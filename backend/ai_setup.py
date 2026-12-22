"""Local-only model administration and explicit cloud routing. No automatic fallback."""
import json, os, platform, re, shutil, threading
from pathlib import Path
from urllib.parse import quote
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from backend import voice
from backend.local_model_router import select_local_model

router=APIRouter(prefix='/api/ai')
ROOT=Path(os.getenv('VAIKUNTH_AI_DIR',str(Path.home()/'.vaikunth'/'ai')))
PROVIDERS={
 'openai':('OpenAI','https://api.openai.com/v1','OPENAI_API_KEY'),
 'openrouter':('OpenRouter','https://openrouter.ai/api/v1','OPENROUTER_API_KEY'),
 'deepseek':('DeepSeek','https://api.deepseek.com/v1','DEEPSEEK_API_KEY'),
 'groq':('Groq','https://api.groq.com/openai/v1','GROQ_API_KEY'),
 'xai':('xAI','https://api.x.ai/v1','XAI_API_KEY'),
 'anthropic':('Anthropic','https://api.anthropic.com/v1','ANTHROPIC_API_KEY'),
 'google':('Google Gemini','https://generativelanguage.googleapis.com/v1beta/openai','GEMINI_API_KEY'),
}
CATALOG=['qwen2.5:3b','llama3.2:3b','gemma3:4b','deepseek-r1:7b','mistral:7b','phi4-mini:3.8b','gpt-oss:20b']
LOCK=threading.RLock(); JOBS={}
class Selection(BaseModel):
    provider:str='local'
    model:str=Field(min_length=1,max_length=200)
    cloud_allowed:bool=False
class Key(BaseModel):
    key:SecretStr=Field(min_length=8,max_length=512)
class Pull(BaseModel):
    model:str=Field(min_length=1,max_length=200)

def selection():
    f=ROOT/'selection.json'
    if not f.exists(): return Selection(model=os.getenv('VAIKUNTH_MODEL','qwen2.5:3b'))
    try: return Selection.model_validate_json(f.read_text())
    except (ValueError,OSError): raise HTTPException(500,'AI settings are unreadable.')

def credential(p):
    if p=='openai': return voice.cloud_key()
    if p not in PROVIDERS: return None
    if os.getenv(PROVIDERS[p][2]): return os.environ[PROVIDERS[p][2]]
    try: return voice.keyring().get_password('Vaikunth AI',p)
    except Exception: return None

def headers(p,key):
    return {'x-api-key':key,'anthropic-version':'2023-06-01'} if p=='anthropic' else {'Authorization':'Bearer '+key}

def google_chat_model(name):
    """Keep model discovery focused on ordinary text chat, not specialized media/tools."""
    model=name.removeprefix('models/').casefold()
    if not model.startswith(('gemini-','gemma-')): return False
    specialized=('-image','-tts','-transcribe','-audio','-live','-robotics','computer-use','embedding','nano-banana')
    return not any(kind in model for kind in specialized)

def models(p,key):
    if p not in PROVIDERS: raise HTTPException(404,'Unknown provider.')
    try:
        with httpx.Client(timeout=15,trust_env=False) as c:
            if p=='google':
                # The Gemini OpenAI-compatible model list includes resource-style
                # IDs (models/foo), while chat/completions expects foo. Use the
                # native catalog for generation capability metadata and paginate
                # it so non-generative models are not offered as Chat models.
                found=set(); token=''; seen_tokens=set()
                for _ in range(10):
                    params={'pageSize':100}
                    if token: params['pageToken']=token
                    r=c.get('https://generativelanguage.googleapis.com/v1beta/models',
                            headers={'x-goog-api-key':key},params=params)
                    r.raise_for_status(); payload=r.json()
                    rows=payload.get('models',[]) if isinstance(payload,dict) else []
                    if not isinstance(rows,list): raise ValueError('Invalid Gemini model catalog.')
                    for item in rows:
                        if not isinstance(item,dict): continue
                        name=item.get('name'); methods=item.get('supportedGenerationMethods')
                        if isinstance(name,str) and google_chat_model(name) and isinstance(methods,list) and 'generateContent' in methods:
                            found.add(name.removeprefix('models/'))
                    next_token=payload.get('nextPageToken','') if isinstance(payload,dict) else ''
                    if not isinstance(next_token,str) or not next_token or next_token in seen_tokens:
                        break
                    seen_tokens.add(next_token); token=next_token
                return sorted(found)[:1000]
            r=c.get(PROVIDERS[p][1]+'/models',headers=headers(p,key));r.raise_for_status()
            data=r.json()['data']
            return sorted({x['id'] for x in data if isinstance(x,dict) and isinstance(x.get('id'),str)})[:1000]
    except (httpx.HTTPError,ValueError,TypeError,KeyError): raise HTTPException(502,'Provider model discovery failed. Check credentials and network.')

