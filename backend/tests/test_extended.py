import io,threading,wave
import httpx,pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend import ai_setup as ai,voice,voice_providers as vp

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(ai,'ROOT',tmp_path/'ai');monkeypatch.setattr(ai,'JOBS',{})
    monkeypatch.setattr(voice,'ROOT',tmp_path/'voice');monkeypatch.setattr(voice,'JOBS',{})
    monkeypatch.setattr(ai,'credential',lambda p:'fixture-key' if p=='openai' else None)
    monkeypatch.setattr(voice,'cloud_key',lambda:'fixture-key')
    monkeypatch.setattr(vp,'credential',lambda p:'fixture-key')
    monkeypatch.setattr(ai,'installed',lambda:([{'name':'llama3.2:3b','size':123}],True))
    return TestClient(app)

def wav():
    b=io.BytesIO()
    with wave.open(b,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0\0'*160)
    return b.getvalue()

def sync_mock(monkeypatch,handler):
    real=httpx.Client
    class Client:
        def __init__(self,**kw):self.c=real(transport=httpx.MockTransport(handler))
        def __enter__(self):return self.c
        def __exit__(self,*args):self.c.close()
    monkeypatch.setattr(httpx,'Client',Client)

def test_status_and_selection(client,monkeypatch):
    monkeypatch.setattr(ai,'available_ram_bytes',lambda:4*1024**3)
    r=client.get('/api/ai/status');assert r.status_code==200;d=r.json();assert len(d['providers'])==7 and d['ollama_online'] and d['hardware']['free_bytes']>0
    assert d['hardware']['ram_bytes'] is None or isinstance(d['hardware']['ram_bytes'],int)
    assert d['hardware']['available_ram_bytes']==4*1024**3
    assert d['local_readiness']['available_ram_bytes']==4*1024**3
    assert 'fixture-key' not in r.text
    r=client.put('/api/ai/selection',json={'model':'llama3.2:3b'});assert r.status_code==200
    status=client.get('/api/ai/status').json()
    assert status['selected']['model']=='llama3.2:3b'
    assert status['local_readiness']['selected_model_installed'] and status['local_readiness']['selected_model_fits_memory']
    monkeypatch.setattr(ai,'available_ram_bytes',lambda:2*1024**3)
    assert client.get('/api/ai/status').json()['local_readiness']['selected_model_fits_memory'] is False
    assert client.post('/api/ai/remove',json={'model':'llama3.2:3b'}).status_code==409
    assert client.put('/api/ai/selection',json={'model':'uninstalled:3b'}).status_code==409

def test_ai_cloud_consent(client):
    assert client.put('/api/ai/selection',json={'provider':'openai','model':'test-model'}).status_code==403
    assert client.put('/api/ai/selection',json={'provider':'openai','model':'test-model','cloud_allowed':True}).status_code==200
    assert client.get('/api/health').json()['provider']=='openai'
    assert client.put('/api/ai/selection',json={'provider':'anthropic','model':'test','cloud_allowed':True}).status_code==409

def test_local_api_security(client):
    for path,body in [('/api/chat',{'messages':[{'role':'user','content':'hi'}]}),('/api/ai/selection',{'model':'llama3.2:3b'}),('/api/voice/realtime',{'sdp':'v=0\nm=audio'})]:
        method=client.put if path.endswith('selection') else client.post
        assert method(path,json=body,headers={'Origin':'https://external.invalid'}).status_code==403
    r=client.put('/api/ai/providers/openai',json={'key':'secret'});assert r.status_code==422 and 'secret' not in r.text

def test_cloud_chat_dispatch(client,monkeypatch):
    import json
    real=httpx.AsyncClient
    def h(r):
        assert r.url.host=='api.openai.com' and r.url.path.endswith('/chat/completions')
        assert r.headers['authorization']=='Bearer fixture-key'
        assert json.loads(r.content)['model']=='fixture-model'
        return httpx.Response(200,json={'choices':[{'message':{'content':'fixture answer'}}]})
    class Async:
        def __init__(self,**kw):self.c=real(transport=httpx.MockTransport(h))
        async def __aenter__(self):return self.c
        async def __aexit__(self,*args):await self.c.aclose()
    monkeypatch.setattr(httpx,'AsyncClient',Async)
    client.put('/api/ai/selection',json={'provider':'openai','model':'fixture-model','cloud_allowed':True})
    r=client.post('/api/chat',json={'messages':[{'role':'user','content':'test'}]});assert r.json()['reply']=='fixture answer'

def test_pull_completion_and_cancel(client,monkeypatch):
    sync_mock(monkeypatch,lambda r:httpx.Response(200,content=b'{"status":"pulling","completed":3,"total":10}\n{"status":"success"}\n'))
    job={'cancel':threading.Event()};ai.pull_worker('llama3.2:3b',job);assert job['state']=='installed'
    job={'cancel':threading.Event()};job['cancel'].set();ai.pull_worker('llama3.2:3b',job);assert job['state']=='cancelled'
    assert client.post('/api/ai/pull',json={'model':'unknown:latest'}).status_code==422

def test_elevenlabs_adapters(client,monkeypatch):
    seen=[]
    def h(r):
        seen.append(r.url.path);assert r.headers['xi-api-key']=='fixture-key'
        if r.url.path.endswith('/voices'):return httpx.Response(200,json={'voices':[{'voice_id':'v1','name':'Fixture'}]})
        if r.url.path.endswith('/speech-to-text'):return httpx.Response(200,json={'text':'नमस्ते'})
        return httpx.Response(200,content=b'\0\0'*160)
    sync_mock(monkeypatch,h)
    assert client.get('/api/voice/providers/elevenlabs/voices').json()['voices'][0]['id']=='v1'
    assert client.put('/api/voice/preferences',json={'stt':'elevenlabs','tts':'elevenlabs'}).status_code==403
    assert client.put('/api/voice/preferences',json={'stt':'elevenlabs','tts':'elevenlabs','elevenlabs_voice':'v1','cloud_allowed':True}).status_code==200
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')}).json()['text']=='नमस्ते'
    assert client.post('/api/voice/speak',json={'text':'test'}).content[:4]==b'RIFF'
    assert '/v1/text-to-speech/v1' in seen

def test_deepgram_adapters(client,monkeypatch):
    def h(r):
        assert r.headers['authorization']=='Token fixture-key'
        if r.url.path.endswith('/listen'):return httpx.Response(200,json={'results':{'channels':[{'alternatives':[{'transcript':'hello'}]}]}})
        return httpx.Response(200,content=wav())
    sync_mock(monkeypatch,h)
    assert client.put('/api/voice/preferences',json={'stt':'deepgram','tts':'deepgram','cloud_allowed':True}).status_code==200
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')}).json()['text']=='hello'
    assert client.post('/api/voice/speak',json={'text':'test'}).content.startswith(b'RIFF')

def test_realtime_handshake_and_privacy(client,monkeypatch):
    offer={'sdp':'v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n'}
    assert client.post('/api/voice/realtime',json=offer).status_code==403
    client.put('/api/voice/preferences',json={'cloud_allowed':True})
    assert client.post('/api/voice/realtime',json={'sdp':'invalid offer'}).status_code==422
    def h(r):
        assert r.url.path=='/v1/realtime/calls' and r.headers['authorization']=='Bearer fixture-key'
        assert b'name="sdp"' in r.content and b'name="session"' in r.content
        return httpx.Response(200,content=b'v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n')
    sync_mock(monkeypatch,h);r=client.post('/api/voice/realtime',json=offer)
    assert r.status_code==200 and r.headers['cache-control']=='no-store' and 'fixture-key' not in r.text

def test_realtime_provider_failure_no_fallback(client,monkeypatch):
    client.put('/api/voice/preferences',json={'cloud_allowed':True})
    sync_mock(monkeypatch,lambda r:httpx.Response(503,json={'error':'fixture-key'}))
    r=client.post('/api/voice/realtime',json={'sdp':'v=0\nm=audio 9'})
    assert r.status_code==502 and 'fixture-key' not in r.text and 'fallback' in r.text

def test_wake_local_only_and_phrase(client,monkeypatch):
    seen=[]
    def local(model,language,data,ext):
        seen.append(model);return 'Hey Vaikunth, listen.'
    monkeypatch.setattr(voice,'local_transcribe',local)
    files={'audio':('a.wav',wav(),'audio/wav')}
    assert client.post('/api/voice/wake/check',files=files).json()=={'activated':True}
    assert client.post('/api/voice/wake/check?phrase=Hello',files=files).json()=={'activated':False}
    client.put('/api/voice/preferences',json={'stt':'openai','cloud_allowed':True})
    assert client.post('/api/voice/wake/check',files=files).status_code==409
    assert seen==['whisper-tiny','whisper-tiny']

def test_download_resume_exact_range(client,monkeypatch):
    import json
    model='whisper-tiny';first=next(iter(voice.CATALOG[model]['files']));stage=voice.ROOT/'models'/(model+'.resume');stage.mkdir(parents=True)
    (stage/first).write_bytes(b'abc');(stage/'resume.json').write_text(json.dumps({first:{'etag':'"fixture"','complete':False}}))
    seen=[]
    def h(r):
        if r.url.path.endswith('/'+first):
            assert r.headers['range']=='bytes=3-' and r.headers['if-range']=='"fixture"';seen.append(True)
            return httpx.Response(206,headers={'ETag':'"fixture"','Content-Range':'bytes 3-5/6'},content=b'def')
        return httpx.Response(200,content=b'other')
    sync_mock(monkeypatch,h);job={'cancel':threading.Event()};voice.download(model,job)
    assert job['state']=='installed' and seen and voice.installed(model)
    assert (voice.ROOT/'models'/model/first).read_bytes()==b'abcdef'
    assert (voice.ROOT/'models'/model/'integrity.json').exists()

def test_download_mismatched_range_not_installed(client,monkeypatch):
    import json
    model='whisper-tiny';first=next(iter(voice.CATALOG[model]['files']));stage=voice.ROOT/'models'/(model+'.resume');stage.mkdir(parents=True)
    (stage/first).write_bytes(b'abc');(stage/'resume.json').write_text(json.dumps({first:{'etag':'"fixture"','complete':False}}))
    sync_mock(monkeypatch,lambda r:httpx.Response(206,headers={'ETag':'"changed"','Content-Range':'bytes 3-5/6'},content=b'def'))
    job={'cancel':threading.Event()};voice.download(model,job);assert job['state']=='failed' and not voice.installed(model)
    assert client.delete(f'/api/voice/models/{model}/partial').status_code==200 and not stage.exists()
