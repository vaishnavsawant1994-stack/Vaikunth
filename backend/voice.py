"""Local-first voice API. Downloads are limited to curated model files; no automatic cloud fallback."""
import io
import json
import hashlib
import hmac
import re
import os
import shutil
import tempfile
import threading
import wave
import subprocess
from pathlib import Path
from typing import Literal
from importlib.util import find_spec
import httpx
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, SecretStr
from backend import voice_providers as vp, wake_engine

router = APIRouter(prefix='/api/voice')
ROOT = Path(os.getenv('VAIKUNTH_VOICE_DIR', str(Path.home() / '.vaikunth' / 'voice')))
LOCK = threading.RLock()
JOBS = {}
MAX_BYTES = 25 * 1024 * 1024
HUB = 'https://huggingface.co/'
OPENAI = 'https://api.openai.com/v1'
CATALOG = {}
for size in ('tiny', 'base', 'small', 'medium', 'large-v3'):
    repo = f'Systran/faster-whisper-{size}'
    CATALOG[f'whisper-{size}'] = dict(name=f'Whisper {size}', kind='stt', engine='faster-whisper', language='Multilingual', source=HUB+repo, files={f:HUB+repo+'/resolve/main/'+f for f in ('config.json','model.bin','tokenizer.json','vocabulary.json' if size=='large-v3' else 'vocabulary.txt')})
for ident, folder, name, lang in [('en_US-lessac-medium','en/en_US/lessac/medium','Lessac','English (US)'),('en_GB-alan-medium','en/en_GB/alan/medium','Alan','English (UK)'),('hi_IN-pratham-medium','hi/hi_IN/pratham/medium','Pratham','Hindi'),('mr_IN-google-medium','mr/mr_IN/google/medium','Google','Marathi')]:
    repo = 'rhasspy/piper-voices'
    CATALOG[ident] = dict(name=name,kind='tts',engine='Piper',language=lang,source=HUB+repo+'/tree/main/'+folder,files={f:HUB+repo+'/resolve/main/'+folder+'/'+f for f in (ident+'.onnx',ident+'.onnx.json')})

class Preferences(BaseModel):
    stt: str = 'whisper-tiny'
    tts: str = 'system'
    language: Literal['auto','en','hi','mr','de','es','fr','gu','ta','te','bn','ja'] = 'auto'
    speed: float = Field(1,ge=.5,le=1.5)
    pitch: float = Field(1,ge=.5,le=1.5)
    volume: float = Field(.8,ge=0,le=1)
    auto_speak: bool = False
    cloud_allowed: bool = False
    cloud_voice: Literal['alloy','ash','ballad','coral','echo','fable','nova','onyx','sage','shimmer','verse','marin','cedar'] = 'alloy'
    elevenlabs_voice: str = Field("",max_length=100)
    deepgram_voice: str = Field("aura-2-asteria-en",max_length=100)
    azure_region: str = Field("eastus",max_length=40)
    azure_voice: str = Field("en-US-JennyNeural",max_length=100)
    google_voice: str = Field("",max_length=100)
    fish_voice: str = Field("",max_length=100)
    polly_voice: str = Field("Joanna",max_length=60)
    polly_engine: Literal["standard","neural","long-form","generative"] = "standard"
    wake_phrase: str = Field("Hey Vaikunth",min_length=1,max_length=80)
    wake_engine: Literal["phrase","onnx"] = "phrase"
    wake_threshold: float = Field(.5,ge=.1,le=.95)
    noise: bool = True
    echo: bool = True

class KeyRequest(BaseModel):
    key: SecretStr = Field(min_length=8,max_length=512)

class SpeakRequest(BaseModel):
    text: str = Field(min_length=1,max_length=4000)