def ollama_url(): return os.getenv('VAIKUNTH_OLLAMA_URL','http://127.0.0.1:11434').rstrip('/')

def installed():
    try:
        with httpx.Client(timeout=4,trust_env=False) as c:
            r=c.get(ollama_url()+'/api/tags');r.raise_for_status();return r.json().get('models',[]),True
    except (httpx.HTTPError,ValueError,AttributeError): return [],False

def available_ram_bytes():
    """Return currently available physical RAM, or None when the OS cannot report it."""
    try:
        if hasattr(os,'sysconf'):
            return os.sysconf('SC_AVPHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')
        if os.name=='nt':
            import ctypes
            class Memory(ctypes.Structure):
                _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(name,ctypes.c_ulonglong) for name in ('total','available','totalpage','availablepage','totalvirtual','availablevirtual','extended')]
            memory=Memory();memory.length=ctypes.sizeof(memory)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                return int(memory.available)
    except (ValueError,OSError,AttributeError):
        return None
    return None

def valid_model(s):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}',s) or '..' in s: raise HTTPException(422,'Invalid model identifier.')
    return s

@router.get('/status')
def status(request:Request):
    voice.guard(request); local,online=installed(); usage=shutil.disk_usage(Path.home())
    selected=selection(); available=available_ram_bytes()
    local_candidate=select_local_model(local,free_ram_bytes=available or 0)
    matching=[item for item in local if isinstance(item,dict) and selected.model.casefold() in {str(item.get('name','')).casefold(),str(item.get('model','')).casefold()}]
    selected_candidate=select_local_model(matching,free_ram_bytes=available or 0,preferred_model=selected.model) if online else None
    ram=None
    try:
        if hasattr(os,'sysconf'): ram=os.sysconf('SC_PHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')
        elif os.name=='nt':
            import ctypes
            class Memory(ctypes.Structure): _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in ('total','available','totalpage','availablepage','totalvirtual','availablevirtual','extended')]
            m=Memory();m.length=ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)): ram=m.total
    except (ValueError,OSError,AttributeError): pass
    with LOCK: jobs={k:{a:b for a,b in v.items() if a!='cancel'} for k,v in JOBS.items()}
    return {'selected':selected,'catalog':CATALOG,'installed':local,'ollama_online':online,'local_readiness':{'selected_model_installed':bool(matching),'selected_model_fits_memory':selected_candidate is not None,'eligible_local_model':local_candidate.model if online and local_candidate else None,'available_ram_bytes':available},'providers':[{'id':p,'name':v[0],'configured':bool(credential(p))} for p,v in PROVIDERS.items()],'jobs':jobs,'hardware':{'os':platform.system(),'cpu_threads':os.cpu_count(),'ram_bytes':ram,'available_ram_bytes':available,'free_bytes':usage.free}}

@router.put('/selection')
def select(s:Selection,request:Request):
    voice.guard(request); valid_model(s.model)
    if s.provider!='local':
        if s.provider not in PROVIDERS: raise HTTPException(404,'Unknown provider.')
        if not s.cloud_allowed: raise HTTPException(403,'Cloud chat requires explicit consent.')
        if not credential(s.provider): raise HTTPException(409,'Connect this provider first.')
    else:
        local,online=installed()
        if not online or not any(s.model in (x.get('name'),x.get('model')) for x in local): raise HTTPException(409,'Install the model before selecting it.')
    with LOCK:
        ROOT.mkdir(parents=True,exist_ok=True); tmp=ROOT/'selection.tmp';tmp.write_text(s.model_dump_json());tmp.replace(ROOT/'selection.json')
    return s

