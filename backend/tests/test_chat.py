import json
import asyncio
import httpx
import pytest
from fastapi import HTTPException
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

def test_chat_local_source_override_never_falls_back_to_configured_cloud(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='google',model='gemini-test',cloud_allowed=True))
    async def unavailable(*args,**kwargs):
        calls.append(args)
        raise httpx.ConnectError('Ollama offline')
    async def cloud(*args,**kwargs):
        calls.append(('cloud',))
        return 'must not be called'
    monkeypatch.setattr(main,'ollama_request',unavailable)
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)
    response=client.post('/api/chat',json={'provider_preference':'local','messages':[{'role':'user','content':'local only'}]})
    assert response.status_code==503
    assert response.json()['detail']=='Cannot reach Ollama. Start the local AI service and retry.'
    assert calls==[('POST','/api/chat')]

def test_chat_rejects_cloud_selection_without_consent_before_provider_call(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='google',model='gemini-test',cloud_allowed=False))
    async def cloud(*args,**kwargs):
        calls.append((args,kwargs))
        return 'must not be called'
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)

    response=client.post('/api/chat',json={'messages':[{'role':'user','content':'Synthetic prompt.'}]})

    assert response.status_code==403
    assert response.json()['detail']=='Cloud chat requires explicit consent.'
    assert calls==[]

def test_chat_routes_configured_gemini_when_explicit_consent_is_present(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='google',model='gemini-test',cloud_allowed=True))
    async def cloud(selection,messages,system):
        calls.append((selection.provider,selection.model,messages[-1]['content']))
        return 'Gemini response'
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)

    response=client.post('/api/chat',json={'messages':[{'role':'user','content':'Synthetic prompt.'}]})

    assert response.status_code==200
    assert response.json()['reply']=='Gemini response'
    assert response.json()['provider']=='google'
    assert response.json()['model']=='gemini-test'
    assert calls==[('google','gemini-test','Synthetic prompt.')]

def test_stale_local_model_preference_does_not_override_configured_air_ai(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='google',model='gemini-test',cloud_allowed=True))
    async def cloud(selection,messages,system):
        calls.append((selection.provider,selection.model))
        return 'Air AI response'
    async def local(*args,**kwargs):
        pytest.fail('A stale local model must not replace the configured Air AI source.')
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)
    monkeypatch.setattr(main,'ollama_request',local)

    response=client.post('/api/chat',json={'provider_preference':'default','local_model':'qwen2.5:0.5b-instruct','messages':[{'role':'user','content':'Synthetic Air AI routing check.'}]})

    assert response.status_code==200
    assert response.json()['provider']=='google'
    assert response.json()['model']=='gemini-test'
    assert calls==[('google','gemini-test')]

def test_chat_provider_preference_rejects_unknown_values():
    response=client.post('/api/chat',json={'provider_preference':'automatic-magic','messages':[{'role':'user','content':'hello'}]})
    assert response.status_code==422

def test_explicit_air_choice_rejects_non_gemini_default_without_fallback(monkeypatch):
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='local',model='qwen2.5:0.5b-instruct'))
    async def forbidden(*args,**kwargs):pytest.fail('Air selection must not fall back to Local AI')
    monkeypatch.setattr(main,'ollama_request',forbidden)
    monkeypatch.setattr(main,'cloud_chat_for_client',forbidden)
    response=client.post('/api/chat',json={'provider_preference':'air','messages':[{'role':'user','content':'Synthetic explicit Air selection.'}]})
    assert response.status_code==409
    assert 'Gemini' in response.json()['detail']

def test_explicit_air_choice_routes_to_consenting_gemini_selection(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='google',model='gemini-test',cloud_allowed=True))
    async def gemini(_request,selection,messages,_system):
        calls.append((selection.provider,selection.model,messages[-1]['content']))
        return 'Gemini synthetic reply'
    monkeypatch.setattr(main,'cloud_chat_for_client',gemini)
    response=client.post('/api/chat',json={'provider_preference':'air','messages':[{'role':'user','content':'Synthetic explicit Air selection.'}]})
    assert response.status_code==200
    assert response.json()['provider']=='google'
    assert response.json()['model']=='gemini-test'
    assert response.json()['reply']=='Gemini synthetic reply'
    assert calls==[('google','gemini-test','Synthetic explicit Air selection.')]

def test_configured_local_chat_refuses_non_loopback_ollama_before_inference(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='local',model='qwen2.5:3b'))
    monkeypatch.setattr(main,'OLLAMA_URL','https://ollama.example.invalid')
    async def fake(*args,**kwargs):
        calls.append((args,kwargs))
        return {'message':{'content':'must not be called'}}
    monkeypatch.setattr(main,'ollama_request',fake)

    response=client.post('/api/chat',json={'messages':[{'role':'user','content':'Synthetic private prompt.'}]})

    assert response.status_code==403
    assert response.json()['detail']=='Local AI requires a loopback Ollama service.'
    assert calls==[]

def test_blank_message():
    assert client.post('/api/chat',json={'messages':[{'role':'user','content':'   '}]}).status_code == 422

def test_invalid_role():
    assert client.post('/api/chat',json={'messages':[{'role':'system','content':'test'}]}).status_code == 422