# Browser-facing API is intended for same-origin local use only. Reject cross-site writes.
def guard(request: Request):
    if request.url.hostname not in ('localhost','127.0.0.1','::1','testserver'):
        raise HTTPException(403,'Voice API is local-only.')
    origin = request.headers.get('origin')
    allowed = {'http://localhost:5173','http://127.0.0.1:5173','http://localhost:8000','http://127.0.0.1:8000','http://localhost:4173','http://127.0.0.1:4173'}
    native_origin = os.getenv('VAIKUNTH_ALLOWED_ORIGIN')
    if native_origin:
        allowed.add(native_origin)
    if origin and origin not in allowed:
        raise HTTPException(403,'Only the local Vaikunth interface is allowed.')
    runtime_token = os.getenv('VAIKUNTH_RUNTIME_TOKEN')
    if runtime_token and not hmac.compare_digest(request.headers.get('x-vaikunth-token', ''), runtime_token):
        raise HTTPException(403,'Desktop runtime authentication required.')

def prefs():
    p=ROOT/'preferences.json'
    if p.exists():
        try: return Preferences.model_validate_json(p.read_text(encoding='utf-8'))
        except (ValueError,OSError): raise HTTPException(500,'Voice preferences could not be read.')
    return Preferences()

def save(p):
    ROOT.mkdir(parents=True,exist_ok=True)
    with LOCK:
        temp=ROOT/'preferences.tmp'; temp.write_text(p.model_dump_json(),encoding='utf-8'); temp.replace(ROOT/'preferences.json')

def entry(model):
    if model not in CATALOG: raise HTTPException(404,'Unknown voice model.')
    return CATALOG[model]

def installed(model):
    return all((ROOT/'models'/model/f).is_file() and (ROOT/'models'/model/f).stat().st_size>0 for f in entry(model)['files'])

def keyring():
    try:
        import keyring as kr
        if kr.get_keyring().priority <= 0 or 'plaintext' in type(kr.get_keyring()).__name__.lower() or not type(kr.get_keyring()).__module__.startswith(('keyring.backends.Windows','keyring.backends.macOS','keyring.backends.SecretService','keyring.backends.kwallet')):
            raise RuntimeError('No supported secure keyring')
        return kr
    except Exception: raise HTTPException(503,'OS credential store unavailable. Install/configure keyring or use OPENAI_API_KEY in the backend environment.')

def cloud_key():
    if os.getenv('OPENAI_API_KEY'): return os.environ['OPENAI_API_KEY']
    try: return keyring().get_password('Vaikunth Voice','openai')
    except Exception: return None

def require_cloud(p):
    if not p.cloud_allowed: raise HTTPException(403,'Cloud audio processing is not enabled.')
    key=cloud_key()
    if not key: raise HTTPException(503,'Connect an OpenAI voice credential first.')
    return {'Authorization':f'Bearer {key}'}

@router.get('/status')
def status(request:Request):
    guard(request)
    with LOCK:
        models=[{**{k:v for k,v in m.items() if k!='files'},'id':i,'installed':installed(i),'job':{k:v for k,v in JOBS.get(i,{}).items() if k!='cancel'}} for i,m in CATALOG.items()]
    from backend import gemini_live
    return {'gemini_configured':bool(gemini_live.key()),'preferences':prefs(),'models':models,'engines':{'whisper':find_spec('faster_whisper') is not None,'piper':find_spec('piper_tts') is not None or find_spec('piper') is not None,'espeak':bool(shutil.which('espeak-ng') or shutil.which('espeak')),'wake_onnx':wake_engine.available(ROOT)},'openai_configured':bool(cloud_key()),'providers':[{ 'id':i,'name':v[0],'configured':bool(vp.credential(i)), 'stt':i in vp.STT, 'tts':i in vp.TTS } for i,v in vp.PROVIDERS.items()]}

@router.put('/preferences')
def configure(p:Preferences,request:Request):
    guard(request)
    if p.stt in vp.PROVIDERS and p.stt not in vp.STT: raise HTTPException(422,'Provider does not support listening.')
    if p.tts in vp.PROVIDERS and p.tts not in vp.TTS: raise HTTPException(422,'Provider does not support speaking.')
    if p.stt not in ('openai',*vp.PROVIDERS) and entry(p.stt)['kind']!='stt': raise HTTPException(422,'Choose a listening model.')
    if p.tts not in ('system','espeak','openai',*vp.PROVIDERS) and entry(p.tts)['kind']!='tts': raise HTTPException(422,'Choose a speaking model.')
    if any(x in ('openai',*vp.PROVIDERS) for x in (p.stt,p.tts)) and not p.cloud_allowed: raise HTTPException(403,'Explicitly permit cloud audio first.')
    save(p); return p

