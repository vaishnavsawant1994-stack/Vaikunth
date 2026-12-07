"""Additional cloud voice adapters. All provider requests require explicit consent in voice.py.
Fixed destinations only; never include credential or upstream response in errors.
"""
import base64, io, os, re, shutil, subprocess, time, wave, uuid, json
from xml.sax.saxutils import escape, quoteattr
import httpx
from fastapi import HTTPException

PROVIDERS={
 'google-cloud':('Google Cloud Speech','GOOGLE_CLOUD_ACCESS_TOKEN','https://texttospeech.googleapis.com/v1'),
 'azure':('Azure Speech','AZURE_SPEECH_KEY',''),
 'assemblyai':('AssemblyAI','ASSEMBLYAI_API_KEY','https://api.assemblyai.com/v2'),
 'fish':('Fish Audio','FISH_API_KEY','https://api.fish.audio'),
 'aws-polly':('Amazon Polly','AWS_PROFILE',''),
 'aws-transcribe':('Amazon Transcribe','AWS_PROFILE',''),
}
STT={'google-cloud','azure','assemblyai','aws-transcribe'}
TTS={'google-cloud','azure','fish','aws-polly'}
LOCALES={'auto':'en-US','en':'en-US','hi':'hi-IN','mr':'mr-IN','de':'de-DE','es':'es-ES','fr':'fr-FR','gu':'gu-IN','ta':'ta-IN','te':'te-IN','bn':'bn-IN','ja':'ja-JP'}

def azure_region(p):
    region=os.getenv('AZURE_SPEECH_REGION') or p.azure_region
    if not re.fullmatch(r'[a-z][a-z0-9]{1,39}',region): raise HTTPException(422,'Configure a valid Azure Speech region first.')
    return region

def pcm_wav(data,rate=16000):
    if not data or len(data)%2: raise ValueError('Invalid PCM')
    out=io.BytesIO()
    with wave.open(out,'wb') as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes(data)
    return out.getvalue()

def normalize_wav(data):
    # All inputs decoded locally and capped at 60 seconds. No shell, no filenames supplied by user.
    if not shutil.which('ffmpeg'): raise HTTPException(503,'Install FFmpeg for this speech provider.')
    try:
        proc=subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','pipe','-i','pipe:0','-t','61','-ac','1','-ar','16000','-f','s16le','pipe:1'],input=data,capture_output=True,timeout=25,check=True)
        if not proc.stdout or len(proc.stdout)>16000*2*60: raise ValueError()
        return pcm_wav(proc.stdout)
    except (subprocess.SubprocessError,ValueError,OSError): raise HTTPException(422,'Could not decode audio or recording exceeds 60 seconds.')

def aws_client(service):
    if not os.getenv('AWS_PROFILE'): raise HTTPException(503,'Configure an AWS CLI profile and AWS_PROFILE in the backend environment.')
    try:
        import boto3
        from botocore.config import Config
        return boto3.Session(profile_name=os.environ['AWS_PROFILE'],region_name=os.getenv('AWS_REGION','us-east-1')).client(service,config=Config(connect_timeout=10,read_timeout=30,retries={'max_attempts':1}))
    except Exception: raise HTTPException(503,'AWS profile or optional boto3 dependency unavailable.')

def headers(provider,key):
    if provider=='azure':return {'Ocp-Apim-Subscription-Key':key}
    if provider=='assemblyai':return {'Authorization':key}
    return {'Authorization':'Bearer '+key}

def google_headers(key):
    h=headers('google-cloud',key)
    if os.getenv('GOOGLE_CLOUD_QUOTA_PROJECT'): h['x-goog-user-project']=os.environ['GOOGLE_CLOUD_QUOTA_PROJECT']
    return h