@router.put('/providers/{provider}')
def connect(provider:str,body:Key,request:Request):
    voice.guard(request); key=body.key.get_secret_value(); available=models(provider,key); kr=voice.keyring()
    try: kr.set_password('Vaikunth Voice' if provider=='openai' else 'Vaikunth AI',provider,key)
    except Exception: raise HTTPException(503,'OS credential store unavailable.')
    return {'models':available}

@router.get('/providers/{provider}/models')
def list_models(provider:str,request:Request):
    voice.guard(request); key=credential(provider)
    if not key: raise HTTPException(409,'Connect the provider first.')
    return {'models':models(provider,key)}

@router.delete('/providers/{provider}')
def disconnect(provider:str,request:Request):
    voice.guard(request)
    if provider not in PROVIDERS: raise HTTPException(404,'Unknown provider.')
    try:
        kr=voice.keyring(); service='Vaikunth Voice' if provider=='openai' else 'Vaikunth AI'
        if kr.get_password(service,provider): kr.delete_password(service,provider)
    except Exception: raise HTTPException(503,'Could not remove stored key.')
    return {'configured':bool(credential(provider))}

def pull_worker(model,job):
    try:
        with httpx.Client(timeout=httpx.Timeout(120,connect=5),trust_env=False) as c:
            with c.stream('POST',ollama_url()+'/api/pull',json={'model':model,'stream':True}) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if job['cancel'].is_set(): raise InterruptedError()
                    if not line: continue
                    d=json.loads(line)
                    if 'error' in d: raise ValueError('Ollama pull failed')
                    with LOCK: job.update(detail=str(d.get('status','')),bytes=d.get('completed',0),total=d.get('total',0))
                    if d.get('status')=='success':
                        with LOCK: job['state']='installed'
                        return
        raise ValueError('No completion event')
    except InterruptedError:
        with LOCK: job['state']='cancelled'
    except Exception:
        with LOCK: job.update(state='failed',detail='Pull failed or connection closed. Retry.')

@router.post('/pull')
def pull(body:Pull,request:Request):
    voice.guard(request); m=valid_model(body.model)
    if m not in CATALOG: raise HTTPException(422,'Choose a model from the curated catalog.')
    return start_pull(m)

def start_pull(m):
    with LOCK:
        if JOBS.get(m,{}).get('state')=='downloading': return {'state':'downloading'}
        if any(j['state']=='downloading' for j in JOBS.values()): raise HTTPException(409,'Finish or cancel the current download first.')
        job={'state':'downloading','cancel':threading.Event()};JOBS[m]=job;threading.Thread(target=pull_worker,args=(m,job),daemon=True).start()
    return {'state':'downloading'}

@router.post('/cancel')
def cancel(body:Pull,request:Request):
    voice.guard(request)
    with LOCK:
        if body.model in JOBS: JOBS[body.model]['cancel'].set()
    return {'requested':True}

@router.post('/remove')
def remove(body:Pull,request:Request):
    voice.guard(request);valid_model(body.model);s=selection()
    if s.provider=='local' and body.model==s.model: raise HTTPException(409,'Select another chat model first.')
    from backend import vision
    v=vision.preferences()
    if v.provider=='local' and body.model==v.model: raise HTTPException(409,'Select another vision model first.')
    with LOCK:
        if JOBS.get(body.model,{}).get('state')=='downloading': raise HTTPException(409,'Cancel download first.')
    try:
        with httpx.Client(timeout=30,trust_env=False) as c:
            r=c.request('DELETE',ollama_url()+'/api/delete',json={'model':body.model});r.raise_for_status()
    except httpx.HTTPError: raise HTTPException(502,'Ollama could not remove this model.')
    return {'removed':True}

