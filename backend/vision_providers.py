"""Additional fixed-destination visual adapters. No frontend-controlled network destinations."""
import base64, os, re
from urllib.parse import urlsplit
import httpx
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from backend import ai_setup, voice, voice_providers, extra_speech

EXTRA={'azure-openai':('Microsoft Azure OpenAI','AZURE_OPENAI_API_KEY'), 'huggingface':('Hugging Face','HF_TOKEN'), 'google-cloud-vision':('Google Cloud Vision','GOOGLE_CLOUD_ACCESS_TOKEN'), 'aws-rekognition':('Amazon Rekognition','AWS_PROFILE'), 'custom':('Custom local compatible API','VAIKUNTH_VISION_CUSTOM_KEY')}
TASKS={'google-cloud-vision':['text-detection','label-detection'],'aws-rekognition':['text-detection','label-detection']}
SHARED=['openai','google','anthropic','openrouter','xai']
class Key(BaseModel):
    key:SecretStr=Field(min_length=8,max_length=512)


def credential(provider):
    if provider in SHARED:return ai_setup.credential(provider)
    if provider=='aws-rekognition':return os.getenv('AWS_PROFILE')
    if provider=='google-cloud-vision':return voice_providers.credential('google-cloud')
    if provider not in EXTRA:return None
    if os.getenv(EXTRA[provider][1]):return os.environ[EXTRA[provider][1]]
    try:return voice.keyring().get_password('Vaikunth Vision',provider)
    except Exception:return None


def endpoint(provider):
    if provider in SHARED:return ai_setup.PROVIDERS[provider][1]
    if provider=='huggingface':return 'https://router.huggingface.co/v1'
    if provider=='azure-openai':
        raw=os.getenv('AZURE_OPENAI_ENDPOINT','').rstrip('/')
        if not re.fullmatch(r'https://[a-zA-Z0-9][a-zA-Z0-9-]{0,62}\.openai\.azure\.com(?:/openai/v1)?',raw):raise HTTPException(503,'Set AZURE_OPENAI_ENDPOINT to your Azure resource HTTPS URL in the backend environment.')
        return raw if raw.endswith('/openai/v1') else raw+'/openai/v1'
    if provider=='custom':
        raw=os.getenv('VAIKUNTH_VISION_CUSTOM_URL','').rstrip('/')
        try:u=urlsplit(raw);port=u.port
        except ValueError:raise HTTPException(503,'Invalid custom local vision endpoint.')
        if u.scheme not in ('http','https') or u.hostname not in ('127.0.0.1','::1') or u.username or u.password or u.query or u.fragment or port is None or u.path!='/v1':raise HTTPException(503,'Set VAIKUNTH_VISION_CUSTOM_URL to an explicitly trusted loopback IP, port and /v1 path.')
        return raw
    raise HTTPException(404,'Unknown vision provider.')


def configured(provider):
    if provider in TASKS:return bool(credential(provider))
    if provider not in SHARED:
        try:endpoint(provider)
        except HTTPException:return False
    return bool(credential(provider)) or provider=='custom'


def headers(provider,key):
    if provider in SHARED:return ai_setup.headers(provider,key)
    if provider=='azure-openai':return {'api-key':key}
    return {'Authorization':'Bearer '+key} if key else {}


def discover(provider):
    if provider in SHARED:
        key=credential(provider)
        if not key:raise HTTPException(409,'Connect this provider in Setup AI first.')
        return ai_setup.models(provider,key)
    if provider not in EXTRA:raise HTTPException(404,'Unknown vision provider.')
    if not configured(provider):raise HTTPException(409,'Configure provider credentials and endpoint first.')
    if provider in TASKS:return TASKS[provider]
    if provider=='azure-openai':return []  # Deployment names are user-specific; no resource management call.
    try:
        with httpx.Client(timeout=15,trust_env=False,follow_redirects=False) as c:
            r=c.get(endpoint(provider)+'/models',headers=headers(provider,credential(provider)));r.raise_for_status();return sorted({x['id'] for x in r.json()['data'] if isinstance(x.get('id'),str)})[:1000]
    except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError):raise HTTPException(502,'Provider discovery failed. Check credentials and endpoint.')


def connect(provider,body):
    if provider not in ('azure-openai','huggingface','custom'):raise HTTPException(422,'Use Setup AI, Setup Voice or your configured AWS profile for shared credentials.')
    endpoint(provider)
    key=body.key.get_secret_value()
    if provider in ('huggingface','custom'):
        try:
            with httpx.Client(timeout=15,trust_env=False,follow_redirects=False) as c:
                r=c.get(endpoint(provider)+'/models',headers=headers(provider,key));r.raise_for_status()
        except httpx.HTTPError:raise HTTPException(502,'Credential verification failed.')
    # Azure requires a deployment-specific inference check; do not make a paid call on save.
    try:voice.keyring().set_password('Vaikunth Vision',provider,key)
    except Exception:raise HTTPException(503,'Secure OS credential store unavailable.')
    return {'configured':True,'verified':provider!='azure-openai'}


def disconnect(provider):
    if provider not in ('azure-openai','huggingface','custom'):raise HTTPException(422,'Remove shared credentials in the corresponding setup module.')
    try:
        kr=voice.keyring()
        if kr.get_password('Vaikunth Vision',provider):kr.delete_password('Vaikunth Vision',provider)
    except Exception:raise HTTPException(503,'Secure OS credential store unavailable.')
    return {'configured':configured(provider)}


def specialized(c,provider,model,key,data,b64):
    if model not in TASKS[provider]:raise HTTPException(422,'Choose text-detection or label-detection for this specialized service.')
    try:
        if provider=='google-cloud-vision':
            mode='TEXT_DETECTION' if model=='text-detection' else 'LABEL_DETECTION'
            r=c.post('https://vision.googleapis.com/v1/images:annotate',headers=extra_speech.google_headers(key),json={'requests':[{'image':{'content':b64},'features':[{'type':mode}]}]});r.raise_for_status();d=r.json()['responses'][0]
            if d.get('error'):raise ValueError()
            if model=='text-detection':reply=d.get('fullTextAnnotation',{}).get('text') or (d.get('textAnnotations') or [{}])[0].get('description','')
            else:reply='\n'.join(f"{x['description']} ({float(x['score'])*100:.0f}%)" for x in d.get('labelAnnotations',[]))
        else:
            if len(data)>5*1024*1024:raise HTTPException(413,'Rekognition byte input is limited to 5 MiB. Choose a lower quality profile.')
            aws=extra_speech.aws_client('rekognition')
            if model=='text-detection':reply='\n'.join(x['DetectedText'] for x in aws.detect_text(Image={'Bytes':data}).get('TextDetections',[]) if x.get('Type')=='LINE')
            else:reply='\n'.join(f"{x['Name']} ({float(x['Confidence']):.0f}%)" for x in aws.detect_labels(Image={'Bytes':data},MaxLabels=20,MinConfidence=60).get('Labels',[]))
        return reply or 'No matching text or labels detected.'
    except HTTPException:raise
    except Exception:raise HTTPException(502,'Specialized vision request failed. Check account permissions and model task.')