@router.put('/providers/openai')
def connect(body:KeyRequest,request:Request):
    guard(request)
    kr=keyring()
    try:
        with httpx.Client(timeout=15,trust_env=False) as client: r=client.get(OPENAI+'/models',headers={'Authorization':'Bearer '+body.key.get_secret_value()}); r.raise_for_status()
    except httpx.HTTPError: raise HTTPException(502,'Provider authentication or network check failed.')
    try: kr.set_password('Vaikunth Voice','openai',body.key.get_secret_value())
    except Exception: raise HTTPException(503,'Could not save credentials securely.')
    return {'configured':True,'detail':'Model endpoint authenticated; audio capability still needs testing.'}

@router.delete('/providers/openai')
def disconnect(request:Request):
    guard(request); kr=keyring()
    try:
        if kr.get_password('Vaikunth Voice','openai'): kr.delete_password('Vaikunth Voice','openai')
    except Exception: raise HTTPException(503,'Could not remove stored credential.')
    return {'configured':bool(os.getenv('OPENAI_API_KEY'))}

def download(model,job):
    # Each model has an isolated staging area. Resume only when a strong validator and exact range match.
    final=ROOT/'models'/model; stage=final.with_name(model+'.resume'); meta_file=stage/'resume.json'
    try:
        final.parent.mkdir(parents=True,exist_ok=True)
        if job['cancel'].is_set(): raise InterruptedError()
        stage.mkdir(exist_ok=True)
        try: meta=json.loads(meta_file.read_text())
        except (ValueError,OSError): meta={}
        def remember():
            temp=stage/'resume.tmp';temp.write_text(json.dumps(meta));temp.replace(meta_file)
        with httpx.Client(timeout=httpx.Timeout(60,connect=15),follow_redirects=True,trust_env=False) as c:
            for i,(name,url) in enumerate(entry(model)['files'].items()):
                if job['cancel'].is_set(): raise InterruptedError()
                fpath=stage/name; record=meta.get(name,{})
                if record.get('complete') and fpath.is_file() and fpath.stat().st_size==record.get('size'):
                    h=hashlib.sha256()
                    with fpath.open('rb') as f:
                        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
                    if h.hexdigest()==record.get('sha256'):
                        with LOCK: job.update(file=name,files_done=i+1,bytes=0,total_bytes=0)
                        continue
                offset=fpath.stat().st_size if fpath.is_file() and record.get('etag') and not record.get('complete') else 0
                headers={'Accept-Encoding':'identity',**({'Range':f'bytes={offset}-','If-Range':record['etag']} if offset else {})}
                with c.stream('GET',url,headers=headers) as r:
                    r.raise_for_status(); length=int(r.headers.get('content-length','0')); etag=r.headers.get('etag',''); etag=etag if etag and not etag.startswith('W/') else ''
                    if r.status_code==206:
                        match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',r.headers.get('content-range',''))
                        if not offset or not match or int(match[1])!=offset or etag!=record.get('etag') or int(match[2])!=int(match[3])-1: raise IOError('Range mismatch; retry')
                        total=int(match[3]); mode='ab'; count=offset
                    elif r.status_code==200: total=length;mode='wb';count=0
                    else: raise IOError('Unexpected download status')
                    if total>8*1024**3 or (total and shutil.disk_usage(stage).free<total-count+16*1024**2): raise IOError('Insufficient disk space')
                    meta[name]={'etag':etag,'complete':False};remember()
                    with fpath.open(mode) as f:
                        for chunk in r.iter_bytes(256*1024):
                            if job['cancel'].is_set(): raise InterruptedError()
                            count+=len(chunk)
                            if count>8*1024**3: raise IOError('Download too large')
                            f.write(chunk)
                            with LOCK: job.update(file=name,bytes=count,total_bytes=total,files_done=i)
                    if not count or (total and count!=total): raise IOError('Incomplete file')
                    h=hashlib.sha256()
                    with fpath.open('rb') as f:
                        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
                    meta[name]={'etag':etag,'complete':True,'size':count,'sha256':h.hexdigest()};remember()
                with LOCK: job.update(files_done=i+1,bytes=0,total_bytes=0)
        with LOCK:
            if job['cancel'].is_set(): raise InterruptedError()
            # Retain hash manifest for later integrity inspection. Atomic publication on same volume.
            meta_file.rename(stage/'integrity.json')
            if final.exists(): shutil.rmtree(final)
            stage.rename(final); job.update(state='installed')
    except InterruptedError:
        with LOCK: job.update(state='cancelled')
    except Exception:
        with LOCK: job.update(state='failed',error='Download failed. Retry to resume verified partial files, or remove partial data first.')
    finally:
        if stage.is_dir() and not any(stage.iterdir()): stage.rmdir()