def verify(provider,key,p):
    if provider=='aws-transcribe':
        try: aws_client('transcribe').list_transcription_jobs(MaxResults=1); return []
        except HTTPException: raise
        except Exception: raise HTTPException(502,'AWS Transcribe discovery failed.')
    if provider=='aws-polly':
        try: return [{'id':v['Id'],'name':v['Name']} for v in aws_client('polly').describe_voices()['Voices']]
        except HTTPException: raise
        except Exception: raise HTTPException(502,'AWS Polly voice discovery failed.')
    try:
        with httpx.Client(timeout=15,trust_env=False) as c:
            h=headers(provider,key)
            if provider=='google-cloud':
                r=c.get(PROVIDERS[provider][2]+'/voices',headers=google_headers(key));r.raise_for_status();return [{'id':v['name'],'name':v['name']} for v in r.json()['voices']]
            if provider=='azure':
                r=c.get('https://'+azure_region(p)+'.tts.speech.microsoft.com/cognitiveservices/voices/list',headers=h);r.raise_for_status();return [{'id':v['ShortName'],'name':v['ShortName']} for v in r.json()]
            if provider=='assemblyai':
                r=c.get(PROVIDERS[provider][2]+'/transcript',headers=h,params={'limit':1});r.raise_for_status();return []
            if provider=='fish':
                r=c.get(PROVIDERS[provider][2]+'/model',headers=h,params={'page_size':1,'self':True});r.raise_for_status();return []
    except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError): raise HTTPException(502,'Voice provider verification failed. Check credential, region and account permissions.')
    raise HTTPException(404,'Unknown provider.')

def aws_transcribe(p,data):
    bucket=os.getenv('VAIKUNTH_TRANSCRIBE_BUCKET','')
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]',bucket): raise HTTPException(503,'Set VAIKUNTH_TRANSCRIBE_BUCKET to your existing private, same-region S3 bucket.')
    s3=aws_client('s3'); tr=aws_client('transcribe'); job='vaikunth-'+uuid.uuid4().hex; prefix='vaikunth-voice/'+job; inp=prefix+'/audio.wav'; out=prefix+'/transcript.json'; started=False; uploaded=False
    try:
        s3.put_object(Bucket=bucket,Key=inp,Body=normalize_wav(data),ContentType='audio/wav',ServerSideEncryption='AES256'); uploaded=True
        tr.start_transcription_job(TranscriptionJobName=job,Media={'MediaFileUri':f's3://{bucket}/{inp}'},MediaFormat='wav',OutputBucketName=bucket,OutputKey=out,**({'IdentifyLanguage':True} if p.language=='auto' else {'LanguageCode':LOCALES[p.language]})); started=True
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            j=tr.get_transcription_job(TranscriptionJobName=job)['TranscriptionJob']; state=j['TranscriptionJobStatus']
            if state=='COMPLETED':
                with s3.get_object(Bucket=bucket,Key=out)['Body'] as f: result=json.loads(f.read(4*1024*1024))
                return ' '.join(x['transcript'] for x in result['results']['transcripts'])
            if state=='FAILED': raise ValueError()
            time.sleep(2)
        raise HTTPException(504,'AWS transcription exceeded the polling limit; verify provider job and storage cleanup.')
    except HTTPException: raise
    except Exception: raise HTTPException(502,'AWS transcription failed; verify job and storage cleanup. No fallback.')
    finally:
        if started:
            try: tr.delete_transcription_job(TranscriptionJobName=job)
            except Exception: pass
        if uploaded:
            for k in (inp,out):
                try: s3.delete_object(Bucket=bucket,Key=k)
                except Exception: pass