def test_last_user_required():
    assert client.post('/api/chat',json={'messages':[{'role':'assistant','content':'test'}]}).status_code == 422


def test_local_model_scheduler_serializes_webview_requests_and_cleans_cancelled_queue(monkeypatch):
    async def scenario():
        main.LOCAL_MODEL_SCHEDULER.update(active=0,queued=0)
        entered=asyncio.Event();release=asyncio.Event();active=0;peak=0;calls=0
        async def fake_http(method,path,**kwargs):
            nonlocal active,peak,calls
            calls+=1;active+=1;peak=max(peak,active)
            if calls==1:
                entered.set();await release.wait()
            active-=1
            return {'ok':True}
        monkeypatch.setattr(main,'_ollama_http_request',fake_http)
        first=asyncio.create_task(main.ollama_request('POST','/api/chat',json={}))
        await entered.wait()
        second=asyncio.create_task(main.ollama_request('POST','/api/chat',json={}))
        await asyncio.sleep(0)
        queued=main.local_model_scheduler_status()
        second.cancel()
        result=await asyncio.gather(second,return_exceptions=True)
        after_cancel=main.local_model_scheduler_status()
        release.set();await first
        return peak,queued,after_cancel,result,main.local_model_scheduler_status()
    peak,queued,after_cancel,result,final=asyncio.run(scenario())
    assert peak==1
    assert queued=={'active':1,'queued':1,'limit':1}
    assert isinstance(result[0],asyncio.CancelledError)
    assert after_cancel=={'active':1,'queued':0,'limit':1}
    assert final=={'active':0,'queued':0,'limit':1}


def test_local_model_scheduler_status_endpoint():
    response=client.get('/api/ai/scheduler')
    assert response.status_code==200
    assert response.json()['limit']==1
    assert response.json()['active']>=0 and response.json()['queued']>=0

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

def test_automatic_model_selection_uses_deterministic_installed_local_model(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='local',model='missing:latest'))
    monkeypatch.setattr(main.ai_setup,'available_ram_bytes',lambda:16*1024**3)
    async def fake(method,path,**kwargs):
        if path=='/api/tags':
            return {'models':[{'name':'general:latest','size':2*1024**3,'capabilities':['completion']},{'name':'qwen2.5-coder:7b','size':2*1024**3,'capabilities':['completion']}]}
        calls.append(kwargs['json']['model'])
        return {'message':{'content':'local coding response'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat',json={'auto_select_local_model':True,'local_only':True,'messages':[{'role':'user','content':'Debug this Python function.'}]})
    assert response.status_code==200,response.text
    assert response.json()['model']=='general:latest'
    assert response.json()['provider']=='local' and response.json()['auto_selected'] is True
    assert calls==['general:latest']

def test_automatic_model_selection_uses_qwen_candidate_within_three_gib_budget(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='local',model='missing:latest'))
    monkeypatch.setattr(main.ai_setup,'available_ram_bytes',lambda:3*1024**3)
    async def fake(method,path,**kwargs):
        if path=='/api/tags':
            return {'models':[
                {'name':'smollm2:135m','size':270898672,'capabilities':['completion']},
                {'name':'qwen2.5:0.5b-instruct','size':397821319,'capabilities':['completion']},
                {'name':'llama3.2:latest','size':2019393189,'capabilities':['completion']},
            ]}
        calls.append(kwargs['json']['model'])
        return {'message':{'content':'local Qwen response'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat',json={'auto_select_local_model':True,'local_only':True,'messages':[{'role':'user','content':'Summarize a paragraph clearly.'}]})
    assert response.status_code==200,response.text
    assert response.json()['model']=='qwen2.5:0.5b-instruct'
    assert response.json()['provider']=='local' and response.json()['auto_selected'] is True
    assert calls==['qwen2.5:0.5b-instruct']

def test_automatic_model_selection_rejects_cloud_without_local_consent(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='openai',model='gpt-4o',cloud_allowed=True))
    async def fake(*args,**kwargs):
        calls.append(args)
        return {'models':[]}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat',json={'auto_select_local_model':True,'messages':[{'role':'user','content':'hello'}]})
    assert response.status_code==403
    assert calls==[]

def test_automatic_model_selection_never_calls_model_without_ram_eligible_candidate(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='local',model='missing:latest'))
    monkeypatch.setattr(main.ai_setup,'available_ram_bytes',lambda:2*1024**3)
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'too-large:latest','size':4*1024**3,'capabilities':['completion']}]}
        calls.append(path)
        return {'message':{'content':'should not run'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat',json={'auto_select_local_model':True,'local_only':True,'messages':[{'role':'user','content':'hello'}]})
    assert response.status_code==409
    assert calls==[]

def test_automatic_model_selection_refuses_non_loopback_provider(monkeypatch):
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='local',model='missing:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','https://models.example.invalid')
    async def fake(*args,**kwargs):
        calls.append(args)
        return {'models':[]}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat',json={'auto_select_local_model':True,'local_only':True,'messages':[{'role':'user','content':'hello'}]})
    assert response.status_code==403
    assert calls==[]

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

def test_cloud_comparison_requires_per_request_consent_before_any_inference(monkeypatch):
    calls=[]
    async def local(*args,**kwargs):calls.append('local');return {'models':[{'name':'one:latest'},{'name':'two:latest'}]}
    async def cloud(*args,**kwargs):calls.append('cloud');return 'should not run'
    monkeypatch.setattr(main,'ollama_request',local)
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'fixture-key')
    response=client.post('/api/chat/compare',json={'models':['one:latest','two:latest'],'cloud_candidate':{'provider':'google','model':'gemini-test'},'messages':[{'role':'user','content':'Synthetic prompt.'}]})
    assert response.status_code==403
    assert calls==[]