@router.post('/models/{model}/download')
def start(model:str,request:Request):
    guard(request); m=entry(model)
    with LOCK:
        if installed(model): return {'state':'installed'}
        if JOBS.get(model,{}).get('state')=='downloading': return {'state':'downloading'}
        if any(j.get('state')=='downloading' for j in JOBS.values()): raise HTTPException(409,'Finish or cancel the current voice download first.')
        job={'state':'downloading','files_done':0,'files_total':len(m['files']),'bytes':0,'total_bytes':0,'cancel':threading.Event()}; JOBS[model]=job
        threading.Thread(target=download,args=(model,job),daemon=True).start()
    return {'state':'downloading'}

@router.post('/models/{model}/cancel')
def cancel(model:str,request:Request):
    guard(request); entry(model)
    with LOCK:
        if JOBS.get(model,{}).get('state')=='downloading': JOBS[model]['cancel'].set()
    return {'requested':True}

@router.delete('/models/{model}')
def remove(model:str,request:Request):
    guard(request); entry(model)
    with LOCK:
        if JOBS.get(model,{}).get('state')=='downloading': raise HTTPException(409,'Cancel download first.')
        if model in (prefs().stt,prefs().tts): raise HTTPException(409,'Select another model before removing this one.')
        shutil.rmtree(ROOT/'models'/model,ignore_errors=True); shutil.rmtree(ROOT/'models'/(model+'.resume'),ignore_errors=True); JOBS.pop(model,None)
    return {'installed':False}

def local_transcribe(model_id,language,data,ext,initial_prompt=None):
    if entry(model_id)['kind']!='stt' or not installed(model_id): raise HTTPException(409,'Download your selected local listening model first.')
    try: from faster_whisper import WhisperModel
    except ImportError: raise HTTPException(503,'Install the optional voice dependencies first.')
    try:
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/('recording'+ext);file.write_bytes(data)
            model=WhisperModel(str(ROOT/'models'/model_id),device='cpu',compute_type='int8',local_files_only=True)
            options={'language':None if language=='auto' else language,'initial_prompt':initial_prompt}
            segments,_=model.transcribe(str(file),vad_filter=True,**options)
            text=' '.join(s.text.strip() for s in segments if s.text.strip()).strip()
            # VAD can discard very short utterances (for example a brief dictated
            # reminder). Retry locally without VAD only when the filtered pass is
            # empty; this does not change provider selection or persist audio.
            if not text:
                segments,_=model.transcribe(str(file),vad_filter=False,**options)
                text=' '.join(s.text.strip() for s in segments if s.text.strip()).strip()
            return text
    except Exception: raise HTTPException(422,'Local transcription failed. Verify the model and recording.')