def transcribe(provider,p,key,data,mime,ext):
    if provider not in STT: raise HTTPException(422,'Provider does not support configured listening.')
    if provider=='aws-transcribe':return aws_transcribe(p,data)
    h=headers(provider,key);lang=LOCALES[p.language]
    try:
        with httpx.Client(timeout=60,trust_env=False) as c:
            if provider=='google-cloud':
                audio=normalize_wav(data)
                r=c.post('https://speech.googleapis.com/v1/speech:recognize',headers=google_headers(key),json={'config':{'encoding':'LINEAR16','sampleRateHertz':16000,'languageCode':lang,'enableAutomaticPunctuation':True},'audio':{'content':base64.b64encode(audio).decode()}});r.raise_for_status();return ' '.join(x['alternatives'][0]['transcript'] for x in r.json().get('results',[]) if x.get('alternatives'))
            if provider=='azure':
                r=c.post('https://'+azure_region(p)+'.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1',headers={**h,'Content-Type':'audio/wav; codecs=audio/pcm; samplerate=16000'},params={'language':lang},content=normalize_wav(data));r.raise_for_status();j=r.json();return j.get('DisplayText','') if j.get('RecognitionStatus') in ('Success','NoMatch','InitialSilenceTimeout') else (_ for _ in ()).throw(ValueError())
            root=PROVIDERS[provider][2]
            r=c.post(root+'/upload',headers={**h,'Content-Type':'application/octet-stream'},content=data);r.raise_for_status();url=r.json()['upload_url']
            if not isinstance(url,str) or not url.startswith('https://'): raise ValueError()
            r=c.post(root+'/transcript',headers=h,json={'audio_url':url,**({'language_detection':True} if p.language=='auto' else {'language_code':p.language})});r.raise_for_status();ident=r.json()['id']
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',ident):raise ValueError()
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                r=c.get(root+'/transcript/'+ident,headers=h,timeout=10);r.raise_for_status();j=r.json()
                if j['status']=='completed':return j.get('text') or ''
                if j['status']=='error':raise ValueError()
                time.sleep(2)
            raise HTTPException(504,'AssemblyAI job still pending; provider may retain the upload and job.')
    except (httpx.HTTPError,ValueError,KeyError,TypeError,IndexError,AttributeError): raise HTTPException(502,'Cloud transcription failed; no fallback was used.')

def speak(provider,p,key,text):
    if provider not in TTS: raise HTTPException(422,'Provider does not support speaking.')
    if provider=='aws-polly':
        try:
            result=aws_client('polly').synthesize_speech(Text=text,VoiceId=p.polly_voice,Engine=p.polly_engine,OutputFormat='pcm',SampleRate='16000')
            with result['AudioStream'] as stream: return pcm_wav(stream.read())
        except HTTPException: raise
        except Exception: raise HTTPException(502,'AWS Polly synthesis failed; no fallback was used.')
    h=headers(provider,key);lang=LOCALES[p.language]
    try:
        with httpx.Client(timeout=120,trust_env=False) as c:
            if provider=='google-cloud':
                v={'languageCode':lang,**({'name':p.google_voice} if p.google_voice else {})}
                if p.google_voice: v['languageCode']='-'.join(p.google_voice.split('-')[:2])
                r=c.post(PROVIDERS[provider][2]+'/text:synthesize',headers=google_headers(key),json={'input':{'text':text},'voice':v,'audioConfig':{'audioEncoding':'LINEAR16','speakingRate':p.speed}});r.raise_for_status();return base64.b64decode(r.json()['audioContent'],validate=True)
            if provider=='azure':
                voice=p.azure_voice;lang='-'.join(voice.split('-')[:2]);ssml='<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang='+quoteattr(lang)+'><voice name='+quoteattr(voice)+'><prosody rate='+quoteattr(f'{(p.speed-1)*100:+.0f}%')+'>'+escape(text)+'</prosody></voice></speak>'
                r=c.post('https://'+azure_region(p)+'.tts.speech.microsoft.com/cognitiveservices/v1',headers={**h,'Content-Type':'application/ssml+xml','X-Microsoft-OutputFormat':'riff-16khz-16bit-mono-pcm','User-Agent':'Vaikunth'},content=ssml.encode());r.raise_for_status();return r.content
            if not re.fullmatch(r'[a-fA-F0-9]{32}',p.fish_voice): raise HTTPException(422,'Enter a valid Fish Audio voice reference ID.')
            r=c.post(PROVIDERS[provider][2]+'/v1/tts',headers=h,json={'text':text,'format':'wav','reference_id':p.fish_voice});r.raise_for_status();return r.content
    except (httpx.HTTPError,ValueError,TypeError,KeyError):raise HTTPException(502,'Cloud synthesis failed; no fallback was used.')