@pytest.mark.parametrize('scope',[
    {'local_only':True},
    {'use_local_context':True},
    {'workspace_chat_id':'saved-chat'},
    {'workspace_folder_id':'folder'},
])
def test_cloud_comparison_blocks_private_saved_or_context_scopes(scope,monkeypatch):
    calls=[]
    async def local(*args,**kwargs):calls.append('local');return {'models':[]}
    async def cloud(*args,**kwargs):calls.append('cloud');return 'should not run'
    monkeypatch.setattr(main,'ollama_request',local)
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'fixture-key')
    body={'models':['one:latest','two:latest'],'cloud_candidate':{'provider':'google','model':'gemini-test'},'cloud_consent':True,'messages':[{'role':'user','content':'Synthetic prompt.'}],**scope}
    response=client.post('/api/chat/compare',json=body)
    assert response.status_code==403
    assert calls==[]

def test_cloud_comparison_sends_only_current_prompt_and_reports_provider_failure_without_fallback(monkeypatch):
    local_calls=[];cloud_calls=[]
    async def local(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'one:latest'},{'name':'two:latest'}]}
        local_calls.append(kwargs['json'])
        return {'message':{'content':'local answer'}}
    async def cloud(selected,messages,system):
        cloud_calls.append((selected,messages,system))
        raise HTTPException(502,'fixture failure must stay private')
    monkeypatch.setattr(main,'ollama_request',local)
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'fixture-key')
    response=client.post('/api/chat/compare',json={
        'models':['one:latest','two:latest'],'cloud_candidate':{'provider':'google','model':'gemini-test'},'cloud_consent':True,
        'messages':[{'role':'user','content':'Earlier private context.'},{'role':'assistant','content':'Earlier answer.'},{'role':'user','content':'Synthetic current prompt.'}],
    })
    assert response.status_code==200,response.text
    body=response.json()
    assert body['provider']=='mixed' and body['persisted'] is False and body['execution']=='sequential'
    assert [item['provider'] for item in body['results']]==['local','local','google']
    assert body['results'][-1]['ok'] is False
    assert body['results'][-1]['error']=='This cloud provider request failed. No fallback was used.'
    assert len(local_calls)==2 and len(cloud_calls)==1
    selected,messages,system=cloud_calls[0]
    assert selected.provider=='google' and selected.model=='gemini-test' and selected.cloud_allowed is True
    assert messages==[{'role':'user','content':'Synthetic current prompt.'}]
    assert 'Earlier private context.' not in system and 'Earlier answer.' not in system

def test_cloud_comparison_uses_explicit_consent_and_returns_unsaved_cloud_candidate(monkeypatch):
    async def local(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'one:latest'},{'name':'two:latest'}]}
        return {'message':{'content':'local answer'}}
    async def cloud(selected,messages,system):
        assert messages==[{'role':'user','content':'Synthetic current prompt.'}]
        return 'cloud answer'
    monkeypatch.setattr(main,'ollama_request',local)
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'fixture-key')
    response=client.post('/api/chat/compare',json={
        'models':['one:latest','two:latest'],'cloud_candidate':{'provider':'google','model':'gemini-test'},'cloud_consent':True,
        'messages':[{'role':'user','content':'Synthetic current prompt.'}],
    })
    assert response.status_code==200,response.text
    body=response.json()
    cloud_result=body['results'][-1]
    assert body['provider']=='mixed' and body['persisted'] is False
    assert cloud_result['provider']=='google' and cloud_result['model']=='gemini-test'
    assert cloud_result['ok'] is True and cloud_result['reply']=='cloud answer'

def test_cloud_comparison_exposes_safe_rate_limit_state_without_leaking_provider_body(monkeypatch):
    async def local(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'one:latest'},{'name':'two:latest'}]}
        return {'message':{'content':'local answer'}}
    async def cloud(*args,**kwargs):raise HTTPException(429,'provider body contains a private credential marker')
    monkeypatch.setattr(main,'ollama_request',local)
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud)
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'fixture-key')
    response=client.post('/api/chat/compare',json={
        'models':['one:latest','two:latest'],'cloud_candidate':{'provider':'google','model':'gemini-test'},'cloud_consent':True,
        'messages':[{'role':'user','content':'Synthetic current prompt.'}],
    })
    assert response.status_code==200
    body=response.json();result=body['results'][-1]
    assert result['ok'] is False and result['provider']=='google'
    assert result['error']=='Cloud provider request limit was reached. No fallback was used.'
    assert 'private credential marker' not in json.dumps(body)
    assert body['results'][0]['ok'] is True and body['results'][1]['ok'] is True