@router.post('/transcribe')
def transcribe(request:Request,audio:UploadFile=File(...),local_only:bool=Form(False)):
    guard(request); p=prefs(); data=audio.file.read(MAX_BYTES+1)
    if not data or len(data)>MAX_BYTES: raise HTTPException(413,'Recording must be nonempty and no more than 25 MB.')
    mime=(audio.content_type or '').split(';')[0]
    if mime=='video/mp4':
        if not local_only:raise HTTPException(403,'Video transcription is available only through local-only transcription.')
        ext='.mp4'
    else:
        ext={'audio/webm':'.webm','audio/ogg':'.ogg','audio/mp4':'.m4a','audio/wav':'.wav','audio/x-wav':'.wav','audio/mpeg':'.mp3'}.get(mime)
    if not ext: raise HTTPException(415,'Unsupported recording format.')
    if local_only and (p.stt in vp.PROVIDERS or p.stt=='openai'):
        raise HTTPException(403,'Protected chat dictation requires an installed local listening model.')
    if p.stt in vp.PROVIDERS:
        text=vp.transcribe(p.stt,p,data,mime,ext)
    elif p.stt=='openai':
        headers=require_cloud(p)
        try:
            with httpx.Client(timeout=120,trust_env=False) as c:
                r=c.post(OPENAI+'/audio/transcriptions',headers=headers,files={'file':('recording'+ext,data,mime)},data={'model':'gpt-transcribe',**({'language':p.language} if p.language!='auto' else {})}); r.raise_for_status(); text=r.json()['text']
        except (httpx.HTTPError,ValueError,KeyError): raise HTTPException(502,'Cloud transcription failed; no fallback was used.')
    else:
        # Give the app's own short dictation flow a lightweight brand-name hint;
        # attachment and wake-word transcription deliberately remain unhinted.
        if ext=='.mp4':
            text=local_transcribe(p.stt,p.language,data,ext)
        else:
            text=local_transcribe(p.stt,p.language,data,ext,initial_prompt='Vaikunth')
    if not isinstance(text,str): raise HTTPException(502,'Invalid transcription response.')
    return {'text':text.strip()}

@router.post('/speak')
def speak(body:SpeakRequest,request:Request):
    guard(request); p=prefs()
    if not body.text.strip(): raise HTTPException(422,'Enter text to speak.')
    if p.tts=='system': raise HTTPException(409,'System voice playback runs in the browser.')
    if p.tts=='espeak':
        executable=shutil.which('espeak-ng') or shutil.which('espeak')
        if not executable: raise HTTPException(503,'Install eSpeak NG first.')
        try:
            with tempfile.TemporaryDirectory() as tmp:
                file=Path(tmp)/'speech.wav'
                subprocess.run([executable,'-v', 'en' if p.language=='auto' else p.language,'-s',str(round(175*p.speed)),'-w',str(file),'--stdin'],input=body.text.encode('utf-8'),capture_output=True,check=True,timeout=30)
                data=file.read_bytes()
        except (OSError,subprocess.SubprocessError): raise HTTPException(422,'eSpeak speech generation failed.')
    elif p.tts in vp.PROVIDERS:
        data=vp.speak(p.tts,p,body.text)
    elif p.tts=='openai':
        headers=require_cloud(p)
        try:
            with httpx.Client(timeout=120,trust_env=False) as c:
                r=c.post(OPENAI+'/audio/speech',headers=headers,json={'model':'gpt-4o-mini-tts','voice':p.cloud_voice,'input':body.text,'response_format':'wav','speed':p.speed}); r.raise_for_status(); data=r.content
        except httpx.HTTPError: raise HTTPException(502,'Cloud synthesis failed; no fallback was used.')
    else:
        if not installed(p.tts): raise HTTPException(409,'Download your selected speaking model first.')
        try:
            try: from piper_tts import PiperVoice, SynthesisConfig
            except ImportError: from piper import PiperVoice, SynthesisConfig
        except ImportError: raise HTTPException(503,'Install optional voice dependencies first.')
        try:
            result=io.BytesIO(); voice=PiperVoice.load(str(ROOT/'models'/p.tts/(p.tts+'.onnx')))
            with wave.open(result,'wb') as w: voice.synthesize_wav(body.text,w,syn_config=SynthesisConfig(length_scale=1/p.speed))
            data=result.getvalue()
        except Exception: raise HTTPException(422,'Local speech synthesis failed. Verify the voice model.')
    if len(data)<44 or data[:4]!=b'RIFF' or data[8:12]!=b'WAVE': raise HTTPException(502,'Invalid synthesized WAV audio.')
    return Response(data,media_type='audio/wav',headers={'Cache-Control':'no-store'})

