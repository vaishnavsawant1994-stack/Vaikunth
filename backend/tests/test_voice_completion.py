import base64, io, shutil, wave, json
import httpx, pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from backend.main import app
from backend import voice, voice_providers as vp, extra_speech as extra, gemini_live, wake_engine, ai_setup

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(voice,'ROOT',tmp_path/'voice');monkeypatch.setattr(ai_setup,'ROOT',tmp_path/'ai');monkeypatch.setattr(voice,'JOBS',{})
    monkeypatch.setattr(vp,'credential',lambda p:'test-provider-key')
    monkeypatch.setattr(gemini_live,'key',lambda:None)
    return TestClient(app)

def wav():return extra.pcm_wav(b'\x00\x00'*1600)

def fake_http(monkeypatch,handler):
    original=httpx.Client
    class C:
        def __init__(self,**kw):self.c=original(transport=httpx.MockTransport(handler))
        def __enter__(self):return self.c
        def __exit__(self,*args):self.c.close()
    monkeypatch.setattr(httpx,'Client',C)

def test_catalog_capability_and_consent(client):
    d=client.get('/api/voice/status').json();p={x['id']:x for x in d['providers']}
    assert p['assemblyai']['stt'] and not p['assemblyai']['tts'] and p['aws-polly']['tts'] and not p['aws-polly']['stt']
    assert p['aws-transcribe']['stt'] and not p['aws-transcribe']['tts']
    for id in ('google-cloud','azure','fish','aws-polly','assemblyai','aws-transcribe'):assert id in p
    assert client.put('/api/voice/preferences',json={'stt':'fish','cloud_allowed':True}).status_code==422
    assert client.put('/api/voice/preferences',json={'tts':'assemblyai','cloud_allowed':True}).status_code==422
    assert client.put('/api/voice/preferences',json={'tts':'fish'}).status_code==403
    assert 'test-provider-key' not in str(d)

@pytest.mark.parametrize('provider',['google-cloud','azure'])
def test_google_azure_routes(client,monkeypatch,provider):
    monkeypatch.setattr(extra,'normalize_wav',lambda data:wav());seen=[]
    def h(r):
        seen.append(str(r.url));
        if provider=='google-cloud':
            assert r.headers['authorization']=='Bearer test-provider-key'
            if 'speech:recognize' in r.url.path:return httpx.Response(200,json={'results':[{'alternatives':[{'transcript':'hello'}]}]})
            return httpx.Response(200,json={'audioContent':base64.b64encode(wav()).decode()})
        assert r.headers['ocp-apim-subscription-key']=='test-provider-key'
        if '.stt.' in r.url.host:return httpx.Response(200,json={'RecognitionStatus':'Success','DisplayText':'hello'})
        assert b'&lt;test&gt;' in r.content;return httpx.Response(200,content=wav())
    fake_http(monkeypatch,h)
    assert client.put('/api/voice/preferences',json={'stt':provider,'tts':provider,'cloud_allowed':True}).status_code==200
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')}).json()=={'text':'hello'}
    assert client.post('/api/voice/speak',json={'text':'<test>'}).content.startswith(b'RIFF') and len(seen)==2

def test_assemblyai_upload_poll(client,monkeypatch):
    def h(r):
        assert r.headers['authorization']=='test-provider-key'
        if r.url.path.endswith('/upload'):return httpx.Response(200,json={'upload_url':'https://example.invalid/audio'})
        if r.method=='POST':return httpx.Response(200,json={'id':'fixture'})
        return httpx.Response(200,json={'status':'completed','text':'hello'})
    fake_http(monkeypatch,h);client.put('/api/voice/preferences',json={'stt':'assemblyai','cloud_allowed':True})
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')}).json()=={'text':'hello'}