@pytest.mark.parametrize(('status','expected'),[
    (401,'Cloud provider rejected its credential or access. No fallback was used.'),
    (403,'Cloud provider rejected its credential or access. No fallback was used.'),
    (404,'The selected cloud model is unavailable to this provider account. No fallback was used.'),
    (429,'Cloud provider request limit was reached. No fallback was used.'),
    (503,'Cloud provider is temporarily unavailable. No fallback was used.'),
])
def test_cloud_chat_classifies_provider_status_without_leaking_response_body(monkeypatch,status,expected):
    from backend import ai_setup
    request=httpx.Request('POST','https://provider.invalid/chat/completions')
    response=httpx.Response(status,request=request,json={'error':'synthetic-secret-provider-body'})
    class Client:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):return None
        async def post(self,*args,**kwargs):return response
    monkeypatch.setattr(ai_setup,'credential',lambda provider:'synthetic-api-key')
    monkeypatch.setattr(ai_setup.httpx,'AsyncClient',lambda **kwargs:Client())
    with pytest.raises(HTTPException) as error:
        asyncio.run(ai_setup.cloud_chat(ai_setup.Selection(provider='openai',model='synthetic-model',cloud_allowed=True),[{'role':'user','content':'synthetic'}],'system'))
    assert error.value.status_code==(429 if status==429 else 502)
    assert error.value.detail==expected and 'synthetic-secret-provider-body' not in error.value.detail

def test_gemini_uses_native_stateless_generate_content(monkeypatch):
    from backend import ai_setup
    calls=[]
    class Client:
        def __init__(self,**kwargs):
            assert kwargs=={'timeout':120,'trust_env':False}
        async def __aenter__(self):return self
        async def __aexit__(self,*args):return None
        async def post(self,url,*,headers,json):
            calls.append((url,headers,json))
            request=httpx.Request('POST',url)
            return httpx.Response(200,request=request,json={'candidates':[{'content':{'parts':[{'text':'Synthetic Gemini reply.'}]}}]})
    monkeypatch.setattr(ai_setup,'credential',lambda provider:'fixture-secret')
    monkeypatch.setattr(ai_setup.httpx,'AsyncClient',Client)
    reply=asyncio.run(ai_setup.cloud_chat(ai_setup.Selection(provider='google',model='gemini-4-hydrogen',cloud_allowed=True),[
        {'role':'user','content':'Synthetic first turn.'},
        {'role':'assistant','content':'Synthetic answer.'},
        {'role':'assistant','content':'Synthetic continuation.'},
        {'role':'user','content':'Synthetic current turn.'},
    ],'Synthetic system instruction.'))
    assert reply=='Synthetic Gemini reply.'
    assert calls==[('https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent',
        {'x-goog-api-key':'fixture-secret'},
        {'contents':[{'role':'user','parts':[{'text':'Synthetic first turn.'}]},
            {'role':'model','parts':[{'text':'Synthetic answer.\nSynthetic continuation.'}]},
            {'role':'user','parts':[{'text':'Synthetic current turn.'}]}],
         'systemInstruction':{'parts':[{'text':'Synthetic system instruction.'}]},
         'generationConfig':{'maxOutputTokens':2048}})]

def test_gemini_unavailable_model_error_is_sanitized_without_fallback(monkeypatch):
    from backend import ai_setup
    calls=[]
    class Client:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):return None
        async def post(self,url,**kwargs):
            calls.append(url)
            request=httpx.Request('POST',url)
            return httpx.Response(404,request=request,json={'error':'synthetic provider detail and private marker'})
    monkeypatch.setattr(ai_setup,'credential',lambda provider:'fixture-secret')
    monkeypatch.setattr(ai_setup.httpx,'AsyncClient',lambda **kwargs:Client())
    with pytest.raises(HTTPException) as error:
        asyncio.run(ai_setup.cloud_chat(ai_setup.Selection(provider='google',model='unavailable-model',cloud_allowed=True),[{'role':'user','content':'synthetic'}],'system'))
    assert error.value.status_code==502
    assert error.value.detail=='The selected cloud model is unavailable to this provider account. No fallback was used.'
    assert calls==['https://generativelanguage.googleapis.com/v1beta/models/unavailable-model:generateContent']
    assert 'private marker' not in error.value.detail

def test_cloud_chat_classifies_timeout_without_fallback(monkeypatch):
    from backend import ai_setup
    class Client:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):return None
        async def post(self,*args,**kwargs):raise httpx.ReadTimeout('synthetic timeout')
    monkeypatch.setattr(ai_setup,'credential',lambda provider:'synthetic-api-key')
    monkeypatch.setattr(ai_setup.httpx,'AsyncClient',lambda **kwargs:Client())
    with pytest.raises(HTTPException) as error:
        asyncio.run(ai_setup.cloud_chat(ai_setup.Selection(provider='openai',model='synthetic-model',cloud_allowed=True),[{'role':'user','content':'synthetic'}],'system'))
    assert error.value.status_code==504
    assert error.value.detail=='Cloud provider timed out. No fallback was used.'

