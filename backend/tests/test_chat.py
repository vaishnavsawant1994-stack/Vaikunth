import httpx
from fastapi.testclient import TestClient
from backend import main

client = TestClient(main.app)

def test_chat_history(monkeypatch):
    async def fake(method, path, **kwargs):
        assert path == '/api/chat' and method == 'POST'
        payload = kwargs['json']
        assert payload['stream'] is False
        assert payload['messages'][0]['role'] == 'system'
        assert payload['messages'][-1]['content'] == 'What is my name?'
        assert payload['messages'][1]['content'] == 'I am Alex'
        return {'message': {'content': 'Alex'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response = client.post('/api/chat',json={'messages':[{'role':'user','content':'I am Alex'},{'role':'assistant','content':'Hello Alex'},{'role':'user','content':'What is my name?'}]})
    assert response.status_code == 200 and response.json()['reply'] == 'Alex'

def test_blank_message():
    assert client.post('/api/chat',json={'messages':[{'role':'user','content':'   '}]}).status_code == 422

def test_invalid_role():
    assert client.post('/api/chat',json={'messages':[{'role':'system','content':'test'}]}).status_code == 422

def test_last_user_required():
    assert client.post('/api/chat',json={'messages':[{'role':'assistant','content':'test'}]}).status_code == 422

def test_health_ready(monkeypatch):
    async def fake(*args,**kwargs): return {'models':[{'name':main.MODEL}]}
    monkeypatch.setattr(main,'ollama_request',fake)
    assert client.get('/api/health').json()['ready'] is True

def test_health_missing_model(monkeypatch):
    async def fake(*args,**kwargs): return {'models':[]}
    monkeypatch.setattr(main,'ollama_request',fake)
    assert client.get('/api/health').json()['ready'] is False

def test_unreachable_provider(monkeypatch):
    async def fake(*args,**kwargs): raise httpx.ConnectError('offline')
    monkeypatch.setattr(main,'ollama_request',fake)
    assert client.get('/api/health').json()['ready'] is False
    assert client.post('/api/chat',json={'messages':[{'role':'user','content':'hello'}]}).status_code == 503

def test_empty_provider_reply(monkeypatch):
    async def fake(*args,**kwargs): return {'message':{'content':''}}
    monkeypatch.setattr(main,'ollama_request',fake)
    assert client.post('/api/chat',json={'messages':[{'role':'user','content':'hello'}]}).status_code == 502

def test_local_model_comparison_runs_selected_models_sequentially_without_persisting(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'qwen2.5:3b'},{'name':'llama3.2:latest'}]}
        calls.append(kwargs['json']['model'])
        return {'message':{'content':f"reply from {kwargs['json']['model']}"},'eval_count':7}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['qwen2.5:3b','llama3.2:latest'],'messages':[{'role':'user','content':'compare this'}]})
    assert response.status_code==200,response.text
    body=response.json()
    assert calls==['qwen2.5:3b','llama3.2:latest']
    assert body['execution']=='sequential' and body['persisted'] is False
    assert [x['reply'] for x in body['results']]==['reply from qwen2.5:3b','reply from llama3.2:latest']
    assert all(x['provider']=='local' and x['usage']['eval_count']==7 for x in body['results'])

def test_local_model_comparison_rejects_duplicate_or_uninstalled_models(monkeypatch):
    async def fake(method,path,**kwargs):return {'models':[{'name':'qwen2.5:3b','capabilities':['completion']},{'name':'nomic-embed-text:latest','capabilities':['embedding']}]}
    monkeypatch.setattr(main,'ollama_request',fake)
    duplicate=client.post('/api/chat/compare',json={'models':['qwen2.5:3b','QWEN2.5:3B'],'messages':[{'role':'user','content':'x'}]})
    assert duplicate.status_code==422
    absent=client.post('/api/chat/compare',json={'models':['qwen2.5:3b','llama3.2:latest'],'messages':[{'role':'user','content':'x'}]})
    assert absent.status_code==409 and 'not installed locally' in absent.json()['detail']
    embedding=client.post('/api/chat/compare',json={'models':['qwen2.5:3b','nomic-embed-text:latest'],'messages':[{'role':'user','content':'x'}]})
    assert embedding.status_code==409 and 'not installed locally' in embedding.json()['detail']

def test_local_model_comparison_reports_per_model_failure(monkeypatch):
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'good:latest'},{'name':'bad:latest'}]}
        if kwargs['json']['model']=='bad:latest':raise httpx.ConnectError('fixture failure')
        return {'message':{'content':'good result'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    body={'models':['good:latest','bad:latest'],'messages':[{'role':'user','content':'compare'}]}
    response=client.post('/api/chat/compare',json=body)
    assert response.status_code==200
    results=response.json()['results']
    assert [item['ok'] for item in results]==[True,False]
    assert results[1]['error']=='This local model request failed.'

def test_local_model_comparison_refuses_non_loopback_ollama(monkeypatch):
    monkeypatch.setattr(main,'OLLAMA_URL','http://192.0.2.10:11434')
    response=client.post('/api/chat/compare',json={'models':['a','b'],'messages':[{'role':'user','content':'x'}]})
    assert response.status_code==403