@router.put('/providers/{provider}')
def connect_extra(provider:str,body:KeyRequest,request:Request):
    guard(request)
    if provider in ('aws-polly','aws-transcribe'): raise HTTPException(422,'Configure AWS_PROFILE in the backend environment instead.')
    key=body.key.get_secret_value();voices=vp.verify(provider,key);kr=keyring()
    try: kr.set_password('Vaikunth Voice',provider,key)
    except Exception: raise HTTPException(503,'Could not save credentials securely.')
    return {'configured':True,'voices':voices,'detail':'Credential authenticated; speech inference not yet verified.'}

@router.get('/providers/{provider}/voices')
def extra_voices(provider:str,request:Request):
    guard(request); key=vp.credential(provider)
    if not key: raise HTTPException(409,'Connect provider first.')
    return {'voices':vp.verify(provider,key)}

@router.delete('/providers/{provider}')
def disconnect_extra(provider:str,request:Request):
    guard(request)
    if provider not in vp.PROVIDERS: raise HTTPException(404,'Unknown voice provider.')
    if provider in ('aws-polly','aws-transcribe'): raise HTTPException(422,'Remove AWS_PROFILE from the backend environment to disconnect.')
    kr=keyring()
    try:
        if kr.get_password('Vaikunth Voice',provider): kr.delete_password('Vaikunth Voice',provider)
    except Exception: raise HTTPException(503,'Could not remove stored credential.')
    return {'configured':bool(vp.credential(provider))}

@router.post('/realtime')
def realtime(body:vp.Offer,request:Request): return vp.realtime(body,request)

@router.delete('/models/{model}/partial')
def discard_partial(model:str,request:Request):
    guard(request);entry(model)
    with LOCK:
        if JOBS.get(model,{}).get('state')=='downloading': raise HTTPException(409,'Cancel download first.')
        shutil.rmtree(ROOT/'models'/(model+'.resume'),ignore_errors=True);JOBS.pop(model,None)
    return {'detail':'Partial files cleared.'}

@router.post('/wake/check')
def wake_check(request:Request,audio:UploadFile=File(...),phrase:str='Hey Vaikunth'):
    guard(request);p=prefs()
    if p.wake_engine=='phrase' and (p.stt not in CATALOG or entry(p.stt)['kind']!='stt'): raise HTTPException(409,'Wake detection requires a local listening model.')
    # No cloud route, and no transcript is returned or persisted. A bounded speech window is decoded locally.
    def normalize(text): return ' '.join(re.findall(r'[^\W_]+',text.casefold(),flags=re.UNICODE))
    target=normalize(phrase)
    if not target or len(phrase)>80: raise HTTPException(422,'Enter a valid activation phrase (up to 80 characters).')
    data=audio.file.read(2*1024*1024+1)
    if not data or len(data)>2*1024*1024: raise HTTPException(413,'Wake audio window is too large or empty.')
    mime=(audio.content_type or '').split(';')[0];ext={'audio/webm':'.webm','audio/ogg':'.ogg','audio/mp4':'.m4a','audio/wav':'.wav','audio/x-wav':'.wav'}.get(mime)
    if not ext: raise HTTPException(415,'Unsupported activation audio format.')
    if p.wake_engine=='onnx': return {'activated':wake_engine.detect(ROOT,data,p.wake_threshold)}
    transcript=normalize(local_transcribe(p.stt,p.language,data,ext))
    return {'activated':transcript==target or transcript.startswith(target+' ')}