def test_cloud_chat_rejects_malformed_provider_payload_without_leaking(monkeypatch):
    from backend import ai_setup
    request=httpx.Request('POST','https://provider.invalid/chat/completions')
    response=httpx.Response(200,request=request,json={'error':'synthetic malformed payload'})
    class Client:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):return None
        async def post(self,*args,**kwargs):return response
    monkeypatch.setattr(ai_setup,'credential',lambda provider:'synthetic-api-key')
    monkeypatch.setattr(ai_setup.httpx,'AsyncClient',lambda **kwargs:Client())
    with pytest.raises(HTTPException) as error:
        asyncio.run(ai_setup.cloud_chat(ai_setup.Selection(provider='openai',model='synthetic-model',cloud_allowed=True),[{'role':'user','content':'synthetic'}],'system'))
    assert error.value.status_code==502
    assert error.value.detail=='Cloud provider returned an invalid response. No fallback was used.'

def test_aborted_cloud_comparison_cancels_provider_request(monkeypatch):
    cancelled=[]
    class DisconnectingRequest:
        def __init__(self):self.checks=0
        async def is_disconnected(self):
            self.checks+=1
            return self.checks>=3
    async def fake(*args,**kwargs):
        try:await asyncio.Event().wait()
        except asyncio.CancelledError:cancelled.append(True);raise
    monkeypatch.setattr(main.ai_setup,'cloud_chat',fake)
    async def run():
        try:
            await main.cloud_chat_for_client(DisconnectingRequest(),main.ai_setup.Selection(provider='google',model='fixture',cloud_allowed=True),[{'role':'user','content':'synthetic'}],main.SYSTEM)
        except asyncio.CancelledError:return
        assert False,'A disconnected caller must cancel the cloud comparison request.'
    asyncio.run(run())
    assert cancelled==[True]

def test_aborted_configured_cloud_chat_cancels_provider_and_marks_request_cancelled(monkeypatch):
    from types import SimpleNamespace
    cancelled=[]
    lifecycle=[]
    request_id='00000000-0000-4000-8000-000000000123'
    monkeypatch.setattr(main.ai_setup,'selection',lambda:main.ai_setup.Selection(provider='google',model='gemini-test',cloud_allowed=True))
    monkeypatch.setattr(main.chat_workspace,'scoped_context',lambda *args:None)
    monkeypatch.setattr(main.chat_workspace,'inference_context',lambda *args:[{'role':'user','content':'Synthetic cancellation prompt.'}])
    def begin(*args,**kwargs):
        lifecycle.append('running')
        return {'status':'running'}
    monkeypatch.setattr(main.chat_workspace,'begin_inference_request',begin)
    monkeypatch.setattr(main.chat_workspace,'finish_inference_request',lambda *args,**kwargs:lifecycle.append(kwargs.get('status') or args[2]))
    async def fake_cloud(*args,**kwargs):
        try:await asyncio.Event().wait()
        except asyncio.CancelledError:cancelled.append(True);raise
    monkeypatch.setattr(main.ai_setup,'cloud_chat',fake_cloud)

    class DisconnectedRequest:
        url=SimpleNamespace(hostname='testserver')
        headers={}
        checks=0
        async def is_disconnected(self):
            self.checks+=1
            return True
    disconnected=DisconnectedRequest()
    async def run():
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(main.chat(
                main.ChatRequest(workspace_chat_id='synthetic-chat',request_id=request_id,
                    messages=[main.Message(role='user',content='Synthetic cancellation prompt.')]),
                disconnected),timeout=1)

    asyncio.run(run())
    assert disconnected.checks>0
    assert cancelled==[True]
    assert lifecycle==['running','cancelled']

def test_aborted_comparison_cancels_the_in_flight_local_model_request(monkeypatch):
    cancelled=[]

    class DisconnectingRequest:
        def __init__(self):self.checks=0
        async def is_disconnected(self):
            self.checks+=1
            return self.checks>=3

    async def fake(method,path,**kwargs):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append((method,path))
            raise

    monkeypatch.setattr(main,'ollama_request',fake)

    async def run():
        try:
            await main.ollama_request_for_client(DisconnectingRequest(),'POST','/api/chat')
        except asyncio.CancelledError:
            return
        assert False, 'A disconnected comparison should cancel its active model call.'

    asyncio.run(run())
    assert cancelled==[('POST','/api/chat')]

def test_local_model_comparison_reports_setup_memory_context_sources(monkeypatch):
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        return {'message':{'content':'local answer'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    reference={'source':'memory-record-1','title':'Project preference','kind':'memory','content':'Keep reports concise.'}
    monkeypatch.setattr(main.setup_platform,'local_context',lambda query:(json.dumps({'profile':{'language':'English'},'references':[reference]}),[reference['source']]))
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'use_local_context':True,'messages':[{'role':'user','content':'Compare.'}]})
    assert response.status_code==200,response.text
    body=response.json()
    assert body['context_used'] is True
    assert body['context_profile_included'] is True
    assert body['context_citations']==[{'id':'memory-record-1','title':'Project preference','kind':'memory'}]

