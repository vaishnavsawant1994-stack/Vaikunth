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
