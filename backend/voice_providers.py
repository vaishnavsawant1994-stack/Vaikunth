"""Explicit cloud speech adapters; provider secrets never returned to the browser."""
import io,os,re,wave,json,hashlib
import httpx
from backend import extra_speech as extra
from fastapi import HTTPException,Request,Response
from pydantic import BaseModel,Field
PROVIDERS={'elevenlabs':('ElevenLabs','ELEVENLABS_API_KEY','https://api.elevenlabs.io/v1'), 'deepgram':('Deepgram','DEEPGRAM_API_KEY','https://api.deepgram.com/v1')}

PROVIDERS.update(extra.PROVIDERS)
STT={'elevenlabs','deepgram'} | extra.STT
TTS={'elevenlabs','deepgram'} | extra.TTS

def credential(provider):
    from backend import voice
    if provider not in PROVIDERS: return None
    if provider in ('aws-polly','aws-transcribe'): return os.getenv('AWS_PROFILE')
    if os.getenv(PROVIDERS[provider][1]): return os.environ[PROVIDERS[provider][1]]
    try: return voice.keyring().get_password('Vaikunth Voice',provider)
    except Exception: return None

def headers(provider,key): return {'xi-api-key':key} if provider=='elevenlabs' else {'Authorization':'Token '+key}
def verify(provider,key):
    if provider not in PROVIDERS: raise HTTPException(404,'Unknown voice provider.')
    if provider in extra.PROVIDERS:
        from backend import voice
        return extra.verify(provider,key,voice.prefs())
    try:
        with httpx.Client(timeout=15,trust_env=False) as c:
            r=c.get(PROVIDERS[provider][2]+('/voices' if provider=='elevenlabs' else '/projects'),headers=headers(provider,key));r.raise_for_status();data=r.json()
        return [{'id':x['voice_id'],'name':x.get('name',x['voice_id'])} for x in data.get('voices',[]) if 'voice_id' in x] if provider=='elevenlabs' else []
    except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError): raise HTTPException(502,'Voice provider verification failed. Check key and account permissions.')

def auth(provider,p):
    if not p.cloud_allowed: raise HTTPException(403,'Cloud audio is not enabled.')
    key=credential(provider)
    if not key: raise HTTPException(503,'Connect the selected voice provider first.')
    return headers(provider,key)

def transcribe(provider,p,data,mime,ext):
    h=auth(provider,p)
    if provider in extra.PROVIDERS: return extra.transcribe(provider,p,credential(provider),data,mime,ext)
    try:
        with httpx.Client(timeout=120,trust_env=False) as c:
            if provider=='elevenlabs':
                r=c.post(PROVIDERS[provider][2]+'/speech-to-text',headers=h,files={'file':('recording'+ext,data,mime)},data={'model_id':'scribe_v1'});r.raise_for_status();return r.json()['text']
            r=c.post(PROVIDERS[provider][2]+'/listen',headers={**h,'Content-Type':mime},params={'model':'nova-3',**({'detect_language':'true'} if p.language=='auto' else {'language':p.language})},content=data);r.raise_for_status();return r.json()['results']['channels'][0]['alternatives'][0]['transcript']
    except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError,AttributeError): raise HTTPException(502,'Cloud transcription failed; no fallback was used.')

def speak(provider,p,text):
    h=auth(provider,p)
    if provider in extra.PROVIDERS: return extra.speak(provider,p,credential(provider),text)
    try:
        with httpx.Client(timeout=120,trust_env=False) as c:
            if provider=='elevenlabs':
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',p.elevenlabs_voice): raise HTTPException(422,'Select a valid ElevenLabs voice ID.')
                r=c.post(PROVIDERS[provider][2]+'/text-to-speech/'+p.elevenlabs_voice,headers=h,params={'output_format':'pcm_16000'},json={'text':text,'model_id':'eleven_multilingual_v2'});r.raise_for_status()
                if not r.content or len(r.content)%2: raise ValueError('Invalid PCM')
                out=io.BytesIO()
                with wave.open(out,'wb') as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(r.content)
                return out.getvalue()
            if not re.fullmatch(r'aura-[a-zA-Z0-9-]{1,80}',p.deepgram_voice): raise HTTPException(422,'Invalid Deepgram voice model.')
            r=c.post(PROVIDERS[provider][2]+'/speak',headers=h,params={'model':p.deepgram_voice,'encoding':'linear16','container':'wav'},json={'text':text});r.raise_for_status();return r.content
    except (httpx.HTTPError,ValueError,TypeError): raise HTTPException(502,'Cloud synthesis failed; no fallback was used.')

class Offer(BaseModel):
    sdp:str=Field(min_length=5,max_length=100000)

# Browser WebRTC peer is negotiated via the server; long-lived API key never leaves server.
def realtime(offer,request):
    from backend import voice
    voice.guard(request); p=voice.prefs();h=voice.require_cloud(p)
    if not offer.sdp.startswith('v=0') or 'm=audio' not in offer.sdp: raise HTTPException(422,'Invalid audio SDP offer.')
    session={'type':'realtime','model':os.getenv('VAIKUNTH_REALTIME_MODEL','gpt-realtime'),'instructions':'You are Vaikunth, a helpful personal AI. Be clear, practical and honest. Do not claim to perform actions. Respond in the language spoken by the user.','audio':{'output':{'voice':'marin'}}}
    try:
        with httpx.Client(timeout=45,trust_env=False) as c:
            r=c.post(voice.OPENAI+'/realtime/calls',headers={**h,'Accept':'application/sdp','OpenAI-Safety-Identifier':hashlib.sha256(str(voice.ROOT).encode()).hexdigest()},files={'sdp':(None,offer.sdp,'application/sdp'),'session':(None,json.dumps(session),'application/json')});r.raise_for_status()
        if not r.text.startswith('v=0') or len(r.content)>100000: raise ValueError()
        return Response(r.content,media_type='application/sdp',headers={'Cache-Control':'no-store'})
    except (httpx.HTTPError,ValueError): raise HTTPException(502,'Realtime connection failed. Check account access and network. No fallback used.')