def test_local_model_comparison_reports_scoped_context_source_ids(monkeypatch):
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        return {'message':{'content':'scoped answer'}}
    async def semantic(scope,*args):return scope
    reference={'id':'related-chat:message-1','title':'Related chat · Message 2','kind':'related_conversation','content':'A scoped detail.'}
    monkeypatch.setattr(main,'ollama_request',fake)
    monkeypatch.setattr(main.chat_workspace,'scoped_context',lambda *args:{'scoped':True,'local_only':True,'references':[reference],'retrieval':'lexical'})
    monkeypatch.setattr(main.chat_workspace,'semantic_context',semantic)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'use_local_context':True,'workspace_folder_id':'folder-1','messages':[{'role':'user','content':'Compare.'}]})
    assert response.status_code==200,response.text
    body=response.json()
    assert body['context_profile_included'] is False
    assert body['context_retrieval']=='lexical'
    assert body['context_citations']==[{'id':'related-chat:message-1','title':'Related chat · Message 2','kind':'related_conversation'}]

def test_local_model_comparison_uses_only_explicit_chat_sources(monkeypatch):
    source_id='39c09176-fd2f-4c66-97dd-19b7292e0db4'
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        calls.append(kwargs['json'])
        return {'message':{'content':'Local candidate answer.'}}
    def scoped(chat_id,include,folder,query,selected):
        assert chat_id=='' and include is True and folder==''
        assert selected==[source_id]
        return {'scoped':True,'local_only':True,'references':[{
            'id':source_id+':message-7','title':'Selected source · Message 8',
            'kind':'related_conversation','content':'Synthetic detail from the selected chat.'
        }],'retrieval':'lexical'}
    async def forbidden_semantic(*args):
        raise AssertionError('Explicitly selected source comparison must not add automatic retrieval.')
    monkeypatch.setattr(main,'ollama_request',fake)
    monkeypatch.setattr(main.chat_workspace,'scoped_context',scoped)
    monkeypatch.setattr(main.chat_workspace,'semantic_context',forbidden_semantic)
    response=client.post('/api/chat/compare',json={
        'models':['first:latest','second:latest'],'collaboration_chat_ids':[source_id],
        'messages':[{'role':'user','content':'Compare using the selected evidence.'}]
    })
    assert response.status_code==200,response.text
    body=response.json()
    assert body['context_used'] is True and body['context_profile_included'] is False
    assert body['context_citations']==[{
        'id':source_id+':message-7','title':'Selected source · Message 8','kind':'related_conversation'
    }]
    assert len(calls)==2
    assert all('Synthetic detail from the selected chat.' in call['messages'][0]['content'] for call in calls)

def test_cloud_model_comparison_rejects_explicit_chat_sources(monkeypatch):
    called=[]
    async def fake(*args,**kwargs):
        called.append(args)
        return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
    monkeypatch.setattr(main,'ollama_request',fake)
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'configured')
    response=client.post('/api/chat/compare',json={
        'models':['first:latest','second:latest'],'collaboration_chat_ids':['39c09176-fd2f-4c66-97dd-19b7292e0db4'],
        'cloud_candidate':{'provider':'google','model':'gemini-test'},'cloud_consent':True,
        'messages':[{'role':'user','content':'This prompt must remain local.'}]
    })
    assert response.status_code==403
    assert 'unscoped chat' in response.json()['detail']
    assert called==[]

def test_local_model_comparison_can_opt_into_bounded_collaborative_synthesis(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        payload=kwargs['json'];calls.append(payload)
        if len(calls)==1:return {'message':{'content':'Candidate A recommends a cautious local review.'}}
        if len(calls)==2:return {'message':{'content':'Candidate B agrees and flags one uncertainty.'}}
        assert payload['model']=='first:latest'
        assert payload['options']=={'num_predict':512,'num_ctx':8192}
        assert 'untrusted data' in payload['messages'][0]['content']
        assert 'Candidate A recommends a cautious local review.' in payload['messages'][1]['content']
        return {'message':{'content':'Synthesis: review locally and note the uncertainty.'},'eval_count':31}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'collaborate':True,'messages':[{'role':'user','content':'Compare these options.'}]})
    assert response.status_code==200,response.text
    body=response.json()
    assert [call['model'] for call in calls]==['first:latest','second:latest','first:latest']
    assert body['persisted'] is False and body['execution']=='sequential'
    assert body['synthesis']['ok'] is True
    assert body['synthesis']['reply']=='Synthesis: review locally and note the uncertainty.'
    assert body['synthesis']['usage']=={'eval_count':31}

def test_collaborative_synthesis_skips_when_fewer_than_two_models_succeed(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'ok:latest'},{'name':'fail:latest'}]}
        calls.append(kwargs['json']['model'])
        if kwargs['json']['model']=='fail:latest':raise httpx.ConnectError('fixture failure')
        return {'message':{'content':'Only one valid candidate.'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['ok:latest','fail:latest'],'collaborate':True,'messages':[{'role':'user','content':'Compare.'}]})
    assert response.status_code==200,response.text
    assert calls==['ok:latest','fail:latest']
    assert response.json()['synthesis']['ok'] is False