def test_fish(client,monkeypatch):
    def h(r):
        assert r.url.host=='api.fish.audio' and json.loads(r.content)['format']=='wav'
        return httpx.Response(200,content=wav())
    fake_http(monkeypatch,h);client.put('/api/voice/preferences',json={'tts':'fish','cloud_allowed':True})
    assert client.post('/api/voice/speak',json={'text':'hello'}).status_code==422
    client.put('/api/voice/preferences',json={'tts':'fish','cloud_allowed':True,'fish_voice':'a'*32})
    assert client.post('/api/voice/speak',json={'text':'hello'}).content.startswith(b'RIFF')

def test_polly_pcm(client,monkeypatch):
    class Polly:
        def synthesize_speech(self,**kwargs):
            assert kwargs['VoiceId']=='Joanna' and kwargs['OutputFormat']=='pcm';return {'AudioStream':io.BytesIO(b'\x01\x00'*1000)}
    monkeypatch.setattr(extra,'aws_client',lambda p:Polly());client.put('/api/voice/preferences',json={'tts':'aws-polly','cloud_allowed':True})
    r=client.post('/api/voice/speak',json={'text':'hello'});assert r.status_code==200
    with wave.open(io.BytesIO(r.content)) as w:assert w.getnframes()==1000

def test_transcribe_requires_existing_bucket(client,monkeypatch):
    monkeypatch.delenv('VAIKUNTH_TRANSCRIBE_BUCKET',raising=False);client.put('/api/voice/preferences',json={'stt':'aws-transcribe','cloud_allowed':True})
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')}).status_code==503

def test_aws_transcribe_cleanup(client,monkeypatch):
    monkeypatch.setenv('VAIKUNTH_TRANSCRIBE_BUCKET','existing-private-fixture');monkeypatch.setattr(extra,'normalize_wav',lambda x:wav());seen=[]
    class S3:
        def put_object(self,**kw):seen.append(('put',kw['Key']));assert kw['ServerSideEncryption']=='AES256'
        def get_object(self,**kw):return {'Body':io.BytesIO(b'{"results":{"transcripts":[{"transcript":"hello"}]}}')}
        def delete_object(self,**kw):seen.append(('delete',kw['Key']))
    class Transcribe:
        def start_transcription_job(self,**kw):seen.append(('start',kw['TranscriptionJobName']));assert kw['OutputBucketName']=='existing-private-fixture'
        def get_transcription_job(self,**kw):return {'TranscriptionJob':{'TranscriptionJobStatus':'COMPLETED'}}
        def delete_transcription_job(self,**kw):seen.append(('deletejob',kw['TranscriptionJobName']))
    monkeypatch.setattr(extra,'aws_client',lambda p:S3() if p=='s3' else Transcribe());client.put('/api/voice/preferences',json={'stt':'aws-transcribe','cloud_allowed':True})
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')}).json()=={'text':'hello'}
    assert [x[0] for x in seen]==['put','start','deletejob','delete','delete']

def test_wake_model_route_no_cloud(client,monkeypatch):
    client.put('/api/voice/preferences',json={'wake_engine':'onnx','wake_threshold':.8,'stt':'openai','cloud_allowed':True})
    files={'audio':('a.wav',wav(),'audio/wav')};assert client.post('/api/voice/wake/check',files=files).status_code==409
    monkeypatch.setattr(wake_engine,'detect',lambda root,data,threshold:threshold==.8)
    assert client.post('/api/voice/wake/check',files=files).json()=={'activated':True}