async def cloud_chat(s,messages,system):
    if not s.cloud_allowed or s.provider not in PROVIDERS: raise HTTPException(403,'Cloud chat is not permitted.')
    key=credential(s.provider)
    if not key: raise HTTPException(503,'Cloud credential unavailable.')
    if s.provider=='google':
        contents=[]
        for message in messages:
            role=message.get('role')
            content=message.get('content')
            if role not in ('user','assistant') or not isinstance(content,str) or not content.strip():
                raise HTTPException(422,'The Gemini request contains an unsupported message.')
            google_role='model' if role=='assistant' else 'user'
            if contents and contents[-1]['role']==google_role:
                contents[-1]['parts'][0]['text']+='\n'+content
            else:
                contents.append({'role':google_role,'parts':[{'text':content}]})
        if not contents or contents[-1]['role']!='user':
            raise HTTPException(422,'The Gemini request must end with a user message.')
        url=f"https://generativelanguage.googleapis.com/v1beta/models/{quote(s.model,safe='-._')}:generateContent"
        body={'contents':contents,'systemInstruction':{'parts':[{'text':system}]},'generationConfig':{'maxOutputTokens':2048}}
        try:
            async with httpx.AsyncClient(timeout=120,trust_env=False) as c:
                r=await c.post(url,headers={'x-goog-api-key':key},json=body);r.raise_for_status();data=r.json()
            parts=data['candidates'][0]['content']['parts']
            reply=''.join(part.get('text','') for part in parts if isinstance(part,dict) and isinstance(part.get('text'),str))
            if not reply.strip(): raise ValueError()
            return reply
        except httpx.TimeoutException as exc:
            raise HTTPException(504,'Cloud provider timed out. No fallback was used.') from exc
        except httpx.HTTPStatusError as exc:
            status=exc.response.status_code
            if status in (401,403): detail='Cloud provider rejected its credential or access. No fallback was used.'
            elif status==404: detail='The selected cloud model is unavailable to this provider account. No fallback was used.'
            elif status==429: detail='Cloud provider request limit was reached. No fallback was used.'
            elif status>=500: detail='Cloud provider is temporarily unavailable. No fallback was used.'
            else: detail='Cloud provider rejected the request. Check the selected model and request settings. No fallback was used.'
            raise HTTPException(429 if status==429 else 502,detail) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(502,'Cloud chat failed. No fallback was used.') from exc
        except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
            raise HTTPException(502,'Cloud provider returned an invalid response. No fallback was used.') from exc
    anthropic=s.provider=='anthropic'
    body={'model':s.model,'messages':messages,'system':system,'max_tokens':2048} if anthropic else {'model':s.model,'messages':[{'role':'system','content':system}]+messages}
    try:
        async with httpx.AsyncClient(timeout=120,trust_env=False) as c:
            r=await c.post(PROVIDERS[s.provider][1]+('/messages' if anthropic else '/chat/completions'),headers=headers(s.provider,key),json=body);r.raise_for_status();d=r.json()
        reply=''.join(x.get('text','') for x in d['content'] if x.get('type')=='text') if anthropic else d['choices'][0]['message']['content']
        if not isinstance(reply,str) or not reply.strip(): raise ValueError()
        return reply
    except httpx.TimeoutException as exc:
        raise HTTPException(504,'Cloud provider timed out. No fallback was used.') from exc
    except httpx.HTTPStatusError as exc:
        status=exc.response.status_code
        if status in (401,403): detail='Cloud provider rejected its credential or access. No fallback was used.'
        elif status==404: detail='The selected cloud model is unavailable to this provider account. No fallback was used.'
        elif status==429: detail='Cloud provider request limit was reached. No fallback was used.'
        elif status>=500: detail='Cloud provider is temporarily unavailable. No fallback was used.'
        else: detail='Cloud provider rejected the request. Check the selected model and request settings. No fallback was used.'
        raise HTTPException(502 if status!=429 else 429,detail) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502,'Cloud chat failed. No fallback was used.') from exc
    except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        raise HTTPException(502,'Cloud provider returned an invalid response. No fallback was used.') from exc