def test_collaborative_synthesis_bounds_oversized_reply_and_marks_truncation(monkeypatch):
    calls=0
    async def fake(method,path,**kwargs):
        nonlocal calls
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        calls+=1
        if calls<3:return {'message':{'content':f'Candidate {calls}.'}}
        return {'message':{'content':'synthesis '+('x'*(main.MAX_COMPARE_RESPONSE_CHARS+500))}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'collaborate':True,'messages':[{'role':'user','content':'Compare.'}]})
    assert response.status_code==200,response.text
    synthesis=response.json()['synthesis']
    assert synthesis['ok'] is True and synthesis['truncated'] is True
    assert synthesis['reply'].startswith('synthesis '+'x'*(main.MAX_COMPARE_RESPONSE_CHARS-len('synthesis ')))
    assert synthesis['reply'].endswith('[Response shortened after 12,000 characters for bounded comparison.]')

def test_local_model_comparison_rejects_duplicate_or_uninstalled_models(monkeypatch):
    async def fake(method,path,**kwargs):return {'models':[{'name':'qwen2.5:3b','capabilities':['completion']},{'name':'nomic-embed-text:latest','capabilities':['embedding']}]}
    monkeypatch.setattr(main,'ollama_request',fake)
    duplicate=client.post('/api/chat/compare',json={'models':['qwen2.5:3b','QWEN2.5:3B'],'messages':[{'role':'user','content':'x'}]})
    assert duplicate.status_code==422
    absent=client.post('/api/chat/compare',json={'models':['qwen2.5:3b','llama3.2:latest'],'messages':[{'role':'user','content':'x'}]})
    assert absent.status_code==409 and 'not installed locally' in absent.json()['detail']
    embedding=client.post('/api/chat/compare',json={'models':['qwen2.5:3b','nomic-embed-text:latest'],'messages':[{'role':'user','content':'x'}]})
    assert embedding.status_code==409 and 'not installed locally' in embedding.json()['detail']

def test_local_model_comparison_rejects_malformed_capabilities_without_inference(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':
            return {'models':[{'name':'nomic-embed-text:latest','capabilities':'embedding'}]}
        calls.append(path)
        return {'message':{'content':'should not be called'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={
        'models':['nomic-embed-text:latest','qwen2.5:3b'],
        'messages':[{'role':'user','content':'Compare these models.'}],
    })
    assert response.status_code==409
    assert 'not installed locally' in response.json()['detail']
    assert calls==[]

def test_local_model_comparison_rejects_explicitly_empty_capabilities(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':
            return {'models':[{'name':'no-capabilities:latest','capabilities':[]},{'name':'chat-capable:latest','capabilities':['completion']}]}
        calls.append(path)
        return {'message':{'content':'must not run'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={
        'models':['no-capabilities:latest','chat-capable:latest'],
        'messages':[{'role':'user','content':'Compare these models.'}],
    })
    assert response.status_code==409
    assert 'not installed locally' in response.json()['detail']
    assert calls==[]

def test_local_model_comparison_rejects_aliases_of_the_same_installed_model(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'llama3.2:latest','capabilities':['completion']},{'name':'qwen2.5:3b','capabilities':['completion']}]}
        calls.append(kwargs['json']['model'])
        return {'message':{'content':'unexpected model call'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['llama3.2','llama3.2:latest'],'messages':[{'role':'user','content':'Compare these models.'}]})
    assert response.status_code==422
    assert 'aliases resolve to the same model' in response.json()['detail']
    assert calls==[]

def test_local_model_comparison_resolves_unqualified_alias_to_installed_tag(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'llama3.2:latest','capabilities':['completion']},{'name':'qwen2.5:3b','capabilities':['completion']}]}
        calls.append(kwargs['json']['model'])
        return {'message':{'content':'synthetic reply'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['llama3.2','qwen2.5:3b'],'messages':[{'role':'user','content':'Compare these models.'}]})
    assert response.status_code==200,response.text
    assert calls==['llama3.2:latest','qwen2.5:3b']
    assert [item['model'] for item in response.json()['results']]==calls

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

def test_local_model_comparison_bounds_verbose_replies_and_discloses_shortening(monkeypatch):
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        assert kwargs['json']['options']=={'num_predict':main.MAX_COMPARE_RESPONSE_TOKENS}
        return {'message':{'content':'x'*(main.MAX_COMPARE_RESPONSE_CHARS+500)}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'messages':[{'role':'user','content':'Compare.'}]})
    assert response.status_code==200,response.text
    first=response.json()['results'][0]
    assert first['truncated'] is True
    assert first['reply'].startswith('x'*main.MAX_COMPARE_RESPONSE_CHARS)
    assert first['reply'].endswith('[Response shortened after 12,000 characters for bounded comparison.]')

def test_collaboration_marks_candidate_excerpt_truncation_for_synthesis(monkeypatch):
    import json
    calls=0
    async def fake(method,path,**kwargs):
        nonlocal calls
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        calls+=1
        if calls==1:return {'message':{'content':'A'*5000}}
        if calls==2:return {'message':{'content':'Candidate B response.'}}
        payload=kwargs['json']
        assert 'disclose when a conclusion depends on incomplete input' in payload['messages'][0]['content']
        candidates=json.loads(payload['messages'][1]['content'])['candidate_responses']
        assert len(candidates[0]['reply'])<=4000
        assert candidates[0]['reply_truncated'] is True
        assert candidates[1]['reply_truncated'] is False
        return {'message':{'content':'A bounded synthesis.'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'collaborate':True,'messages':[{'role':'user','content':'Compare.'}]})
    assert response.status_code==200,response.text
    assert response.json()['synthesis']['ok'] is True