def test_gemini_websocket_guard(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect('/api/voice/gemini-live',headers={'Origin':'https://external.invalid'}):pass
    with client.websocket_connect('/api/voice/gemini-live',headers={'Origin':'http://localhost:5173'}) as ws:
        assert ws.receive_json()['type']=='error'

def test_gemini_accepts_only_configured_local_ui_origin(client,monkeypatch):
    monkeypatch.setenv('VAIKUNTH_ALLOWED_ORIGIN','http://127.0.0.1:5174')
    with client.websocket_connect('/api/voice/gemini-live',headers={'Origin':'http://127.0.0.1:5174'}) as ws:
        assert 'Enable cloud audio' in ws.receive_json()['message']

def test_gemini_desktop_websocket_requires_launch_token_before_provider_setup(client,monkeypatch):
    monkeypatch.setenv('VAIKUNTH_RUNTIME_TOKEN','fixture-desktop-token')
    monkeypatch.setenv('VAIKUNTH_ALLOWED_ORIGIN','http://tauri.localhost')
    monkeypatch.setattr(gemini_live,'key',lambda:None)
    with client.websocket_connect('/api/voice/gemini-live',headers={'Origin':'http://tauri.localhost'}) as ws:
        ws.send_json({'type':'authenticate','token':'wrong-token'})
        rejected=ws.receive_json()
        assert rejected=={'type':'error','message':'Desktop runtime authentication required.'}
        with pytest.raises(WebSocketDisconnect):ws.receive_text()
    with client.websocket_connect('/api/voice/gemini-live',headers={'Origin':'http://tauri.localhost'}) as ws:
        ws.send_json({'type':'authenticate','token':'fixture-desktop-token'})
        assert ws.receive_json()['message']=='Enable cloud audio and connect Gemini under Setup AI first.'

@pytest.mark.skipif(not (shutil.which('espeak-ng') or shutil.which('espeak')),reason='eSpeak unavailable')
def test_real_offline_synthesis(client):
    client.put('/api/voice/preferences',json={'tts':'espeak','language':'en'})
    r=client.post('/api/voice/speak',json={'text':'Hello, I am Vaikunth. How can I help you today?'})
    assert r.status_code==200
    with wave.open(io.BytesIO(r.content),'rb') as w:
        frames=w.readframes(w.getnframes());assert w.getnframes()>w.getframerate() and any(frames)
    if shutil.which('ffmpeg'):
        with wave.open(io.BytesIO(extra.normalize_wav(r.content))) as w:assert w.getframerate()==16000 and w.getnframes()>16000

def test_gemini_sdk_bridge_uses_only_audio_and_closes(client,monkeypatch):
    import asyncio,sys,types
    from types import SimpleNamespace as N
    monkeypatch.setattr(gemini_live,'key',lambda:'test-key')
    monkeypatch.delenv('VAIKUNTH_GEMINI_LIVE_MODEL',raising=False)
    client.put('/api/voice/preferences',json={'cloud_allowed':True})
    sent=[];stopped=[]
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):stopped.append(True)
        async def send_realtime_input(self,**kw):sent.append(kw['audio'].data)
        async def receive(self):
            yield N(server_content=N(interrupted=True,model_turn=N(parts=[N(inline_data=N(data=b'\x00\x01',mime_type='audio/pcm;rate=24000'))])))
            await asyncio.sleep(3600)
    class Client:
        def __init__(self,**kw):assert kw['api_key']=='test-key';self.aio=self;self.live=self
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        def connect(self,**kw):assert kw['model']=='gemini-live-1';assert kw['config']['response_modalities']==['AUDIO'];return Session()
    sdk=types.ModuleType('google.genai');sdk.Client=Client;sdk.types=N(Blob=lambda **kw:N(**kw));google=types.ModuleType('google');google.genai=sdk
    monkeypatch.setitem(sys.modules,'google',google);monkeypatch.setitem(sys.modules,'google.genai',sdk)
    with client.websocket_connect('/api/voice/gemini-live',headers={'Origin':'http://localhost:5173'}) as ws:
        assert ws.receive_json()=={'type':'ready'}
        ws.send_bytes(b'\x01\x00');assert ws.receive_json()=={'type':'interrupted'};assert ws.receive_bytes()==b'\x00\x01'
        ws.send_bytes(b'x') # invalid PCM: closes, no fallback
        with pytest.raises(WebSocketDisconnect):ws.receive_bytes()
    assert sent==[b'\x01\x00'] and stopped

def test_real_ffmpeg_rejects_bad_audio():
    if not shutil.which('ffmpeg'):pytest.skip('FFmpeg unavailable')
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:extra.normalize_wav(b'not audio')
    assert exc.value.status_code==422
