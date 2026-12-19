import io
import threading
import wave
import httpx
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend import voice

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(voice,'ROOT',tmp_path)
    monkeypatch.setattr(voice,'JOBS',{})
    monkeypatch.setattr(voice,'cloud_key',lambda:None)
    return TestClient(app)

def wav():
    result=io.BytesIO()
    with wave.open(result,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\x00\x00'*160)
    return result.getvalue()

def test_catalog_and_defaults(client):
    data=client.get('/api/voice/status').json()
    assert len(data['models'])==9
    assert not data['preferences']['cloud_allowed']
    assert not data['openai_configured']
    assert all(not x['installed'] for x in data['models'])
    assert 'vocabulary.json' in voice.CATALOG['whisper-large-v3']['files']

def test_settings_persist(client):
    assert client.put('/api/voice/preferences',json={'language':'mr','speed':1.2}).status_code==200
    assert client.get('/api/voice/status').json()['preferences']['language']=='mr'
    assert (voice.ROOT/'preferences.json').is_file()

def test_invalid_models(client):
    assert client.put('/api/voice/preferences',json={'stt':'en_US-lessac-medium'}).status_code==422
    assert client.put('/api/voice/preferences',json={'tts':'../../secret'}).status_code==404
    assert client.post('/api/voice/models/missing/download').status_code==404

def test_cloud_opt_in(client):
    assert client.put('/api/voice/preferences',json={'tts':'openai'}).status_code==403
    assert client.put('/api/voice/preferences',json={'tts':'openai','cloud_allowed':True}).status_code==200
    assert client.post('/api/voice/speak',json={'text':'test'}).status_code==503

def test_cross_origin_denied(client):
    assert client.put('/api/voice/preferences',json={},headers={'origin':'https://example.com'}).status_code==403
    assert client.get('/api/voice/status',headers={'host':'external.example'}).status_code==403
    assert client.put('/api/voice/preferences',json={},headers={'origin':'http://127.0.0.1:4173'}).status_code==200

def test_configured_local_origin_allowed(client,monkeypatch):
    monkeypatch.setenv('VAIKUNTH_ALLOWED_ORIGIN','http://127.0.0.1:5174')
    assert client.get('/api/voice/status',headers={'origin':'http://127.0.0.1:5174'}).status_code==200

def test_validation_no_key_echo(client):
    r=client.put('/api/voice/providers/openai',json={'key':'secret'})
    assert r.status_code==422 and 'secret' not in r.text

def test_missing_local_and_audio_validation(client):
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')}).status_code==409
    assert client.post('/api/voice/transcribe',files={'audio':('a.txt',b'x','text/plain')}).status_code==415
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',b'','audio/wav')}).status_code==413

def test_system_voice_backend_not_claimed(client):
    assert client.post('/api/voice/speak',json={'text':'hello'}).status_code==409
    assert client.post('/api/voice/speak',json={'text':' '}).status_code==422

def test_download_atomic_and_cancel(client, monkeypatch):
    real=httpx.Client
    class MockClient:
        def __init__(self,**kw): self.c=real(transport=httpx.MockTransport(lambda req:httpx.Response(200,content=b'fixture model bytes')))
        def __enter__(self): return self.c
        def __exit__(self,*args): self.c.close()
    monkeypatch.setattr(voice.httpx,'Client',MockClient)
    job={'cancel':threading.Event()};voice.download('whisper-tiny',job)
    assert job['state']=='installed' and voice.installed('whisper-tiny')
    job={'cancel':threading.Event()};job['cancel'].set();voice.download('whisper-base',job)
    assert job['state']=='cancelled' and not voice.installed('whisper-base')
    assert not list((voice.ROOT/'models').glob('*.partial-*'))

def test_selected_model_protected(client):
    assert client.delete('/api/voice/models/whisper-tiny').status_code==409
    assert client.delete('/api/voice/models/whisper-base').status_code==200

def test_cloud_routes_mocked(client,monkeypatch):
    monkeypatch.setattr(voice,'cloud_key',lambda:'test-only-key')
    real=httpx.Client
    seen=[]
    def handler(req):
        seen.append((req.url.path,req.headers.get('authorization')))
        return httpx.Response(200,json={'text':'Hello Vaikunth'}) if req.url.path.endswith('transcriptions') else httpx.Response(200,content=wav())
    class MockClient:
        def __init__(self,**kw): self.c=real(transport=httpx.MockTransport(handler))
        def __enter__(self): return self.c
        def __exit__(self,*args): self.c.close()
    monkeypatch.setattr(voice.httpx,'Client',MockClient)
    assert client.put('/api/voice/preferences',json={'stt':'openai','tts':'openai','cloud_allowed':True}).status_code==200
    r=client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')})
    assert r.json()=={'text':'Hello Vaikunth'}
    r=client.post('/api/voice/speak',json={'text':'hello'})
    assert r.headers['content-type']=='audio/wav' and r.content.startswith(b'RIFF')
    assert seen==[('/v1/audio/transcriptions','Bearer test-only-key'),('/v1/audio/speech','Bearer test-only-key')]
    assert 'test-only-key' not in client.get('/api/voice/status').text

def test_local_stt_adapter_with_fixture_engine(client,monkeypatch):
    import sys,types
    class Whisper:
        def __init__(self,path,**kw):
            assert kw['local_files_only'] and kw['device']=='cpu'
        def transcribe(self,path,**kw):
            assert kw['language']=='mr' and kw['vad_filter'] and kw['initial_prompt']=='Vaikunth'
            return [types.SimpleNamespace(text=' नमस्कार ')],None
    monkeypatch.setitem(sys.modules,'faster_whisper',types.SimpleNamespace(WhisperModel=Whisper))
    monkeypatch.setattr(voice,'installed',lambda _:True)
    client.put('/api/voice/preferences',json={'language':'mr'})
    assert client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')},data={'local_only':'true'}).json()=={'text':'नमस्कार'}

def test_local_stt_retries_short_utterance_without_vad(client,monkeypatch):
    import sys,types
    calls=[]
    class Whisper:
        def __init__(self,path,**kw):pass
        def transcribe(self,path,**kw):
            calls.append(kw['vad_filter'])
            result=[] if kw['vad_filter'] else [types.SimpleNamespace(text=' remind me tomorrow ')]
            return result,None
    monkeypatch.setitem(sys.modules,'faster_whisper',types.SimpleNamespace(WhisperModel=Whisper))
    monkeypatch.setattr(voice,'installed',lambda _:True)
    response=client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')},data={'local_only':'true'})
    assert response.status_code==200 and response.json()=={'text':'remind me tomorrow'}
    assert calls==[True,False]

def test_local_only_protected_video_mp4_uses_local_whisper(client,monkeypatch):
    import sys,types
    from pathlib import Path
    media=b'\x00\x00\x00\x18ftypisomsynthetic-local-video'
    class Whisper:
        def __init__(self,path,**kw):assert kw['local_files_only'] and kw['device']=='cpu'
        def transcribe(self,path,**kw):
            assert Path(path).suffix=='.mp4' and Path(path).read_bytes()==media
            assert kw['language']=='en' and kw['vad_filter'] and kw['initial_prompt'] is None
            return [types.SimpleNamespace(text=' local protected video transcript ')],None
    monkeypatch.setitem(sys.modules,'faster_whisper',types.SimpleNamespace(WhisperModel=Whisper))
    monkeypatch.setattr(voice,'installed',lambda _:True)
    client.put('/api/voice/preferences',json={'language':'en'})
    response=client.post('/api/voice/transcribe',files={'audio':('private.mp4',media,'video/mp4')},data={'local_only':'true'})
    assert response.status_code==200 and response.json()=={'text':'local protected video transcript'}

def test_video_mp4_transcription_requires_local_only_and_never_uses_cloud(client,monkeypatch):
    from backend import voice_providers as vp
    monkeypatch.setattr(voice,'cloud_key',lambda:'test-only-key')
    monkeypatch.setattr(vp,'transcribe',lambda *args,**kwargs:pytest.fail('Protected MP4 transcription must not reach a cloud provider.'))
    assert client.put('/api/voice/preferences',json={'stt':'openai','cloud_allowed':True}).status_code==200
    media=b'\x00\x00\x00\x18ftypisomsynthetic-local-video'
    files={'audio':('private.mp4',media,'video/mp4')}
    assert client.post('/api/voice/transcribe',files=files).status_code==403
    local=client.post('/api/voice/transcribe',files=files,data={'local_only':'true'})
    assert local.status_code==403 and 'local listening model' in local.json()['detail']

def test_protected_dictation_rejects_cloud_transcription(client,monkeypatch):
    monkeypatch.setattr(voice,'cloud_key',lambda:'test-only-key')
    assert client.put('/api/voice/preferences',json={'stt':'openai','cloud_allowed':True}).status_code==200
    response=client.post('/api/voice/transcribe',files={'audio':('a.wav',wav(),'audio/wav')},data={'local_only':'true'})
    assert response.status_code==403 and 'local listening model' in response.json()['detail']

def test_local_tts_adapter_with_fixture_engine(client,monkeypatch):
    import sys,types
    class Piper:
        @classmethod
        def load(cls,path): return cls()
        def synthesize_wav(self,text,output,syn_config):
            assert text=='test' and syn_config.length_scale==.8
            output.setnchannels(1);output.setsampwidth(2);output.setframerate(16000);output.writeframes(b'\x00\x00'*160)
    monkeypatch.setitem(sys.modules,'piper_tts',types.SimpleNamespace(PiperVoice=Piper,SynthesisConfig=lambda **kw:types.SimpleNamespace(**kw)))
    monkeypatch.setattr(voice,'installed',lambda _:True)
    client.put('/api/voice/preferences',json={'tts':'en_US-lessac-medium','speed':1.25})
    r=client.post('/api/voice/speak',json={'text':'test'})
    assert r.status_code==200 and r.content.startswith(b'RIFF')

def test_download_failure_does_not_install(client,monkeypatch):
    real=httpx.Client
    class MockClient:
        def __init__(self,**kw): self.c=real(transport=httpx.MockTransport(lambda req:httpx.Response(503)))
        def __enter__(self): return self.c
        def __exit__(self,*args): self.c.close()
    monkeypatch.setattr(voice.httpx,'Client',MockClient)
    job={'cancel':threading.Event()};voice.download('whisper-tiny',job)
    assert job['state']=='failed' and not voice.installed('whisper-tiny')