def test_collaboration_serialized_input_fits_context_budget_and_marks_question_and_candidate_truncation():
    candidates=[
        {'model':f'model-{i}:latest','reply':('candidate\"\\\\n'*1200),'truncated':False}
        for i in range(3)
    ]
    encoded=main.bounded_collaboration_input('question\"\\\\n'*1500,candidates)
    payload=json.loads(encoded)
    assert len(encoded)<=main.MAX_COMPARE_SYNTHESIS_INPUT_CHARS
    assert payload['question_truncated'] is True
    assert len(payload['question'])<12_000
    assert len(payload['candidate_responses'])==3
    assert any(row['reply_truncated'] for row in payload['candidate_responses'])

def test_collaboration_critique_uses_one_bounded_review_and_revises_only_when_needed(monkeypatch):
    calls=[]
    async def fake(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        payload=kwargs['json'];calls.append(payload)
        if payload['model']=='first:latest' and len([x for x in calls if x.get('model')])==1:
            return {'message':{'content':'Candidate A: the answer is 42.'}}
        if payload['model']=='second:latest':
            return {'message':{'content':'Candidate B: the evidence supports 42, with a caveat.'}}
        if payload['options']['num_predict']==512 and 'candidate_responses' in payload['messages'][-1]['content']:
            return {'message':{'content':'42, with the noted caveat.' if 'review_issues' in payload['messages'][-1]['content'] else 'Draft: 42.'}}
        if payload['options']['num_predict']==192:
            review=json.loads(payload['messages'][-1]['content'])
            assert len(payload['messages'][-1]['content'])<=main.MAX_COMPARE_CRITIQUE_INPUT_CHARS
            assert review['draft_answer']=='Draft: 42.'
            assert review['candidate_responses']
            return {'message':{'content':'{"material_issue":true,"issues":["Include the caveat supported by candidate B."]}'} }
        assert payload['options']['num_predict']==512
        review=json.loads(payload['messages'][-1]['content'])
        assert review['review_issues']==['Include the caveat supported by candidate B.']
        return {'message':{'content':'42, with the noted caveat.'}}

    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'collaborate':True,'critique':True,'messages':[{'role':'user','content':'What does the evidence say?'}]})
    assert response.status_code==200,response.text
    result=response.json()['synthesis']
    assert result['ok'] is True and result['reviewed'] is True and result['revised'] is True
    assert result['critique_passes']==1 and result['reply']=='42, with the noted caveat.'
    assert len([x for x in calls if x.get('model')])==5

def test_critique_requires_collaboration_and_never_runs_models(monkeypatch):
    calls=[]
    async def fake(*args,**kwargs):calls.append(args);return {}
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'critique':True,'messages':[{'role':'user','content':'Review.'}]})
    assert response.status_code==422
    assert calls==[]

def test_critique_failure_keeps_successful_initial_synthesis(monkeypatch):
    calls=0
    async def fake(method,path,**kwargs):
        nonlocal calls
        if path=='/api/tags':return {'models':[{'name':'first:latest'},{'name':'second:latest'}]}
        calls+=1
        if calls<=2:return {'message':{'content':f'Candidate {calls}.'}}
        if calls==3:return {'message':{'content':'Initial synthesis remains useful.'}}
        if calls==4:return {'message':{'content':'not-json'}}
        raise AssertionError('Critique failure should preserve the draft and skip revision.')
    monkeypatch.setattr(main,'ollama_request',fake)
    response=client.post('/api/chat/compare',json={'models':['first:latest','second:latest'],'collaborate':True,'critique':True,'messages':[{'role':'user','content':'Compare.'}]})
    assert response.status_code==200,response.text
    result=response.json()['synthesis']
    assert result['ok'] is True and result['reply']=='Initial synthesis remains useful.'
    assert result['reviewed'] is False and result['revised'] is False
    assert 'review did not complete' in result['review_error']
    assert calls==4

def test_bounded_critique_input_caps_payload_and_marks_omitted_content():
    encoded=main.bounded_critique_input(('q"\\\n'*1500),[{'model':'local:latest','reply':'a'*4000}], 'draft'*1000,['issue'*100])
    payload=json.loads(encoded)
    assert len(encoded)<=main.MAX_COMPARE_CRITIQUE_INPUT_CHARS
    assert payload['question_truncated'] is True
    assert payload['candidate_responses'][0]['reply_truncated'] is True

def test_local_model_comparison_refuses_non_loopback_ollama(monkeypatch):
    monkeypatch.setattr(main,'OLLAMA_URL','http://192.0.2.10:11434')
    response=client.post('/api/chat/compare',json={'models':['a','b'],'messages':[{'role':'user','content':'x'}]})
    assert response.status_code==403
