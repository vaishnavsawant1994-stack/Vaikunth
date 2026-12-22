import asyncio
import json
import base64
import io
import os
import subprocess
import sqlite3
import sys
import uuid
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend import main, setup_platform as sp, chat_workspace
from backend import voice
from backend.chat_workspace import scoped_context, inference_context as chat_workspace_context

@pytest.fixture
def api(tmp_path,monkeypatch):
    monkeypatch.setattr(sp,'ROOT',tmp_path/'data')
    credentials={}
    class TestKeyring:
        def get_password(self, service, username): return credentials.get((service,username))
        def set_password(self, service, username, value): credentials[(service,username)]=value
        def delete_password(self, service, username): credentials.pop((service,username),None)
    monkeypatch.setattr(voice,'keyring',lambda:TestKeyring())
    return TestClient(main.app)

P='/api/chat-workspace'
def create(api,title='Example',meta=None,tags=''):
    r=api.post(P+'/chats',json={'title':title,'tags':tags,'messages':[{'role':'user','content':'hello there'},{'role':'assistant','content':'hi'}],'meta':meta or {}})
    assert r.status_code==201,r.text
    return r.json()

def test_explicit_air_provider_preference_round_trips_in_chat_metadata(api):
    chat=create(api,'Air provider preference',meta={'local_only':False,'provider_preference':'air'})
    loaded=api.get(P+'/chats/'+chat['id'])
    assert loaded.status_code==200
    assert loaded.json()['meta']['provider_preference']=='air'

def test_automatic_model_preference_requires_local_only_chat(api):
    response=api.post(P+'/chats',json={'title':'Unsafe auto model metadata','messages':[{'role':'user','content':'hello'}],
        'meta':{'auto_model':True,'local_only':False}})
    assert response.status_code==422

def test_organize_metadata_update_preserves_unloaded_history_and_checks_revision(api):
    messages=[{'id':str(uuid.uuid4()),'role':'user' if i%2==0 else 'assistant','content':f'metadata-safe-history-{i}'} for i in range(120)]
    created=api.post(P+'/chats',json={'title':'Floating Files metadata preservation','messages':messages})
    assert created.status_code==201,created.text
    chat=created.json();ident=chat['id'];old_revision=chat['revision']
    updated_meta={**chat['meta'],'notes':'Saved through the floating Files tab.'}
    organized=api.put(P+f'/chats/{ident}/organize?include_messages=false',json={'title':chat['title'],'tags':chat['tags'],'revision':old_revision,'meta':updated_meta})
    assert organized.status_code==200,organized.text
    assert organized.json()['message_count']==120 and organized.json()['meta']['notes']==updated_meta['notes']
    pages=[]
    for offset in (0,50,100):
        response=api.get(P+f'/chats/{ident}/messages',params={'offset':offset,'limit':50})
        assert response.status_code==200
        pages.extend(response.json()['messages'])
    assert [m['id'] for m in pages]==[m['id'] for m in messages]
    assert [m['content'] for m in pages]==[m['content'] for m in messages]
    stale=api.put(P+f'/chats/{ident}/organize?include_messages=false',json={'title':chat['title'],'tags':chat['tags'],'revision':old_revision,'meta':updated_meta})
    assert stale.status_code==409

def test_master_workflow_runs_bounded_local_delegations_and_persists_results(api,monkeypatch):
    from backend import master_chat
    monkeypatch.setattr(main.ai_setup,'available_ram_bytes',lambda:8*1024**3)
    first=create(api,'Research',meta={'local_only':True})
    second=create(api,'Review',meta={'local_only':True})
    calls=[]
    async def ollama(method,path,**kwargs):
        calls.append((method,path,kwargs))
        if path=='/api/tags':return {'models':[{'name':'qwen2.5:0.5b-instruct','size':400_000_000}]}
        return {'message':{'content':f"Delegated result {len(calls)}"}}
    monkeypatch.setattr(main,'ollama_request',ollama)
    created=api.post('/api/chat-workspace/master-workflows',json={
        'objective':'Compare the two approaches using recent discussion.',
        'participant_chat_ids':[first['id'],second['id']],
        'model':'qwen2.5:0.5b-instruct','subtasks':['Summarize the research findings.','Review the risks and gaps.']})
    assert created.status_code==201,created.text
    assert created.json()['status']=='ready'
    limits=created.json()['resource_limits']
    assert limits=={'max_participants':3,'participant_count':2,'delegation_depth':0,'max_context_chars_per_participant':6000,'max_reply_chars_per_participant':8000,'max_consolidation_input_chars':12000,'sequential_execution':True}
    result=api.post(f"/api/chat-workspace/master-workflows/{created.json()['id']}/run")
    assert result.status_code==200,result.text
    assert result.json()['status']=='completed'
    assert len(result.json()['steps'])==2
    assert all(step['status']=='completed' and step['reply'].startswith('Delegated result') for step in result.json()['steps'])
    assert [step['subtask'] for step in result.json()['steps']]==['Summarize the research findings.','Review the risks and gaps.']
    assert all('ASSIGNED SUBTASK' in call[2]['json']['messages'][0]['content'] for call in calls[1:3])
    assert 'Review the risks and gaps.' in calls[2][2]['json']['messages'][0]['content']
    assert [call[1] for call in calls]==['/api/tags','/api/chat','/api/chat','/api/chat']
    assert result.json()['consolidated'].startswith('Delegated result')
    assert all(call[2]['json']['stream'] is False for call in calls[1:])
    recovered=api.get('/api/chat-workspace/master-workflows/'+created.json()['id'])
    assert recovered.json()==result.json()

def test_master_workflow_retry_reuses_failed_step_identity_without_duplication(api,monkeypatch):
    monkeypatch.setattr(main.ai_setup,'available_ram_bytes',lambda:8*1024**3)
    participant=create(api,'Retryable local research',meta={'local_only':True})
    workflow=api.post('/api/chat-workspace/master-workflows',json={
        'objective':'Review the synthetic source.', 'participant_chat_ids':[participant['id']],
        'model':'qwen2.5:0.5b-instruct','subtasks':['Summarize its main evidence.']}).json()
    chat_calls=[]
    async def ollama(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'qwen2.5:0.5b-instruct','size':400_000_000}]}
        chat_calls.append(kwargs['json'])
        if len(chat_calls)==1:raise RuntimeError('synthetic endpoint interruption')
        return {'message':{'content':'Recovered delegated result.'}}
    monkeypatch.setattr(main,'ollama_request',ollama)

    failed=api.post(f"/api/chat-workspace/master-workflows/{workflow['id']}/run")
    assert failed.status_code==200 and failed.json()['steps'][0]['status']=='failed'
    request_id=failed.json()['steps'][0]['request_id']
    assert api.post(f"/api/chat-workspace/master-workflows/{workflow['id']}/steps/0/retry").status_code==200
    retried=api.get('/api/chat-workspace/master-workflows/'+workflow['id']).json()
    assert retried['steps'][0]['status']=='completed'
    assert retried['steps'][0]['request_id']==request_id
    assert retried['steps'][0]['reply']=='Recovered delegated result.'
    assert len(retried['steps'])==1 and len(chat_calls)==2

def test_master_workflow_cancels_only_the_selected_running_step(api,monkeypatch):
    from backend import master_chat
    participant=create(api,'Cancellable research',meta={'local_only':True})
    workflow=api.post('/api/chat-workspace/master-workflows',json={
        'objective':'Review synthetic notes.', 'participant_chat_ids':[participant['id']],
        'model':'qwen2.5:0.5b-instruct','subtasks':['Summarize the key evidence.']}).json()
    started=asyncio.Event()
    async def ollama(method,path,**kwargs):
        started.set()
        await asyncio.Event().wait()
    monkeypatch.setattr(main,'ollama_request',ollama)
    async def exercise():
        runner=asyncio.create_task(master_chat.execute_step(workflow['id'],0))
        await asyncio.wait_for(started.wait(),2)
        request=__import__('starlette.requests',fromlist=['Request']).Request({
            'type':'http','asgi':{'version':'3.0','spec_version':'2.3'},'http_version':'1.1',
            'method':'POST','scheme':'http','path':'/cancel','raw_path':b'/cancel',
            'query_string':b'','headers':[],'client':('127.0.0.1',1),'server':('testserver',80)})
        result=await master_chat.cancel_step(workflow['id'],0,request)
        await asyncio.wait_for(runner,2)
        return result
    result=asyncio.run(exercise())
    assert result['steps'][0]['status']=='cancelled'
    assert api.get('/api/chat-workspace/master-workflows/'+workflow['id']).json()['steps'][0]['status']=='cancelled'

def test_master_workflow_rejects_scoped_or_non_local_chats(api):
    local=create(api,'Local research',meta={'local_only':True})
    cloud=create(api,'Cloud review',meta={'local_only':False})
    for ids in ([local['id'],cloud['id']], [local['id'],local['id']]):
        response=api.post('/api/chat-workspace/master-workflows',json={
            'objective':'Compare the approaches.', 'participant_chat_ids':ids,
            'model':'qwen2.5:0.5b-instruct','subtasks':['Research the facts.','Review the conclusions.']})
        assert response.status_code in (403,422)
    assert api.post('/api/chat-workspace/master-workflows',json={
        'objective':'x','participant_chat_ids':[local['id']]*4,
        'model':'qwen2.5:0.5b-instruct'}).status_code==422

def test_master_workflow_rechecks_chat_privacy_before_delegating(api,monkeypatch):
    monkeypatch.setattr(main.ai_setup,'available_ram_bytes',lambda:8*1024**3)
    participant=create(api,'Research',meta={'local_only':True})
    workflow=api.post('/api/chat-workspace/master-workflows',json={
        'objective':'Summarize the research.', 'participant_chat_ids':[participant['id']],
        'model':'qwen2.5:0.5b-instruct','subtasks':['Summarize key evidence.']}).json()
    updated={key:participant[key] for key in ('title','tags','messages','meta','revision')}
    updated['meta']['local_only']=False
    assert api.put(P+'/chats/'+participant['id'],json=updated).status_code==200
    calls=[]
    async def ollama(method,path,**kwargs):
        calls.append(path)
        return {'models':[{'name':'qwen2.5:0.5b-instruct','size':400_000_000}]} if path=='/api/tags' else {'message':{'content':'must not run'}}
    monkeypatch.setattr(main,'ollama_request',ollama)
    response=api.post(f"/api/chat-workspace/master-workflows/{workflow['id']}/run")
    assert response.status_code==403
    assert calls==['/api/tags']

def test_master_workflow_results_are_removed_when_a_participant_is_purged(api):
    participant=create(api,'Disposable research',meta={'local_only':True})
    workflow=api.post('/api/chat-workspace/master-workflows',json={
        'objective':'Review synthetic notes.', 'participant_chat_ids':[participant['id']],
        'model':'qwen2.5:0.5b-instruct','subtasks':['Identify the main point.']}).json()
    updated={key:participant[key] for key in ('title','tags','messages','meta','revision')}
    updated['meta']['deleted']=True
    assert api.put(P+'/chats/'+participant['id'],json=updated).status_code==200
    assert api.delete(P+'/chats/'+participant['id']+'?confirm=true').status_code==200
    assert api.get('/api/chat-workspace/master-workflows/'+workflow['id']).status_code==404

def test_master_workflow_generates_reviewable_bounded_plan_without_persisting_it(api,monkeypatch):
    monkeypatch.setattr(main.ai_setup,'available_ram_bytes',lambda:8*1024**3)
    participant=create(api,'Planning source',meta={'local_only':True})
    calls=[]
    async def ollama(method,path,**kwargs):
        calls.append((path,kwargs))
        if path=='/api/tags':return {'models':[{'name':'qwen2.5:0.5b-instruct','size':400_000_000}]}
        return {'message':{'content':json.dumps({'tasks':[{'chat_id':participant['id'],'subtask':'Extract the main evidence and uncertainty.'}]})}}
    monkeypatch.setattr(main,'ollama_request',ollama)
    response=api.post('/api/chat-workspace/master-workflows/plan',json={
        'objective':'Prepare a concise evidence review.', 'participant_chat_ids':[participant['id']],
        'model':'qwen2.5:0.5b-instruct'})
    assert response.status_code==200,response.text
    assert response.json()['requires_review'] is True and response.json()['executed'] is False
    assert response.json()['tasks']==[{'chat_id':participant['id'],'subtask':'Extract the main evidence and uncertainty.'}]
    assert calls[1][1]['json']['format']=='json'
    from backend import master_chat
    with chat_workspace.store() as c:
        master_chat.ensure_tables(c)
        assert c.execute('SELECT COUNT(*) FROM master_workflows').fetchone()[0]==0

def test_import_preview_validates_without_writing_and_warns_on_foreign_links(api):
    payload={'version':1,'title':'Preview only','tags':'synthetic','messages':[{'id':'source-1','role':'user','content':'A sample import.'}],'meta':{'folder':'foreign-folder','linked_files':['foreign-file']}}
    before=api.get(P+'/library').json()['chats'];preview=api.post(P+'/import/preview',json=payload)
    assert preview.status_code==200,preview.text
    assert preview.json()['valid'] and preview.json()['message_count']==1 and preview.json()['message_ids_will_be_remapped']
    assert preview.json()['warnings'] and api.get(P+'/library').json()['chats']==before
    duplicate={**payload,'messages':[payload['messages'][0],payload['messages'][0]]}
    assert api.post(P+'/import/preview',json=duplicate).status_code==422

def test_local_auto_title_is_revision_guarded_and_applies_only_valid_model_output(api,monkeypatch):
    saved=create(api,'hello there')
    calls=[]
    async def ollama(method,path,**kwargs):
        calls.append((method,path,kwargs))
        if path=='/api/tags':return {'models':[{'name':'qwen2.5:3b'}]}
        return {'message':{'content':json.dumps({'title':'  SQLite conversation history  '})}}
    monkeypatch.setattr(main,'ollama_request',ollama)
    result=api.post(P+f"/chats/{saved['id']}/auto-title",json={'revision':saved['revision'],'expected_title':'hello there','model':'qwen2.5:3b'})
    assert result.status_code==200,result.text
    assert result.json()['title']=='SQLite conversation history'
    assert result.json()['message_count']==2
    assert len(calls)==2 and calls[1][2]['json']['format']=='json'
    title_request=calls[1][2]['json']
    assert json.loads(title_request['messages'][1]['content'])=={'conversation_user_messages':['hello there']}
    assert 'exactly this shape' in title_request['messages'][0]['content']
    stale=api.post(P+f"/chats/{saved['id']}/auto-title",json={'revision':saved['revision'],'expected_title':'hello there','model':'qwen2.5:3b'})
    assert stale.status_code==409
    assert api.get(P+f"/chats/{saved['id']}").json()['title']=='SQLite conversation history'

def test_local_auto_title_rejects_malformed_output_without_mutating_chat(api,monkeypatch):
    saved=create(api,'Keep this title')
    async def ollama(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':'qwen2.5:0.5b-instruct'}]}
        return {'message':{'content':'{"messages":[{"role":"user","content":"hello there"}]} '}}
    monkeypatch.setattr(main,'ollama_request',ollama)
    result=api.post(P+f"/chats/{saved['id']}/auto-title",json={'revision':saved['revision'],'expected_title':'Keep this title','model':'qwen2.5:0.5b-instruct'})
    assert result.status_code==502
    current=api.get(P+f"/chats/{saved['id']}").json()
    assert current['title']=='Keep this title' and current['revision']==saved['revision']

def test_multi_chat_exports_and_batch_import_preview_roundtrip(api):
    a=create(api,'Batch export one');b=create(api,'Batch export two')
    for fmt,expected in [('json','application/json'),('md','text/markdown'),('txt','text/plain'),('pdf','application/pdf')]:
        response=api.post(P+'/export',json={'chat_ids':[a['id'],b['id']],'format':fmt})
        assert response.status_code==200 and response.headers['content-type'].startswith(expected)
        if fmt=='json':
            bundle=response.json();assert bundle['version']==2 and [x['title'] for x in bundle['chats']]==[a['title'],b['title']]
        if fmt=='pdf':
            from pypdf import PdfReader
            pages=PdfReader(io.BytesIO(response.content)).pages
            text='\n'.join(page.extract_text() or '' for page in pages)
            assert response.content.startswith(b'%PDF-') and 'Batch export one' in text and 'Batch export two' in text and 'hello there' in text
    bundle=api.post(P+'/export',json={'chat_ids':[a['id'],b['id']],'format':'json'}).json()
    before=len(api.get(P+'/library').json()['chats']);preview=api.post(P+'/import/batch/preview',json=bundle)
    assert preview.status_code==200 and preview.json()['chat_count']==2 and preview.json()['message_count']==4
    assert len(api.get(P+'/library').json()['chats'])==before
    imported=api.post(P+'/import/batch',json=bundle)
    assert imported.status_code==201 and imported.json()['imported']==2
    assert all(x['id'] not in (a['id'],b['id']) for x in imported.json()['chats'])
    for result in imported.json()['chats']:
        restored=api.get(P+'/chats/'+result['id']).json()
        assert restored['meta']['local_only'] and restored['message_count']==2

def test_pdf_chat_export_preserves_unicode_and_escapes_markup(api):
    saved=api.post(P+'/chats',json={'title':'????? chat','messages':[{'role':'user','content':'?????? & <script>literal</script>'}],'meta':{}})
    assert saved.status_code==201,saved.text
    response=api.post(P+'/export',json={'chat_ids':[saved.json()['id']],'format':'pdf'})
    assert response.status_code==200,response.text
    from pypdf import PdfReader
    text='\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(response.content)).pages)
    assert '??????' in text and '<script>literal</script>' in text

def test_knowledge_record_pdf_export_is_bounded_and_rejects_non_knowledge_records(api,monkeypatch):
    monkeypatch.setattr(main.voice,'guard',lambda _request:None)
    record=api.post('/api/setup/records',json={'module':'knowledge','kind':'document','title':'Synthetic Notes / QA','content':'Knowledge export marker 6194 & <script>literal</script>'})
    assert record.status_code==201,record.text
    response=api.get(P+f"/knowledge/{record.json()['id']}/export/pdf",headers={'Origin':'http://tauri.localhost'})
    assert response.status_code==200 and response.headers['content-type'].startswith('application/pdf')
    assert response.headers.get('access-control-expose-headers')=='Content-Disposition'
    assert 'vaikunth-knowledge-Synthetic-Notes-QA.pdf' in response.headers['content-disposition']
    from pypdf import PdfReader
    text='\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(response.content)).pages)
    assert 'Synthetic Notes / QA' in text and 'Knowledge export marker 6194' in text and '<script>literal</script>' in text
    task=api.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Not Knowledge','content':'Task content'})
    assert task.status_code==201,task.text
    refused=api.get(P+f"/knowledge/{task.json()['id']}/export/pdf")
    assert refused.status_code==404

def test_single_message_exports_use_stable_id_and_only_that_message(api):
    saved=create(api,'Single message export')
    selected=saved['messages'][0]
    for fmt,expected in [('json','application/json'),('md','text/markdown'),('txt','text/plain'),('pdf','application/pdf')]:
        response=api.post(P+f"/chats/{saved['id']}/messages/{selected['id']}/export",json={'format':fmt})
        assert response.status_code==200 and response.headers['content-type'].startswith(expected)
        if fmt=='json':
            payload=response.json();assert payload['message']['id']==selected['id'] and payload['message']['content']=='hello there'
        elif fmt=='pdf':
            from pypdf import PdfReader
            text='\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(response.content)).pages)
            assert 'hello there' in text and 'hi' not in text
        else:assert 'hello there' in response.text and 'hi' not in response.text
    missing=api.post(P+f"/chats/{saved['id']}/messages/{uuid.uuid4()}/export",json={'format':'txt'})
    assert missing.status_code==404

def test_batch_import_rejects_duplicate_ids_without_partial_write(api):
    item={'title':'Bad duplicate','messages':[{'id':'same','role':'user','content':'one'},{'id':'same','role':'assistant','content':'two'}]}
    payload={'version':2,'chats':[{'title':'Valid first','messages':[{'role':'user','content':'first'}]},item]}
    before=len(api.get(P+'/library').json()['chats'])
    assert api.post(P+'/import/batch/preview',json=payload).status_code==422
    assert api.post(P+'/import/batch',json=payload).status_code==422
    assert len(api.get(P+'/library').json()['chats'])==before
def folder(api,name,parent=''):
    r=api.post(P+'/folders',json={'name':name,'parent':parent,'instructions':'Project '+name})
    assert r.status_code==201,r.text
    return r.json()

def test_folder_move_cannot_strand_content_encrypted_by_inherited_key(api):
    root=folder(api,'Synthetic protected parent')
    phrase='synthetic protected ancestor recovery phrase'
    assert api.put(P+f"/folders/{root['id']}/key-protection",json={'method':'passphrase','passphrase':phrase}).status_code==200
    child_id=str(uuid.uuid4())
    child=chat_workspace.Folder(name='Synthetic imported child',parent=root['id'],color='blue')
    with chat_workspace.store(True) as c:
        c.execute('INSERT INTO chat_folders VALUES (?,?)',(child_id,child.model_dump_json()))
    saved=create(api,'Synthetic inherited-key chat',{'folder':child_id})
    draft_id=str(uuid.uuid4())
    assert api.put(P+'/preferences',json={'draft_recovery':True}).status_code==200
    draft=api.put(P+f'/drafts/{draft_id}',json={'content':'Synthetic inherited-key draft','folder_id':child_id,'independent':True})
    assert draft.status_code==200,draft.text
    with chat_workspace.store() as c:
        stored=c.execute('SELECT content FROM chat_messages WHERE chat_id=? ORDER BY ordinal LIMIT 1',(saved['id'],)).fetchone()['content']
        assert 'hello there' not in stored
    moved=api.put(P+f'/folders/{child_id}',json={**child.model_dump(),'parent':''})
    assert moved.status_code==409 and 'protected-content migration workflow' in moved.json()['detail']
    reopened=api.get(P+f"/chats/{saved['id']}")
    assert reopened.status_code==200 and reopened.json()['messages'][0]['content']=='hello there'
    restored_draft=api.get(P+f'/drafts/{draft_id}')
    assert restored_draft.status_code==200 and restored_draft.json()['content']=='Synthetic inherited-key draft'

def test_protected_folder_supports_encrypted_nested_labels_and_blocks_empty_scope_escape(api):
    root=folder(api,'Synthetic nested protection root')
    phrase='synthetic nested folder protection passphrase'
    configured=api.put(P+f"/folders/{root['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
    assert configured.status_code==200,configured.text
    child=folder(api,'Synthetic nested private label',root['id'])
    with chat_workspace.store() as c:
        payload=json.loads(c.execute('SELECT payload FROM chat_folders WHERE id=?',(child['id'],)).fetchone()['payload'])
        assert set(payload)=={'parent','private_payload'}
        assert payload['private_payload'].startswith('private1.')
        assert 'Synthetic nested private label' not in json.dumps(payload)
        assert c.execute("SELECT COUNT(*) FROM chat_folder_fts WHERE chat_folder_fts MATCH 'nested private label'").fetchone()[0]==0

    locked=api.post(P+f"/folders/{root['id']}/lock")
    assert locked.status_code==200,locked.text
    tree=api.get(P+'/library').json()['folders']
    assert next(item for item in tree if item['id']==child['id'])['name']=='Private folder (locked)'
    assert api.get(P+'/search',params={'query':'nested private label'}).json()['total']==0
    moved=api.put(P+f"/folders/{child['id']}",json={'name':'Synthetic nested private label','parent':'','color':'blue','instructions':'Project Synthetic nested private label'})
    assert moved.status_code==409 and 'protected ancestor' in moved.json()['detail']

    unlocked=api.post(P+f"/folders/{root['id']}/unlock",json={'method':'passphrase','passphrase':phrase})
    assert unlocked.status_code==200,unlocked.text
    tree=api.get(P+'/library').json()['folders']
    assert next(item for item in tree if item['id']==child['id'])['name']=='Synthetic nested private label'
    private_chat=create(api,'Synthetic nested folder chat',{'folder':child['id']})
    with chat_workspace.store() as c:
        stored=c.execute('SELECT content FROM chat_messages WHERE chat_id=? ORDER BY ordinal LIMIT 1',(private_chat['id'],)).fetchone()['content']
        assert 'hello there' not in stored

def test_inherited_private_folder_status_tracks_ancestor_lock(api):
    root=folder(api,'Synthetic inherited protection status root')
    phrase='synthetic inherited protection status passphrase'
    assert api.put(P+f"/folders/{root['id']}/key-protection",json={'method':'passphrase','passphrase':phrase}).status_code==200
    child=folder(api,'Synthetic inherited protection status child',root['id'])

    status=api.get(P+f"/folders/{child['id']}/key-protection")
    assert status.status_code==200,status.text
    assert status.json()['key_protection_configured'] is False
    assert status.json()['protected'] is True and status.json()['protected_by_ancestor'] is True
    assert status.json()['protection_folder_id']==root['id']
    assert status.json()['unlocked'] is True and status.json()['attachments_encrypted'] is True

    inherited_lock=api.post(P+f"/folders/{child['id']}/lock")
    assert inherited_lock.status_code==409 and 'Lock the protecting ancestor' in inherited_lock.json()['detail']
    assert api.get(P+f"/folders/{root['id']}/key-protection").json()['unlocked'] is True

    assert api.post(P+f"/folders/{root['id']}/lock").status_code==200
    locked=api.get(P+f"/folders/{child['id']}/key-protection")
    assert locked.status_code==200,locked.text
    assert locked.json()['protected'] is True and locked.json()['protected_by_ancestor'] is True
    assert locked.json()['unlocked'] is False and locked.json()['attachments_encrypted'] is True

    assert api.post(P+f"/folders/{root['id']}/unlock",json={'method':'passphrase','passphrase':phrase}).status_code==200
    reopened=api.get(P+f"/folders/{child['id']}/key-protection")
    assert reopened.json()['unlocked'] is True

def test_deleting_empty_protected_folder_clears_cached_key(api):
    protected=folder(api,'Synthetic disposable protected folder')
    phrase='synthetic disposable folder key phrase'
    configured=api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
    assert configured.status_code==200,configured.text
    assert chat_workspace.chat_private.cached_unlocked_key(protected['id']) is not None

    removed=api.delete(P+f"/folders/{protected['id']}")
    assert removed.status_code==200,removed.text
    assert chat_workspace.chat_private.cached_unlocked_key(protected['id']) is None
    with chat_workspace.store() as c:
        assert c.execute('SELECT 1 FROM chat_folders WHERE id=?',(protected['id'],)).fetchone() is None
        assert c.execute('SELECT 1 FROM chat_folder_keys WHERE folder_id=?',(protected['id'],)).fetchone() is None

def test_scoped_export_includes_nested_folder_chats_and_excludes_other_folders(api):
    root=folder(api,'Export root');child=folder(api,'Nested export',root['id']);other=folder(api,'Outside export')
    create(api,'Root chat',{'folder':root['id']});create(api,'Nested chat',{'folder':child['id']});create(api,'Outside chat',{'folder':other['id']})
    response=api.post(P+'/export/scope',json={'scope':'folder','scope_id':root['id'],'format':'json'})
    assert response.status_code==200,response.text
    bundle=response.json()
    assert bundle['version']==3 and {item['title'] for item in bundle['chats']}=={'Root chat','Nested chat'}
    preview=api.post(P+'/import/folder-tree/preview',json=bundle)
    assert preview.status_code==200,preview.text
    assert preview.json()['folder_count']==2 and preview.json()['chat_count']==2 and preview.json()['message_count']==4
    cyclic=json.loads(json.dumps(bundle));cyclic['folders'][0]['folder']['parent']=cyclic['folders'][1]['id']
    assert api.post(P+'/import/folder-tree/preview',json=cyclic).status_code==422
    assert len(api.get(P+'/library').json()['folders'])==3
    imported=api.post(P+'/import/folder-tree',json=bundle)
    assert imported.status_code==201,imported.text
    folders={item['name']:item for item in api.get(P+'/library').json()['folders']}
    assert folders['Export root']['id']!=root['id'] and folders['Nested export']['parent']==folders['Export root']['id']
    imported_chats=[api.get(P+'/chats/'+item['id']).json() for item in imported.json()['chats']]
    assert {item['title'] for item in imported_chats}=={'Root chat','Nested chat'}
    assert {item['meta']['folder'] for item in imported_chats}=={folders['Export root']['id'],folders['Nested export']['id']}
    invalid=api.post(P+'/export/scope',json={'scope':'folder','scope_id':str(uuid.uuid4()),'format':'json'})
    assert invalid.status_code==404

def test_folder_tree_import_normalizes_case_variant_uuid_references(api):
    root=folder(api,'Synthetic uppercase UUID export root')
    child=folder(api,'Synthetic uppercase UUID export child',root['id'])
    saved=create(api,'Synthetic uppercase UUID folder chat',{'folder':child['id']})
    exported=api.post(P+'/export/scope',json={'scope':'folder','scope_id':root['id'],'format':'json'})
    assert exported.status_code==200,exported.text
    bundle=exported.json()
    folders={item['id']:item for item in bundle['folders']}
    root_id=root['id'].upper();child_id=child['id'].upper()
    folders[root['id']]['id']=root_id
    folders[child['id']]['id']=child_id
    folders[child['id']]['folder']['parent']=root_id
    chat=next(item for item in bundle['chats'] if item['title']==saved['title'])
    chat['meta']['folder']=child_id

    preview=api.post(P+'/import/folder-tree/preview',json=bundle)
    assert preview.status_code==200,preview.text
    imported=api.post(P+'/import/folder-tree',json=bundle)
    assert imported.status_code==201,imported.text
    restored=api.get(P+'/chats/'+imported.json()['chats'][0]['id']).json()
    library=api.get(P+'/library').json()['folders']
    copied_root=next(item for item in library if item['name']==root['name'] and item['id']!=root['id'])
    copied_child=next(item for item in library if item['name']==child['name'] and item['id']!=child['id'])
    assert copied_child['parent']==copied_root['id']
    assert restored['meta']['folder']==copied_child['id']

def test_encrypted_archive_import_normalizes_case_variant_attachment_links(api):
    uploaded=api.post('/api/setup/files',files={'file':('uppercase-id.txt',b'case variant UUID attachment payload','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    chat=create(api,'Synthetic uppercase attachment link archive',{'linked_files':[uploaded.json()['record_id']]})
    password='synthetic uppercase attachment archive password'
    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':password})
    assert exported.status_code==200,exported.text
    archive=sp.decrypt_chat_archive(exported.json()['envelope'],password)
    record_id=archive['attachments'][0]['record_id']
    attachment_id=archive['attachments'][0]['id']
    archive['attachments'][0]['record_id']=record_id.upper()
    archive['attachments'][0]['id']=attachment_id.upper()
    archive['chats'][0]['meta']['linked_files']=[record_id.upper()]
    envelope=sp.encrypt_chat_archive(json.dumps(archive,separators=(',',':')).encode(),password)

    preview=api.post(P+'/import/encrypted/preview',json={'envelope':envelope,'password':password})
    assert preview.status_code==200 and preview.json()['attachment_count']==1,preview.text
    imported=api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password,'confirm':True})
    assert imported.status_code==201,imported.text
    restored=api.get(P+'/chats/'+imported.json()['chats'][0]['id']).json()
    assert len(restored['meta']['linked_files'])==1
    assert api.get('/api/setup/files/'+next(item for item in api.get('/api/setup/files').json()['files'] if item['record_id']==restored['meta']['linked_files'][0])['id']+'/content').content==b'case variant UUID attachment payload'

def test_empty_folder_tree_can_be_exported_and_restored(api):
    empty=folder(api,'à¤µà¤¾à¤‡à¤•à¥à¤‚à¤  export root');child=folder(api,'è³‡æ–™ export folder',empty['id'])
    plain=api.post(P+'/export/scope',json={'scope':'folder','scope_id':empty['id'],'format':'json'})
    assert plain.status_code==200,plain.text
    bundle=plain.json()
    assert bundle['version']==3 and bundle['chats']==[] and len(bundle['folders'])==2
    text_export=api.post(P+'/export/scope',json={'scope':'folder','scope_id':empty['id'],'format':'txt'})
    markdown_export=api.post(P+'/export/scope',json={'scope':'folder','scope_id':empty['id'],'format':'md'})
    pdf_export=api.post(P+'/export/scope',json={'scope':'folder','scope_id':empty['id'],'format':'pdf'})
    assert text_export.status_code==200 and 'à¤µà¤¾à¤‡à¤•à¥à¤‚à¤  export root / è³‡æ–™ export folder'.encode() in text_export.content
    assert markdown_export.status_code==200 and 'à¤µà¤¾à¤‡à¤•à¥à¤‚à¤  export root / è³‡æ–™ export folder'.encode() in markdown_export.content
    assert pdf_export.status_code==200 and pdf_export.content.startswith(b'%PDF')
    preview=api.post(P+'/import/folder-tree/preview',json=bundle)
    assert preview.status_code==200 and preview.json()['chat_count']==0 and preview.json()['folder_count']==2
    imported=api.post(P+'/import/folder-tree',json=bundle)
    assert imported.status_code==201 and imported.json()['imported']==0 and imported.json()['folders_imported']==2
    password='synthetic empty folder export passphrase'
    encrypted=api.post(P+'/export/scope/encrypted',json={'scope':'folder','scope_id':empty['id'],'password':password})
    assert encrypted.status_code==200,encrypted.text
    archive=sp.decrypt_chat_archive(encrypted.json()['envelope'],password)
    assert archive['chats']==[] and len(archive['folders'])==2
    encrypted_preview=api.post(P+'/import/encrypted/preview',json={'envelope':encrypted.json()['envelope'],'password':password})
    assert encrypted_preview.status_code==200 and encrypted_preview.json()['chat_count']==0

def test_empty_folder_pdf_fallback_preserves_unsupported_unicode_as_codepoints(api,monkeypatch):
    root=folder(api,'Synthetic \u8cc7\u6599 PDF root')
    child=folder(api,'Synthetic \U0001f30c PDF child',root['id'])
    original_is_file=Path.is_file
    def without_export_fonts(path):
        if path.name.casefold() in {'nirmala.ttc','arial.ttf','dejavusans.ttf'}:return False
        return original_is_file(path)
    monkeypatch.setattr(Path,'is_file',without_export_fonts)

    exported=api.post(P+'/export/scope',json={'scope':'folder','scope_id':root['id'],'format':'pdf'})
    assert exported.status_code==200,exported.text
    from pypdf import PdfReader
    text='\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(exported.content)).pages)
    assert r'Synthetic \u8CC7\u6599 PDF root / Synthetic \U0001F30C PDF child' in text

def test_protected_empty_folder_encrypted_archive_v4_remains_importable(api):
    protected=folder(api,'Synthetic protected empty archive folder')
    assert api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic protected empty folder key'}).status_code==200
    password='synthetic protected empty archive password'
    exported=api.post(P+'/export/scope/encrypted',json={'scope':'folder','scope_id':protected['id'],'password':password})
    assert exported.status_code==200,exported.text
    envelope=exported.json()['envelope'];archive=sp.decrypt_chat_archive(envelope,password)
    assert archive['version']==4 and archive['chats']==[] and archive['protected_folders']==[protected['id']],archive
    preview=api.post(P+'/import/encrypted/preview',json={'envelope':envelope,'password':password})
    assert preview.status_code==200 and preview.json()['chat_count']==0 and preview.json()['requires_destination_folder_passphrase']
    imported=api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password,'folder_passphrase':'synthetic new empty folder passphrase','confirm':True})
    assert imported.status_code==201 and imported.json()['folders_imported']==1 and imported.json()['protected_folders_imported']==1
    copies=[item for item in api.get(P+'/library').json()['folders'] if item['name']=='Synthetic protected empty archive folder']
    assert len(copies)==2 and len({item['id'] for item in copies})==2

def test_private_chat_export_requires_password_archive(api):
    private=api.post(P+'/folders',json={'name':'Synthetic export privacy folder'})
    assert private.status_code==201,private.text
    folder_id=private.json()['id'];password='synthetic private chat export password'
    assert api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic private folder export key'}).status_code==200
    empty_plain_scope=api.post(P+'/export/scope',json={'scope':'folder','scope_id':folder_id,'format':'json'})
    assert empty_plain_scope.status_code==403
    chat=create(api,'Synthetic private export conversation',{'folder':folder_id})
    plain_batch=api.post(P+'/export',json={'chat_ids':[chat['id']],'format':'json'})
    assert plain_batch.status_code==403
    plain_scope=api.post(P+'/export/scope',json={'scope':'folder','scope_id':folder_id,'format':'json'})
    assert plain_scope.status_code==403
    plain_message=api.post(P+f"/chats/{chat['id']}/messages/{chat['messages'][0]['id']}/export",json={'format':'txt'})
    assert plain_message.status_code==403
    encrypted_batch=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':password})
    assert encrypted_batch.status_code==200,encrypted_batch.text
    restored_payload=sp.decrypt_chat_archive(encrypted_batch.json()['envelope'],password)
    assert restored_payload['chats'][0]['title']=='Synthetic private export conversation'
    encrypted_scope=api.post(P+'/export/scope/encrypted',json={'scope':'folder','scope_id':folder_id,'password':password})
    assert encrypted_scope.status_code==200,encrypted_scope.text
    scoped_payload=sp.decrypt_chat_archive(encrypted_scope.json()['envelope'],password)
    assert [item['title'] for item in scoped_payload['chats']]==['Synthetic private export conversation']

def test_unrelated_locked_private_chat_does_not_block_scoped_exports(api):
    ordinary=folder(api,'Synthetic ordinary export folder')
    project=link(api,'project','Synthetic export project')
    visible=create(api,'Synthetic ordinary project chat',{'folder':ordinary['id'],'project':project})
    private=api.post(P+'/folders',json={'name':'Synthetic unrelated locked folder'})
    assert private.status_code==201,private.text
    private_id=private.json()['id']
    assert api.put(P+f'/folders/{private_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic unrelated private key'}).status_code==200
    create(api,'Synthetic unrelated locked chat',{'folder':private_id})
    assert api.post(P+f'/folders/{private_id}/lock').status_code==200
    project_export=api.post(P+'/export/scope',json={'scope':'project','scope_id':project,'format':'json'})
    assert project_export.status_code==200,project_export.text
    assert [item['title'] for item in project_export.json()['chats']]==['Synthetic ordinary project chat']
    folder_export=api.post(P+'/export/scope',json={'scope':'folder','scope_id':ordinary['id'],'format':'json'})
    assert folder_export.status_code==200,folder_export.text
    assert [item['title'] for item in folder_export.json()['chats']]==['Synthetic ordinary project chat']

def test_encrypted_scoped_archive_preview_and_confirmed_folder_restore(api):
    root=folder(api,'Encrypted archive root');child=folder(api,'Encrypted archive child',root['id'])
    create(api,'Encrypted scoped chat',{'folder':child['id']})
    password='synthetic-encrypted-archive-passphrase'
    exported=api.post(P+'/export/scope/encrypted',json={'scope':'folder','scope_id':root['id'],'password':password})
    assert exported.status_code==200,exported.text
    envelope=exported.json()['envelope']
    raw=sp.decrypt_chat_archive(envelope,password)
    assert raw['version']==3 and [chat['title'] for chat in raw['chats']]==['Encrypted scoped chat']
    assert 'Encrypted scoped chat' not in envelope
    before=len(api.get(P+'/library').json()['chats'])
    preview=api.post(P+'/import/encrypted/preview',json={'envelope':envelope,'password':password})
    assert preview.status_code==200,preview.text
    assert preview.json()['encrypted'] and preview.json()['requires_confirmation']
    assert preview.json()['folder_count']==2 and preview.json()['chat_count']==1
    assert len(api.get(P+'/library').json()['chats'])==before
    assert api.post(P+'/import/encrypted/preview',json={'envelope':envelope,'password':'incorrect-archive-passphrase'}).status_code==422
    assert api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password}).status_code==409
    assert len(api.get(P+'/library').json()['chats'])==before
    restored=api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password,'confirm':True})
    assert restored.status_code==201,restored.text
    assert restored.json()['imported']==1 and restored.json()['folders_imported']==2
    chats=api.get(P+'/library').json()['chats']
    assert len(chats)==before+1 and any(chat['title']=='Encrypted scoped chat' for chat in chats)

def test_encrypted_scoped_archive_transfers_linked_attachment_bytes(api):
    root=folder(api,'Attachment archive root')
    uploaded=api.post('/api/setup/files',files={'file':('archive-note.txt',b'private synthetic attachment bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment=uploaded.json()
    chat=create(api,'Attachment archive chat',{'folder':root['id'],'linked_files':[attachment['record_id']]})
    password='synthetic linked attachment archive password'
    exported=api.post(P+'/export/scope/encrypted',json={'scope':'folder','scope_id':root['id'],'password':password})
    assert exported.status_code==200,exported.text
    envelope=exported.json()['envelope']
    assert 'private synthetic attachment bytes' not in envelope and 'archive-note.txt' not in envelope
    archive=sp.decrypt_chat_archive(envelope,password)
    assert len(archive['attachments'])==1
    assert archive['attachments'][0]['record_id']==attachment['record_id']
    assert base64.b64decode(archive['attachments'][0]['content'])==b'private synthetic attachment bytes'
    tampered=json.loads(json.dumps(archive));tampered['attachments'][0]['content']=base64.b64encode(b'tampered bytes').decode()
    invalid_envelope=sp.encrypt_chat_archive(json.dumps(tampered,separators=(',',':')).encode(),password)
    assert api.post(P+'/import/encrypted/preview',json={'envelope':invalid_envelope,'password':password}).status_code==422
    files_before=api.get('/api/setup/files').json()['total_files']
    preview=api.post(P+'/import/encrypted/preview',json={'envelope':envelope,'password':password})
    assert preview.status_code==200,preview.text
    assert preview.json()['attachment_count']==1 and preview.json()['attachment_bytes']==len(b'private synthetic attachment bytes')
    assert api.get('/api/setup/files').json()['total_files']==files_before
    assert api.post(P+'/import/folder-tree/preview',json=archive).status_code==403
    restored=api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password,'confirm':True})
    assert restored.status_code==201,restored.text
    assert restored.json()['attachments_imported']==1
    imported=api.get(P+'/chats/'+restored.json()['chats'][0]['id']).json()
    restored_record_id=imported['meta']['linked_files'][0]
    assert restored_record_id!=attachment['record_id']
    files=api.get('/api/setup/files').json()['files']
    restored_file=next(item for item in files if item['record_id']==restored_record_id)
    assert restored_file['id']!=attachment['id']
    assert api.get('/api/setup/files/'+restored_file['id']+'/content').content==b'private synthetic attachment bytes'

def test_encrypted_chat_archive_rejects_attachment_path_outside_storage_root(api):
    root=folder(api,'Archive path validation folder')
    payload=b'synthetic outside attachment archive payload'
    uploaded=api.post('/api/setup/files',files={'file':('path-check.txt',payload,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    create(api,'Archive path validation chat',{'folder':root['id'],'linked_files':[item['record_id']]})
    outside=sp.ROOT/'outside.txt'
    outside.write_bytes(payload)
    with sp.db() as db:
        db.execute('UPDATE attachments SET storage_name=?,encrypted=0 WHERE id=?',('../outside.txt',item['id']))

    response=api.post(P+'/export/scope/encrypted',json={
        'scope':'folder','scope_id':root['id'],'password':'synthetic path-boundary archive password',
    })
    assert response.status_code==409
    assert 'invalid storage reference' in response.json()['detail']
    assert outside.read_bytes()==payload


def test_encrypted_archive_preview_rejects_case_variant_duplicate_attachment_record_ids(api):
    uploaded=api.post('/api/setup/files',files={'file':('canonical-id.txt',b'canonical ID test bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment=uploaded.json()
    chat=create(api,'Canonical attachment ID chat',{'linked_files':[attachment['record_id']]})
    password='synthetic canonical attachment archive passphrase'
    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':password})
    assert exported.status_code==200,exported.text
    payload=sp.decrypt_chat_archive(exported.json()['envelope'],password)
    original=payload['attachments'][0]
    duplicate={**original,'id':str(uuid.uuid4()),'record_id':original['record_id'].upper()}
    assert duplicate['record_id']!=original['record_id']
    payload['attachments'].append(duplicate)
    malformed=sp.encrypt_chat_archive(json.dumps(payload,separators=(',',':')).encode(),password)

    preview=api.post(P+'/import/encrypted/preview',json={'envelope':malformed,'password':password})
    assert preview.status_code==422
    assert preview.json()['detail']=='Encrypted Chat archive contains duplicate attachment IDs.'

def test_encrypted_folder_archive_deduplicates_shared_attachment_and_preserves_links(api):
    root=folder(api,'Shared attachment archive root')
    child=folder(api,'Shared attachment archive child',root['id'])
    uploaded=api.post('/api/setup/files',files={'file':('shared-note.txt',b'shared synthetic archive bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment=uploaded.json()
    record=next(item for item in api.get('/api/setup/records',params={'module':'knowledge'}).json()['records'] if item['id']==attachment['record_id'])
    record['title']='Friendly shared attachment title'
    updated=api.put('/api/setup/records/'+attachment['record_id'],json={key:value for key,value in record.items() if key in sp.Record.model_fields})
    assert updated.status_code==200,updated.text
    create(api,'First linked archive chat',{'folder':root['id'],'linked_files':[attachment['record_id']]})
    create(api,'Second linked archive chat',{'folder':child['id'],'linked_files':[attachment['record_id']]})
    password='synthetic shared attachment archive passphrase'

    exported=api.post(P+'/export/scope/encrypted',json={'scope':'folder','scope_id':root['id'],'password':password})
    assert exported.status_code==200,exported.text
    archive=sp.decrypt_chat_archive(exported.json()['envelope'],password)
    assert len(archive['chats'])==2 and len(archive['attachments'])==1
    assert archive['attachments'][0]['record']['title']=='Friendly shared attachment title'
    assert {chat['meta']['linked_files'][0] for chat in archive['chats']}=={attachment['record_id']}
    assert base64.b64decode(archive['attachments'][0]['content'])==b'shared synthetic archive bytes'

    restored=api.post(P+'/import/encrypted',json={'envelope':exported.json()['envelope'],'password':password,'confirm':True})
    assert restored.status_code==201,restored.text
    assert restored.json()['attachments_imported']==1 and restored.json()['imported']==2
    restored_chats=[api.get(P+'/chats/'+item['id']).json() for item in restored.json()['chats']]
    linked_ids={chat['meta']['linked_files'][0] for chat in restored_chats}
    assert len(linked_ids)==1 and attachment['record_id'] not in linked_ids
    restored_record_id=next(iter(linked_ids))
    restored_file=next(item for item in api.get('/api/setup/files').json()['files'] if item['record_id']==restored_record_id)
    assert restored_file['filename']=='shared-note.txt' and restored_file['title']=='Friendly shared attachment title'
    assert api.get('/api/setup/files/'+restored_file['id']+'/content').content==b'shared synthetic archive bytes'
    restored_folder_ids={chat['meta']['folder'] for chat in restored_chats}
    original_folder_ids={root['id'],child['id']}
    restored_folders={item['id'] for item in api.get(P+'/library').json()['folders'] if item['name'] in {'Shared attachment archive root','Shared attachment archive child'} and item['id'] not in original_folder_ids}
    assert restored_folder_ids==restored_folders and len(restored_folder_ids)==2


def test_encrypted_selected_chat_archive_includes_attachments_and_restores_as_copy(api):
    uploaded=api.post('/api/setup/files',files={'file':('selected-note.txt',b'selected archive attachment payload','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment=uploaded.json()
    chat=create(api,'Unorganized encrypted selection',{'linked_files':[attachment['record_id']]})
    password='synthetic selected chat archive password'
    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':password})
    assert exported.status_code==200,exported.text
    envelope=exported.json()['envelope']
    assert 'Unorganized encrypted selection' not in envelope and 'selected archive attachment payload' not in envelope
    archive=sp.decrypt_chat_archive(envelope,password)
    assert archive['version']==2 and len(archive['chats'])==1 and len(archive['attachments'])==1
    assert archive['attachments'][0]['record_id']==attachment['record_id']
    assert base64.b64decode(archive['attachments'][0]['content'])==b'selected archive attachment payload'
    before=len(api.get(P+'/library').json()['chats'])
    preview=api.post(P+'/import/encrypted/preview',json={'envelope':envelope,'password':password})
    assert preview.status_code==200 and preview.json()['attachment_count']==1
    assert len(api.get(P+'/library').json()['chats'])==before
    restored=api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password,'confirm':True})
    assert restored.status_code==201,restored.text
    assert restored.json()['imported']==1 and restored.json()['attachments_imported']==1
    restored_chat=api.get(P+'/chats/'+restored.json()['chats'][0]['id']).json()
    restored_record_id=restored_chat['meta']['linked_files'][0]
    assert restored_chat['id']!=chat['id'] and restored_record_id!=attachment['record_id']
    restored_file=next(item for item in api.get('/api/setup/files').json()['files'] if item['record_id']==restored_record_id)
    with sp.db() as db:
        row=db.execute('SELECT storage_name,encrypted FROM attachments WHERE id=?',(restored_file['id'],)).fetchone()
    stored=(sp.ROOT/'attachments'/row['storage_name']).read_bytes()
    assert row['encrypted']==1 and stored.startswith(b'VAF1') and b'selected archive attachment payload' not in stored
    assert api.get('/api/setup/files/'+restored_file['id']+'/content').content==b'selected archive attachment payload'
    assert api.post(P+'/export/encrypted',json={'chat_ids':[chat['id'],chat['id']],'password':password}).status_code==422

def test_encrypted_archive_export_rejects_conversation_changed_during_snapshot(api,monkeypatch):
    chat=create(api,'Synthetic archive snapshot race')
    original_export=chat_workspace.export_chats_data
    appended={'done':False}

    def export_then_append(payload,request,*,allow_private=False):
        response=original_export(payload,request,allow_private=allow_private)
        if not appended['done']:
            current=api.get(P+f"/chats/{chat['id']}").json()
            change=api.post(P+f"/chats/{chat['id']}/messages/append",json={
                'revision':current['revision'],'expected_count':current['message_count'],
                'messages':[{'id':str(uuid.uuid4()),'role':'assistant','content':'Synthetic concurrent archive change'}],
                'idempotency_key':'synthetic-archive-race-key-01','meta':current['meta']})
            assert change.status_code==200,change.text
            appended['done']=True
        return response

    monkeypatch.setattr(chat_workspace,'export_chats_data',export_then_append)
    result=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':'synthetic archive race passphrase'})
    assert result.status_code==409 and 'changed during encrypted export' in result.json()['detail']

def test_encrypted_archive_rejects_unlinked_attachment_before_any_import_writes(api):
    uploaded=api.post('/api/setup/files',files={'file':('linked-note.txt',b'valid synthetic archive payload','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    chat=create(api,'Synthetic linked archive conversation',{'linked_files':[uploaded.json()['record_id']]})
    password='synthetic unlinked archive attachment password'
    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':password})
    assert exported.status_code==200,exported.text
    payload=sp.decrypt_chat_archive(exported.json()['envelope'],password)
    orphan=json.loads(json.dumps(payload['attachments'][0]))
    orphan['id']=str(uuid.uuid4())
    orphan['record_id']=str(uuid.uuid4())
    orphan['filename']='orphan-note.txt'
    orphan['record']['title']=orphan['filename']
    payload['attachments'].append(orphan)
    malformed=sp.encrypt_chat_archive(json.dumps(payload,separators=(',',':')).encode(),password)

    before_files=api.get('/api/setup/files').json()['total_files']
    before_chats=len(api.get(P+'/library').json()['chats'])
    with sp.db() as db:
        before_records=db.execute('SELECT COUNT(*) FROM records').fetchone()[0]
        before_attachments=db.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]
    before_disk=set((sp.ROOT/'attachments').glob('*'))
    preview=api.post(P+'/import/encrypted/preview',json={'envelope':malformed,'password':password})
    assert preview.status_code==422 and 'not linked' in preview.json()['detail']
    imported=api.post(P+'/import/encrypted',json={'envelope':malformed,'password':password,'confirm':True})
    assert imported.status_code==422 and 'not linked' in imported.json()['detail']
    with sp.db() as db:
        assert db.execute('SELECT COUNT(*) FROM records').fetchone()[0]==before_records
        assert db.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==before_attachments
    assert api.get('/api/setup/files').json()['total_files']==before_files
    assert len(api.get(P+'/library').json()['chats'])==before_chats
    assert set((sp.ROOT/'attachments').glob('*'))==before_disk

def test_encrypted_archive_restore_rolls_back_if_attachment_encryption_fails(api,monkeypatch):
    from backend import attachment_crypto
    uploaded=api.post('/api/setup/files',files={'file':('rollback-archive.txt',b'synthetic rollback payload','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    chat=create(api,'Synthetic attachment rollback archive',{'linked_files':[uploaded.json()['record_id']]})
    password='synthetic rollback archive password'
    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':password})
    assert exported.status_code==200,exported.text
    envelope=exported.json()['envelope']
    before_files=api.get('/api/setup/files').json()['total_files']
    before_chats=len(api.get(P+'/library').json()['chats'])
    with sp.db() as c:
        before_records=c.execute('SELECT COUNT(*) FROM records').fetchone()[0]
        before_attachments=c.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]
    before_disk=set((sp.ROOT/'attachments').glob('*'))
    def fail_encryption(*_args,**_kwargs):
        raise RuntimeError('synthetic archive attachment encryption failure')
    monkeypatch.setattr(attachment_crypto,'encrypt',fail_encryption)
    with pytest.raises(RuntimeError,match='synthetic archive attachment encryption failure'):
        api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password,'confirm':True})
    with sp.db() as c:
        assert c.execute('SELECT COUNT(*) FROM records').fetchone()[0]==before_records
        assert c.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==before_attachments
    assert api.get('/api/setup/files').json()['total_files']==before_files
    assert len(api.get(P+'/library').json()['chats'])==before_chats
    assert set((sp.ROOT/'attachments').glob('*'))==before_disk

def test_encrypted_archive_restore_removes_blob_after_partial_write_failure(api,monkeypatch):
    uploaded=api.post('/api/setup/files',files={'file':('partial-restore.txt',b'synthetic partial archive restore payload','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    chat=create(api,'Synthetic partial restore rollback',{'linked_files':[uploaded.json()['record_id']]})
    password='synthetic partial restore archive password'
    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':password})
    assert exported.status_code==200,exported.text
    envelope=exported.json()['envelope']
    before_files=api.get('/api/setup/files').json()['total_files']
    before_chats=len(api.get(P+'/library').json()['chats'])
    with sp.db() as db:
        before_records=db.execute('SELECT COUNT(*) FROM records').fetchone()[0]
        before_attachments=db.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]
    before_disk=set((sp.ROOT/'attachments').glob('*'))
    real_fdopen=chat_workspace.os.fdopen

    def fail_after_partial_write(fd,mode):
        output=real_fdopen(fd,mode)
        class FailingWriter:
            def __enter__(self):return self
            def write(self,data):
                output.write(data[:8]);output.flush()
                raise OSError('synthetic archive restore disk-full interruption')
            def __exit__(self,*_args):output.close()
        return FailingWriter()

    monkeypatch.setattr(chat_workspace.os,'fdopen',fail_after_partial_write)
    with pytest.raises(OSError,match='synthetic archive restore disk-full interruption'):
        api.post(P+'/import/encrypted',json={'envelope':envelope,'password':password,'confirm':True})
    with sp.db() as db:
        assert db.execute('SELECT COUNT(*) FROM records').fetchone()[0]==before_records
        assert db.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==before_attachments
    assert api.get('/api/setup/files').json()['total_files']==before_files
    assert len(api.get(P+'/library').json()['chats'])==before_chats
    assert set((sp.ROOT/'attachments').glob('*'))==before_disk

def test_v4_encrypted_archive_rekeys_private_attachments_after_id_remap(api,monkeypatch):
    root=folder(api,'Synthetic private archive folder')
    assert api.put(P+f"/folders/{root['id']}/key-protection",json={'method':'passphrase','passphrase':'source private folder passphrase'}).status_code==200
    chat=create(api,'Synthetic protected archive chat',{'folder':root['id']})
    content=b'protected synthetic archive payload'
    uploaded=api.post('/api/setup/chat-private/chats/'+chat['id']+'/files',files={'file':('private-archive.txt',content,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    archive_password='synthetic archive transport password';destination_passphrase='separate destination folder passphrase'
    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':archive_password})
    assert exported.status_code==200,exported.text
    envelope=exported.json()['envelope'];decoded=sp.decrypt_chat_archive(envelope,archive_password)
    assert decoded['version']==4 and decoded['private_attachments'][0]['filename']=='private-archive.txt'
    assert base64.b64decode(decoded['private_attachments'][0]['content'])==content
    assert content.decode() not in envelope and 'private-archive.txt' not in envelope
    source_key=chat_workspace.chat_private.cached_unlocked_key(root['id'])
    assert source_key and base64.b64encode(source_key).decode() not in json.dumps(decoded)
    assert 'folder_keys' not in decoded and 'private_folder_key' not in decoded
    preview=api.post(P+'/import/encrypted/preview',json={'envelope':envelope,'password':archive_password})
    assert preview.status_code==200,preview.text
    assert preview.json()['private_attachment_count']==1 and preview.json()['requires_destination_folder_passphrase']
    assert api.post(P+'/import/encrypted',json={'envelope':envelope,'password':archive_password,'confirm':True}).status_code==422
    for change in (
        lambda item:item.update(source_chat_id=str(uuid.uuid4())),
        lambda item:item.update(source_folder_id=str(uuid.uuid4())),
        lambda item:item.update(content=base64.b64encode(b'altered private bytes').decode()),
    ):
        tampered=json.loads(json.dumps(decoded));change(tampered['private_attachments'][0])
        bad=sp.encrypt_chat_archive(json.dumps(tampered,separators=(',',':')).encode(),archive_password)
        assert api.post(P+'/import/encrypted/preview',json={'envelope':bad,'password':archive_password}).status_code==422

    created_destination_ids=[]
    original_create=chat_workspace.chat_private.create_key_envelope
    original_seal=chat_workspace.chat_private.seal_attachment
    with monkeypatch.context() as patch:
        def capture_key(folder_id,**kwargs):
            result=original_create(folder_id,**kwargs);created_destination_ids.append(folder_id);return result
        def fail_sealing(*args,**kwargs):raise RuntimeError('synthetic private archive write interruption')
        patch.setattr(chat_workspace.chat_private,'create_key_envelope',capture_key)
        patch.setattr(chat_workspace.chat_private,'seal_attachment',fail_sealing)
        with pytest.raises(RuntimeError,match='synthetic private archive write interruption'):
            api.post(P+'/import/encrypted',json={'envelope':envelope,'password':archive_password,'folder_passphrase':destination_passphrase,'confirm':True})
    assert created_destination_ids and chat_workspace.chat_private.cached_unlocked_key(created_destination_ids[0]) is None
    with sp.db() as db:
        assert db.execute('SELECT COUNT(*) FROM private_attachments').fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM chat_folder_keys').fetchone()[0]==1

    restored=api.post(P+'/import/encrypted',json={'envelope':envelope,'password':archive_password,'folder_passphrase':destination_passphrase,'confirm':True})
    assert restored.status_code==201,restored.text
    assert restored.json()['private_attachments_imported']==1 and restored.json()['protected_folders_imported']==1

    # UUID references are case-insensitive. The v4 importer normalizes the
    # protected attachment reference, so it must normalize the chat-side map too.
    case_variant=json.loads(json.dumps(decoded))
    case_variant['chats'][0]['source_chat_id']=str(uuid.UUID(case_variant['chats'][0]['source_chat_id'])).upper()
    case_variant_envelope=sp.encrypt_chat_archive(json.dumps(case_variant,separators=(',',':')).encode(),archive_password)
    case_variant_import=api.post(P+'/import/encrypted',json={'envelope':case_variant_envelope,'password':archive_password,'folder_passphrase':destination_passphrase,'confirm':True})
    assert case_variant_import.status_code==201,case_variant_import.text
    assert case_variant_import.json()['private_attachments_imported']==1
    restored_chat=api.get(P+'/chats/'+restored.json()['chats'][0]['id']).json()
    assert restored_chat['id']!=chat['id'] and restored_chat['meta']['folder']!=root['id']
    destination_folder=restored_chat['meta']['folder']
    status=api.get(P+f'/folders/{destination_folder}/key-protection').json()
    assert status['key_protection_configured'] and 'passphrase' in status['methods']
    if os.name=='nt':assert 'dpapi' in status['methods']
    files=api.get('/api/setup/chat-private/chats/'+restored_chat['id']+'/files')
    assert files.status_code==200 and files.json()['files'][0]['filename']=='private-archive.txt'
    restored_file=files.json()['files'][0]
    row_id=restored_file['id']
    with sp.db() as db:row=db.execute('SELECT folder_id,storage_name,metadata FROM private_attachments WHERE id=?',(row_id,)).fetchone()
    stored=sp.attachment_path(row['storage_name']).read_bytes()
    assert row['folder_id']==destination_folder and content not in stored and b'private-archive.txt' not in row['metadata'].encode()
    assert api.get('/api/setup/chat-private/files/'+row_id+'/download').content==content
    assert api.post(P+f'/folders/{destination_folder}/lock').status_code==200
    unlocked=api.post(P+f'/folders/{destination_folder}/unlock',json={'method':'passphrase','passphrase':destination_passphrase})
    assert unlocked.status_code==200,unlocked.text
    assert api.get('/api/setup/chat-private/chats/'+restored_chat['id']+'/files').status_code==200

def test_private_archive_export_rejects_tampered_filename_metadata(api):
    root=folder(api,'Synthetic private export metadata folder')
    phrase='synthetic private export metadata folder passphrase'
    assert api.put(P+f"/folders/{root['id']}/key-protection",json={'method':'passphrase','passphrase':phrase}).status_code==200
    chat=create(api,'Synthetic private export metadata chat',{'folder':root['id']})
    uploaded=api.post('/api/setup/chat-private/chats/'+chat['id']+'/files',files={'file':('safe-private.txt',b'synthetic private export attachment','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment_id=uploaded.json()['id']
    key=chat_workspace.chat_private.cached_unlocked_key(root['id'])
    with sp.db() as db:
        row=db.execute('SELECT folder_id,metadata FROM private_attachments WHERE id=?',(attachment_id,)).fetchone()
        metadata=json.loads(chat_workspace.chat_private.unseal(row['folder_id'],f'attachment-meta:{attachment_id}',row['metadata'],key))
        metadata['filename']='../outside.txt'
        sealed=chat_workspace.chat_private.seal(row['folder_id'],f'attachment-meta:{attachment_id}',json.dumps(metadata).encode(),key)
        db.execute('UPDATE private_attachments SET metadata=? WHERE id=?',(sealed,attachment_id))

    exported=api.post(P+'/export/encrypted',json={'chat_ids':[chat['id']],'password':'synthetic private export archive password'})
    assert exported.status_code==409 and 'failed validation' in exported.json()['detail']

def test_scoped_export_selects_project_and_task_conversations(api):
    project=link(api,'project','Export project');task=link(api,'task','Export task')
    create(api,'Project-linked',{'project':project});create(api,'Task-linked',{'task':task});create(api,'Unlinked')
    for scope,ident,title in [('project',project,'Project-linked'),('task',task,'Task-linked')]:
        response=api.post(P+'/export/scope',json={'scope':scope,'scope_id':ident,'format':'json'})
        assert response.status_code==200,response.text
        assert [item['title'] for item in response.json()['chats']]==[title]
def organize(api,c,**changes):
    return api.put(P+'/chats/'+c['id']+'/organize',json={'title':c['title'],'tags':c['tags'],'revision':c['revision'],'meta':{**c['meta'],**changes}})
def link(api,kind,title):
    r=api.post('/api/setup/records',json={'module':'workspace','kind':kind,'title':title,'content':title})
    assert r.status_code==201,r.text
    return r.json()['id']

def test_legacy_record_same_identity(api):
    r=api.post('/api/setup/records',json={'module':'memory','kind':'conversation','title':'Legacy','content':json.dumps([{'role':'user','content':'Old discussion'}])}).json()
    c=api.get(P+'/library').json()['chats'][0];assert c['id']==r['id']
    assert api.get(P+'/chats/'+r['id']).json()['messages'][0]['content']=='Old discussion'
    assert len(api.get('/api/setup/records?module=memory&kind=conversation').json()['records'])==1

def test_legacy_migration_interruption_rolls_back_and_retries(api,monkeypatch):
    from backend import chat_workspace
    ident=str(uuid.uuid4());messages=[{'role':'user','content':'Legacy prompt'},{'role':'assistant','content':'Legacy reply'}]
    record=sp.Record(module='memory',kind='conversation',title='Interrupted migration',content=json.dumps(messages))
    with sp.db() as c:c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(ident,'memory',record.model_dump_json(),sp.now(),sp.now()))
    original=chat_workspace.migrate_legacy_records
    def interrupted(c,identifiers=None):
        c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created) VALUES (?,?,?,?,?,?)',(ident,str(uuid.uuid4()),0,'user','partial write',sp.now()))
        raise RuntimeError('simulated migration interruption')
    monkeypatch.setattr(chat_workspace,'migrate_legacy_records',interrupted)
    with pytest.raises(RuntimeError,match='simulated migration interruption'):api.get(P+f'/chats/{ident}')
    with sp.db() as c:
        assert c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_messages'").fetchone()
        assert c.execute('SELECT COUNT(*) FROM chat_messages').fetchone()[0]==0
        assert not c.execute('SELECT 1 FROM chat_schema WHERE id=1').fetchone()
        assert json.loads(sp.get_record(c,ident)['content'])==messages
    monkeypatch.setattr(chat_workspace,'migrate_legacy_records',original)
    recovered=api.get(P+f'/chats/{ident}');assert recovered.status_code==200
    assert [m['content'] for m in recovered.json()['messages']]==['Legacy prompt','Legacy reply']
    with sp.db() as c:assert c.execute('SELECT version FROM chat_schema WHERE id=1').fetchone()[0]==7

def test_operational_v1_backup_restore_then_migration_retry_in_disposable_database(api,tmp_path,monkeypatch):
    ident=str(uuid.uuid4());messages=[{'role':'user','content':'pre-migration prompt'},{'role':'assistant','content':'pre-migration reply'}]
    record=sp.Record(module='memory',kind='conversation',title='Pre-migration rollback drill',content=json.dumps(messages))
    now=sp.now();payload={'version':1,'records':[{'id':ident,**record.model_dump(),'created':now,'updated':now}],'preferences':sp.Preferences().model_dump()}
    password='isolated-recovery-drill';envelope=sp.encrypt(json.dumps(payload,ensure_ascii=False).encode(),password)
    monkeypatch.setattr(sp,'ROOT',tmp_path/'recovered-disposable-db')
    from backend import chat_workspace as cw
    original=cw.migrate_legacy_records
    def interrupted(c,identifiers=None):
        c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created) VALUES (?,?,?,?,?,?)',(ident,str(uuid.uuid4()),0,'user','partial',sp.now()))
        raise RuntimeError('operational interruption')
    monkeypatch.setattr(cw,'migrate_legacy_records',interrupted)
    with pytest.raises(RuntimeError,match='operational interruption'):
        api.post('/api/setup/backup/restore',json={'password':password,'envelope':envelope,'confirm':True})
    with sp.db() as c:
        assert c.execute('SELECT COUNT(*) FROM records WHERE id=?',(ident,)).fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='chat_messages'").fetchone()[0]==0
    monkeypatch.setattr(cw,'migrate_legacy_records',original)
    restored=api.post('/api/setup/backup/restore',json={'password':password,'envelope':envelope,'confirm':True})
    assert restored.status_code==200 and restored.json()['restored']==1
    migrated=api.get(P+'/chats/'+ident)
    assert migrated.status_code==200 and migrated.json()['id']==ident
    assert [m['content'] for m in migrated.json()['messages']]==['pre-migration prompt','pre-migration reply']

def test_process_crash_during_legacy_migration_rolls_back_and_retries(tmp_path,monkeypatch):
    """Exercise SQLite recovery after abrupt process exit, without touching owner data."""
    root=tmp_path/'abrupt-migration-db';monkeypatch.setattr(sp,'ROOT',root)
    ident=str(uuid.uuid4());messages=[{'role':'user','content':'crash drill prompt'},{'role':'assistant','content':'crash drill reply'}]
    record=sp.Record(module='memory',kind='conversation',title='Abrupt migration drill',content=json.dumps(messages))
    with sp.db() as c:c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(ident,'memory',record.model_dump_json(),sp.now(),sp.now()))
    crash_script='''
import os, uuid
from backend import chat_workspace as cw, setup_platform as sp
def crash_after_partial_write(c, identifiers=None):
    c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created) VALUES (?,?,?,?,?,?)',
        (os.environ['VAIKUNTH_CRASH_DRILL_ID'],str(uuid.uuid4()),0,'user','uncommitted partial migration',sp.now()))
    os._exit(73)
cw.migrate_legacy_records=crash_after_partial_write
with sp.db() as c:
    cw.ensure_tables(c)
'''
    env=os.environ.copy();env['VAIKUNTH_SETUP_DIR']=str(root);env['VAIKUNTH_CRASH_DRILL_ID']=ident
    crashed=subprocess.run([sys.executable,'-c',crash_script],cwd=str(Path(__file__).resolve().parents[2]),env=env,check=False,timeout=30)
    assert crashed.returncode==73
    with sp.db() as c:
        assert json.loads(sp.get_record(c,ident)['content'])==messages
        assert c.execute('SELECT COUNT(*) FROM chat_messages').fetchone()[0]==0
    with chat_workspace.store() as c:
        recovered=chat_workspace.conversation(c,ident)
        assert recovered['id']==ident
        assert [m['content'] for m in recovered['messages']]==['crash drill prompt','crash drill reply']
        assert c.execute('SELECT version FROM chat_schema WHERE id=1').fetchone()[0]==7

def test_sqlite_pre_migration_backup_operational_restore_and_retry(tmp_path,monkeypatch):
    """Exercise file-level recovery from a verified legacy snapshot in isolation."""
    root=tmp_path/'operational-migration-recovery';monkeypatch.setattr(sp,'ROOT',root)
    ident=str(uuid.uuid4());messages=[{'role':'user','content':'synthetic recovery prompt'},{'role':'assistant','content':'synthetic recovery reply'}]
    record=sp.Record(module='memory',kind='conversation',title='Operational recovery fixture',content=json.dumps(messages))
    with sp.db() as c:
        c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(ident,'memory',record.model_dump_json(),sp.now(),sp.now()))
    live_db=root/'platform.sqlite3';backup=root/'pre-migration.sqlite3'
    # SQLite's backup API produces a consistent snapshot even if the source uses WAL.
    with sqlite3.connect(live_db) as source,sqlite3.connect(backup) as target:
        source.backup(target)
    with sqlite3.connect(backup) as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert c.execute('SELECT id FROM records WHERE id=?',(ident,)).fetchone()[0]==ident

    original=chat_workspace.migrate_legacy_records
    def interrupted(c,identifiers=None):
        c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created) VALUES (?,?,?,?,?,?)',
            (ident,str(uuid.uuid4()),0,'user','uncommitted migration fragment',sp.now()))
        raise RuntimeError('operational migration failure')
    monkeypatch.setattr(chat_workspace,'migrate_legacy_records',interrupted)
    with pytest.raises(RuntimeError,match='operational migration failure'):
        with chat_workspace.store():pass
    # Restore the verified pre-migration snapshot as an operator would after failure.
    with sqlite3.connect(backup) as source,sqlite3.connect(live_db) as target:
        source.backup(target)
    with sqlite3.connect(live_db) as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert c.execute('SELECT id FROM records WHERE id=?',(ident,)).fetchone()[0]==ident
        assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='chat_messages'").fetchone()[0]==0

    monkeypatch.setattr(chat_workspace,'migrate_legacy_records',original)
    with chat_workspace.store() as c:
        migrated=c.execute('SELECT chat_id,message_id,ordinal,role,content FROM chat_messages WHERE chat_id=? ORDER BY ordinal',(ident,)).fetchall()
        assert c.execute('SELECT id FROM records WHERE id=?',(ident,)).fetchone()[0]==ident
        assert c.execute('SELECT version FROM chat_schema WHERE id=1').fetchone()[0]==7
        assert [(r['ordinal'],r['role'],r['content']) for r in migrated]==[(0,'user',messages[0]['content']),(1,'assistant',messages[1]['content'])]
        assert all(r['chat_id']==ident and r['message_id'] for r in migrated)
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]

def test_normalized_thousand_message_history_pages_and_survives_restart(api,tmp_path,monkeypatch):
    payload={'title':'Long archive','messages':[{'role':'user' if i%2==0 else 'assistant','content':f'message {i} '+('x'*80)} for i in range(1000)]}
    r=api.post(P+'/chats',json=payload);assert r.status_code==201,r.text
    chat=r.json();ident=chat['id'];assert len(chat['messages'])==1000
    header=api.get(P+f'/chats/{ident}',params={'include_messages':'false'}).json()
    assert header['message_count']==1000 and header['messages']==[]
    first_ids=[m['id'] for m in chat['messages'][:3]]
    assert len(set(first_ids))==3 and all(chat['messages'][i]['created'] for i in range(3))
    page=api.get(P+f'/chats/{ident}/messages',params={'offset':450,'limit':100}).json()
    assert page['total']==1000 and page['has_more'] and [m['content'] for m in page['messages']]==[f'message {i} '+('x'*80) for i in range(450,550)]
    assert api.get(P+f'/chats/{ident}/messages',params={'limit':201}).status_code==422
    changed=list(chat['messages']);changed[10]={**changed[10],'content':'edited message 10'};changed.append({'role':'user','content':'message 1000'})
    updated=api.put(P+f'/chats/{ident}',json={**payload,'messages':changed,'revision':chat['revision'],'meta':chat['meta']})
    assert updated.status_code==200,updated.text
    assert [m['id'] for m in updated.json()['messages'][:3]]==first_ids
    assert updated.json()['messages'][10]['id']==chat['messages'][10]['id']
    branch=api.post(P+f'/chats/{ident}/fork',json={'title':'Long branch','through':1001})
    assert branch.status_code==201 and len(branch.json()['messages'])==1001
    bounded_branch=api.post(P+f'/chats/{ident}/fork',params={'include_messages':'false'},json={'title':'Bounded long branch','through':1001})
    assert bounded_branch.status_code==201 and bounded_branch.json()['message_count']==1001 and bounded_branch.json()['messages']==[]
    monkeypatch.setattr(sp,'ROOT',tmp_path/'data')
    restarted=TestClient(main.app)
    recovered=restarted.get(P+f'/chats/{ident}/messages',params={'offset':1000,'limit':10})
    assert recovered.status_code==200 and recovered.json()['total']==1001
    assert recovered.json()['messages'][0]['content']=='message 1000'
    with sp.db() as c:
        row=sp.get_record(c,ident)
        assert row['content']=='[]'
        assert c.execute('SELECT COUNT(*) FROM chat_messages WHERE chat_id=?',(ident,)).fetchone()[0]==1001
    version_id=api.get(P+f'/chats/{ident}/versions').json()['versions'][0]['id']
    current=api.get(P+f'/chats/{ident}',params={'include_messages':'false'}).json()
    restored=api.post(P+f'/chats/{ident}/versions/{version_id}/restore',params={'include_messages':'false'},json={'revision':current['revision']})
    assert restored.status_code==200 and restored.json()['message_count']==1000 and restored.json()['messages']==[]

def test_protected_folder_requires_unlock_after_real_process_restart(tmp_path):
    state=tmp_path/'separate-process-private-state'
    env=os.environ.copy();env['VAIKUNTH_SETUP_DIR']=str(state)
    root=Path(__file__).resolve().parents[2]
    create_script='''
import json
from fastapi.testclient import TestClient
from backend import main
p='/api/chat-workspace'
with TestClient(main.app) as c:
 f=c.post(p+'/folders',json={'name':'Synthetic process restart folder'}).json()
 protected=c.put(p+f"/folders/{f['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic process restart phrase'})
 assert protected.status_code==200,protected.text
 chat=c.post(p+'/chats',json={'title':'Synthetic restart protected chat','messages':[{'role':'user','content':'SYNTHETIC_PRIVATE_RESTART_MARKER'}],'meta':{'folder':f['id']}})
 assert chat.status_code==201,chat.text
 print(json.dumps({'folder':f['id'],'chat':chat.json()['id']}))
'''
    created=subprocess.run([sys.executable,'-c',create_script],cwd=root,env=env,capture_output=True,text=True,timeout=40)
    assert created.returncode==0,created.stderr
    ids=json.loads(created.stdout.strip().splitlines()[-1])
    verify_script='''
import json,sys
from fastapi.testclient import TestClient
from backend import main
p='/api/chat-workspace';folder_id,chat_id=sys.argv[1:]
with TestClient(main.app) as c:
 status=c.get(p+f'/folders/{folder_id}/key-protection')
 locked=c.get(p+f'/chats/{chat_id}')
 unlocked=c.post(p+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':'synthetic process restart phrase'})
 chat=c.get(p+f'/chats/{chat_id}')
 print(json.dumps({'unlocked_before':status.json()['unlocked'],'locked_status':locked.status_code,'unlock_status':unlocked.status_code,'content':chat.json()['messages'][0]['content']}))
'''
    restarted=subprocess.run([sys.executable,'-c',verify_script,ids['folder'],ids['chat']],cwd=root,env=env,capture_output=True,text=True,timeout=40)
    assert restarted.returncode==0,restarted.stderr
    result=json.loads(restarted.stdout.strip().splitlines()[-1])
    assert result=={'unlocked_before':False,'locked_status':423,'unlock_status':200,'content':'SYNTHETIC_PRIVATE_RESTART_MARKER'}
    with sqlite3.connect(state/'platform.sqlite3') as c:
        raw=c.execute('SELECT content FROM chat_messages WHERE chat_id=?',(ids['chat'],)).fetchone()[0]
        assert 'SYNTHETIC_PRIVATE_RESTART_MARKER' not in raw
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()

def test_chat_create_retry_is_idempotent(api):
    key='request-retry-123';payload={'title':'Retry-safe','messages':[{'role':'user','content':'once'}],'idempotency_key':key}
    first=api.post(P+'/chats',json=payload);retry=api.post(P+'/chats',json=payload)
    assert first.status_code==201 and retry.status_code==201 and first.json()['id']==retry.json()['id']
    changed={**payload,'messages':[{'role':'user','content':'once, then continued'}]}
    continued=api.post(P+'/chats',json=changed)
    assert continued.status_code==201 and continued.json()['id']==first.json()['id']
    assert continued.json()['messages'][0]['content']=='once, then continued'
    assert len(api.get(P+'/library').json()['chats'])==1

def test_append_save_only_writes_new_message_rows(api):
    chat=create(api,'Append only')
    with sp.db() as c:
        c.execute('CREATE TABLE chat_write_events(kind TEXT NOT NULL)')
        for action in ('INSERT','UPDATE','DELETE'):
            c.execute(f'CREATE TRIGGER observe_chat_{action.lower()} AFTER {action} ON chat_messages BEGIN INSERT INTO chat_write_events VALUES (\'{action}\'); END')
    payload={'title':chat['title'],'tags':chat['tags'],'meta':chat['meta'],'revision':chat['revision'],'messages':chat['messages']+[{'role':'user','content':'append this'}]}
    response=api.put(P+'/chats/'+chat['id'],json=payload);assert response.status_code==200,response.text
    with sp.db() as c:
        events=[r[0] for r in c.execute('SELECT kind FROM chat_write_events')]
    assert events==['INSERT']

def test_legacy_conversation_migrates_once_without_changing_conversation_id(api):
    raw=api.post('/api/setup/records',json={'module':'memory','kind':'conversation','title':'Old','content':json.dumps([{'role':'user','content':f'old {i}'} for i in range(40)])}).json()
    one=api.get(P+'/chats/'+raw['id']).json();two=api.get(P+'/chats/'+raw['id']).json()
    assert one['id']==raw['id'] and len(one['messages'])==40
    assert [m['id'] for m in one['messages']]==[m['id'] for m in two['messages']]
    assert api.get(P+'/chats/'+raw['id']+'/messages',params={'offset':39}).json()['messages'][0]['content']=='old 39'

def test_encrypted_v2_backup_with_legacy_chat_json_restores(api,tmp_path,monkeypatch):
    ident=str(uuid.uuid4());body=[{'role':'user','content':'from v2 backup'},{'role':'assistant','content':'restored'}]
    record=sp.Record(module='memory',kind='conversation',title='Legacy backup',content=json.dumps(body))
    with sp.db() as c:
        c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(ident,'memory',record.model_dump_json(),sp.now(),sp.now()))
    exported=api.post('/api/setup/backup/export',json={'password':'v3-backup-password'})
    assert exported.status_code==200
    v3=sp.decrypt(exported.json()['envelope'],'v3-backup-password')
    assert v3['version']==3 and v3['chat_workspace']['messages'][ident][0]['content']=='from v2 backup'
    assert next(x for x in v3['records'] if x['id']==ident)['content']=='[]'
    data={'version':2,'records':[{'id':ident,**record.model_dump()}],'preferences':sp.Preferences().model_dump(),'chat_workspace':{'folders':{},'meta':{},'versions':{},'collections':{}}}
    envelope=sp.encrypt(json.dumps(data).encode(),'v2-backup-password')
    monkeypatch.setattr(sp,'ROOT',tmp_path/'v2-restore')
    restored=TestClient(main.app)
    result=restored.post('/api/setup/backup/restore',json={'password':'v2-backup-password','envelope':envelope,'confirm':True})
    assert result.status_code==200,result.text
    chat=restored.get(P+'/chats/'+ident);assert chat.status_code==200
    assert [m['content'] for m in chat.json()['messages']]==['from v2 backup','restored']
    assert chat.json()['id']==ident

def test_nested_folders_and_cycles(api):
    a=folder(api,'Parent');b=folder(api,'Child',a['id']);c=create(api,meta={'folder':b['id']})
    assert api.get(P+'/library',params={'folder_id':b['id']}).json()['chats'][0]['id']==c['id']
    assert api.put(P+'/folders/'+a['id'],json={'name':'Parent','parent':b['id']}).status_code==409
    assert api.delete(P+'/folders/'+a['id']).status_code==409
    assert api.delete(P+'/folders/'+b['id']).status_code==409
    assert organize(api,c,folder='').status_code==200
    assert api.delete(P+'/folders/'+b['id']).status_code==200

def test_library_stale_folder_filter_returns_empty_and_lists_current_folders(api):
    existing=folder(api,'Current folder')
    result=api.get(P+'/library',params={'folder_id':'deleted-folder-id'})
    assert result.status_code==200
    assert result.json()['chats']==[]
    assert existing['id'] in {item['id'] for item in result.json()['folders']}

def test_folder_model_defaults_roundtrip_and_legacy_payload(api):
    created=api.post(P+'/folders',json={'name':'Local models','parent':'','preferred_model':'qwen2.5vl:3b'})
    assert created.status_code==201 and created.json()['preferred_model']=='qwen2.5vl:3b'
    ident=created.json()['id']
    updated=api.put(P+'/folders/'+ident,json={key:value for key,value in created.json().items() if key!='id'})
    assert updated.status_code==200 and updated.json()['preferred_model']=='qwen2.5vl:3b'
    legacy=api.post(P+'/folders',json={'name':'Legacy folder','parent':''})
    assert legacy.status_code==201 and legacy.json()['preferred_model']==''

def test_save_update_revision_and_search(api):
    c=create(api);payload={'title':'New name','messages':[{'role':'user','content':'unique search text'}],'revision':c['revision'],'meta':c['meta']}
    r=api.put(P+'/chats/'+c['id'],json=payload);assert r.status_code==200,r.text
    assert api.put(P+'/chats/'+c['id'],json=payload).status_code==409
    assert api.get(P+'/library',params={'query':'unique search'}).json()['chats'][0]['id']==c['id']
    assert len(api.get(P+'/library').json()['chats'])==1

def test_fts_search_message_metadata_filters_edit_and_pagination(api):
    folder_id=folder(api,'Research')['id']
    first=api.post(P+'/chats',json={'title':'Chromatic archive','tags':'design, palette','messages':[{'role':'user','content':'violet quartz meadow'},{'role':'assistant','content':'A careful chromatic analysis.'}],'meta':{'folder':folder_id,'mode':'research'}})
    assert first.status_code==201,first.text
    chat=first.json();
    second=api.post(P+'/chats',json={'title':'Unrelated notes','messages':[{'role':'user','content':'violet quartz elsewhere'}],'meta':{'folder':folder_id}})
    assert second.status_code==201
    results=api.get(P+'/search',params={'query':'violet quartz','folder_id':folder_id,'limit':1})
    assert results.status_code==200,results.text
    page=results.json();assert page['total']==2 and page['results'][0]['chat_id'] in {chat['id'],second.json()['id']}
    next_page=api.get(P+'/search',params={'query':'violet quartz','folder_id':folder_id,'offset':1,'limit':1}).json()
    assert next_page['total']==2 and next_page['results'][0]['chat_id']!=page['results'][0]['chat_id']
    message_hit=next((item for item in page['results']+next_page['results'] if item['chat_id']==chat['id']),None)
    assert message_hit and message_hit['message_id']==chat['messages'][0]['id'] and '[violet]' in message_hit['excerpt']
    title=api.get(P+'/search',params={'query':'chromatic archive'}).json()
    assert title['total']==1 and title['results'][0]['kind']=='conversation' and title['results'][0]['chat_id']==chat['id']
    stale=api.get(P+'/search',params={'query':'quartz','folder_id':str(uuid.uuid4())}).json()
    assert stale['total']==0
    edited=api.patch(P+f"/chats/{chat['id']}/messages/{chat['messages'][0]['id']}",json={'revision':chat['revision'],'content':'indigo basalt ridge','idempotency_key':str(uuid.uuid4())})
    assert edited.status_code==200,edited.text
    assert api.get(P+'/search',params={'query':'quartz','folder_id':folder_id}).json()['total']==1
    assert api.get(P+'/search',params={'query':'basalt','folder_id':folder_id}).json()['total']==1
    renamed=api.put(P+f"/chats/{chat['id']}/organize",json={'title':'Updated chromatic record','tags':'design, palette','revision':edited.json()['revision'],'meta':edited.json()['meta']})
    assert renamed.status_code==200
    assert api.get(P+'/search',params={'query':'updated chromatic'}).json()['total']==1
    deleted=organize(api,renamed.json(),deleted=True)
    assert deleted.status_code==200
    assert api.delete(P+f"/chats/{chat['id']}",params={'confirm':True}).status_code==200
    assert api.get(P+'/search',params={'query':'updated chromatic'}).json()['total']==0

def test_fts_search_reuses_conversation_metadata_for_message_hits(api,monkeypatch):
    saved=api.post(P+'/chats',json={'title':'Repeated hit fixture','messages':[{'role':'user','content':'needle occurrence one'},{'role':'assistant','content':'needle occurrence two'},{'role':'user','content':'needle occurrence three'}]})
    assert saved.status_code==201,saved.text
    original=chat_workspace.Meta.model_validate_json
    parsed=[]
    def tracked(payload,*args,**kwargs):
        parsed.append(payload)
        return original(payload,*args,**kwargs)
    monkeypatch.setattr(chat_workspace.Meta,'model_validate_json',tracked)
    result=api.get(P+'/search',params={'query':'needle','limit':10})
    assert result.status_code==200,result.text
    page=result.json()
    assert page['total']==3 and len(page['results'])==3
    assert {item['chat_id'] for item in page['results']}=={saved.json()['id']}
    assert len(parsed)==1

def test_unfiltered_fts_search_counts_message_hits_without_duplicate_chat_title(api):
    saved=api.post(P+'/chats',json={'title':'Needle conversation title','messages':[{'role':'user','content':'needle first message'},{'role':'assistant','content':'needle second message'}]})
    assert saved.status_code==201,saved.text
    result=api.get(P+'/search',params={'query':'needle','limit':1})
    assert result.status_code==200,result.text
    page=result.json()
    assert page['total']==2 and len(page['results'])==1
    assert page['results'][0]['kind']=='message' and page['results'][0]['chat_id']==saved.json()['id']

def test_unfiltered_fts_bounded_prefetch_matches_final_conversation_update_order(api):
    text='tie rank pagination marker 481516'
    older_chat=api.post(P+'/chats',json={'title':'Older conversation','messages':[{'role':'user','content':text}]})
    newer_chat=api.post(P+'/chats',json={'title':'Newer conversation','messages':[{'role':'user','content':text}]})
    assert older_chat.status_code==newer_chat.status_code==201
    # The first chat's message remains older, but its conversation is updated
    # after the second chat. Equal-rank final ordering therefore prefers it.
    reordered=api.put(P+f"/chats/{older_chat.json()['id']}/organize",json={
        'title':'Recently updated conversation','tags':'','revision':older_chat.json()['revision'],
        'meta':older_chat.json()['meta'],
    })
    assert reordered.status_code==200,reordered.text
    result=api.get(P+'/search',params={'query':'481516','limit':1}).json()
    assert result['total']==2 and len(result['results'])==1
    assert result['results'][0]['chat_id']==older_chat.json()['id']

def test_indexed_search_filter_matrix(api):
    target_folder=folder(api,'Search filter folder')['id']
    project=link(api,'project','Search filter project')
    task=link(api,'task','Search filter task')
    marker='filtermatrixneedle86420'
    target_id='filter-matrix-message-target'
    target=api.post(P+'/chats',json={
        'title':'Filter matrix target','tags':'alpha, reviewed',
        'messages':[{'id':target_id,'role':'user','content':marker,
                     'created':'2025-03-11T12:00:00+00:00',
                     'provider':'local','model':'llama3.2:latest'}],
        'meta':{'folder':target_folder,'project':project,'task':task,
                'mode':'research','pinned':True,'favorite':True,
                'bookmark_ids':[target_id],'preferred_model':'llama3.2:latest'},
    })
    assert target.status_code==201,target.text
    target=target.json()
    other=api.post(P+'/chats',json={
        'title':'Filter matrix control','tags':'beta',
        'messages':[{'id':'filter-matrix-message-control','role':'user','content':marker,
                     'created':'2026-08-15T12:00:00+00:00',
                     'provider':'openai','model':'qwen2.5:3b'}],
        'meta':{'mode':'general','preferred_model':'qwen2.5:3b'},
    })
    assert other.status_code==201,other.text
    other=other.json()

    def ids(**filters):
        result=api.get(P+'/search',params={'query':marker,**filters})
        assert result.status_code==200,result.text
        return {item['chat_id'] for item in result.json()['results']}

    assert ids()=={target['id'],other['id']}
    for key,value in [('folder_id',target_folder),('project_id',project),('task_id',task),
                      ('tag','reviewed'),('mode','research'),
                      ('model','llama3.2:latest'),('provider','local'),
                      ('view','pinned'),('view','favorites'),('view','bookmarked')]:
        assert ids(**{key:value})=={target['id']},(key,value)
    assert ids(date_from='2025-03-11',date_to='2025-03-11')=={target['id']}
    assert ids(date_from='2025-03-12')=={other['id']}
    assert ids(date_to='2025-03-10')==set()
    archived=organize(api,other,archived=True)
    assert archived.status_code==200,archived.text
    assert ids()=={target['id']}
    assert ids(view='archived')=={other['id']}

def test_message_model_filter_does_not_attribute_unstamped_messages_to_preference(api):
    marker='messageprovenancefilter92173'
    saved=api.post(P+'/chats',json={
        'title':'Message provenance filter fixture',
        'messages':[
            {'id':'unattributed-model-hit','role':'user','content':marker},
            {'id':'qwen-model-hit','role':'assistant','content':marker,'model':'qwen2.5:3b','provider':'local'},
        ],
        'meta':{'preferred_model':'llama3.2:latest'},
    })
    assert saved.status_code==201,saved.text
    chat_id=saved.json()['id']
    def ids(model):
        result=api.get(P+'/search',params={'query':marker,'model':model})
        assert result.status_code==200,result.text
        return {item['message_id'] for item in result.json()['results'] if item['kind']=='message'}

    assert ids('qwen2.5:3b')=={'qwen-model-hit'}
    assert ids('llama3.2:latest')==set()

def test_bookmarked_search_only_returns_matching_bookmarked_messages(api):
    marker='bookmarksearchspecificmessage48106'
    created=api.post(P+'/chats',json={
        'title':'Bookmark search message filter',
        'messages':[{'role':'user','content':marker+' first'},
                    {'role':'assistant','content':marker+' selected'},
                    {'role':'user','content':marker+' third'}],
        'meta':{'bookmarks':[1]},
    })
    assert created.status_code==201,created.text
    chat=created.json();bookmark_id=chat['meta']['bookmark_ids'][0]
    result=api.get(P+'/search',params={'query':marker,'view':'bookmarked'})
    assert result.status_code==200,result.text
    hits=[item for item in result.json()['results'] if item['kind']=='message']
    assert len(hits)==1
    assert hits[0]['chat_id']==chat['id'] and hits[0]['message_id']==bookmark_id and hits[0]['ordinal']==1

def test_search_rejects_invalid_or_reversed_date_filters(api):
    for params in (
        {'date_from':'2025-02-30'},
        {'date_to':'not-a-date'},
        {'date_from':'2025-W01-1'},
        {'date_from':'2025-03-12','date_to':'2025-03-11'},
    ):
        response=api.get(P+'/search',params={'query':'validsearchterm',**params})
        assert response.status_code==422,response.text

def test_date_filter_applies_conversation_updated_date_to_metadata_hits(api):
    created=api.post(P+'/chats',json={
        'title':'metadata dated marker title 735193',
        'messages':[{'role':'user','content':'Unrelated conversation body.'}],
    })
    assert created.status_code==201,created.text
    chat=created.json()
    updated_day=chat['updated'][:10]
    unfiltered=api.get(P+'/search',params={'query':'735193'}).json()
    filtered=api.get(P+'/search',params={
        'query':'735193','date_from':updated_day,'date_to':updated_day,
    })
    assert filtered.status_code==200,filtered.text
    results=filtered.json()['results']
    assert len(results)==1 and results[0]['kind']=='conversation'
    assert results[0]['chat_id']==chat['id']
    assert results[0]['updated']==chat['updated'] and results[0]['created']==chat['updated']
    assert unfiltered['results'][0]['chat_id']==chat['id']

def test_organize_metadata_uses_bounded_message_reads(api,monkeypatch):
    chat=create(api,'bounded metadata save')
    meta=chat['meta'];meta['bookmark_ids']=[chat['messages'][0]['id']]
    original=chat_workspace.conversation;calls=[]
    def bounded(conn,ident,include_messages=True):
        calls.append(include_messages)
        assert include_messages is False
        return original(conn,ident,include_messages=False)
    monkeypatch.setattr(chat_workspace,'conversation',bounded)
    response=api.put(P+f"/chats/{chat['id']}/organize?include_messages=false",json={'title':chat['title'],'tags':chat['tags'],'revision':chat['revision'],'meta':meta})
    assert response.status_code==200,response.text
    assert response.json()['messages']==[] and calls==[False,False]
    with sp.db() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE chat_id=?',(chat['id'],)).fetchone()[0]==2

def test_local_ai_analysis_is_bounded_reviewable_and_revision_checked(api,monkeypatch,tmp_path):
    from backend.ai_setup import Selection
    chat=create(api,'Analysis acceptance')
    explicit_preference=api.patch(P+f"/chats/{chat['id']}/messages/{chat['messages'][0]['id']}",json={'revision':chat['revision'],'content':'I prefer to keep chat messages in normalized SQLite storage.','idempotency_key':str(uuid.uuid4())})
    assert explicit_preference.status_code==200,explicit_preference.text
    chat=api.get(P+f"/chats/{chat['id']}").json()
    target_folder=folder(api,'Development')
    response_json={'title':'Reviewed title','summary':'The saved conversation discusses a local indexed search feature.','tags':['chat','search'],'folder_suggestion':'Development','decisions':['Use a local FTS index.'],'task_suggestions':['Measure 10k search latency.'],'memory_suggestions':['I prefer to keep chat messages in normalized SQLite storage.'],'knowledge_suggestions':['Keep this implementation note.'],'open_questions':['How should filters be ranked?'],'next_steps':['Run native search acceptance.']}
    calls=[]
    async def fake_ollama(method,path,**kwargs):
        calls.append((method,path,kwargs))
        if method=='GET':return {'models':[{'name':'local:3b'}]}
        request=kwargs['json'];assert request['model']=='local:3b' and request['format']==chat_workspace.ChatAnalysis.model_json_schema()
        assert 'memory is only an explicitly stated durable user preference' in request['messages'][0]['content']
        supplied=json.loads(request['messages'][-1]['content']);assert supplied['source_range']=={'first_ordinal':0,'last_ordinal':0}
        assert 'Development' in supplied['allowed_folder_suggestions']
        assert [m['content'] for m in supplied['messages']]==['I prefer to keep chat messages in normalized SQLite storage.']
        return {'message':{'content':json.dumps(response_json)}}
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    monkeypatch.setattr(main,'ollama_request',fake_ollama)
    route='/api/chat-workspace/chats/'+chat['id']+'/analyze'
    generated=api.post(route,json={'revision':chat['revision']});assert generated.status_code==200,generated.text
    suggestion=generated.json();assert suggestion['status']=='pending' and suggestion['model']=='local:3b'
    assert len(calls)==2 and api.get(P+'/chats/'+chat['id']+'/analysis').json()['suggestions'][0]['analysis']['decisions']==response_json['decisions']
    action_path='/api/chat-workspace/analysis/'+suggestion['id']+'/tasks/0'
    task=api.post(action_path,json={'revision':chat['revision']});assert task.status_code==201,task.text
    assert task.json()['created'] and task.json()['task']['module']=='workspace' and task.json()['task']['kind']=='task'
    duplicate=api.post(action_path,json={'revision':chat['revision']});assert duplicate.status_code==201 and not duplicate.json()['created'] and duplicate.json()['task']['id']==task.json()['task']['id']
    listed=api.get(P+'/chats/'+chat['id']+'/analysis').json()['suggestions'][0]
    assert listed['summary_applied'] is False
    assert listed['task_actions']==[{'index':0,'record_id':task.json()['task']['id'],'title':'Measure 10k search latency.'}]
    memory_path='/api/chat-workspace/analysis/'+suggestion['id']+'/records/memory/0'
    memory=api.post(memory_path,json={'revision':chat['revision']});assert memory.status_code==201,memory.text
    assert memory.json()['created'] and memory.json()['record']['module']=='memory' and memory.json()['record']['kind']=='fact'
    memory_retry=api.post(memory_path,json={'revision':chat['revision']});assert memory_retry.status_code==201 and not memory_retry.json()['created'] and memory_retry.json()['record']['id']==memory.json()['record']['id']
    knowledge_path='/api/chat-workspace/analysis/'+suggestion['id']+'/records/knowledge/0'
    stale_knowledge=api.post('/api/chat-workspace/analysis/'+suggestion['id']+'/records/knowledge/1',json={'revision':'stale-revision'});assert stale_knowledge.status_code==409
    knowledge=api.post(knowledge_path,json={'revision':chat['revision']});assert knowledge.status_code==201,knowledge.text
    assert knowledge.json()['created'] and knowledge.json()['record']['module']=='knowledge' and knowledge.json()['record']['kind']=='note'
    assert api.post(knowledge_path,json={'revision':'stale-revision'}).status_code==201
    listed=api.get(P+'/chats/'+chat['id']+'/analysis').json()['suggestions'][0]
    assert {(a['kind'],a['index'],a['record_id']) for a in listed['record_actions']}=={('memory',0,memory.json()['record']['id']),('knowledge',0,knowledge.json()['record']['id'])}
    decision=api.post('/api/chat-workspace/analysis/'+suggestion['id']+'/decision',json={'action':'accept','revision':chat['revision'],'apply_title':True,'apply_summary':True,'apply_tags':False,'apply_folder':True})
    assert decision.status_code==200,decision.text
    assert decision.json()['summary_applied'] is True and decision.json()['summary_version_id']
    summary_version=decision.json()['summary_version_id'];summary_history=api.get(P+f"/chats/{chat['id']}/summaries").json()['versions']
    assert len(summary_history)==1 and summary_history[0]['id']==summary_version and summary_history[0]['summary']==response_json['summary'] and summary_history[0]['outdated'] is False
    saved=api.get(P+'/chats/'+chat['id']).json();assert saved['title']=='Reviewed title' and saved['meta']['summary']==response_json['summary'] and saved['tags']==chat['tags'] and saved['meta']['folder']==target_folder['id']
    applied=api.get(P+'/chats/'+chat['id']+'/analysis').json()['suggestions'][0]
    assert applied['summary_applied'] is True and applied['summary_outdated'] is False
    changed=api.put(P+'/chats/'+chat['id'],json={'title':'Reviewed title updated','messages':saved['messages'],'revision':saved['revision'],'tags':saved['tags'],'meta':saved['meta']})
    assert changed.status_code==200,changed.text
    assert api.get(P+f"/chats/{chat['id']}/summaries").json()['versions'][0]['outdated'] is False
    after_title_edit=api.get(P+'/chats/'+chat['id']+'/analysis').json()['suggestions'][0]
    assert after_title_edit['summary_applied'] is True and after_title_edit['summary_outdated'] is False
    retry=api.post('/api/chat-workspace/analysis/'+suggestion['id']+'/decision',json={'action':'accept','revision':chat['revision']})
    assert retry.status_code==200 and retry.json()['status']=='accepted' and retry.json()['summary_applied'] is True
    password='analysis-backup-review';backup=api.post('/api/setup/backup/export',json={'password':password})
    assert backup.status_code==200,backup.text
    snapshot=sp.decrypt(backup.json()['envelope'],password)
    assert snapshot['chat_workspace']['ai_suggestions'][suggestion['id']]['payload']['summary']==response_json['summary']
    assert snapshot['chat_workspace']['ai_suggestions'][suggestion['id']]['summary_applied'] is True
    assert snapshot['chat_workspace']['summary_versions'][summary_version]['summary']==response_json['summary']
    assert snapshot['chat_workspace']['summary_versions'][summary_version]['source_message_ids']==[message['id'] for message in chat['messages']]
    assert len(snapshot['chat_workspace']['summary_versions'][summary_version]['source_fingerprint'])==64
    assert snapshot['chat_workspace']['ai_task_actions'][suggestion['id']+':0']['record_id']==task.json()['task']['id']
    assert snapshot['chat_workspace']['ai_record_actions'][suggestion['id']+':memory:0']['record_id']==memory.json()['record']['id']
    assert snapshot['chat_workspace']['ai_record_actions'][suggestion['id']+':knowledge:0']['record_id']==knowledge.json()['record']['id']
    monkeypatch.setattr(sp,'ROOT',tmp_path/'analysis-restore')
    restored=TestClient(main.app)
    payload={'password':password,'envelope':backup.json()['envelope'],'confirm':True}
    result=restored.post('/api/setup/backup/restore',json=payload);assert result.status_code==200,result.text
    suggestions=restored.get(P+'/chats/'+chat['id']+'/analysis').json()['suggestions']
    assert suggestions[0]['id']==suggestion['id'] and suggestions[0]['status']=='accepted' and suggestions[0]['summary_applied'] is True and suggestions[0]['summary_outdated'] is False
    assert {(a['kind'],a['index']) for a in suggestions[0]['record_actions']}=={('memory',0),('knowledge',0)}
    restored_history=restored.get(P+f"/chats/{chat['id']}/summaries").json()['versions']
    assert len(restored_history)==1 and restored_history[0]['id']==summary_version and restored_history[0]['outdated'] is False
    current=restored.get(P+f"/chats/{chat['id']}").json()
    rollback=restored.post(P+f"/chats/{chat['id']}/summaries/{summary_version}/restore",json={'revision':current['revision']})
    assert rollback.status_code==200 and rollback.json()['summary']==response_json['summary']
    assert restored.get(P+f"/chats/{chat['id']}").json()['meta']['summary']==response_json['summary']
    assert restored.get(P+f"/chats/{chat['id']}/summaries").json()['versions'][0]['outdated'] is False
    restored_chat=restored.get(P+f"/chats/{chat['id']}").json()
    edited_source=restored.patch(P+f"/chats/{chat['id']}/messages/{chat['messages'][0]['id']}",json={'revision':restored_chat['revision'],'content':'edited source invalidates this summary','idempotency_key':str(uuid.uuid4())})
    assert edited_source.status_code==200,edited_source.text
    assert restored.get(P+f"/chats/{chat['id']}/summaries").json()['versions'][0]['outdated'] is True
    assert restored.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions'][0]['summary_outdated'] is True
    assert suggestions[0]['task_actions'][0]['record_id']==task.json()['task']['id']
    restored_task=restored.get('/api/setup/records',params={'module':'workspace','kind':'task','record_id':task.json()['task']['id']})
    assert restored_task.status_code==200 and restored_task.json()['records'][0]['kind']=='task'

def test_private_ai_analysis_and_summary_history_are_sealed_and_backup_safe(api,monkeypatch,tmp_path):
    protected=folder(api,'Synthetic derived-data protection')
    phrase='synthetic derived-data passphrase'
    configured=api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
    assert configured.status_code==200,configured.text
    chat=create(api,'Synthetic protected analysis',meta={'folder':protected['id']})
    analysis=chat_workspace.ChatAnalysis.model_validate({'title':'Synthetic title marker','summary':'SYNTHETIC_SUMMARY_SECRET','tags':['synthetic'],'folder_suggestion':'','decisions':[],'task_suggestions':['SYNTHETIC_TASK_SECRET'],'memory_suggestions':[],'knowledge_suggestions':[],'open_questions':[],'next_steps':[]})
    suggestion=chat_workspace.save_ai_suggestion(chat['id'],chat['revision'],'local:test',0,1,analysis)
    with sp.db() as c:
        row=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(suggestion['id'],)).fetchone()
        assert row['payload'].startswith('private1.')
        assert 'SYNTHETIC_SUMMARY_SECRET' not in row['payload'] and 'SYNTHETIC_TASK_SECRET' not in row['payload']
    visible=api.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions'][0]
    assert visible['analysis']['summary']=='SYNTHETIC_SUMMARY_SECRET'
    decision=api.post('/api/chat-workspace/analysis/'+suggestion['id']+'/decision',json={'action':'accept','revision':chat['revision'],'apply_summary':True})
    assert decision.status_code==200,decision.text
    version_id=decision.json()['summary_version_id']
    history=api.get(P+f"/chats/{chat['id']}/summaries").json()['versions']
    assert len(history)==1 and history[0]['summary']=='SYNTHETIC_SUMMARY_SECRET'
    with sp.db() as c:
        row=c.execute('SELECT source_message_ids,summary,source_fingerprint FROM chat_summary_versions WHERE id=?',(version_id,)).fetchone()
        assert row['summary'].startswith('private1.') and row['source_message_ids']=='[]' and row['source_fingerprint']==''
        assert 'SYNTHETIC_SUMMARY_SECRET' not in row['summary']
        source_ids=[message['id'] for message in chat['messages']]
        fingerprint=chat_workspace.summary_source_fingerprint(c,chat['id'],source_ids)
        c.execute('UPDATE chat_ai_suggestions SET payload=? WHERE id=?',(analysis.model_dump_json(),suggestion['id']))
        c.execute('UPDATE chat_summary_versions SET source_message_ids=?,summary=?,source_fingerprint=? WHERE id=?',(json.dumps(source_ids),'SYNTHETIC_SUMMARY_SECRET',fingerprint,version_id))
        unlocked_meta=chat_workspace.Meta.model_validate(chat['meta']);unlocked_meta.folder=''
        chat_workspace.set_meta(c,chat['id'],unlocked_meta)
        plain_suggestion=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(suggestion['id'],)).fetchone()['payload']
        plain_summary=c.execute('SELECT source_message_ids,summary,source_fingerprint FROM chat_summary_versions WHERE id=?',(version_id,)).fetchone()
        assert not plain_suggestion.startswith('private1.') and 'SYNTHETIC_SUMMARY_SECRET' in plain_suggestion
        assert plain_summary['summary']=='SYNTHETIC_SUMMARY_SECRET' and plain_summary['source_message_ids']==json.dumps(source_ids)
        chat_workspace.set_meta(c,chat['id'],chat_workspace.Meta.model_validate(chat['meta']))
    assert api.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions'][0]['analysis']['summary']=='SYNTHETIC_SUMMARY_SECRET'
    assert api.get(P+f"/chats/{chat['id']}/summaries").json()['versions'][0]['summary']=='SYNTHETIC_SUMMARY_SECRET'
    with sp.db() as c:
        raw_suggestion=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(suggestion['id'],)).fetchone()['payload']
        raw_summary=c.execute('SELECT source_message_ids,summary,source_fingerprint FROM chat_summary_versions WHERE id=?',(version_id,)).fetchone()
        assert raw_suggestion.startswith('private1.') and 'SYNTHETIC_SUMMARY_SECRET' not in raw_suggestion
        assert raw_summary['summary'].startswith('private1.') and raw_summary['source_message_ids']=='[]' and raw_summary['source_fingerprint']==''
    locked=api.post(P+f"/folders/{protected['id']}/lock")
    assert locked.status_code==200,locked.text
    password='synthetic derived-data backup password'
    backup=api.post('/api/setup/backup/export',json={'password':password})
    assert backup.status_code==200,backup.text
    snapshot=sp.decrypt(backup.json()['envelope'],password)['chat_workspace']
    saved_suggestion=snapshot['ai_suggestions'][suggestion['id']]['payload']
    saved_summary=snapshot['summary_versions'][version_id]['summary']
    assert set(saved_suggestion)=={'private_envelope'} and saved_suggestion['private_envelope'].startswith('private1.')
    assert set(saved_summary)=={'private_envelope'} and saved_summary['private_envelope'].startswith('private1.')
    assert 'SYNTHETIC_SUMMARY_SECRET' not in json.dumps(snapshot)
    monkeypatch.setattr(sp,'ROOT',tmp_path/'derived-data-restore')
    restored=TestClient(main.app)
    result=restored.post('/api/setup/backup/restore',json={'password':password,'envelope':backup.json()['envelope'],'confirm':True})
    assert result.status_code==200,result.text
    unlocked=restored.post(P+f"/folders/{protected['id']}/unlock",json={'method':'passphrase','passphrase':phrase})
    assert unlocked.status_code==200,unlocked.text
    restored_suggestion=restored.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions'][0]
    restored_history=restored.get(P+f"/chats/{chat['id']}/summaries").json()['versions']
    assert restored_suggestion['analysis']['summary']=='SYNTHETIC_SUMMARY_SECRET'
    assert len(restored_history)==1 and restored_history[0]['summary']=='SYNTHETIC_SUMMARY_SECRET'


def test_unlocked_protected_chat_uses_local_ai_for_sealed_analysis_and_auto_title(api,monkeypatch):
    from backend.ai_setup import Selection
    protected=folder(api,'Synthetic local analysis folder')
    phrase='synthetic local analysis unlock phrase'
    configured=api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
    assert configured.status_code==200,configured.text
    chat=create(api,'Protected conversation title',meta={'folder':protected['id']})
    calls=[]
    output={'title':'Protected local summary title','summary':'SYNTHETIC_PROTECTED_SUMMARY_MARKER','tags':['private'],
        'folder_suggestion':'','decisions':[],'task_suggestions':[],'memory_suggestions':[],
        'knowledge_suggestions':[],'open_questions':[],'next_steps':[]}
    async def fake_ollama(method,path,**kwargs):
        calls.append((method,path,kwargs))
        if path=='/api/tags':return {'models':[{'name':'local:3b'}]}
        if len([call for call in calls if call[1]=='/api/chat'])==1:
            return {'message':{'content':json.dumps(output)}}
        return {'message':{'content':json.dumps({'title':'Protected local AI title'})}}
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    monkeypatch.setattr(main,'ollama_request',fake_ollama)

    analyzed=api.post(P+f"/chats/{chat['id']}/analyze",json={'revision':chat['revision'],'model':'local:3b'})
    assert analyzed.status_code==200,analyzed.text
    assert analyzed.json()['analysis']['summary']=='SYNTHETIC_PROTECTED_SUMMARY_MARKER'
    analysis_request=next(call[2]['json'] for call in calls if call[1]=='/api/chat')
    assert 'hello there' in analysis_request['messages'][1]['content']
    accepted=api.post('/api/chat-workspace/analysis/'+analyzed.json()['id']+'/decision',json={
        'action':'accept','revision':chat['revision'],'apply_summary':True})
    assert accepted.status_code==200,accepted.text
    current=api.get(P+f"/chats/{chat['id']}").json()
    titled=api.post(P+f"/chats/{chat['id']}/auto-title",json={
        'revision':current['revision'],'expected_title':current['title'],'model':'local:3b'})
    assert titled.status_code==200,titled.text
    assert titled.json()['title']=='Protected local AI title'
    title_request=[call[2]['json'] for call in calls if call[1]=='/api/chat'][-1]
    assert 'hello there' in title_request['messages'][1]['content']

    with sp.db() as c:
        suggestion=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(analyzed.json()['id'],)).fetchone()
        summary=c.execute('SELECT summary FROM chat_summary_versions WHERE chat_id=?',(chat['id'],)).fetchone()
        record=c.execute('SELECT payload FROM records WHERE id=?',(chat['id'],)).fetchone()
        assert suggestion['payload'].startswith('private1.')
        assert summary['summary'].startswith('private1.')
        stored_record=json.loads(record['payload'])
        assert stored_record['title']=='Private conversation'
        assert 'Protected local AI title' not in record['payload']
        assert 'SYNTHETIC_PROTECTED_SUMMARY_MARKER' not in suggestion['payload']+summary['summary']

    locked=api.post(P+f"/folders/{protected['id']}/lock")
    assert locked.status_code==200,locked.text
    blocked_analysis=api.post(P+f"/chats/{chat['id']}/analyze",json={'revision':titled.json()['revision'],'model':'local:3b'})
    blocked_title=api.post(P+f"/chats/{chat['id']}/auto-title",json={
        'revision':titled.json()['revision'],'expected_title':titled.json()['title'],'model':'local:3b'})
    assert blocked_analysis.status_code==423 and blocked_title.status_code==423
    assert len([call for call in calls if call[1]=='/api/chat'])==2


def test_local_ai_analysis_rejects_unknown_folders_and_deduplicates_suggestions(api,monkeypatch):
    from backend.ai_setup import Selection
    chat=create(api,'Suggestion sanitization')
    folder(api,'Development')
    output={'title':'Search notes','summary':'A saved local search discussion.','tags':['Search',' search ','SQLite'],
        'folder_suggestion':'Invented Folder','decisions':['Use FTS5','use fts5'],
        'task_suggestions':['Measure latency','Measure  latency'],'memory_suggestions':['durable user preference: use normalized SQLite storage'],
        'knowledge_suggestions':[],'open_questions':[],'next_steps':['Benchmark search','benchmark search']}
    async def fake_ollama(method,path,**kwargs):
        if method=='GET':return {'models':[{'name':'local:3b'}]}
        return {'message':{'content':json.dumps(output)}}
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    monkeypatch.setattr(main,'ollama_request',fake_ollama)
    response=api.post('/api/chat-workspace/chats/'+chat['id']+'/analyze',json={'revision':chat['revision']})
    assert response.status_code==200,response.text
    analysis=response.json()['analysis']
    assert analysis['folder_suggestion']==''
    assert analysis['tags']==['Search','SQLite']
    assert analysis['decisions']==['Use FTS5']
    assert analysis['task_suggestions']==['Measure latency']
    assert analysis['memory_suggestions']==[]
    assert analysis['next_steps']==['Benchmark search']

def test_local_ai_analysis_rejects_oversized_review_items_without_saving(api,monkeypatch):
    from backend.ai_setup import Selection
    chat=create(api,'Bounded suggestion output')
    async def fake_ollama(method,path,**kwargs):
        if method=='GET':return {'models':[{'name':'local:3b'}]}
        return {'message':{'content':json.dumps({'title':'Bounded title','summary':'A concise summary.','task_suggestions':['x'*501]})}}
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    monkeypatch.setattr(main,'ollama_request',fake_ollama)
    response=api.post(P+f"/chats/{chat['id']}/analyze",json={'revision':chat['revision']})
    assert response.status_code==502
    assert response.json()['detail']=='The local model returned invalid analysis; no suggestion was saved.'
    assert api.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions']==[]

def test_local_ai_analysis_rejects_whitespace_only_title_without_saving(api,monkeypatch):
    from backend.ai_setup import Selection
    chat=create(api,'Whitespace title rejection')
    async def fake_ollama(method,path,**kwargs):
        if method=='GET':return {'models':[{'name':'local:3b'}]}
        return {'message':{'content':json.dumps({'title':' \t\n ','summary':'A supported summary.'})}}
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    monkeypatch.setattr(main,'ollama_request',fake_ollama)
    response=api.post(P+f"/chats/{chat['id']}/analyze",json={'revision':chat['revision']})
    assert response.status_code==502
    assert response.json()['detail']=='The local model returned invalid analysis; no suggestion was saved.'
    assert api.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions']==[]

def test_local_ai_analysis_normalizes_suggested_title_whitespace():
    analysis=chat_workspace.ChatAnalysis(title='  Local   conversation\n summary  ',summary='A grounded summary.')
    assert analysis.title=='Local conversation summary'

def test_schema_v3_suggestion_migration_preserves_summary_provenance(api):
    chat=create(api,'Schema v3 AI summary')
    analysis=chat_workspace.ChatAnalysis(title='Reviewed title',summary='A persisted generated summary.')
    suggestion=chat_workspace.save_ai_suggestion(chat['id'],chat['revision'],'local:3b',0,1,analysis)
    with sp.db() as c:
        row=c.execute('SELECT * FROM chat_ai_suggestions WHERE id=?',(suggestion['id'],)).fetchone()
        c.execute('DROP TABLE chat_ai_task_actions')
        c.execute('DROP TABLE chat_ai_suggestions')
        c.execute('UPDATE chat_schema SET version=3 WHERE id=1')
        c.execute("CREATE TABLE chat_ai_suggestions(id TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, revision TEXT NOT NULL, model TEXT NOT NULL, source_first INTEGER NOT NULL, source_last INTEGER NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','accepted','dismissed')), created TEXT NOT NULL)")
        c.execute('INSERT INTO chat_ai_suggestions VALUES (?,?,?,?,?,?,?,?,?)',tuple(row[key] for key in ('id','chat_id','revision','model','source_first','source_last','payload','status','created')))
        chat_workspace.ensure_tables(c)
        migrated=c.execute('SELECT summary_applied FROM chat_ai_suggestions WHERE id=?',(suggestion['id'],)).fetchone()
        assert migrated['summary_applied']==0
        assert c.execute('SELECT version FROM chat_schema WHERE id=1').fetchone()[0]==7
    listed=api.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions']
    assert listed[0]['id']==suggestion['id'] and listed[0]['summary_applied'] is False

def test_schema_v4_summary_history_migrates_source_fingerprint(api):
    chat=create(api,'Schema v4 summary history')
    ident=str(uuid.uuid4());source_ids=json.dumps([message['id'] for message in chat['messages']]);created=sp.now()
    with sp.db() as c:
        c.execute('DROP TABLE chat_summary_versions')
        c.execute('CREATE TABLE chat_summary_versions(id TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, revision TEXT NOT NULL, model TEXT NOT NULL, source_first INTEGER NOT NULL, source_last INTEGER NOT NULL, source_message_ids TEXT NOT NULL, summary TEXT NOT NULL, created TEXT NOT NULL)')
        c.execute('INSERT INTO chat_summary_versions VALUES (?,?,?,?,?,?,?,?,?)',(ident,chat['id'],chat['revision'],'local:test',0,len(chat['messages'])-1,source_ids,'An existing v4 summary.',created))
        c.execute('UPDATE chat_schema SET version=4 WHERE id=1')
        chat_workspace.ensure_tables(c)
        row=c.execute('SELECT source_fingerprint FROM chat_summary_versions WHERE id=?',(ident,)).fetchone()
        assert row['source_fingerprint']==''
        assert c.execute('SELECT version FROM chat_schema WHERE id=1').fetchone()[0]==7
    history=api.get(P+f"/chats/{chat['id']}/summaries").json()['versions']
    assert history[0]['id']==ident and history[0]['outdated'] is False
    renamed=api.put(P+f"/chats/{chat['id']}",json={'title':'Renamed legacy summary','messages':chat['messages'],'revision':chat['revision'],'tags':chat['tags'],'meta':chat['meta']})
    assert renamed.status_code==200,renamed.text
    # Legacy summary rows have no source fingerprint, so metadata changes stay
    # conservatively outdated rather than risking a false-current badge.
    history=api.get(P+f"/chats/{chat['id']}/summaries").json()['versions']
    assert history[0]['id']==ident and history[0]['outdated'] is True

def test_summary_history_becomes_outdated_when_new_messages_are_appended(api):
    chat=create(api,'Summary coverage freshness')
    analysis=chat_workspace.ChatAnalysis(title='Summary coverage',summary='Covers the first two messages.')
    suggestion=chat_workspace.save_ai_suggestion(chat['id'],chat['revision'],'local:test',0,1,analysis)
    accepted=api.post('/api/chat-workspace/analysis/'+suggestion['id']+'/decision',json={'action':'accept','revision':chat['revision'],'apply_summary':True})
    assert accepted.status_code==200,accepted.text
    history_path=P+f"/chats/{chat['id']}/summaries"
    assert api.get(history_path).json()['versions'][0]['outdated'] is False
    current=api.get(P+f"/chats/{chat['id']}").json()
    appended=api.post(P+f"/chats/{chat['id']}/messages/append",json={'revision':accepted.json()['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),'meta':current['meta'],'messages':[{'role':'user','content':'A new message arrived after the generated summary.'}]})
    assert appended.status_code==200,appended.text
    assert api.get(history_path).json()['versions'][0]['outdated'] is True

@pytest.mark.parametrize('state', ['archived','deleted'])
def test_summary_restore_requires_conversation_to_be_active(api,state):
    chat=create(api,'Inactive summary restore')
    analysis=chat_workspace.ChatAnalysis(title='Inactive summary restore',summary='Earlier reviewed summary.')
    suggestion=chat_workspace.save_ai_suggestion(chat['id'],chat['revision'],'local:test',0,1,analysis)
    accepted=api.post('/api/chat-workspace/analysis/'+suggestion['id']+'/decision',json={'action':'accept','revision':chat['revision'],'apply_summary':True})
    assert accepted.status_code==200,accepted.text
    version=accepted.json()['summary_version_id']
    current=api.get(P+f"/chats/{chat['id']}").json()
    edited=api.put(P+f"/chats/{chat['id']}",json={'title':current['title'],'messages':current['messages'],'revision':current['revision'],'tags':current['tags'],'meta':{**current['meta'],'summary':'Newer user summary.'}})
    assert edited.status_code==200,edited.text
    inactive=organize(api,edited.json(),**{state:True})
    assert inactive.status_code==200,inactive.text
    restored=api.post(P+f"/chats/{chat['id']}/summaries/{version}/restore",json={'revision':inactive.json()['revision']})
    assert restored.status_code==409
    unchanged=api.get(P+f"/chats/{chat['id']}").json()
    assert unchanged['meta']['summary']=='Newer user summary.'

def test_ai_task_suggestion_requires_current_reviewable_revision(api):
    chat=create(api,'Task suggestion revision guard')
    analysis=chat_workspace.ChatAnalysis(title='Reviewed',summary='',task_suggestions=['Inspect the test fixture'])
    old=chat_workspace.save_ai_suggestion(chat['id'],chat['revision'],'local:test',0,1,analysis)
    renamed=api.put(P+f"/chats/{chat['id']}/organize",json={'title':'Changed after review','tags':chat['tags'],'revision':chat['revision'],'meta':chat['meta']})
    assert renamed.status_code==200
    path='/api/chat-workspace/analysis/'+old['id']+'/tasks/0'
    stale=api.post(path,json={'revision':old['revision']});assert stale.status_code==409
    assert api.get('/api/setup/records',params={'module':'workspace'}).json()['records']==[]
    fresh=chat_workspace.save_ai_suggestion(chat['id'],renamed.json()['revision'],'local:test',0,1,analysis)
    dismissed=api.post('/api/chat-workspace/analysis/'+fresh['id']+'/decision',json={'action':'dismiss','revision':renamed.json()['revision']})
    assert dismissed.status_code==200
    assert api.post('/api/chat-workspace/analysis/'+fresh['id']+'/tasks/0',json={'revision':renamed.json()['revision']}).status_code==409
    assert api.post('/api/chat-workspace/analysis/'+fresh['id']+'/tasks/12',json={'revision':renamed.json()['revision']}).status_code==422

def test_protected_ai_suggestions_cannot_write_plaintext_cross_module_records(api):
    created=api.post(P+'/folders',json={'name':'Synthetic protected suggestion scope'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    configured=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic suggestion protection phrase'})
    assert configured.status_code==200,configured.text
    chat=create(api,'Synthetic protected suggestion chat',{'folder':folder_id})
    analysis=chat_workspace.ChatAnalysis.model_validate({
        'title':'Reviewed synthetic analysis','summary':'Protected summary stays in its chat.',
        'task_suggestions':['SYNTHETIC_PROTECTED_TASK_CANARY'],
        'memory_suggestions':['SYNTHETIC_PROTECTED_MEMORY_CANARY'],
        'knowledge_suggestions':['SYNTHETIC_PROTECTED_KNOWLEDGE_CANARY'],
    })
    suggestion=chat_workspace.save_ai_suggestion(chat['id'],chat['revision'],'local:test',0,1,analysis)
    with sp.db() as c:
        before=c.execute('SELECT COUNT(*) FROM records').fetchone()[0]
    root='/api/chat-workspace/analysis/'+suggestion['id']
    task=api.post(root+'/tasks/0',json={'revision':chat['revision']})
    memory=api.post(root+'/records/memory/0',json={'revision':chat['revision']})
    knowledge=api.post(root+'/records/knowledge/0',json={'revision':chat['revision']})
    assert task.status_code==409 and 'protected cross-module record storage' in task.json()['detail']
    assert memory.status_code==409 and 'protected cross-module record storage' in memory.json()['detail']
    assert knowledge.status_code==409 and 'protected cross-module record storage' in knowledge.json()['detail']
    with sp.db() as c:
        assert c.execute('SELECT COUNT(*) FROM records').fetchone()[0]==before
        assert c.execute('SELECT COUNT(*) FROM chat_ai_task_actions WHERE suggestion_id=?',(suggestion['id'],)).fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM chat_ai_record_actions WHERE suggestion_id=?',(suggestion['id'],)).fetchone()[0]==0
        payload=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(suggestion['id'],)).fetchone()['payload']
        assert payload.startswith('private1.')
        assert all(canary not in payload for canary in ('SYNTHETIC_PROTECTED_TASK_CANARY','SYNTHETIC_PROTECTED_MEMORY_CANARY','SYNTHETIC_PROTECTED_KNOWLEDGE_CANARY'))

def test_search_includes_only_metadata_for_files_linked_to_conversation(api):
    linked=create(api,'Linked file search')
    unrelated=create(api,'Unrelated file search')
    upload=api.post('/api/setup/files',files={'file':('vaikunth_attachment_marker_7314.txt',b'private synthetic file','text/plain')})
    assert upload.status_code==201,upload.text
    file=upload.json()
    knowledge=next(item for item in api.get('/api/setup/records',params={'module':'knowledge'}).json()['records'] if item['id']==file['record_id'])
    knowledge['title']='initial_attachment_title_unique_7314'
    assert api.put('/api/setup/records/'+file['record_id'],json={k:v for k,v in knowledge.items() if k in sp.Record.model_fields}).status_code==200
    detail=api.get(P+f"/chats/{linked['id']}").json()
    meta={**detail['meta'],'linked_files':[file['record_id']]}
    saved=api.put(P+f"/chats/{linked['id']}/organize",json={'title':detail['title'],'tags':detail['tags'],'revision':detail['revision'],'meta':meta})
    assert saved.status_code==200,saved.text
    result=api.get(P+'/search',params={'query':'vaikunth_attachment_marker_7314'}).json()
    matches=[item for item in result['results'] if item['kind']=='attachment']
    assert len(matches)==1 and matches[0]['chat_id']==linked['id']
    assert '[vaikunth_attachment_marker_7314]' in matches[0]['excerpt']
    assert unrelated['id'] not in [item['chat_id'] for item in matches]
    outside_date=api.get(P+'/search',params={'query':'vaikunth_attachment_marker_7314','date_from':'2100-01-01'}).json()
    assert not [item for item in outside_date['results'] if item['kind']=='attachment']
    knowledge=next(item for item in api.get('/api/setup/records',params={'module':'knowledge'}).json()['records'] if item['id']==file['record_id'])
    knowledge.update(title='renamed attachment metadata marker 7314',tags='reindexed metadata')
    updated=api.put('/api/setup/records/'+file['record_id'],json={k:v for k,v in knowledge.items() if k in sp.Record.model_fields})
    assert updated.status_code==200,updated.text
    renamed=api.get(P+'/search',params={'query':'renamed attachment metadata marker'}).json()
    assert len([item for item in renamed['results'] if item['kind']=='attachment'])==1
    assert not [item for item in api.get(P+'/search',params={'query':'initial_attachment_title_unique_7314'}).json()['results'] if item['kind']=='attachment']
    assert api.delete('/api/setup/records/'+file['record_id']).status_code==200
    assert not [item for item in api.get(P+'/search',params={'query':'renamed attachment metadata marker'}).json()['results'] if item['kind']=='attachment']

def test_ai_analysis_rejects_stale_revisions_and_does_not_fallback_to_cloud(api,monkeypatch):
    from backend.ai_setup import Selection
    chat=create(api,'Stale analysis')
    called=[]
    async def fake_ollama(*args,**kwargs):called.append(1);return {'models':[{'name':'local:3b'}]}
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='openai',model='not-local'))
    monkeypatch.setattr(main,'ollama_request',fake_ollama)
    result=api.post('/api/chat-workspace/chats/'+chat['id']+'/analyze',json={'revision':'stale'})
    assert result.status_code==409 and not called
    no_fallback=api.post('/api/chat-workspace/chats/'+chat['id']+'/analyze',json={'revision':chat['revision']})
    assert no_fallback.status_code==409 and called==[1]

def test_ai_analysis_discards_model_result_if_chat_changes_while_model_is_running(api,monkeypatch):
    from backend.ai_setup import Selection
    from types import SimpleNamespace
    chat=create(api,'Analysis race before generation')
    calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    monkeypatch.setattr(main.voice,'guard',lambda _request:None)

    async def fake_ollama(method,path,**kwargs):
        calls.append((method,path))
        if method=='GET':return {'models':[{'name':'local:3b'}]}
        renamed=chat_workspace.Rename(title='Concurrent user rename',revision=chat['revision'],tags=chat['tags'],meta=chat_workspace.Meta.model_validate(chat['meta']))
        chat_workspace.organize(chat['id'],renamed,SimpleNamespace(),include_messages=False)
        return {'message':{'content':json.dumps({'title':'Stale model title','summary':'Stale model summary.'})}}

    monkeypatch.setattr(main,'ollama_request',fake_ollama)
    result=api.post(P+f"/chats/{chat['id']}/analyze",json={'revision':chat['revision']})
    assert result.status_code==409 and 'Conversation changed' in result.json()['detail']
    assert calls==[('GET','/api/tags'),('POST','/api/chat')]
    current=api.get(P+f"/chats/{chat['id']}").json()
    assert current['title']=='Concurrent user rename' and current['meta']['summary']==''
    assert api.get(P+f"/chats/{chat['id']}/analysis").json()['suggestions']==[]

def test_pin_favorite_archive_recover_purge(api):
    c=create(api);c=organize(api,c,pinned=True,favorite=True).json()
    for v in ['pinned','favorites']:assert len(api.get(P+'/library',params={'view':v}).json()['chats'])==1
    c=organize(api,c,archived=True).json();assert not api.get(P+'/library').json()['chats']
    assert len(api.get(P+'/library',params={'view':'archived'}).json()['chats'])==1
    c=organize(api,c,archived=False,deleted=True).json();assert len(api.get(P+'/library',params={'view':'deleted'}).json()['chats'])==1
    assert api.delete(P+'/chats/'+c['id']).status_code==409
    c=organize(api,c,deleted=False).json();assert len(api.get(P+'/library').json()['chats'])==1
    c=organize(api,c,deleted=True).json();assert api.delete(P+'/chats/'+c['id'],params={'confirm':True}).status_code==200
    assert api.get(P+'/chats/'+c['id']).status_code==404

def test_project_task_and_scope(api):
    a=folder(api,'Alpha');b=folder(api,'Beta');pr=link(api,'project','Alpha project');ta=link(api,'task','Alpha task')
    c=create(api,meta={'folder':a['id'],'project':pr,'task':ta});create(api,meta={'folder':b['id']})
    assert api.get(P+'/chats/'+c['id']+'/context').status_code==403
    pref=api.get('/api/setup/preferences').json();pref['context_enabled']=True;assert api.put('/api/setup/preferences',json=pref).status_code==200
    refs=api.get(P+'/chats/'+c['id']+'/context').json();assert refs['local_only'] and refs['scoped'];assert {r['id'] for r in refs['references']}=={a['id'],pr,ta}
    assert organize(api,c,project=ta).status_code==422

def test_cross_chat_context_is_opt_in_bounded_and_scope_isolated(api,monkeypatch):
    alpha=folder(api,'Recall Alpha');beta=folder(api,'Recall Beta')
    def saved(title,folder_id,content,**scope):
        response=api.post(P+'/chats',json={'title':title,'messages':[{'role':'user','content':content}],'meta':{'folder':folder_id,**scope}})
        assert response.status_code==201,response.text
        return response.json()
    current=saved('Current discussion',alpha['id'],'Can you find notes about violet quartz?')
    related=saved('Related design notes',alpha['id'],'The violet quartz finish was approved for the north room.')
    unrelated=saved('Other private folder',beta['id'],'Violet quartz should stay in this separate folder.')
    archived=saved('Archived design notes',alpha['id'],'Violet quartz is in the archived conversation.')
    assert organize(api,archived,archived=True).status_code==200
    preferences=api.get('/api/setup/preferences').json();preferences['context_enabled']=True
    assert api.put('/api/setup/preferences',json=preferences).status_code==200
    without_opt_in=scoped_context(current['id'],False,query='violet quartz')
    assert all(ref['kind']!='related_conversation' for ref in without_opt_in['references'])
    with_opt_in=scoped_context(current['id'],True,query='violet quartz')
    related_refs=[ref for ref in with_opt_in['references'] if ref['kind']=='related_conversation']
    assert len(related_refs)==1 and related_refs[0]['id'].startswith(related['id']+':')
    assert unrelated['id'] not in {ref['id'].split(':',1)[0] for ref in related_refs}
    assert archived['id'] not in {ref['id'].split(':',1)[0] for ref in related_refs}
    assert 'violet quartz' in related_refs[0]['content'].casefold()
    preview=api.get(P+'/chats/'+current['id']+'/context',params={'query':'violet quartz'})
    assert preview.status_code==200 and any(r['kind']=='related_conversation' for r in preview.json()['references'])
    assert api.get(P+'/chats/'+current['id']+'/context',params={'query':'x'*12001}).status_code==422
    project=link(api,'project','Recall project');other_project=link(api,'project','Separate project')
    project_current=saved('Project current',alpha['id'],'Question about basalt silk',project=project)
    project_related=saved('Project recall',beta['id'],'Basalt silk sample passed review',project=project)
    project_only_folder=saved('Folder only',alpha['id'],'Basalt silk belongs to another project',project=other_project)
    project_refs=[r for r in scoped_context(project_current['id'],True,query='basalt silk')['references'] if r['kind']=='related_conversation']
    assert any(r['id'].startswith(project_related['id']+':') for r in project_refs)
    assert all(not r['id'].startswith(project_only_folder['id']+':') for r in project_refs)
    task=link(api,'task','Recall task');other_task=link(api,'task','Separate task')
    task_current=saved('Task current',alpha['id'],'Question about copper wool',project=project,task=task)
    task_related=saved('Task recall',beta['id'],'Copper wool prototype passed review',project=project,task=task)
    project_only=saved('Project only',alpha['id'],'Copper wool remains undecided',project=project,task=other_task)
    task_refs=[r for r in scoped_context(task_current['id'],True,query='copper wool')['references'] if r['kind']=='related_conversation']
    assert any(r['id'].startswith(task_related['id']+':') for r in task_refs)
    assert all(not r['id'].startswith(project_only['id']+':') for r in task_refs)
    from backend.ai_setup import Selection
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    calls=[];embedding_failure={'enabled':False}
    async def fake_ollama(method,path,**kwargs):
        calls.append(path)
        if path=='/api/embed':
            if embedding_failure['enabled']:raise RuntimeError('Local embedding model unavailable.')
            inputs=kwargs['json']['input']
            return {'embeddings':[[1.0,0.0] if i==0 or 'Related design notes' in text else [0.0,1.0] for i,text in enumerate(inputs)]}
        assert path=='/api/chat'
        prompt=kwargs['json']['messages'][0]['content']
        assert 'Related design notes' in prompt and 'finish was approved' in prompt
        assert 'Other private folder' not in prompt and 'Archived design notes' not in prompt
        assert related['id'] not in prompt and related_refs[0]['id'].split(':',1)[1] not in prompt
        return {'message':{'content':'The related design note approved the finish.'}}
    monkeypatch.setattr(main,'ollama_request',fake_ollama)
    inference=api.post('/api/chat',json={'messages':[{'role':'user','content':'violet quartz'}],
        'use_local_context':True,'workspace_chat_id':current['id'],'local_only':True,'request_id':str(uuid.uuid4())})
    assert inference.status_code==200,inference.text
    assert inference.json()['provider']=='local' and inference.json()['context_retrieval']=='semantic'
    assert any(c['title'].startswith('Related design notes') for c in inference.json()['context_citations'])
    assert calls==['/api/embed','/api/chat']
    embedding_failure['enabled']=True
    fallback=api.post('/api/chat',json={'messages':[{'role':'user','content':'violet quartz'}],
        'use_local_context':True,'workspace_chat_id':current['id'],'local_only':True,'request_id':str(uuid.uuid4())})
    assert fallback.status_code==200 and fallback.json()['context_retrieval']=='lexical_fallback'
    assert calls==['/api/embed','/api/chat','/api/embed','/api/chat']


def test_explicit_collaboration_sources_are_bounded_and_scope_authorized(api,monkeypatch):
    alpha=folder(api,'Explicit collaboration scope')
    beta=folder(api,'Different collaboration scope')
    current=create(api,'Destination chat',{'folder':alpha['id']})
    selected=api.post(P+'/chats',json={'title':'Selected notes','meta':{'folder':alpha['id']},'messages':[
        {'role':'user','content':'A synthetic project note mentions indigo basalt.'},
    ]}).json()
    unselected=api.post(P+'/chats',json={'title':'Unselected note','meta':{'folder':alpha['id']},'messages':[
        {'role':'user','content':'An unselected private note mentions indigo basalt.'},
    ]}).json()
    wrong_scope=create(api,'Wrong scope',{'folder':beta['id']})
    preferences=api.get('/api/setup/preferences').json();preferences['context_enabled']=True
    assert api.put('/api/setup/preferences',json=preferences).status_code==200

    result=scoped_context(current['id'],True,query='indigo basalt',selected_chat_ids=[selected['id']])
    related=[item for item in result['references'] if item['kind']=='related_conversation']
    assert len(related)==1 and related[0]['id'].startswith(selected['id']+':')
    assert 'unselected private note' not in str(result['references'])
    assert result['local_only'] is True
    listed=api.get(P+'/collaboration/sources',params={'chat_id':current['id']})
    assert listed.status_code==200
    assert selected['id'] in {source['id'] for source in listed.json()['sources']}
    assert unselected['id'] in {source['id'] for source in listed.json()['sources']}
    assert wrong_scope['id'] not in {source['id'] for source in listed.json()['sources']}
    assert current['id'] not in {source['id'] for source in listed.json()['sources']}
    assert all('content' not in source for source in listed.json()['sources'])
    from backend.ai_setup import Selection
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='synthetic:local'))
    prompts=[]
    async def local_model(method,path,**kwargs):
        assert path=='/api/chat'
        prompt=kwargs['json']['messages'][0]['content'];prompts.append(prompt)
        assert 'synthetic project note mentions indigo basalt' in prompt
        assert 'unselected private note' not in prompt
        return {'message':{'content':'The selected note mentions indigo basalt.'}}
    monkeypatch.setattr(main,'ollama_request',local_model)
    inference=api.post('/api/chat',json={'messages':[{'role':'user','content':'Summarize the selected notes about indigo basalt.'}],
        'workspace_folder_id':alpha['id'],'collaboration_chat_ids':[selected['id']],
        'local_only':True,'request_id':str(uuid.uuid4())})
    assert inference.status_code==200,inference.text
    assert inference.json()['provider']=='local'
    assert any(citation['id'].startswith(selected['id']+':') for citation in inference.json()['context_citations'])
    assert prompts

    with pytest.raises(main.HTTPException) as mismatch:
        scoped_context(current['id'],True,selected_chat_ids=[wrong_scope['id']])
    assert mismatch.value.status_code==403
    with pytest.raises(main.HTTPException) as self_reference:
        scoped_context(current['id'],True,selected_chat_ids=[current['id']])
    assert self_reference.value.status_code==422
    with pytest.raises(main.HTTPException) as too_many:
        scoped_context(current['id'],True,selected_chat_ids=[str(uuid.uuid4()) for _ in range(4)])
    assert too_many.value.status_code==422

def test_explicit_collaboration_sources_reject_protected_folder_context(api):
    protected=folder(api,'Synthetic collaboration private folder')
    phrase='synthetic collaboration private folder passphrase'
    assert api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':phrase}).status_code==200
    private_chat=create(api,'Synthetic protected collaboration source',{'folder':protected['id']})
    public_chat=create(api,'Synthetic unprotected collaboration target')

    # Protected source data cannot flow into an ordinary destination.
    with pytest.raises(main.HTTPException) as source_rejected:
        scoped_context(public_chat['id'],True,selected_chat_ids=[private_chat['id']])
    assert source_rejected.value.status_code==403

    # An unlocked protected destination still cannot import another Chat.
    with pytest.raises(main.HTTPException) as destination_rejected:
        scoped_context(private_chat['id'],True,selected_chat_ids=[public_chat['id']])
    assert destination_rejected.value.status_code==403

    listed=api.get(P+'/collaboration/sources',params={'chat_id':public_chat['id']})
    assert listed.status_code==200
    assert private_chat['id'] not in {item['id'] for item in listed.json()['sources']}

def test_hybrid_workspace_chat_sources_require_exact_folder_project_and_task_scope(api):
    """The source picker used beside workspace panels exposes only exact-scope Chats."""
    folder_a=folder(api,'Hybrid authorization Alpha')
    folder_b=folder(api,'Hybrid authorization Beta')
    project_a=link(api,'project','Hybrid authorization Project A')
    project_b=link(api,'project','Hybrid authorization Project B')
    task_a=link(api,'task','Hybrid authorization Task A')
    task_b=link(api,'task','Hybrid authorization Task B')
    scope={'folder':folder_a['id'],'project':project_a,'task':task_a}
    current=create(api,'Hybrid authorization current',scope)
    allowed=create(api,'Hybrid authorization allowed source',scope)
    wrong_folder=create(api,'Hybrid authorization wrong folder',{'folder':folder_b['id'],'project':project_a,'task':task_a})
    wrong_project=create(api,'Hybrid authorization wrong project',{'folder':folder_a['id'],'project':project_b,'task':task_a})
    wrong_task=create(api,'Hybrid authorization wrong task',{'folder':folder_a['id'],'project':project_a,'task':task_b})

    listed=api.get(P+'/collaboration/sources',params={'chat_id':current['id']})
    assert listed.status_code==200,listed.text
    visible={item['id'] for item in listed.json()['sources']}
    assert allowed['id'] in visible
    assert current['id'] not in visible
    assert {wrong_folder['id'],wrong_project['id'],wrong_task['id']}.isdisjoint(visible)
    assert all('content' not in item for item in listed.json()['sources'])

    preferences=api.get('/api/setup/preferences').json()
    preferences['context_enabled']=True
    assert api.put('/api/setup/preferences',json=preferences).status_code==200
    accepted=scoped_context(current['id'],True,selected_chat_ids=[allowed['id']])
    assert any(item['id'].startswith(allowed['id']+':') for item in accepted['references'])
    for forbidden in (wrong_folder,wrong_project,wrong_task):
        with pytest.raises(main.HTTPException) as mismatch:
            scoped_context(current['id'],True,selected_chat_ids=[forbidden['id']])
        assert mismatch.value.status_code==403
def test_local_context_rejects_non_loopback_before_semantic_embedding(api,monkeypatch):
    from backend.ai_setup import Selection
    scope=folder(api,'Non-loopback semantic retrieval')
    current=create(api,'Current local context chat',{'folder':scope['id']})
    related=api.post(P+'/chats',json={'title':'Scoped synthetic retrieval source','meta':{'folder':scope['id']},'messages':[
        {'role':'user','content':'SYNTHETIC_PRIVATE_SCOPE_MARKER quartz basalt decision.'},
    ]})
    assert related.status_code==201,related.text
    preferences=api.get('/api/setup/preferences').json();preferences['context_enabled']=True
    assert api.put('/api/setup/preferences',json=preferences).status_code==200
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='local:3b'))
    monkeypatch.setattr(main,'OLLAMA_URL','https://non-loopback-embedding.invalid')
    calls=[]
    async def fake_ollama(method,path,**kwargs):
        calls.append((path,kwargs.get('json',{})))
        return {'embeddings':[[1.0,0.0],[1.0,0.0]]}
    monkeypatch.setattr(main,'ollama_request',fake_ollama)

    response=api.post('/api/chat',json={'messages':[{'role':'user','content':'quartz basalt decision'}],
        'use_local_context':True,'workspace_chat_id':current['id'],'local_only':True,'request_id':str(uuid.uuid4())})

    assert response.status_code==403
    assert response.json()['detail']=='Local AI requires a loopback Ollama service.'
    assert calls==[]

def test_semantic_candidates_include_older_lexical_matches_before_recent_tail(api):
    from backend.chat_workspace import related_context_candidates
    scope=folder(api,'Historical recall')
    current=create(api,meta={'folder':scope['id']})
    older_response=api.post(P+'/chats',json={'title':'Older design decision','meta':{'folder':scope['id']},'messages':[
        {'role':'user','content':'The selenium migration was approved after review.'},
        {'role':'assistant','content':'The old decision remains authoritative.'},
    ]})
    assert older_response.status_code==201,older_response.text
    older=older_response.json()
    for index in range(35):
        recent=api.post(P+'/chats',json={'title':f'Recent unrelated note {index}','meta':{'folder':scope['id']},'messages':[
            {'role':'user','content':f'Unrelated recent topic number {index}.'},
        ]})
        assert recent.status_code==201,recent.text
    candidates=related_context_candidates(current['id'],query='selenium migration')
    assert len(candidates)<=60
    assert any(candidate['chat_id']==older['id'] and 'selenium migration' in candidate['content'] for candidate in candidates)

def test_semantic_candidates_find_late_topic_terms_in_long_queries(api):
    from backend.chat_workspace import related_context_candidates
    scope=folder(api,'Long query retrieval')
    current=create(api,meta={'folder':scope['id']})
    older=api.post(P+'/chats',json={'title':'Older selenium migration decision','meta':{'folder':scope['id']},'messages':[
        {'role':'user','content':'The selenium migration decision was to keep the legacy parser until validation finishes.'},
    ]})
    assert older.status_code==201,older.text
    for index in range(35):
        recent=api.post(P+'/chats',json={'title':f'Recent unrelated note {index}','meta':{'folder':scope['id']},'messages':[
            {'role':'user','content':f'Unrelated recent topic number {index}.'},
        ]})
        assert recent.status_code==201,recent.text
    query='Please could you search all my saved chats and find the specific engineering conversation about selenium migration decision details mentioned near the end'
    candidates=related_context_candidates(current['id'],query=query)
    assert len(candidates)<=60
    assert any(candidate['chat_id']==older.json()['id'] and 'selenium migration decision' in candidate['content'] for candidate in candidates)

def test_semantic_candidates_diversify_matches_across_conversations(api):
    from backend.chat_workspace import related_context_candidates
    scope=folder(api,'Diversified recall')
    current=create(api,meta={'folder':scope['id']})
    repeated=[{'role':'user' if i%2==0 else 'assistant','content':f'Quartz alloy review detail {i}.'} for i in range(12)]
    crowded=api.post(P+'/chats',json={'title':'Crowded matching chat','meta':{'folder':scope['id']},'messages':repeated})
    other=api.post(P+'/chats',json={'title':'Second matching chat','meta':{'folder':scope['id']},'messages':[{'role':'user','content':'Quartz alloy has one separate finding.'}]})
    assert crowded.status_code==other.status_code==201
    candidates=related_context_candidates(current['id'],query='quartz alloy')
    assert len(candidates)<=60
    assert sum(candidate['chat_id']==crowded.json()['id'] for candidate in candidates)<=5
    assert any(candidate['chat_id']==other.json()['id'] for candidate in candidates)

def test_semantic_context_tie_scores_choose_stable_distinct_scoped_chats(api):
    scope_folder=folder(api,'Stable semantic ranking')
    outside_folder=folder(api,'Outside stable semantic ranking')
    current=create(api,'Current semantic chat',{'folder':scope_folder['id']})
    candidate_ids=[]
    for index in range(5):
        response=api.post(P+'/chats',json={'title':f'Scoped matching chat {index}','meta':{'folder':scope_folder['id']},'messages':[
            {'role':'user','content':'Indigo basalt calibration result.'},
        ]})
        assert response.status_code==201,response.text
        candidate_ids.append(response.json()['id'])
    outside=api.post(P+'/chats',json={'title':'Outside matching chat','meta':{'folder':outside_folder['id']},'messages':[
        {'role':'user','content':'Indigo basalt calibration result.'},
    ]})
    assert outside.status_code==201,outside.text
    preferences=api.get('/api/setup/preferences').json();preferences['context_enabled']=True
    assert api.put('/api/setup/preferences',json=preferences).status_code==200
    scope=chat_workspace.scoped_context(current['id'],True,query='indigo basalt')
    async def equal_embeddings(*args,**kwargs):
        return {'embeddings':[[1.0,0.0] for _ in kwargs['json']['input']]}
    result=asyncio.run(chat_workspace.semantic_context(scope,current['id'],'','indigo basalt',equal_embeddings))
    related=[item for item in result['references'] if item['kind']=='related_conversation']
    selected=[item['id'].split(':',1)[0] for item in related]
    assert result['retrieval']=='semantic'
    assert selected==sorted(candidate_ids)[:3]
    assert len(selected)==len(set(selected))==3
    assert current['id'] not in selected and outside.json()['id'] not in selected

def test_semantic_context_rejects_oversized_embedding_dimensions(api,monkeypatch):
    scope={'scoped':True,'references':[{'id':'lexical-chat:message-1','title':'Lexical match','content':'Authorized excerpt.','kind':'related_conversation'}],'retrieval':'lexical'}
    monkeypatch.setattr(chat_workspace,'related_context_candidates',lambda *args,**kwargs:[
        {'id':'semantic-chat:message-1','chat_id':'semantic-chat','title':'Semantic match','ordinal':0,'role':'user','content':'Authorized semantic excerpt.'},
    ])
    calls=[]
    async def oversized_embeddings(*args,**kwargs):
        calls.append(kwargs['json']['input'])
        vector=[1.0]*(chat_workspace.MAX_CONTEXT_EMBEDDING_DIMENSIONS+1)
        return {'embeddings':[vector,vector.copy()]}
    result=asyncio.run(chat_workspace.semantic_context(scope,'current-chat','','synthetic query',oversized_embeddings))
    assert len(calls)==1
    assert result['retrieval']=='lexical_fallback'
    assert result['references']==scope['references']

def test_semantic_context_rejects_boolean_embedding_coordinates(api,monkeypatch):
    lexical={'id':'lexical-chat:message-1','title':'Lexical match','content':'Authorized excerpt.','kind':'related_conversation'}
    scope={'scoped':True,'references':[lexical],'retrieval':'lexical'}
    monkeypatch.setattr(chat_workspace,'related_context_candidates',lambda *args,**kwargs:[
        {'id':'semantic-chat:message-1','chat_id':'semantic-chat','title':'Malformed candidate','ordinal':0,'role':'user','content':'Authorized candidate.'},
    ])
    async def boolean_embeddings(*args,**kwargs):
        return {'embeddings':[[True,False],[False,True]]}
    result=asyncio.run(chat_workspace.semantic_context(scope,'current-chat','','synthetic query',boolean_embeddings))
    assert result['retrieval']=='lexical_fallback'
    assert result['references']==[lexical]

def test_semantic_context_uses_overflow_safe_cosine_for_finite_embeddings(api,monkeypatch):
    lexical={'id':'lexical-chat:message-1','title':'Lexical match','content':'Authorized excerpt.','kind':'related_conversation'}
    scope={'scoped':True,'references':[lexical],'retrieval':'lexical'}
    monkeypatch.setattr(chat_workspace,'related_context_candidates',lambda *args,**kwargs:[
        {'id':'semantic-chat:message-1','chat_id':'semantic-chat','title':'Unrelated semantic candidate','ordinal':0,'role':'user','content':'Authorized but unrelated excerpt.'},
    ])
    async def huge_finite_embeddings(*args,**kwargs):
        return {'embeddings':[[1e308,1e308],[1e308,-1e308]]}
    result=asyncio.run(chat_workspace.semantic_context(scope,'current-chat','','synthetic query',huge_finite_embeddings))
    assert result['retrieval']=='lexical'
    assert result['references']==[lexical]

def test_semantic_context_excludes_low_relevance_same_scope_false_positive(api,monkeypatch):
    lexical=[
        {'id':'related-chat:message-1','title':'Lexical candidate','content':'Authorized but weak lexical match.','kind':'related_conversation'},
    ]
    scope={'scoped':True,'references':lexical,'retrieval':'lexical'}
    monkeypatch.setattr(chat_workspace,'related_context_candidates',lambda *args,**kwargs:[
        {'id':'relevant-chat:message-1','chat_id':'relevant-chat','title':'Relevant source','ordinal':0,'role':'assistant','content':'Approved finish for the room.'},
        {'id':'false-positive-chat:message-1','chat_id':'false-positive-chat','title':'Unrelated same-folder result','ordinal':0,'role':'user','content':'Unrelated indexed-search target.'},
    ])
    relevant_score=0.744
    weak_score=0.559
    async def scored_embeddings(*args,**kwargs):
        return {'embeddings':[[1.0,0.0],[relevant_score,(1-relevant_score**2)**0.5],[weak_score,(1-weak_score**2)**0.5]]}
    result=asyncio.run(chat_workspace.semantic_context(scope,'current-chat','','room finish',scored_embeddings))
    assert result['retrieval']=='semantic'
    related=[item for item in result['references'] if item['kind']=='related_conversation']
    assert [item['id'] for item in related]==['relevant-chat:message-1']

def test_semantic_candidates_decrypt_only_unlocked_private_chat_content(api):
    from backend.chat_workspace import related_context_candidates
    created=api.post(P+'/folders',json={'name':'Synthetic protected retrieval scope'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    phrase='synthetic protected retrieval phrase'
    configured=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':phrase})
    assert configured.status_code==200,configured.text
    current=create(api,'Synthetic protected retrieval current',{'folder':folder_id})
    private_content='SYNTHETIC_PRIVATE_RETRIEVAL_MARKER verified in the private source. '+'x'*1800
    source=api.post(P+'/chats',json={'title':'Synthetic protected retrieval source','meta':{'folder':folder_id},'messages':[
        {'role':'user','content':'A separate synthetic prompt.'},
        {'role':'assistant','content':private_content},
    ]})
    assert source.status_code==201,source.text
    with sp.db() as c:
        stored=c.execute('SELECT content FROM chat_messages WHERE chat_id=? ORDER BY ordinal DESC LIMIT 1',(source.json()['id'],)).fetchone()['content']
        assert 'SYNTHETIC_PRIVATE_RETRIEVAL_MARKER' not in stored
    candidates=related_context_candidates(current['id'],query='unmatched retrieval words')
    source_candidates=[candidate for candidate in candidates if candidate['chat_id']==source.json()['id']]
    assert source_candidates and all(candidate['title']=='Synthetic protected retrieval source' for candidate in source_candidates)
    recovered=next(candidate['content'] for candidate in source_candidates if 'SYNTHETIC_PRIVATE_RETRIEVAL_MARKER' in candidate['content'])
    assert recovered==private_content[:900] and len(recovered)==900
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200
    with pytest.raises(chat_workspace.HTTPException) as locked:
        related_context_candidates(current['id'],query='unmatched retrieval words')
    assert locked.value.status_code==423

def test_branch_and_duplicate(api):
    c=create(api);r=api.post(P+'/chats/'+c['id']+'/fork',json={'title':'Branch','through':1});assert r.status_code==201,r.text
    assert r.json()['id']!=c['id'] and len(r.json()['messages'])==1
    assert len(api.get(P+'/chats/'+c['id']).json()['messages'])==2
    assert api.post(P+'/chats/'+c['id']+'/fork',json={'title':'Bad','through':3}).status_code==422

def test_large_history_fork_selects_only_requested_prefix_and_can_return_metadata_only(api):
    messages=[{'id':str(uuid.uuid4()),'role':'user' if i%2==0 else 'assistant','content':f'bounded fork message {i}'} for i in range(1001)]
    source=api.post(P+'/chats',json={'title':'Large bounded fork source','messages':messages})
    assert source.status_code==201,source.text
    forked=api.post(P+f"/chats/{source.json()['id']}/fork?include_messages=false",json={'title':'Small bounded fork','through':7})
    assert forked.status_code==201,forked.text
    result=forked.json()
    assert result['message_count']==7 and result['messages']==[]
    with chat_workspace.store() as c:
        rows=c.execute('SELECT message_id,content FROM chat_messages WHERE chat_id=? ORDER BY ordinal',(result['id'],)).fetchall()
    assert [row['message_id'] for row in rows]==[message['id'] for message in messages[:7]]
    assert [row['content'] for row in rows]==[message['content'] for message in messages[:7]]

def test_origin_and_validation(api):
    assert api.get(P+'/library',headers={'Origin':'https://example.com'}).status_code==403
    assert api.post(P+'/chats',json={'title':'x','messages':[]}).status_code==422
    assert api.post(P+'/folders',json={'name':'x','parent':'nonexistent'}).status_code==404

def test_backup_folders_links_and_versions(api,monkeypatch,tmp_path):
    f=folder(api,'Root');child=folder(api,'Child',f['id']);pr=link(api,'project','Project')
    c=create(api,meta={'folder':child['id'],'project':pr,'bookmarks':[0]});i=c['id']
    r=api.put(P+'/chats/'+i,json={'title':'Edited','messages':[{'role':'user','content':'replacement'}],'revision':c['revision'],'meta':c['meta']});assert r.status_code==200,r.text
    assert len(api.get(P+'/chats/'+i+'/versions').json()['versions'])==1
    p='test-chat-backup-password';r=api.post('/api/setup/backup/export',json={'password':p});assert r.status_code==200,r.text
    env=r.json()['envelope'];assert 'replacement' not in env
    monkeypatch.setattr(sp,'ROOT',tmp_path/'restore')
    data={'password':p,'envelope':env,'confirm':False};preview=api.post('/api/setup/backup/restore',json=data);assert preview.status_code==200,preview.text
    assert preview.json()['new_folders']==2 and preview.json()['new_chat_versions']==1
    assert not api.get(P+'/library').json()['chats']
    assert api.post('/api/setup/backup/restore',json={**data,'confirm':True}).status_code==200
    got=api.get(P+'/chats/'+i).json();assert got['meta']['folder']==child['id'] and got['meta']['project']==pr and got['meta']['bookmarks']==[0]
    versions=api.get(P+'/chats/'+i+'/versions').json()['versions']
    restore=api.post(P+'/chats/'+i+'/versions/'+versions[0]['id']+'/restore',json={'revision':got['revision']});assert restore.status_code==200,restore.text
    assert restore.json()['messages']==c['messages']
    assert len(api.get(P+'/chats/'+i+'/versions').json()['versions'])==2

def test_encrypted_backup_roundtrips_private_folder_key_wrappers(api,monkeypatch,tmp_path):
    created=api.post(P+'/folders',json={'name':'Synthetic key backup folder'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    phrase='synthetic portable folder phrase'
    configured=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':phrase})
    assert configured.status_code==200,configured.text
    private_folder=api.put(P+f'/folders/{folder_id}',json={**{key:value for key,value in created.json().items() if key!='id'},'name':'Synthetic protected folder label','instructions':'SYNTHETIC_PRIVATE_FOLDER_INSTRUCTION'})
    assert private_folder.status_code==200,private_folder.text
    chat=create(api,'Synthetic protected backup conversation',{'folder':folder_id,'notes':'SYNTHETIC_PRIVATE_NOTE_MARKER','summary':'Synthetic private summary','preferred_model':'llama3.2','mode':'research'})
    with sp.db() as c:
        folder_payload=json.loads(c.execute('SELECT payload FROM chat_folders WHERE id=?',(folder_id,)).fetchone()[0])
        assert set(folder_payload)=={'parent','private_payload'}
        assert folder_payload['private_payload'].startswith('private1.') and 'Synthetic protected folder label' not in json.dumps(folder_payload) and 'SYNTHETIC_PRIVATE_FOLDER_INSTRUCTION' not in json.dumps(folder_payload)
        assert not c.execute('SELECT 1 FROM chat_folder_fts WHERE folder_id=?',(folder_id,)).fetchone()
    edited=api.patch(P+f"/chats/{chat['id']}/messages/{chat['messages'][0]['id']}",json={'revision':chat['revision'],'content':'synthetic protected version phrase','idempotency_key':str(uuid.uuid4())})
    assert edited.status_code==200,edited.text
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200
    password='synthetic encrypted backup password'
    exported=api.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    snapshot=sp.decrypt(exported.json()['envelope'],password)
    stored=snapshot['chat_workspace']['folder_keys'][folder_id]
    assert set(stored['envelope']['wrappers'])=={'passphrase'}
    metadata=snapshot['chat_workspace']['meta'][chat['id']]
    assert set(metadata)<= {'folder','archived','deleted'}
    protected_meta=snapshot['chat_workspace']['private_meta'][chat['id']]
    assert protected_meta.startswith('private1.') and 'SYNTHETIC_PRIVATE_NOTE_MARKER' not in protected_meta
    assert snapshot['chat_workspace']['folders'][folder_id]=={'parent':''}
    assert snapshot['chat_workspace']['private_folders'][folder_id].startswith('private1.')
    protected_record=snapshot['chat_workspace']['private_records'][chat['id']]
    assert isinstance(protected_record,str) and protected_record.startswith('private1.')
    assert api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':phrase}).status_code==200
    with chat_workspace.store() as c:
        assert json.loads(chat_workspace.reveal_private_json(c,folder_id,f"record-metadata:{chat['id']}",protected_record))['title']=='Synthetic protected backup conversation'
    assert phrase not in json.dumps(snapshot)
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200
    monkeypatch.setattr(sp,'ROOT',tmp_path/'restored-private-key')
    restore_data={'password':password,'envelope':exported.json()['envelope'],'confirm':False}
    preview=api.post('/api/setup/backup/restore',json=restore_data)
    assert preview.status_code==200,preview.text
    assert preview.json()['new_folder_keys']==1
    restored=api.post('/api/setup/backup/restore',json={**restore_data,'confirm':True})
    assert restored.status_code==200,restored.text
    with sp.db() as c:
        restored_payload=json.loads(c.execute('SELECT payload FROM records WHERE id=?',(chat['id'],)).fetchone()[0])
        assert restored_payload.get('private_metadata')==protected_record
    status=api.get(P+f'/folders/{folder_id}/key-protection').json()
    assert status['key_protection_configured'] and not status['unlocked']
    locked_folder=next(item for item in api.get(P+'/library').json()['folders'] if item['id']==folder_id)
    assert locked_folder['name']=='Private folder (locked)' and locked_folder['instructions']==''
    unlocked=api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':phrase})
    assert unlocked.status_code==200,unlocked.text
    restored_folder=next(item for item in api.get(P+'/library').json()['folders'] if item['id']==folder_id)
    assert restored_folder['name']=='Synthetic protected folder label' and restored_folder['instructions']=='SYNTHETIC_PRIVATE_FOLDER_INSTRUCTION'
    restored_chat=api.get(P+f"/chats/{chat['id']}")
    assert restored_chat.status_code==200 and restored_chat.json()['title']=='Synthetic protected backup conversation' and restored_chat.json()['messages'][0]['content']=='synthetic protected version phrase'
    assert restored_chat.json()['meta']['notes']=='SYNTHETIC_PRIVATE_NOTE_MARKER'
    assert restored_chat.json()['meta']['summary']=='Synthetic private summary'
    assert restored_chat.json()['meta']['preferred_model']=='llama3.2'
    restored_versions=api.get(P+f"/chats/{chat['id']}/versions")
    assert restored_versions.status_code==200 and restored_versions.json()['versions'][0]['messages']==2

def test_version_restore_conflict_and_bookmark_bounds(api):
    c=create(api);i=c['id'];assert organize(api,c,bookmarks=[99]).status_code==422
    r=api.put(P+'/chats/'+i,json={'title':c['title'],'messages':[{'role':'user','content':'new message'}],'revision':c['revision'],'meta':c['meta']});assert r.status_code==200
    v=api.get(P+'/chats/'+i+'/versions').json()['versions'][0]
    assert api.post(P+'/chats/'+i+'/versions/'+v['id']+'/restore',json={'revision':c['revision']}).status_code==409
    other=create(api,'Other');assert api.post(P+'/chats/'+other['id']+'/versions/'+v['id']+'/restore',json={'revision':other['revision']}).status_code==404

def test_stable_bookmark_migrates_from_legacy_index_and_metadata_stays_bounded(api):
    c=create(api,meta={'bookmarks':[1]});ident=c['id'];stable=c['messages'][1]['id']
    assert c['meta']['bookmark_ids']==[stable]
    migrated=api.put(P+f'/chats/{ident}/organize',json={'title':c['title'],'tags':c['tags'],'revision':c['revision'],'meta':c['meta']})
    assert migrated.status_code==200 and migrated.json()['meta']['bookmarks']==[]
    assert migrated.json()['meta']['bookmark_ids']==[stable]
    header=api.get(P+f'/chats/{ident}',params={'include_messages':'false'}).json()
    assert header['message_count']==2 and header['messages']==[] and header['meta']['bookmark_ids']==[stable]
    target=api.get(P+f'/chats/{ident}/messages/{stable}').json()
    assert target['ordinal']==1 and target['message']['id']==stable

def test_incremental_append_is_revision_checked_and_idempotent(api):
    c=create(api);ident=c['id'];user_id=str(uuid.uuid4());assistant_id=str(uuid.uuid4())
    body={'revision':c['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),'messages':[{'id':user_id,'role':'user','content':'continue'},{'id':assistant_id,'role':'assistant','content':'continued','parent_id':user_id}]}
    first=api.post(P+f'/chats/{ident}/messages/append',json=body)
    assert first.status_code==200 and first.json()['message_count']==4 and len(first.json()['messages'])==2
    retry=api.post(P+f'/chats/{ident}/messages/append',json=body)
    assert retry.status_code==200 and retry.json()['revision']==first.json()['revision']
    assert api.get(P+f'/chats/{ident}/messages',params={'offset':0,'limit':20}).json()['total']==4
    stale={**body,'idempotency_key':str(uuid.uuid4()),'expected_count':4}
    assert api.post(P+f'/chats/{ident}/messages/append',json=stale).status_code==409

def test_incremental_append_persists_assistant_provider_in_row_and_provenance_index(api):
    chat=create(api);ident=chat['id'];assistant_id=str(uuid.uuid4())
    meta={**chat['meta'],'provenance':{**chat['meta']['provenance'],'2':{'provider':'local','model':'qwen2.5:0.5b-instruct'}}}
    appended=api.post(P+f'/chats/{ident}/messages/append',json={
        'revision':chat['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),'meta':meta,
        'messages':[{'id':assistant_id,'role':'assistant','content':'Local split response.','parent_id':chat['messages'][0]['id'],'provider':'local','model':'qwen2.5:0.5b-instruct'}],
    })
    assert appended.status_code==200,appended.text
    assert appended.json()['meta']['provenance']['2']=={'provider':'local','model':'qwen2.5:0.5b-instruct'}
    page=api.get(P+f'/chats/{ident}/messages',params={'offset':2,'limit':2}).json()
    assert page['messages']==[{'id':assistant_id,'created':page['messages'][0]['created'],'role':'assistant','content':'Local split response.','parent_id':chat['messages'][0]['id'],'provider':'local','model':'qwen2.5:0.5b-instruct'}]

def test_incremental_edit_preserves_older_pages_bookmarks_and_original_branch(api):
    messages=[{'id':str(uuid.uuid4()),'role':'user' if i%2==0 else 'assistant','content':f'message {i}'} for i in range(130)]
    created=api.post(P+'/chats',json={'title':'Edit branch','messages':messages,'meta':{'bookmarks':[5,105]}})
    assert created.status_code==201,created.text
    chat=created.json();ident=chat['id'];edited_id=messages[54]['id']
    keep_bookmark=chat['meta']['bookmark_ids'][0];removed_bookmark=chat['meta']['bookmark_ids'][1]
    edit={'revision':chat['revision'],'content':'updated question','idempotency_key':str(uuid.uuid4())}
    result=api.patch(P+f'/chats/{ident}/messages/{edited_id}',json=edit)
    assert result.status_code==200,result.text
    data=result.json();assert data['message_count']==55 and data['offset']==50
    retry=api.patch(P+f'/chats/{ident}/messages/{edited_id}',json=edit);assert retry.status_code==200 and retry.json()==data
    assert [m['id'] for m in data['messages']]==[m['id'] for m in messages[50:55]]
    assert data['messages'][-1]['content']=='updated question'
    assert data['meta']['bookmark_ids']==[keep_bookmark]
    canonical=api.get(P+f'/chats/{ident}').json()
    assert [m['id'] for m in canonical['messages']]==[m['id'] for m in messages[:55]]
    assert canonical['messages'][54]['content']=='updated question'
    assert chat_workspace_context(ident,'updated question')[-1]=={'role':'user','content':'updated question'}
    assert sum(m=={'role':'user','content':'updated question'} for m in chat_workspace_context(ident,'updated question'))==1
    versions=api.get(P+f'/chats/{ident}/versions').json()['versions'];assert len(versions)==1 and versions[0]['messages']==130
    restored=api.post(P+f"/chats/{ident}/versions/{versions[0]['id']}/restore",json={'revision':canonical['revision']})
    assert restored.status_code==200,restored.text
    assert [m['id'] for m in restored.json()['messages']]==[m['id'] for m in messages]
    assert restored.json()['messages'][54]['content']=='message 54'
    assert restored.json()['meta']['bookmark_ids']==[keep_bookmark,removed_bookmark]
    assert api.patch(P+f'/chats/{ident}/messages/{edited_id}',json={'revision':chat['revision'],'content':'stale','idempotency_key':str(uuid.uuid4())}).status_code==409

def test_message_edit_rejects_assistant_and_missing_ids(api):
    chat=create(api);ident=chat['id']
    assert api.patch(P+f"/chats/{ident}/messages/{chat['messages'][1]['id']}",json={'revision':chat['revision'],'content':'no','idempotency_key':str(uuid.uuid4())}).status_code==422
    assert api.patch(P+f"/chats/{ident}/messages/{uuid.uuid4()}",json={'revision':chat['revision'],'content':'no','idempotency_key':str(uuid.uuid4())}).status_code==404

def test_fork_import_and_merge_preserve_bookmarks_with_stable_ids(api):
    source_messages=[
        {'id':str(uuid.uuid4()),'role':'user','content':'first'},
        {'id':str(uuid.uuid4()),'role':'assistant','content':'reply','parent_id':''},
        {'id':str(uuid.uuid4()),'role':'user','content':'second'},
        {'id':str(uuid.uuid4()),'role':'assistant','content':'later'},
    ]
    source=api.post(P+'/chats',json={'title':'Source','messages':source_messages,'meta':{'bookmarks':[1,3]}}).json()
    original_bookmarks=source['meta']['bookmark_ids']
    forked=api.post(P+f"/chats/{source['id']}/fork",json={'title':'Prefix','through':2})
    assert forked.status_code==201,forked.text
    assert forked.json()['meta']['bookmark_ids']==original_bookmarks[:1]
    assert {m['id'] for m in forked.json()['messages']} >= set(forked.json()['meta']['bookmark_ids'])

    imported=api.post(P+'/import',json={'version':1,'title':'Imported','messages':source['messages'],'meta':source['meta']})
    assert imported.status_code==201,imported.text
    imported_chat=imported.json()
    imported_ids={m['id'] for m in imported_chat['messages']}
    assert not imported_ids.intersection(m['id'] for m in source['messages'])
    assert set(imported_chat['meta']['bookmark_ids'])==set(imported_ids).intersection(imported_chat['meta']['bookmark_ids'])
    assert len(imported_chat['meta']['bookmark_ids'])==2
    assert all(m['parent_id'] in imported_ids or not m['parent_id'] for m in imported_chat['messages'])

    left=create(api,'Left',meta={'bookmark_ids':[]})
    right=create(api,'Right',meta={'bookmark_ids':[]})
    for chat in (left,right):
        detail=api.get(P+f"/chats/{chat['id']}").json()
        organized=api.put(P+f"/chats/{chat['id']}/organize",json={'title':chat['title'],'tags':chat['tags'],'revision':detail['revision'],'meta':{**detail['meta'],'bookmark_ids':[detail['messages'][0]['id']]}})
        assert organized.status_code==200,organized.text
    merged=api.post(P+f"/chats/{left['id']}/merge",json={'other':right['id'],'title':'Merged'})
    assert merged.status_code==201,merged.text
    merged_chat=merged.json();merged_ids={m['id'] for m in merged_chat['messages']}
    assert len(merged_ids)==4
    assert len(merged_chat['meta']['bookmark_ids'])==2
    assert set(merged_chat['meta']['bookmark_ids'])<=merged_ids
    assert not merged_ids.intersection(m['id'] for m in left['messages']+right['messages'])

def test_model_context_is_bounded_and_assembled_from_saved_history(api):
    payload={'title':'Canonical','messages':[{'role':'user' if i%2==0 else 'assistant','content':f'canonical {i}'} for i in range(100)]}
    chat=api.post(P+'/chats',json=payload).json()
    context=chat_workspace_context(chat['id'],'current prompt')
    assert len(context)==40 and context[0]['content']=='canonical 61'
    assert context[-2]['content']=='canonical 99' and context[-1]=={'role':'user','content':'current prompt'}

def test_hidden_archive_from_legacy_global_search(api):
    c=create(api,'Secret conversation');c=organize(api,c,deleted=True).json()
    assert not api.get('/api/setup/navigation/search',params={'query':'Secret conversation'}).json()['records']
    assert api.get('/api/setup/records',params={'module':'memory','record_id':c['id']}).status_code==404
    assert api.delete('/api/setup/records/'+c['id']).status_code==409

def test_scope_model_override_and_cloud_rejection(api,monkeypatch):
    from backend import ai_setup
    f=folder(api,'Allowed');other=folder(api,'Forbidden');c=create(api,meta={'folder':f['id']})
    pref=api.get('/api/setup/preferences').json();pref['context_enabled']=True;api.put('/api/setup/preferences',json=pref)
    seen=[]
    async def fake(method,path,**kw):
        if path=='/api/tags':return {'models':[{'name':'local:3b'}]}
        seen.append(kw['json']);return {'message':{'content':'done'}}
    monkeypatch.setattr(main,'ollama_request',fake);monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(ai_setup,'selection',lambda:ai_setup.Selection(provider='openai',model='cloud',cloud_allowed=True))
    async def fail(*a,**kw):pytest.fail('Unexpected cloud request')
    monkeypatch.setattr(ai_setup,'cloud_chat',fail)
    p={'messages':[{'role':'user','content':'question'}],'workspace_chat_id':c['id'],'use_local_context':True}
    assert api.post('/api/chat',json=p).status_code==403
    r=api.post('/api/chat',json={**p,'local_model':'local:3b'});assert r.status_code==200,r.text
    assert r.json()['provider']=='local' and r.json()['model']=='local:3b' and r.json()['context_sources']==[f['id']]
    assert r.json()['context_citations']==[{'id':f['id'],'title':'Allowed','kind':'folder_instructions'}]
    assert r.json()['context_window_messages']==3
    assert r.json()['context_profile_included'] is False
    assert 'Project Allowed' in seen[-1]['messages'][0]['content'] and 'Forbidden' not in seen[-1]['messages'][0]['content']
    assert api.post('/api/chat',json={**p,'local_model':'not-installed'}).status_code==409
    assert api.post('/api/chat',json={'messages':p['messages'],'local_only':True}).status_code==403
    r=api.post('/api/chat',json={'messages':p['messages'],'workspace_folder_id':f['id'],'local_model':'local:3b','use_local_context':True});assert r.status_code==200 and r.json()['context_sources']==[f['id']]
    assert r.json()['context_citations']==[{'id':f['id'],'title':'Allowed','kind':'folder_instructions'}]

def test_preferences_import_merge_and_unlink(api):
    assert api.get(P+'/preferences').json()=={'auto_save':False,'draft_recovery':False,'restore_tabs':False}
    assert api.put(P+'/preferences',json={'auto_save':True,'draft_recovery':False}).status_code==200
    assert api.get(P+'/preferences').json()['auto_save'] is True
    p=link(api,'project','Project');c=create(api,meta={'project':p});other=create(api,'Other')
    assert api.post(P+'/chats/'+c['id']+'/merge',json={'other':other['id'],'title':'Combined'}).status_code==409
    assert api.delete('/api/setup/records/'+p).status_code==200
    c=api.get(P+'/chats/'+c['id']).json();assert c['meta']['project']==''
    r=api.post(P+'/chats/'+c['id']+'/merge',json={'other':other['id'],'title':'Combined'});assert r.status_code==201 and len(r.json()['messages'])==4
    f=folder(api,'Original');payload={'version':1,'title':'Imported','messages':c['messages'],'meta':{**c['meta'],'folder':f['id'],'local_only':False}}
    r=api.post(P+'/import',json=payload);assert r.status_code==201 and not r.json()['meta']['folder'] and r.json()['meta']['local_only']

def test_durable_draft_recovery_is_opt_in_revision_checked_and_cleared(api):
    assert api.put(P+'/drafts/new',json={'content':'private draft','revision':''}).status_code==409
    assert api.put(P+'/preferences',json={'auto_save':False,'draft_recovery':True}).status_code==200
    created=api.put(P+'/drafts/new',json={'content':'new chat draft','revision':''})
    assert created.status_code==200 and created.json()['saved']
    with sp.db() as c:
        stored=c.execute('SELECT content FROM chat_drafts WHERE draft_id=?',('new',)).fetchone()[0]
    if os.name=='nt':
        assert stored.startswith('dpapi1.') and 'new chat draft' not in stored
    else:
        assert stored.startswith('plain1.') and 'new chat draft' not in stored
    assert api.get(P+'/drafts/new').json()['content']=='new chat draft'
    tab_a,tab_b=str(uuid.uuid4()),str(uuid.uuid4())
    assert api.put(P+f'/drafts/{tab_a}',json={'content':'tab A draft','independent':True}).status_code==200
    assert api.put(P+f'/drafts/{tab_b}',json={'content':'tab B draft','independent':True}).status_code==200
    assert api.get(P+f'/drafts/{tab_a}').json()['content']=='tab A draft'
    assert api.get(P+f'/drafts/{tab_b}').json()['content']=='tab B draft'
    chat=create(api,'Recoverable')
    saved=api.put(P+f"/drafts/{chat['id']}",json={'content':'saved chat draft','revision':chat['revision']})
    assert saved.status_code==200
    assert api.get(P+f"/drafts/{chat['id']}").json()['conflict'] is False
    append={'revision':chat['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),'messages':[{'role':'user','content':'next'}]}
    assert api.post(P+f"/chats/{chat['id']}/messages/append",json=append).status_code==200
    assert api.get(P+f"/drafts/{chat['id']}").json()['conflict'] is True
    assert api.put(P+'/preferences',json={'auto_save':False,'draft_recovery':False}).status_code==200
    assert api.get(P+'/drafts/new').json()['content']==''
    assert api.get(P+f"/drafts/{chat['id']}").json()['content']==''
    assert api.put(P+'/drafts/not-a-chat-id',json={'content':'no','revision':''}).status_code==422

def test_folder_name_is_indexed_updated_and_removed_from_search(api):
    created=api.post(P+'/folders',json={'name':'Synthetic cobalt observatory','color':'blue'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    result=api.get(P+'/search',params={'query':'cobalt observatory'}).json()
    folder_hits=[item for item in result['results'] if item.get('kind')=='folder']
    assert len(folder_hits)==1 and folder_hits[0]['folder_id']==folder_id
    assert '[cobalt]' in folder_hits[0]['excerpt']
    updated=api.put(P+f'/folders/{folder_id}',json={'name':'Synthetic amber archive','color':'amber'})
    assert updated.status_code==200,updated.text
    assert not any(item.get('kind')=='folder' for item in api.get(P+'/search',params={'query':'cobalt'}).json()['results'])
    renamed=api.get(P+'/search',params={'query':'amber archive'}).json()['results']
    assert any(item.get('kind')=='folder' and item['folder_id']==folder_id for item in renamed)
    assert api.delete(P+f'/folders/{folder_id}').status_code==200
    assert not any(item.get('kind')=='folder' for item in api.get(P+'/search',params={'query':'amber'}).json()['results'])

def test_folder_key_protection_lifecycle_is_explicit_and_empty_folder_only(api):
    created=api.post(P+'/folders',json={'name':'Synthetic protected empty folder'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    status=api.get(P+f'/folders/{folder_id}/key-protection')
    assert status.status_code==200 and status.json()['key_protection_configured'] is False
    assert status.json()['attachments_encrypted'] is False
    configured=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic recovery phrase'})
    assert configured.status_code==200,configured.text
    assert configured.json()['methods']==['passphrase']
    assert configured.json()['message_body_encryption'].startswith('AES-256-GCM')
    assert 'per-chat settings' in configured.json()['metadata_encryption'] and 'folder labels' in configured.json()['metadata_encryption']
    assert configured.json()['attachments_encrypted'] is True
    assert 'AES-256-GCM' in configured.json()['attachments_encryption'] and 'Legacy linked files' in configured.json()['attachments_encryption']
    status=api.get(P+f'/folders/{folder_id}/key-protection').json()
    assert status['key_protection_configured'] and status['unlocked']
    assert status['attachments_encrypted'] is True
    assert api.post(P+f'/folders/{folder_id}/lock').json()['locked']
    locked_status=api.get(P+f'/folders/{folder_id}/key-protection').json()
    assert locked_status['unlocked'] is False and locked_status['attachments_encrypted'] is True
    wrong=api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':'wrong recovery phrase'})
    assert wrong.status_code==403
    unlocked=api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':'synthetic recovery phrase'})
    assert unlocked.status_code==200 and unlocked.json()['unlocked']
    duplicate=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'another phrase'})
    assert duplicate.status_code==409

def test_folder_key_protection_refuses_existing_chat_assignment(api):
    created=api.post(P+'/folders',json={'name':'Synthetic occupied folder'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    saved=create(api,'Synthetic assigned chat',{'folder':folder_id})
    assert saved['meta']['folder']==folder_id
    rejected=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic phrase'})
    assert rejected.status_code==409

def test_dual_folder_key_protection_unlocks_with_either_method_through_api(api,monkeypatch):
    if os.name!='nt':pytest.skip('The dual DPAPI wrapper is available only on Windows.')
    monkeypatch.setattr(chat_workspace.chat_private,'_dpapi_protect',lambda key,entropy:b'test-dpapi:'+key+entropy)
    monkeypatch.setattr(chat_workspace.chat_private,'_dpapi_unprotect',lambda blob,entropy:blob[len(b'test-dpapi:'):-len(entropy)])
    created=api.post(P+'/folders',json={'name':'Synthetic dual-wrapper folder'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    configured=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'both','passphrase':'synthetic dual recovery phrase'})
    assert configured.status_code==200,configured.text
    assert configured.json()['methods']==['dpapi','passphrase']
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200

    passphrase_unlock=api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':'synthetic dual recovery phrase'})
    assert passphrase_unlock.status_code==200 and passphrase_unlock.json()['unlocked']
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200
    account_unlock=api.post(P+f'/folders/{folder_id}/unlock',json={'method':'dpapi'})
    assert account_unlock.status_code==200 and account_unlock.json()['unlocked']

def test_locked_private_folder_hides_chat_and_folder_metadata(api):
    created=api.post(P+'/folders',json={'name':'Synthetic private label','instructions':'synthetic secret instruction'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    assert api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic recovery phrase'}).status_code==200
    saved=create(api,'SYNTHETIC_PRIVATE_TITLE_MARKER',{'folder':folder_id})
    with chat_workspace.store() as c:
        private_row=c.execute('SELECT payload FROM records WHERE id=?',(saved['id'],)).fetchone()
        assert 'SYNTHETIC_PRIVATE_TITLE_MARKER' not in private_row['payload']
        assert json.loads(private_row['payload'])['title']=='Private conversation'
        assert json.loads(private_row['payload'])['private_metadata'].startswith('private1.')
        assert not c.execute('SELECT 1 FROM chat_info_fts WHERE chat_id=? AND chat_info_fts MATCH ?',(saved['id'],'SYNTHETIC_PRIVATE_TITLE_MARKER')).fetchone()
    library=api.get(P+'/library').json()
    assert any(item['id']==saved['id'] and item['title']=='SYNTHETIC_PRIVATE_TITLE_MARKER' for item in library['chats'])
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200
    locked=api.get(P+'/library').json()
    assert not any(item['id']==saved['id'] or item['title']=='SYNTHETIC_PRIVATE_TITLE_MARKER' for item in locked['chats'])
    folder=next(item for item in locked['folders'] if item['id']==folder_id)
    assert folder['name']=='Private folder (locked)' and folder['instructions']==''
    assert not any(item.get('chat_id')==saved['id'] or item.get('title')=='SYNTHETIC_PRIVATE_TITLE_MARKER' for item in api.get(P+'/search',params={'query':'SYNTHETIC_PRIVATE_TITLE_MARKER'}).json()['results'])
    assert not any(item.get('folder_id')==folder_id or item.get('title')=='Synthetic private label' for item in api.get(P+'/search',params={'query':'Synthetic private label'}).json()['results'])
    assert api.get(P+f"/chats/{saved['id']}",params={'include_messages':'false'}).status_code==423
    assert api.get('/api/setup/records',params={'module':'memory','record_id':saved['id']}).status_code==423
    assert api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':'synthetic recovery phrase'}).status_code==200
    unlocked=api.get(P+'/library').json()
    assert any(item['id']==saved['id'] and item['title']=='SYNTHETIC_PRIVATE_TITLE_MARKER' for item in unlocked['chats'])

def test_inherited_private_chat_metadata_stays_out_of_search_indexes(api):
    root=folder(api,'Synthetic inherited privacy root')
    phrase='synthetic inherited privacy recovery phrase'
    assert api.put(P+f"/folders/{root['id']}/key-protection",json={'method':'passphrase','passphrase':phrase}).status_code==200
    child=folder(api,'Synthetic inherited privacy child',root['id'])
    title='SYNTHETIC_INHERITED_PRIVATE_TITLE_2048'
    tags='SYNTHETIC_INHERITED_PRIVATE_TAG_2048'
    saved=create(api,title,{'folder':child['id']},tags=tags)

    with chat_workspace.store() as c:
        raw=json.loads(c.execute('SELECT payload FROM records WHERE id=?',(saved['id'],)).fetchone()['payload'])
        assert raw['title']=='Private conversation' and raw['tags']==''
        assert title not in json.dumps(raw) and tags not in json.dumps(raw)
        assert c.execute('SELECT 1 FROM chat_messages_fts WHERE chat_messages_fts MATCH ?',(title,)).fetchone() is None
        assert c.execute('SELECT 1 FROM chat_info_fts WHERE chat_info_fts MATCH ?',(title,)).fetchone() is None
        assert c.execute('SELECT 1 FROM chat_folder_fts WHERE chat_folder_fts MATCH ?',(child['name'],)).fetchone() is None

    rebuilt=api.post(P+'/search/rebuild')
    assert rebuilt.status_code==200,rebuilt.text
    assert api.get(P+'/search',params={'query':title}).json()['total']==0
    assert api.get(P+'/search',params={'query':tags}).json()['total']==0
    assert api.post(P+f"/folders/{root['id']}/lock").status_code==200
    locked=api.get(P+'/library').json()
    assert not any(item['id']==saved['id'] or title in json.dumps(item) for item in locked['chats'])
    assert api.post(P+f"/folders/{root['id']}/unlock",json={'method':'passphrase','passphrase':phrase}).status_code==200
    unlocked=api.get(P+'/library').json()
    restored=next(item for item in unlocked['chats'] if item['id']==saved['id'])
    assert restored['title']==title and restored['tags']==tags

def test_chat_scope_migration_rekeys_history_versions_and_recovery_drafts(api):
    source=folder(api,'Synthetic migration source')
    destination=folder(api,'Synthetic migration destination')
    plain=folder(api,'Synthetic migration unprotected target')
    for item,phrase in ((source,'synthetic source migration phrase'),(destination,'synthetic destination migration phrase')):
        configured=api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
        assert configured.status_code==200,configured.text
    saved=create(api,'Synthetic protected migration title',{'folder':source['id']},tags='synthetic-protected-tag')
    first=saved['messages'][0]
    edited=api.patch(P+f"/chats/{saved['id']}/messages/{first['id']}",json={
        'revision':saved['revision'],'content':'edited protected migration prompt','idempotency_key':str(uuid.uuid4())})
    assert edited.status_code==200,edited.text
    current=api.get(P+f"/chats/{saved['id']}").json()
    assert api.put(P+'/preferences',json={'draft_recovery':True}).status_code==200
    draft_id=str(uuid.uuid4())
    draft=api.put(P+f'/drafts/{draft_id}',json={'content':'synthetic migration draft','chat_id':saved['id'],'revision':current['revision']})
    assert draft.status_code==200,draft.text

    def move(chat,target_folder):
        metadata=dict(chat['meta']);metadata['folder']=target_folder
        return api.put(P+f"/chats/{saved['id']}/organize",json={
            'title':chat['title'],'tags':chat['tags'],'revision':chat['revision'],'meta':metadata})

    moved_out=move(current,plain['id'])
    assert moved_out.status_code==200,moved_out.text
    plain_chat=api.get(P+f"/chats/{saved['id']}").json()
    assert plain_chat['title']=='Synthetic protected migration title'
    assert plain_chat['tags']=='synthetic-protected-tag'
    assert plain_chat['messages'][0]['content']=='edited protected migration prompt'
    assert api.get(P+f'/drafts/{draft_id}').json()['content']=='synthetic migration draft'
    version_list=api.get(P+f"/chats/{saved['id']}/versions").json()['versions']
    assert len(version_list)==1 and version_list[0]['messages']==2
    with chat_workspace.store() as c:
        version=c.execute('SELECT payload FROM chat_versions WHERE chat_id=?',(saved['id'],)).fetchone()['payload']
        message=c.execute('SELECT content FROM chat_messages WHERE chat_id=? ORDER BY ordinal LIMIT 1',(saved['id'],)).fetchone()['content']
        assert not version.startswith('private1.') and message=='edited protected migration prompt'

    moved_back=move(plain_chat,destination['id'])
    assert moved_back.status_code==200,moved_back.text
    protected_chat=api.get(P+f"/chats/{saved['id']}").json()
    assert protected_chat['title']=='Synthetic protected migration title'
    assert protected_chat['tags']=='synthetic-protected-tag'
    assert protected_chat['messages'][0]['content']=='edited protected migration prompt'
    assert api.get(P+f'/drafts/{draft_id}').json()['content']=='synthetic migration draft'
    assert api.get(P+f"/chats/{saved['id']}/versions").json()['versions'][0]['messages']==2
    with chat_workspace.store() as c:
        version=c.execute('SELECT payload FROM chat_versions WHERE chat_id=?',(saved['id'],)).fetchone()['payload']
        message=c.execute('SELECT content FROM chat_messages WHERE chat_id=? ORDER BY ordinal LIMIT 1',(saved['id'],)).fetchone()['content']
        record=json.loads(c.execute('SELECT payload FROM records WHERE id=?',(saved['id'],)).fetchone()['payload'])
        assert version.startswith('private1.') and 'edited protected migration prompt' not in message
        assert 'Synthetic protected migration title' not in json.dumps(record)
        assert c.execute("SELECT 1 FROM chat_messages_fts WHERE chat_messages_fts MATCH 'edited protected migration prompt'").fetchone() is None
        assert c.execute("SELECT 1 FROM chat_info_fts WHERE chat_info_fts MATCH 'Synthetic protected migration title'").fetchone() is None
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'

def test_protected_inference_recovery_input_uses_folder_key_and_migrates_with_scope(api):
    source=folder(api,'Synthetic inference-input source')
    destination=folder(api,'Synthetic inference-input destination')
    plain=folder(api,'Synthetic inference-input ordinary')
    for item,phrase in ((source,'synthetic inference-input source phrase'),(destination,'synthetic inference-input destination phrase')):
        configured=api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
        assert configured.status_code==200,configured.text
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    prompt='SYNTHETIC_PROTECTED_RECOVERY_PROMPT_5D71'
    saved=api.post(P+'/chats',json={'title':'Synthetic recovery-input scope','messages':[{'id':user_id,'role':'user','content':prompt}],'meta':{'folder':source['id'],'auto_save':'always'}})
    assert saved.status_code==201,saved.text
    chat=saved.json()
    assert chat_workspace.begin_inference_request(request_id,chat['id'],'runtime-private','llama3.2:latest','local',user_id,prompt)['status']=='running'
    assert chat_workspace.finish_inference_request(request_id,'runtime-private','failed',error='synthetic retryable failure')

    with chat_workspace.store() as c:
        raw=c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['request_input']
        assert raw.startswith('private1.') and prompt not in raw
        assert chat_workspace.reveal_inference_recovery_input(c,source['id'],request_id,raw)==prompt
    assert api.post(P+f"/folders/{source['id']}/lock").status_code==200
    locked_retry=api.post('/api/chat/requests/'+request_id+'/retry')
    assert locked_retry.status_code==423,locked_retry.text
    assert api.post(P+f"/folders/{source['id']}/unlock",json={'method':'passphrase','passphrase':'synthetic inference-input source phrase'}).status_code==200

    # Existing protected rows used the older request-bound device wrapper. An
    # authorized retry read upgrades that value to the folder-key envelope.
    legacy=chat_workspace.chat_private.protect_inference_recovery_input(request_id,prompt)
    with chat_workspace.store(True) as c:
        c.execute('UPDATE chat_inference_requests SET request_input=? WHERE request_id=?',(legacy,request_id))
    recovered=chat_workspace.prepare_inference_retry(request_id)
    assert recovered['request_input']==prompt and recovered['chat_id']==chat['id']
    with chat_workspace.store() as c:
        raw=c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['request_input']
        assert raw.startswith('private1.') and prompt not in raw

    def move(current,target):
        metadata=dict(current['meta']);metadata['folder']=target
        return api.put(P+f"/chats/{chat['id']}/organize",json={'title':current['title'],'tags':current['tags'],'revision':current['revision'],'meta':metadata})
    moved_out=move(api.get(P+f"/chats/{chat['id']}").json(),plain['id'])
    assert moved_out.status_code==200,moved_out.text
    with chat_workspace.store() as c:
        raw=c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['request_input']
        assert raw.startswith(('dpapiq1.','plainq1.')) and prompt not in raw
        assert chat_workspace.reveal_inference_recovery_input(c,'',request_id,raw)==prompt

    moved_back=move(moved_out.json(),destination['id'])
    assert moved_back.status_code==200,moved_back.text
    with chat_workspace.store() as c:
        raw=c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['request_input']
        assert raw.startswith('private1.') and prompt not in raw
        assert chat_workspace.reveal_inference_recovery_input(c,destination['id'],request_id,raw)==prompt
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'

def test_chat_scope_migration_reencrypts_private_attachments_between_protected_folders(api):
    source=folder(api,'Synthetic attachment migration source')
    destination=folder(api,'Synthetic attachment migration destination')
    for item,phrase in ((source,'synthetic attachment source phrase'),(destination,'synthetic attachment destination phrase')):
        configured=api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
        assert configured.status_code==200,configured.text
    saved=create(api,'Synthetic private attachment migration',{'folder':source['id']})
    content=b'SYNTHETIC_PRIVATE_ATTACHMENT_SCOPE_MIGRATION_CANARY'
    uploaded=api.post(f"/api/setup/chat-private/chats/{saved['id']}/files",files={'file':('synthetic-scope.txt',content,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment=uploaded.json()
    with chat_workspace.store() as c:
        row=c.execute('SELECT * FROM private_attachments WHERE id=?',(attachment['id'],)).fetchone()
        old_storage=row['storage_name'];old_path=sp.attachment_path(old_storage)
        old_blob=old_path.read_bytes()
        assert row['folder_id']==source['id'] and content not in old_blob
    metadata=dict(saved['meta']);metadata['folder']=destination['id']
    moved=api.put(P+f"/chats/{saved['id']}/organize",json={'title':saved['title'],'tags':saved['tags'],'revision':saved['revision'],'meta':metadata})
    assert moved.status_code==200,moved.text
    with chat_workspace.store() as c:
        row=c.execute('SELECT * FROM private_attachments WHERE id=?',(attachment['id'],)).fetchone()
        assert row['chat_id']==saved['id'] and row['folder_id']==destination['id']
        assert row['storage_name']!=old_storage and row['metadata']!=attachment.get('metadata')
        new_blob=sp.attachment_path(row['storage_name']).read_bytes()
        assert content not in new_blob
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
    assert not old_path.exists()
    assert api.get(f"/api/setup/chat-private/files/{attachment['id']}/download").content==content
    assert api.post(P+f"/folders/{source['id']}/lock").status_code==200
    assert api.get(f"/api/setup/chat-private/files/{attachment['id']}/download").content==content
    assert api.post(P+f"/folders/{destination['id']}/lock").status_code==200
    assert api.get(f"/api/setup/chat-private/files/{attachment['id']}/download").status_code==423

def test_chat_scope_migration_rejects_corrupt_private_attachment_without_changing_scope(api):
    source=folder(api,'Synthetic corrupt attachment source')
    destination=folder(api,'Synthetic corrupt attachment destination')
    for item,phrase in ((source,'synthetic corrupt source phrase'),(destination,'synthetic corrupt destination phrase')):
        configured=api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
        assert configured.status_code==200,configured.text
    saved=create(api,'Synthetic corrupt private attachment migration',{'folder':source['id']})
    uploaded=[]
    for filename,payload in (('synthetic-valid-first.txt',b'SYNTHETIC-FIRST-CONTENT'),('synthetic-corrupt-second.txt',b'SYNTHETIC-SECOND-CONTENT')):
        response=api.post(f"/api/setup/chat-private/chats/{saved['id']}/files",files={'file':(filename,payload,'text/plain')})
        assert response.status_code==201,response.text
        uploaded.append(response.json())
    with chat_workspace.store() as c:
        rows=c.execute('SELECT id,storage_name FROM private_attachments WHERE chat_id=? ORDER BY id',(saved['id'],)).fetchall()
        original_names={row['storage_name'] for row in rows}
        path=sp.attachment_path(rows[-1]['storage_name'])
    path.write_bytes(b'corrupt encrypted bytes')
    metadata=dict(saved['meta']);metadata['folder']=destination['id']
    moved=api.put(P+f"/chats/{saved['id']}/organize",json={'title':saved['title'],'tags':saved['tags'],'revision':saved['revision'],'meta':metadata})
    assert moved.status_code==409,moved.text
    current=api.get(P+f"/chats/{saved['id']}").json()
    assert current['meta']['folder']==source['id']
    assert current['messages']==saved['messages']
    with chat_workspace.store() as c:
        rows=c.execute('SELECT id,folder_id,storage_name FROM private_attachments WHERE chat_id=? ORDER BY id',(saved['id'],)).fetchall()
        assert all(row['folder_id']==source['id'] for row in rows)
        assert {row['storage_name'] for row in rows}==original_names
    assert {path.name for path in (sp.ROOT/'attachments').iterdir()}==original_names

def test_chat_scope_migration_refuses_linked_master_chat_workflows(api):
    from backend import master_chat
    protected=folder(api,'Synthetic master migration protected target')
    assert api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic master migration phrase'}).status_code==200
    saved=create(api,'Synthetic Master-linked ordinary conversation')
    workflow_id=str(uuid.uuid4())
    request_id=str(uuid.uuid4())
    with chat_workspace.store(True) as c:
        master_chat.ensure_tables(c)
        now=sp.now()
        c.execute('INSERT INTO master_workflows(id,objective,model,status,created,updated) VALUES (?,?,?,?,?,?)',(workflow_id,'synthetic workflow','local:test','ready',now,now))
        c.execute('INSERT INTO master_workflow_steps(workflow_id,step_index,chat_id,status,request_id,subtask,updated) VALUES (?,?,?,?,?,?,?)',(workflow_id,0,saved['id'],'pending',request_id,'synthetic delegated task',now))
    current=api.get(P+f"/chats/{saved['id']}").json()
    metadata=dict(current['meta']);metadata['folder']=protected['id']
    moved=api.put(P+f"/chats/{saved['id']}/organize",json={'title':current['title'],'tags':current['tags'],'revision':current['revision'],'meta':metadata})
    assert moved.status_code==409 and 'Master Chat workflow references' in moved.json()['detail']
    unchanged=api.get(P+f"/chats/{saved['id']}").json()
    assert unchanged['meta']['folder']=='' and unchanged['messages']==saved['messages']
    with chat_workspace.store() as c:
        row=c.execute('SELECT chat_id FROM master_workflow_steps WHERE workflow_id=?',(workflow_id,)).fetchone()
        assert row['chat_id']==saved['id']
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'

def test_chat_scope_migration_refuses_legacy_knowledge_attachment_without_mutation(api):
    protected=folder(api,'Synthetic linked-file migration target')
    assert api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic linked-file migration phrase'}).status_code==200
    saved=create(api,'Synthetic linked-file migration source')
    content=b'SYNTHETIC_LINKED_FILE_SCOPE_MIGRATION_CONTENT'
    uploaded=api.post('/api/setup/files',files={'file':('synthetic-linked-migration.txt',content,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment_id=uploaded.json()['id']
    file_id=uploaded.json()['record_id']
    current=api.get(P+f"/chats/{saved['id']}").json()
    metadata={**current['meta'],'linked_files':[file_id]}
    linked=api.put(P+f"/chats/{saved['id']}/organize",json={
        'title':current['title'],'tags':current['tags'],'revision':current['revision'],'meta':metadata})
    assert linked.status_code==200,linked.text
    before=api.get(P+f"/chats/{saved['id']}").json()
    file_before=api.get('/api/setup/files/'+attachment_id+'/download')
    assert file_before.status_code==200 and file_before.content==content
    with chat_workspace.store() as c:
        linked_payload_before=c.execute('SELECT payload FROM records WHERE id=?',(file_id,)).fetchone()['payload']

    next_meta={**before['meta'],'folder':protected['id']}
    moved=api.put(P+f"/chats/{saved['id']}/organize",json={
        'title':before['title'],'tags':before['tags'],'revision':before['revision'],'meta':next_meta})
    assert moved.status_code==409 and 'Remove linked attachments' in moved.json()['detail']

    after=api.get(P+f"/chats/{saved['id']}").json()
    assert after['meta']['folder']=='' and after['meta']['linked_files']==[file_id]
    assert after['messages']==before['messages'] and after['revision']==before['revision']
    assert api.get('/api/setup/files/'+attachment_id+'/download').content==content
    with chat_workspace.store() as c:
        row=c.execute('SELECT payload FROM records WHERE id=?',(saved['id'],)).fetchone()
        linked_row=c.execute('SELECT payload FROM records WHERE id=?',(file_id,)).fetchone()
        assert row and json.loads(row['payload'])['content']=='[]'
        assert linked_row and linked_row['payload']==linked_payload_before
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]

def test_protected_inference_errors_are_sealed_and_migrate_with_the_chat(api):
    protected=folder(api,'Synthetic inference error protection')
    assert api.put(P+f"/folders/{protected['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic inference error phrase'}).status_code==200
    saved=create(api,'Synthetic protected inference error',{'folder':protected['id']})
    request_id=str(uuid.uuid4())
    assert chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-error','local:test','local')['status']=='running'
    error='SYNTHETIC_PROVIDER_ERROR_MARKER'
    assert chat_workspace.finish_inference_request(request_id,'runtime-error','failed',error=error)
    with chat_workspace.store() as c:
        raw=c.execute('SELECT error FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['error']
        assert raw.startswith('private1.') and error not in raw
    listed=api.get(P+f"/chats/{saved['id']}/requests").json()['requests'][0]
    assert listed['error']==error
    with chat_workspace.store(True) as c:c.execute('UPDATE chat_inference_requests SET error=? WHERE request_id=?',(error,request_id))
    legacy=api.get(P+f"/chats/{saved['id']}/requests").json()['requests'][0]
    assert legacy['error']==error
    with chat_workspace.store() as c:
        upgraded=c.execute('SELECT error FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['error']
        assert upgraded.startswith('private1.') and error not in upgraded

    def move(chat,target):
        metadata=dict(chat['meta']);metadata['folder']=target
        return api.put(P+f"/chats/{saved['id']}/organize",json={'title':chat['title'],'tags':chat['tags'],'revision':chat['revision'],'meta':metadata})
    current=api.get(P+f"/chats/{saved['id']}").json()
    moved_out=move(current,'')
    assert moved_out.status_code==200,moved_out.text
    with chat_workspace.store() as c:
        assert c.execute('SELECT error FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['error']==error
    moved_back=move(moved_out.json(),protected['id'])
    assert moved_back.status_code==200,moved_back.text
    with chat_workspace.store() as c:
        raw=c.execute('SELECT error FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()['error']
        assert raw.startswith('private1.') and error not in raw
    listed=api.get(P+f"/chats/{saved['id']}/requests").json()['requests'][0]
    assert listed['error']==error

def test_protected_folder_can_be_deleted_after_moving_its_chat_scope(api):
    from backend import chat_private
    source=folder(api,'Synthetic protected folder to delete')
    destination=folder(api,'Synthetic protected folder to retain')
    for item,phrase in ((source,'synthetic source deletion key'),(destination,'synthetic target deletion key')):
        configured=api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
        assert configured.status_code==200,configured.text
    saved=create(api,'Synthetic protected folder deletion conversation',{'folder':source['id']})
    current=api.get(P+f"/chats/{saved['id']}").json()
    metadata=dict(current['meta']);metadata['folder']=destination['id']
    moved=api.put(P+f"/chats/{saved['id']}/organize",json={'title':current['title'],'tags':current['tags'],'revision':current['revision'],'meta':metadata})
    assert moved.status_code==200,moved.text
    assert moved.json()['messages']==saved['messages']
    deleted=api.delete(P+f"/folders/{source['id']}")
    assert deleted.status_code==200,deleted.text
    assert chat_private.cached_unlocked_key(source['id']) is None
    retained=api.get(P+f"/chats/{saved['id']}")
    assert retained.status_code==200 and retained.json()['meta']['folder']==destination['id']
    assert retained.json()['messages']==saved['messages']
    with chat_workspace.store() as c:
        assert c.execute('SELECT 1 FROM chat_folders WHERE id=?',(source['id'],)).fetchone() is None
        assert c.execute('SELECT 1 FROM chat_folder_keys WHERE folder_id=?',(source['id'],)).fetchone() is None
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()

def test_legacy_private_title_is_migrated_after_folder_unlock(api):
    created=api.post(P+'/folders',json={'name':'Synthetic legacy metadata folder'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    assert api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic recovery phrase'}).status_code==200
    saved=create(api,'Synthetic legacy title',{'folder':folder_id})
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200
    # Recreate the on-disk shape left by versions before title/tag encryption.
    with sp.db() as c:
        payload=json.loads(c.execute('SELECT payload FROM records WHERE id=?',(saved['id'],)).fetchone()[0])
        payload.pop('private_metadata')
        payload['title']='Synthetic legacy title';payload['tags']='legacy-tag'
        c.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(payload),saved['id']))
    assert api.get(P+f"/chats/{saved['id']}",params={'include_messages':'false'}).status_code==423
    unlocked=api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':'synthetic recovery phrase'})
    assert unlocked.status_code==200
    visible=api.get(P+f"/chats/{saved['id']}",params={'include_messages':'false'})
    assert visible.status_code==200 and visible.json()['title']=='Synthetic legacy title'
    with sp.db() as c:
        payload=json.loads(c.execute('SELECT payload FROM records WHERE id=?',(saved['id'],)).fetchone()[0])
        assert payload['title']=='Private conversation' and payload['tags']==''
        assert payload['private_metadata'].startswith('private1.')

def test_private_folder_drafts_are_encrypted_and_require_unlocked_key(api):
    assert api.put(P+'/preferences',json={'draft_recovery':True}).status_code==200
    created=api.post(P+'/folders',json={'name':'Synthetic private draft folder'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    assert api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic recovery phrase'}).status_code==200
    saved=create(api,'Private draft owner',{'folder':folder_id})
    draft='private composer text'
    assert api.put(P+f"/drafts/{saved['id']}",json={'content':draft,'revision':saved['revision'],'chat_id':saved['id']}).status_code==200
    with chat_workspace.store() as c:
        row=c.execute('SELECT content,folder_id FROM chat_drafts WHERE draft_id=?',(saved['id'],)).fetchone()
        assert row['content'].startswith('private1.') and draft not in row['content'] and row['folder_id']==folder_id
    assert api.get(P+f"/drafts/{saved['id']}").json()['content']==draft
    assert api.put(P+'/drafts/new',json={'content':'new private draft','folder_id':folder_id,'independent':True}).status_code==200
    with chat_workspace.store() as c:
        assert c.execute('SELECT content FROM chat_drafts WHERE draft_id=?',('new',)).fetchone()[0].startswith('private1.')
    assert api.delete(P+f'/folders/{folder_id}').status_code==409
    assert api.post(P+f'/folders/{folder_id}/lock').status_code==200
    assert api.get(P+f"/drafts/{saved['id']}").status_code==423
    assert api.get(P+'/drafts/new').status_code==423
    assert api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':'synthetic recovery phrase'}).status_code==200
    assert api.get(P+f"/drafts/{saved['id']}").json()['content']==draft
    assert api.get(P+'/drafts/new').json()['content']=='new private draft'

def test_key_protection_cannot_be_enabled_while_folder_recovery_drafts_exist(api):
    assert api.put(P+'/preferences',json={'draft_recovery':True}).status_code==200
    created=api.post(P+'/folders',json={'name':'Synthetic folder with pending draft'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    draft=api.put(P+'/drafts/new',json={'content':'Synthetic pending folder draft','folder_id':folder_id,'independent':True})
    assert draft.status_code==200,draft.text
    rejected=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic folder key phrase'})
    assert rejected.status_code==409 and 'recoverable drafts' in rejected.json()['detail']
    assert api.get(P+'/drafts/new').json()['content']=='Synthetic pending folder draft'
    assert api.delete(P+'/drafts/new').status_code==200

def test_key_protected_folder_encrypts_canonical_messages_and_versions(api):
    created=api.post(P+'/folders',json={'name':'Synthetic encrypted message folder'})
    assert created.status_code==201,created.text
    folder_id=created.json()['id']
    phrase='synthetic message encryption phrase'
    assert api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':phrase}).status_code==200
    marker='PRIVATE_CANONICAL_MESSAGE_71A9'
    chat=create(api,'Synthetic encrypted message chat',{'folder':folder_id})
    chat_id=chat['id'];message_id=chat['messages'][0]['id']
    with chat_workspace.store() as c:
        raw=c.execute('SELECT content FROM chat_messages WHERE chat_id=? AND message_id=?',(chat_id,message_id)).fetchone()['content']
        assert raw.startswith('v1.') and marker not in raw
        assert c.execute("SELECT COUNT(*) FROM chat_info_fts WHERE chat_info_fts MATCH ?",('"encrypted message chat"',)).fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM chat_folder_fts WHERE chat_folder_fts MATCH ?",('"encrypted message folder"',)).fetchone()[0]==0
    assert api.get(P+f'/chats/{chat_id}').json()['messages'][0]['content']=='hello there'
    assert api.get(P+f'/chats/{chat_id}/messages',params={'limit':2}).json()['messages'][0]['content']=='hello there'
    assert chat_workspace.inference_context(chat_id,'hello there')[0]['content']=='hello there'
    assert api.get(P+'/search',params={'query':marker}) .json()['total']==0
    with chat_workspace.store() as c:
        assert c.execute("SELECT COUNT(*) FROM chat_messages_fts WHERE chat_messages_fts MATCH ?",(marker,)).fetchone()[0]==0
    edited=api.patch(P+f"/chats/{chat_id}/messages/{message_id}",json={'revision':chat['revision'],'content':marker,'idempotency_key':str(uuid.uuid4())})
    assert edited.status_code==200,edited.text
    assert edited.json()['messages'][0]['content']==marker
    versions=api.get(P+f'/chats/{chat_id}/versions')
    assert versions.status_code==200 and versions.json()['versions'][0]['messages']==2
    marked_meta=edited.json()['meta'];marked_meta['bookmark_ids']=[message_id]
    organized=api.put(P+f'/chats/{chat_id}/organize',json={'title':chat['title'],'tags':chat['tags'],'revision':edited.json()['revision'],'meta':marked_meta})
    assert organized.status_code==200,organized.text
    bookmarked=api.get(P+'/library',params={'view':'bookmarked'}).json()['chats']
    assert next(chat for chat in bookmarked if chat['id']==chat_id)['bookmarked_messages'][0]['excerpt']==marker
    exported=api.post(P+f'/chats/{chat_id}/messages/{message_id}/export',json={'format':'txt'})
    assert exported.status_code==403
    with chat_workspace.store() as c:
        version_payload=c.execute('SELECT payload FROM chat_versions WHERE chat_id=?',(chat_id,)).fetchone()['payload']
        raw=c.execute('SELECT content FROM chat_messages WHERE chat_id=? AND message_id=?',(chat_id,message_id)).fetchone()['content']
        assert version_payload.startswith('private1.') and marker not in version_payload
        assert raw.startswith('v1.') and marker not in raw
    append={'revision':organized.json()['revision'],'expected_count':1,'idempotency_key':str(uuid.uuid4()),'meta':organized.json()['meta'],'messages':[{'role':'assistant','content':'PRIVATE_APPEND_REPLY_71A9'}]}
    appended=api.post(P+f'/chats/{chat_id}/messages/append',json=append)
    assert appended.status_code==200,appended.text
    assert appended.json()['messages'][0]['content']=='PRIVATE_APPEND_REPLY_71A9'
    assert api.post(P+f'/chats/{chat_id}/messages/append',json=append).json()==appended.json()
    with chat_workspace.store() as c:
        stored_reply=c.execute('SELECT content FROM chat_messages WHERE chat_id=? AND ordinal=1',(chat_id,)).fetchone()['content']
        stored_idempotency=c.execute('SELECT result FROM chat_append_idempotency WHERE key=?',(append['idempotency_key'],)).fetchone()['result']
        assert stored_reply.startswith('v1.') and 'PRIVATE_APPEND_REPLY_71A9' not in stored_reply
        assert stored_idempotency.startswith('private1.') and 'PRIVATE_APPEND_REPLY_71A9' not in stored_idempotency
    version_id=versions.json()['versions'][0]['id']
    restored_version=api.post(P+f'/chats/{chat_id}/versions/{version_id}/restore',json={'revision':appended.json()['revision']})
    assert restored_version.status_code==200,restored_version.text
    assert restored_version.json()['messages'][0]['content']=='hello there'
    api.post(P+f'/folders/{folder_id}/lock')
    assert api.get(P+f'/chats/{chat_id}').status_code==423
    assert api.get(P+f'/chats/{chat_id}/messages').status_code==423
    assert api.post(P+f'/folders/{folder_id}/unlock',json={'method':'passphrase','passphrase':phrase}).status_code==200
    restored=api.get(P+f'/chats/{chat_id}')
    assert restored.status_code==200 and restored.json()['messages'][0]['content']=='hello there'
    rebuilt=api.post(P+'/search/rebuild')
    assert rebuilt.status_code==200 and rebuilt.json()['message_indexed']==0
    assert rebuilt.json()['conversation_indexed']==0 and rebuilt.json()['folder_indexed']==0
    assert api.get(P+'/search',params={'query':marker}).json()['total']==0

def test_protected_inference_recovery_result_and_inserted_reply_are_encrypted(api):
    folder_response=api.post(P+'/folders',json={'name':'Synthetic protected inference folder'})
    folder_id=folder_response.json()['id'];phrase='synthetic inference folder phrase'
    assert api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':phrase}).status_code==200
    user_id=str(uuid.uuid4())
    saved=api.post(P+'/chats',json={'title':'Synthetic recoverable private request','messages':[{'id':user_id,'role':'user','content':'private request prompt'}],'meta':{'folder':folder_id,'auto_save':'always'}})
    assert saved.status_code==201,saved.text
    request_id=str(uuid.uuid4());runtime_id=str(uuid.uuid4());reply='PRIVATE_INFERENCE_REPLY_2F1C'
    assert chat_workspace.begin_inference_request(request_id,saved.json()['id'],runtime_id,'llama3.2:latest','local',user_id,'private request prompt')['status']=='running'
    assert chat_workspace.finish_inference_request(request_id,runtime_id,'completed',{'reply':reply,'model':'llama3.2:latest'})
    with chat_workspace.store() as c:
        result=c.execute('SELECT result,request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        assert result['result'].startswith('private1.') and reply not in result['result']
        assert 'private request prompt' not in result['request_input']
    available=chat_workspace.get_inference_request(request_id,runtime_id)
    assert available['result']['reply']==reply
    recovered=api.post(P+f"/chats/{saved.json()['id']}/requests/{request_id}/recover")
    assert recovered.status_code==200,recovered.text
    assert recovered.json()['conversation']['message_count']==2
    with chat_workspace.store() as c:
        response_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'vaikunth-inference-response:'+request_id))
        stored=c.execute('SELECT content FROM chat_messages WHERE chat_id=? AND message_id=?',(saved.json()['id'],response_id)).fetchone()['content']
        assert stored.startswith('v1.') and reply not in stored

def test_search_index_rebuild_repairs_missing_fts_rows(api):
    folder=api.post(P+'/folders',json={'name':'Synthetic folder recovery lexical'})
    assert folder.status_code==201
    chat=create(api,'Search rebuild fixture')
    appended=api.post(P+f"/chats/{chat['id']}/messages/append",json={'revision':chat['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),'messages':[{'role':'user','content':'Synthetic message recovery unique 69172.'}]})
    assert appended.status_code==200,appended.text
    with chat_workspace.store(True) as c:
        c.execute("INSERT INTO chat_messages_fts(chat_messages_fts) VALUES('delete-all')")
        c.execute('DELETE FROM chat_info_fts')
        c.execute('DELETE FROM chat_folder_fts')
    assert api.get(P+'/search',params={'query':'message recovery unique 69172'}).json()['total']==0
    rebuilt=api.post(P+'/search/rebuild')
    assert rebuilt.status_code==200,rebuilt.text
    assert rebuilt.json()=={'message_indexed':3,'conversation_indexed':1,'folder_indexed':1,'attachment_indexed':0}
    result=api.get(P+'/search',params={'query':'message recovery unique 69172'}).json()
    assert result['total']==1 and result['results'][0]['kind']=='message'
    folder_result=api.get(P+'/search',params={'query':'folder recovery lexical'}).json()
    assert folder_result['total']==1 and folder_result['results'][0]['kind']=='folder'

def test_search_index_rebuild_repairs_attachment_fts_rows(api):
    chat=create(api,'Attachment FTS rebuild fixture')
    upload=api.post('/api/setup/files',files={'file':('attachment_rebuild_marker_81623.txt',b'synthetic searchable attachment','text/plain')})
    assert upload.status_code==201,upload.text
    file=upload.json();detail=api.get(P+f"/chats/{chat['id']}").json()
    linked={**detail['meta'],'linked_files':[file['record_id']]}
    assert api.put(P+f"/chats/{chat['id']}/organize",json={'title':detail['title'],'tags':detail['tags'],'revision':detail['revision'],'meta':linked}).status_code==200
    with chat_workspace.store(True) as c:c.execute('DELETE FROM chat_attachment_fts')
    query='attachment rebuild marker 81623'
    assert not [item for item in api.get(P+'/search',params={'query':query}).json()['results'] if item['kind']=='attachment']
    rebuilt=api.post(P+'/search/rebuild')
    assert rebuilt.status_code==200,rebuilt.text
    assert rebuilt.json()['attachment_indexed']==1
    hits=[item for item in api.get(P+'/search',params={'query':query}).json()['results'] if item['kind']=='attachment']
    assert len(hits)==1 and hits[0]['chat_id']==chat['id']

def test_provisioning_folder_key_purges_existing_plaintext_fts_rows(api):
    protected=folder(api,'Synthetic FTS purge folder')
    chat=create(api,'SYNTHETIC_PRIVATE_TITLE_8172',{'folder':''})
    # Model an existing/legacy chat association before folder protection was
    # enabled. The current public provisioning endpoint rejects this unsafe
    # migration; the DB trigger also protects restore and future migration paths.
    with chat_workspace.store(True) as c:
        meta=json.loads(c.execute('SELECT payload FROM chat_meta WHERE id=?',(chat['id'],)).fetchone()['payload'])
        meta['folder']=protected['id']
        c.execute('UPDATE chat_meta SET payload=? WHERE id=?',(json.dumps(meta),chat['id']))
        c.execute("UPDATE records SET payload=json_set(payload,'$.title',?) WHERE id=?",('SYNTHETIC_PRIVATE_TITLE_8172',chat['id']))
        message_row=c.execute('SELECT rowid,content FROM chat_messages WHERE chat_id=? LIMIT 1',(chat['id'],)).fetchone()
        c.execute("UPDATE chat_messages SET content='SYNTHETIC_PRIVATE_BODY_8172' WHERE rowid=?",(message_row['rowid'],))
        assert c.execute("SELECT COUNT(*) FROM chat_messages_fts WHERE chat_messages_fts MATCH 'SYNTHETIC_PRIVATE_BODY_8172'").fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM chat_info_fts WHERE chat_info_fts MATCH 'SYNTHETIC_PRIVATE_TITLE_8172'").fetchone()[0]==1
        c.execute('INSERT INTO chat_folder_keys(folder_id,envelope,created) VALUES (?,?,?)',(protected['id'],'{}',sp.now()))
        assert c.execute("SELECT COUNT(*) FROM chat_messages_fts WHERE chat_messages_fts MATCH 'SYNTHETIC_PRIVATE_BODY_8172'").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM chat_info_fts WHERE chat_info_fts MATCH 'SYNTHETIC_PRIVATE_TITLE_8172'").fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM chat_folder_fts WHERE folder_id=?',(protected['id'],)).fetchone()[0]==0

def test_provisioning_folder_key_rebuilds_fts_if_message_is_already_ciphertext(api):
    protected=folder(api,'Synthetic stale FTS folder')
    chat=create(api,'SYNTHETIC_STALE_PRIVATE_TITLE_8194')
    with chat_workspace.store(True) as c:
        meta=json.loads(c.execute('SELECT payload FROM chat_meta WHERE id=?',(chat['id'],)).fetchone()['payload'])
        meta['folder']=protected['id']
        c.execute('UPDATE chat_meta SET payload=? WHERE id=?',(json.dumps(meta),chat['id']))
        c.execute("UPDATE records SET payload=json_set(payload,'$.title',?) WHERE id=?",('SYNTHETIC_STALE_PRIVATE_TITLE_8194',chat['id']))
        message_row=c.execute('SELECT rowid FROM chat_messages WHERE chat_id=? LIMIT 1',(chat['id'],)).fetchone()
        c.execute("UPDATE chat_messages SET content='SYNTHETIC_STALE_PRIVATE_BODY_8194' WHERE rowid=?",(message_row['rowid'],))
        assert c.execute("SELECT COUNT(*) FROM chat_messages_fts WHERE chat_messages_fts MATCH 'SYNTHETIC_STALE_PRIVATE_BODY_8194'").fetchone()[0]==1
        # Simulate a legacy conversion that replaced canonical content without
        # touching FTS; a delete command using the current ciphertext cannot
        # remove the stale plaintext token, so key insertion must rebuild.
        c.execute('DROP TRIGGER chat_messages_fts_update')
        c.execute("UPDATE chat_messages SET content='private1.synthetic-ciphertext' WHERE rowid=?",(message_row['rowid'],))
        assert c.execute("SELECT COUNT(*) FROM chat_messages_fts WHERE chat_messages_fts MATCH 'SYNTHETIC_STALE_PRIVATE_BODY_8194'").fetchone()[0]==1
        c.execute('INSERT INTO chat_folder_keys(folder_id,envelope,created) VALUES (?,?,?)',(protected['id'],'{}',sp.now()))
        assert c.execute("SELECT COUNT(*) FROM chat_messages_fts WHERE chat_messages_fts MATCH 'SYNTHETIC_STALE_PRIVATE_BODY_8194'").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM chat_info_fts WHERE chat_info_fts MATCH 'SYNTHETIC_STALE_PRIVATE_TITLE_8194'").fetchone()[0]==0

def test_private_folder_rejects_managed_attachment_links_until_folder_key_encryption(api):
    protected=api.post(P+'/folders',json={'name':'Synthetic attachment privacy folder'})
    assert protected.status_code==201,protected.text
    folder_id=protected.json()['id']
    configured=api.put(P+f'/folders/{folder_id}/key-protection',json={'method':'passphrase','passphrase':'synthetic folder attachment passphrase'})
    assert configured.status_code==200,configured.text
    uploaded=api.post('/api/setup/files',files={'file':('private_link_guard_91473.txt',b'synthetic attachment payload','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    before=api.get(P+'/library').json()
    response=api.post(P+'/chats',json={'title':'Synthetic private attachment guard','meta':{'folder':folder_id,'linked_files':[item['record_id']]},'messages':[{'role':'user','content':'Synthetic private message.'}]})
    assert response.status_code==409 and 'not yet encrypted with the private-folder key' in response.json()['detail']
    after=api.get(P+'/library').json()
    assert len(after['chats'])==len(before['chats'])
    legacy=create(api,'Synthetic legacy private attachment chat',{'folder':folder_id})
    with chat_workspace.store(True) as c:
        meta=chat_workspace.Meta.model_validate(legacy['meta']);meta.linked_files=[item['record_id']]
        values=meta.model_dump(mode='json');public={key:values[key] for key in ('folder','archived','deleted')}
        secret={key:value for key,value in values.items() if key not in public}
        public['private_payload']=chat_workspace.protect_private_json(c,folder_id,f"chat-meta:{legacy['id']}",json.dumps(secret,ensure_ascii=False))
        c.execute('UPDATE chat_meta SET payload=? WHERE id=?',(json.dumps(public,ensure_ascii=False),legacy['id']))
    loaded=api.get(P+f"/chats/{legacy['id']}").json()
    assert loaded['meta']['linked_files']==[item['record_id']]
    organized=api.put(P+f"/chats/{legacy['id']}/organize",json={'title':loaded['title'],'tags':loaded['tags'],'revision':loaded['revision'],'meta':loaded['meta']})
    assert organized.status_code==200,organized.text
    appended=api.post(P+f"/chats/{legacy['id']}/messages/append",json={'revision':organized.json()['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),'messages':[{'role':'user','content':'Synthetic legacy-linked append.'}],'meta':organized.json()['meta']})
    assert appended.status_code==200,appended.text

def test_search_index_tracks_edit_branch_import_and_delete(api):
    chat=create(api,'Search lifecycle fixture')
    first=chat['messages'][0]
    edited=api.patch(P+f"/chats/{chat['id']}/messages/{first['id']}",json={'revision':chat['revision'],'content':'Original search lifecycle phrase 4182.','idempotency_key':str(uuid.uuid4())})
    assert edited.status_code==200,edited.text
    def hits(query):return api.get(P+'/search',params={'query':query}).json()['total']
    assert hits('original lifecycle phrase 4182')==1
    revised=api.patch(P+f"/chats/{chat['id']}/messages/{first['id']}",json={'revision':edited.json()['revision'],'content':'Revised search lifecycle phrase 9275.','idempotency_key':str(uuid.uuid4())})
    assert revised.status_code==200,revised.text
    assert hits('original lifecycle phrase 4182')==0 and hits('revised lifecycle phrase 9275')==1
    branch=api.post(P+f"/chats/{chat['id']}/fork",json={'title':'Search lifecycle branch','through':1})
    assert branch.status_code==201,branch.text
    assert hits('revised lifecycle phrase 9275')==2
    imported=api.post(P+'/import',json={'version':1,'title':'Search lifecycle import','messages':branch.json()['messages'],'meta':{}})
    assert imported.status_code==201,imported.text
    assert hits('revised lifecycle phrase 9275')==3
    branch_chat=branch.json()
    deleted=api.put(P+f"/chats/{branch_chat['id']}/organize?include_messages=false",json={'title':branch_chat['title'],'tags':branch_chat['tags'],'revision':branch_chat['revision'],'meta':{**branch_chat['meta'],'deleted':True}})
    assert deleted.status_code==200,deleted.text
    assert api.delete(P+f"/chats/{branch.json()['id']}?confirm=true").status_code==200
    assert hits('revised lifecycle phrase 9275')==2

def test_saved_inference_request_is_idempotent_and_restart_marks_interrupted(api):
    from backend import chat_workspace as cw
    saved=create(api,'Request lifecycle',meta={'auto_save':'always'})
    assert saved['meta']['auto_save']=='always'
    first=str(uuid.uuid4())
    assert cw.begin_inference_request(first,saved['id'],'runtime-a','llama3.2:latest','local',str(uuid.uuid4()),'authorized recovery prompt')['status']=='running'
    result={'request_id':first,'reply':'one response','model':'llama3.2:latest','provider':'local'}
    assert cw.finish_inference_request(first,'runtime-a','completed',result)
    assert cw.begin_inference_request(first,saved['id'],'runtime-b','llama3.2:latest','local')=={'status':'completed','result':result}
    assert api.get('/api/chat/requests/'+first).json()['status']=='completed'
    second=str(uuid.uuid4())
    cw.begin_inference_request(second,saved['id'],'runtime-a','llama3.2:latest','local')
    assert cw.interrupt_orphaned_inference_requests('runtime-b')==1
    state=api.get('/api/chat/requests/'+second).json()
    assert state['status']=='interrupted' and state['chat_id']==saved['id']

def test_running_inference_request_cannot_be_replaced_by_another_runtime(api,monkeypatch):
    from backend.ai_setup import Selection
    saved=create(api,'Cross-runtime duplicate request',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,'one authorized prompt')
    monkeypatch.setattr(main,'RUNTIME_ID','runtime-b')
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    calls=[]
    async def unexpected(*args,**kwargs):
        calls.append(True)
        return {'message':{'content':'duplicate response must not run'}}
    monkeypatch.setattr(main,'ollama_request',unexpected)

    response=api.post('/api/chat',json={
        'request_id':request_id,'workspace_chat_id':saved['id'],'user_message_id':user_id,
        'messages':[{'role':'user','content':'one authorized prompt'}],
    })

    assert response.status_code==409
    assert 'another vaikunth runtime' in response.json()['detail'].lower()
    assert calls==[]
    with chat_workspace.store() as c:
        row=c.execute('SELECT status,runtime_id FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        assert tuple(row)==('running','runtime-a')

def test_activity_lists_completed_and_interrupted_saved_requests(api):
    saved=create(api,'Request activity')
    completed,interrupted=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(completed,saved['id'],'runtime-a','llama3.2:latest','local')
    chat_workspace.finish_inference_request(completed,'runtime-a','completed',{'reply':'Recorded synthetic reply'})
    chat_workspace.begin_inference_request(interrupted,saved['id'],'runtime-a','llama3.2:latest','local')
    chat_workspace.get_inference_request(interrupted,'runtime-b')
    response=api.get(P+f"/chats/{saved['id']}/requests")
    assert response.status_code==200
    items={r['request_id']:r for r in response.json()['requests']}
    assert items[completed]['status']=='completed' and items[completed]['result']['content_retained'] is False
    assert 'reply' not in items[completed]['result'] and not items[completed]['recoverable']
    assert items[interrupted]['status']=='interrupted' and 'restarted' in items[interrupted]['error'].lower()
    assert 'request_input' not in items[completed]
    repeated=chat_workspace.begin_inference_request(completed,saved['id'],'runtime-b','llama3.2:latest','local')
    assert repeated=={'status':'completed','result':items[completed]['result']}

def test_metadata_only_request_history_reports_retry_eligibility_without_payload(api,monkeypatch):
    saved=create(api,'Metadata-only request history',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    assert chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','qwen-local','local',user_id,'synthetic private prompt')['status']=='running'
    assert chat_workspace.finish_inference_request(request_id,'runtime-a','failed',error='synthetic transport failure')
    def unexpected(*_args,**_kwargs):
        raise AssertionError('metadata-only request history must not decrypt result payloads')
    monkeypatch.setattr(chat_workspace,'reveal_inference_result',unexpected)

    response=api.get(P+f"/chats/{saved['id']}/requests?metadata_only=true")

    assert response.status_code==200,response.text
    item=response.json()['requests'][0]
    assert item['request_id']==request_id and item['status']=='failed'
    assert item['model']=='qwen-local' and item['provider']=='local'
    assert item['retryable'] is True and item['recoverable'] is False
    assert not {'result','error','request_input','reply'} & item.keys()

def test_autosave_completed_request_recovers_exchange_exactly_once(api):
    saved=create(api,'Recover completed request',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    assert chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,'recover this prompt')['status']=='running'
    result={'request_id':request_id,'reply':'Recovered local answer','model':'llama3.2:latest','provider':'local'}
    assert chat_workspace.finish_inference_request(request_id,'runtime-a','completed',result)
    activity=api.get(P+f"/chats/{saved['id']}/requests").json()['requests'][0]
    assert activity['recoverable'] is True and 'request_input' not in activity
    route=P+f"/chats/{saved['id']}/requests/{request_id}/recover"
    recovered=api.post(route);assert recovered.status_code==200,recovered.text
    assert recovered.json()['conversation']['message_count']==4
    messages=api.get(P+f"/chats/{saved['id']}/messages",params={'offset':0,'limit':10}).json()['messages']
    assert [m['content'] for m in messages[-2:]]==['recover this prompt','Recovered local answer']
    assert messages[-2]['id']==user_id and messages[-1]['parent_id']==user_id
    retry=api.post(route);assert retry.status_code==200 and retry.json()['already_saved'] is True
    messages_after=api.get(P+f"/chats/{saved['id']}/messages",params={'offset':0,'limit':10}).json()['messages']
    assert len(messages_after)==4
    with chat_workspace.store() as c:assert c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]==''

def test_recovery_rejects_unrelated_append_reusing_request_id(api):
    saved=create(api,'Reject recovery idempotency collision',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    prompt='original recoverable prompt';reply='original recoverable answer'
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,prompt)
    assert chat_workspace.finish_inference_request(request_id,'runtime-a','completed',{'request_id':request_id,'reply':reply,'model':'llama3.2:latest','provider':'local'})
    collision=api.post(P+f"/chats/{saved['id']}/messages/append",json={
        'revision':saved['revision'],'expected_count':2,'idempotency_key':request_id,'meta':saved['meta'],
        'messages':[{'role':'user','content':'unrelated message with a colliding idempotency key'}],
    })
    assert collision.status_code==200,collision.text

    recovered=api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover")

    assert recovered.status_code==409 and 'changed' in recovered.json()['detail'].lower()
    with chat_workspace.store() as c:
        row=c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        assert row['request_input']
    messages=api.get(P+f"/chats/{saved['id']}/messages",params={'offset':0,'limit':10}).json()['messages']
    assert all(m['content']!=reply for m in messages)


def test_recovery_accepts_existing_exact_assistant_append_for_saved_user(api):
    prompt='saved user before inference';reply='exact assistant response'
    saved=api.post(P+'/chats',json={'title':'Exact existing recovery append','messages':[{'role':'user','content':prompt}], 'meta':{'auto_save':'always'}}).json()
    request_id=str(uuid.uuid4());user_id=saved['messages'][0]['id'];assistant_id=str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,prompt)
    assert chat_workspace.finish_inference_request(request_id,'runtime-a','completed',{'request_id':request_id,'reply':reply,'model':'llama3.2:latest','provider':'local'})
    appended=api.post(P+f"/chats/{saved['id']}/messages/append",json={
        'revision':saved['revision'],'expected_count':1,'idempotency_key':request_id,'meta':saved['meta'],
        'messages':[{'id':assistant_id,'role':'assistant','content':reply,'parent_id':user_id,'provider':'local','model':'llama3.2:latest'}],
    })
    assert appended.status_code==200,appended.text

    with chat_workspace.store() as c:
        assert c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]==''
    messages=api.get(P+f"/chats/{saved['id']}/messages",params={'offset':0,'limit':10}).json()['messages']
    assert [m['content'] for m in messages]==[prompt,reply]

def test_per_chat_autosave_changes_persist_and_control_recovery_input(api):
    saved=create(api,'Per-chat save preference',meta={'auto_save':'inherit'})
    assert api.get(P+'/preferences').json()['auto_save'] is False
    always_response=organize(api,saved,auto_save='always')
    assert always_response.status_code==200,always_response.text
    always=always_response.json()
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,always['id'],'runtime-a','llama3.2:latest','local',user_id,'opted in prompt')
    with chat_workspace.store() as c:
        stored=c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]
        assert 'opted in prompt' not in stored
        assert chat_workspace.chat_private.unprotect_inference_recovery_input(request_id,stored)=='opted in prompt'
    manual_response=organize(api,always,auto_save='manual')
    assert manual_response.status_code==200,manual_response.text
    manual=manual_response.json()
    request_id=str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,manual['id'],'runtime-a','llama3.2:latest','local',str(uuid.uuid4()),'manual prompt')
    with chat_workspace.store() as c:
        assert c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]==''
    assert api.get(P+f"/chats/{manual['id']}").json()['meta']['auto_save']=='manual'


def test_manual_save_request_does_not_retain_recovery_input(api):
    saved=create(api,'Manual save request',meta={'auto_save':'manual'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,'private prompt')
    activity=api.get(P+f"/chats/{saved['id']}/requests").json()['requests'][0]
    assert activity['recoverable'] is False
    assert api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover").status_code==409
    with chat_workspace.store() as c:assert c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]==''

def test_disabling_global_autosave_clears_inherited_recovery_input(api):
    assert api.put(P+'/preferences',json={'auto_save':True}).status_code==200
    saved=create(api,'Clear opt-out recovery input')
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,'clear me on opt-out')
    with chat_workspace.store() as c:
        stored=c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]
        assert 'clear me on opt-out' not in stored
        assert chat_workspace.chat_private.unprotect_inference_recovery_input(request_id,stored)=='clear me on opt-out'
    assert api.put(P+'/preferences',json={'auto_save':False}).status_code==200
    activity=api.get(P+f"/chats/{saved['id']}/requests").json()['requests'][0]
    assert activity['retryable'] is False and activity['recoverable'] is False
    with chat_workspace.store() as c:assert c.execute('SELECT request_input FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]==''

def test_autosave_opt_out_clears_request_payload_and_volatile_reply(api):
    assert api.put(P+'/preferences',json={'auto_save':True}).status_code==200
    saved=create(api,'Per-chat opt-out cleanup',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,'recovery prompt')
    reply={'request_id':request_id,'reply':'volatile answer','model':'llama3.2:latest','provider':'local'}
    assert chat_workspace.finish_inference_request(request_id,'runtime-a','completed',reply)
    chat_workspace.remember_completed_response(request_id,saved['id'],reply)
    with chat_workspace.store() as c:
        raw=c.execute('SELECT result FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]
        assert raw.startswith('dpapir1.' if os.name=='nt' else 'plainr1.') and 'volatile answer' not in raw
        stored=json.loads(chat_workspace.reveal_inference_result(c,'',request_id,raw))
        assert stored['reply']=='volatile answer'
    response=organize(api,saved,auto_save='manual')
    assert response.status_code==200,response.text
    with chat_workspace.store() as c:
        row=c.execute('SELECT request_input,result FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        assert row['request_input']==''
        stored=json.loads(chat_workspace.reveal_inference_result(c,'',request_id,row['result']))
        assert stored['content_retained'] is False and 'reply' not in stored
    assert chat_workspace.completed_response_in_memory(request_id,saved['id']) is None

def test_global_autosave_opt_out_clears_only_non_always_requests(api):
    assert api.put(P+'/preferences',json={'auto_save':True}).status_code==200
    inherited=create(api,'Inherited opt-out',meta={'auto_save':'inherit'})
    always=create(api,'Always retained',meta={'auto_save':'always'})
    request_ids=[]
    for chat in (inherited,always):
        request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4());request_ids.append(request_id)
        chat_workspace.begin_inference_request(request_id,chat['id'],'runtime-a','llama3.2:latest','local',user_id,'authorized prompt')
        reply={'request_id':request_id,'reply':'authorized answer','model':'llama3.2:latest','provider':'local'}
        assert chat_workspace.finish_inference_request(request_id,'runtime-a','completed',reply)
        chat_workspace.remember_completed_response(request_id,chat['id'],reply)
    assert api.put(P+'/preferences',json={'auto_save':False}).status_code==200
    with chat_workspace.store() as c:
        inherited_row=c.execute('SELECT request_input,result FROM chat_inference_requests WHERE request_id=?',(request_ids[0],)).fetchone()
        always_row=c.execute('SELECT request_input,result FROM chat_inference_requests WHERE request_id=?',(request_ids[1],)).fetchone()
        assert inherited_row['request_input']=='' and 'reply' not in json.loads(chat_workspace.reveal_inference_result(c,'',request_ids[0],inherited_row['result']))
        assert always_row['request_input'] and 'reply' in json.loads(chat_workspace.reveal_inference_result(c,'',request_ids[1],always_row['result']))
    assert chat_workspace.completed_response_in_memory(request_ids[0],inherited['id']) is None
    assert chat_workspace.completed_response_in_memory(request_ids[1],always['id']) is not None

def test_autosave_revocation_during_running_request_prevents_late_cache_retention(api):
    assert api.put(P+'/preferences',json={'auto_save':True}).status_code==200
    saved=create(api,'Opt-out during inference')
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,'running recovery prompt')
    assert api.put(P+'/preferences',json={'auto_save':False}).status_code==200
    reply={'request_id':request_id,'reply':'late response','model':'llama3.2:latest','provider':'local'}
    assert chat_workspace.finish_inference_request(request_id,'runtime-a','completed',reply)
    chat_workspace.remember_completed_response(request_id,saved['id'],reply)
    with chat_workspace.store() as c:
        row=c.execute('SELECT request_input,result FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        assert row['request_input']=='' and 'reply' not in json.loads(chat_workspace.reveal_inference_result(c,'',request_id,row['result']))
    assert chat_workspace.completed_response_in_memory(request_id,saved['id']) is None

def test_explicit_local_retry_after_restart_reuses_request_id_and_recovers_once(api,monkeypatch):
    from backend.ai_setup import Selection
    saved=create(api,'Retry interrupted request',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'old-runtime','llama3.2:latest','local',user_id,'retry this exact input')
    state=api.get('/api/chat/requests/'+request_id)
    assert state.status_code==200 and state.json()['status']=='interrupted'
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    calls=[]
    async def fake(method,path,**kwargs):
        calls.append((method,path,kwargs))
        if path=='/api/tags':return {'models':[{'name':'llama3.2:latest'}]}
        assert kwargs['json']['messages'][-1]['content']=='retry this exact input'
        return {'message':{'content':'retried answer'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    retried=api.post('/api/chat/requests/'+request_id+'/retry')
    assert retried.status_code==200,retried.text
    assert retried.json()['request_id']==request_id and retried.json()['reply']=='retried answer'
    assert [p for _,p,_ in calls]==['/api/tags','/api/chat']
    recovered=api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover")
    assert recovered.status_code==200,recovered.text
    messages=api.get(P+f"/chats/{saved['id']}/messages",params={'offset':0,'limit':10}).json()['messages']
    assert [m['content'] for m in messages[-2:]]==['retry this exact input','retried answer']
    assert api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover").json()['already_saved'] is True

def test_interrupted_request_replay_requires_explicit_retry_action(api,monkeypatch):
    from backend.ai_setup import Selection
    saved=create(api,'Manual interrupted retry gate',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'old-runtime','llama3.2:latest','local',user_id,'only retry on request')
    assert api.get('/api/chat/requests/'+request_id).json()['status']=='interrupted'
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    calls=[]
    async def fake(method,path,**kwargs):
        calls.append(path)
        if path=='/api/tags':return {'models':[{'name':'llama3.2:latest'}]}
        return {'message':{'content':'explicit retry answer'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    replay=api.post('/api/chat',json={'workspace_chat_id':saved['id'],'request_id':request_id,'user_message_id':user_id,'messages':[{'role':'user','content':'only retry on request'}]})
    assert replay.status_code==409 and 'explicit retry' in replay.json()['detail'].lower()
    assert calls==[]

    retried=api.post('/api/chat/requests/'+request_id+'/retry')
    assert retried.status_code==200,retried.text
    assert retried.json()['reply']=='explicit retry answer' and calls==['/api/tags','/api/chat']

def test_cloud_request_retry_is_manual_provider_pinned_and_recovers_once(api,monkeypatch):
    from backend.ai_setup import Selection
    saved=create(api,'Retry cloud request',meta={'auto_save':'always','local_only':False})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'old-runtime','fixture-cloud-model','openai',user_id,'retry cloud prompt')
    assert api.get('/api/chat/requests/'+request_id).json()['status']=='interrupted'
    activity=api.get(P+f"/chats/{saved['id']}/requests").json()['requests'][0]
    assert activity['status']=='interrupted' and activity['retryable'] is True
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='openai',model='fixture-cloud-model',cloud_allowed=True))
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'fixture-only-credential' if provider=='openai' else None)
    calls=[]
    async def cloud_chat(selected,messages,system):
        calls.append((selected,messages,system));assert messages[-1]['content']=='retry cloud prompt';return 'retried cloud answer'
    monkeypatch.setattr(main.ai_setup,'cloud_chat',cloud_chat)
    retried=api.post('/api/chat/requests/'+request_id+'/retry')
    assert retried.status_code==200,retried.text
    assert retried.json()['provider']=='openai' and retried.json()['request_id']==request_id
    assert len(calls)==1 and calls[0][0].model=='fixture-cloud-model'
    recovered=api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover")
    assert recovered.status_code==200,recovered.text
    messages=api.get(P+f"/chats/{saved['id']}/messages",params={'offset':0,'limit':10}).json()['messages']
    assert [m['content'] for m in messages[-2:]]==['retry cloud prompt','retried cloud answer']
    assert api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover").json()['already_saved'] is True

def test_cloud_request_retry_refuses_changed_provider_or_local_only_scope(api,monkeypatch):
    from backend.ai_setup import Selection
    saved=create(api,'Changed provider retry',meta={'auto_save':'always','local_only':False})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'old-runtime','fixture-cloud-model','openai',user_id,'retry cloud prompt')
    api.get('/api/chat/requests/'+request_id)
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='openai',model='different-cloud-model',cloud_allowed=True))
    monkeypatch.setattr(main.ai_setup,'credential',lambda provider:'fixture-only-credential')
    retried=api.post('/api/chat/requests/'+request_id+'/retry')
    assert retried.status_code==409 and 'differs' in retried.json()['detail']

    protected=create(api,'Protected retry',meta={'auto_save':'always','local_only':True})
    protected_request,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(protected_request,protected['id'],'old-runtime','fixture-cloud-model','openai',user_id,'protected prompt')
    api.get('/api/chat/requests/'+protected_request)
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='openai',model='fixture-cloud-model',cloud_allowed=True))
    protected_retry=api.post('/api/chat/requests/'+protected_request+'/retry')
    assert protected_retry.status_code==403 and 'requires local AI' in protected_retry.json()['detail']

def test_local_request_retry_refuses_conversation_revision_conflict(api,monkeypatch):
    saved=create(api,'Reject stale retry',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'old-runtime','llama3.2:latest','local',user_id,'old request')
    append={'revision':saved['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),'messages':[{'role':'user','content':'newer request'}],'meta':saved['meta']}
    assert api.post(P+f"/chats/{saved['id']}/messages/append",json=append).status_code==200
    assert api.get('/api/chat/requests/'+request_id).json()['status']=='interrupted'
    retried=api.post('/api/chat/requests/'+request_id+'/retry')
    assert retried.status_code==409 and 'changed' in retried.json()['detail'].lower()

def test_local_request_retry_rejects_edited_history_even_when_request_user_is_tail(api,monkeypatch):
    saved=create(api,'Reject retry after prior-message edit',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'old-runtime','llama3.2:latest','local',user_id,'stable retry prompt')
    appended=api.post(P+f"/chats/{saved['id']}/messages/append",json={
        'revision':saved['revision'],'expected_count':2,'idempotency_key':str(uuid.uuid4()),
        'meta':saved['meta'],'messages':[{'id':user_id,'role':'user','content':'stable retry prompt'}],
    })
    assert appended.status_code==200,appended.text
    edited=api.patch(P+f"/chats/{saved['id']}/messages/{saved['messages'][0]['id']}",json={
        'revision':appended.json()['revision'],'content':'Changed earlier context after inference started.',
        'idempotency_key':str(uuid.uuid4()),
    })
    assert edited.status_code==200,edited.text
    assert api.get('/api/chat/requests/'+request_id).json()['status']=='interrupted'
    calls=[]
    async def unexpected(*args,**kwargs):calls.append(True);return {'message':{'content':'must not run'}}
    monkeypatch.setattr(main,'ollama_request',unexpected)
    retried=api.post('/api/chat/requests/'+request_id+'/retry')
    assert retried.status_code==409 and 'changed' in retried.json()['detail'].lower()
    assert calls==[]

def test_saved_chat_inference_returns_same_completed_request(api,monkeypatch):
    from backend import ai_setup
    monkeypatch.setattr(chat_workspace,'_COMPLETED_RESPONSE_CACHE',{})
    saved=create(api,'Idempotent inference');request_id=str(uuid.uuid4());calls=[]
    monkeypatch.setattr(ai_setup,'selection',lambda:ai_setup.Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    async def fake(method,path,**kwargs):
        calls.append(path);return {'message':{'content':'saved response'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    body={'request_id':request_id,'workspace_chat_id':saved['id'],'messages':[{'role':'user','content':'one question'}]}
    first=api.post('/api/chat',json=body);retry=api.post('/api/chat',json=body)
    assert first.status_code==retry.status_code==200
    assert first.json()==retry.json() and first.json()['request_id']==request_id
    assert calls==['/api/chat']
    assert api.get('/api/chat/requests/'+request_id).json()['status']=='completed'
    with chat_workspace.store() as c:
        stored=json.loads(chat_workspace.reveal_inference_result(c,'',request_id,c.execute('SELECT result FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()[0]))
    assert stored['content_retained'] is False and 'reply' not in stored
    chat_workspace.clear_completed_response_cache(saved['id'])
    after_restart=api.post('/api/chat',json=body)
    assert after_restart.status_code==409 and 'autosave was disabled' in after_restart.json()['detail']

def test_late_cancel_does_not_downgrade_completed_recoverable_request(api):
    saved=create(api,'Completed request cancellation',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],'runtime-a','llama3.2:latest','local',user_id,'completed prompt')
    result={'request_id':request_id,'reply':'completed answer','model':'llama3.2:latest','provider':'local'}
    assert chat_workspace.finish_inference_request(request_id,'runtime-a','completed',result)

    cancelled=api.post('/api/chat/requests/'+request_id+'/cancel')

    assert cancelled.status_code==200 and cancelled.json()['status']=='completed'
    assert api.get('/api/chat/requests/'+request_id).json()['status']=='completed'
    recovered=api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover")
    assert recovered.status_code==200 and recovered.json()['already_saved'] is False
    assert api.post(P+f"/chats/{saved['id']}/requests/{request_id}/recover").json()['already_saved'] is True
    messages=api.get(P+f"/chats/{saved['id']}/messages",params={'offset':0,'limit':10}).json()['messages']
    assert [m['content'] for m in messages[-2:]]==['completed prompt','completed answer']

def test_cancel_does_not_abort_live_handler_after_request_is_completed(api,monkeypatch):
    from starlette.requests import Request
    saved=create(api,'Completion and cancel race',meta={'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],main.RUNTIME_ID,'llama3.2:latest','local',user_id,'completed prompt')
    assert chat_workspace.finish_inference_request(request_id,main.RUNTIME_ID,'completed',{'request_id':request_id,'reply':'completed answer','model':'llama3.2:latest','provider':'local'})
    class ActiveHandler:
        cancelled=False
        def cancel(self):self.cancelled=True
    task=ActiveHandler();monkeypatch.setitem(main.ACTIVE_REQUESTS,request_id,task);monkeypatch.setattr(main.voice,'guard',lambda _request:None)
    request=Request({'type':'http','method':'POST','path':'/api/chat/requests/'+request_id+'/cancel','headers':[],'query_string':b''})
    result=asyncio.run(main.cancel_chat_request(request_id,request))
    assert result=={'request_id':request_id,'status':'completed'}
    assert task.cancelled is False
    assert api.get('/api/chat/requests/'+request_id).json()['status']=='completed'

def test_upload_gate_converts_only_confirmed_client_disconnect_to_499(monkeypatch):
    from starlette.requests import Request
    monkeypatch.delenv('VAIKUNTH_RUNTIME_TOKEN',raising=False)
    scope={'type':'http','scheme':'http','server':('testserver',80),'client':('127.0.0.1',12345),'method':'POST','path':'/api/chat','headers':[],'query_string':b''}
    async def disconnected():return {'type':'http.disconnect'}
    async def normal_request():return {'type':'http.request','body':b'','more_body':False}
    async def fails(_request):raise RuntimeError('No response returned.')
    response=asyncio.run(main.vision_upload_gate(Request(scope,disconnected),fails))
    assert response.status_code==499
    with pytest.raises(RuntimeError,match='No response returned'):
        asyncio.run(main.vision_upload_gate(Request(scope,normal_request),fails))

def test_cancel_before_backend_start_prevents_late_inference(api,monkeypatch):
    from backend import ai_setup
    request_id=str(uuid.uuid4());calls=[]
    monkeypatch.setattr(ai_setup,'selection',lambda:ai_setup.Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    async def fake(*args,**kwargs):calls.append(True);return {'message':{'content':'should not run'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    assert api.post('/api/chat/requests/'+request_id+'/cancel').json()['status']=='cancelled'
    response=api.post('/api/chat',json={'request_id':request_id,'messages':[{'role':'user','content':'cancelled'}]})
    assert response.status_code==409 and not calls

def test_cancel_known_saved_chat_before_request_arrives_persists_cancelled_state(api):
    saved=create(api,'Cancelled request before arrival',meta={'local_only':True})
    request_id=str(uuid.uuid4())
    cancelled=api.post('/api/chat/requests/'+request_id+'/cancel',params={'chat_id':saved['id']})
    assert cancelled.status_code==200 and cancelled.json()['status']=='cancelled'
    persisted=api.get('/api/chat/requests/'+request_id)
    assert persisted.status_code==200 and persisted.json()['status']=='cancelled'
    with chat_workspace.store() as c:
        row=c.execute('SELECT chat_id,status,user_message_id,request_input,error FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
    assert row['chat_id']==saved['id'] and row['status']=='cancelled'
    assert row['user_message_id']=='' and row['request_input']==''
    assert row['error']=='Request cancelled before inference began.'

def test_explicit_retry_clears_cancelled_request_cache(api,monkeypatch):
    saved=create(api,'Retry after cancellation',meta={'local_only':True,'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    chat_workspace.begin_inference_request(request_id,saved['id'],main.RUNTIME_ID,'qwen2.5:0.5b-instruct','local',user_id,'retry this request')
    assert chat_workspace.finish_inference_request(request_id,main.RUNTIME_ID,'cancelled',error='Request cancelled by user.')
    main.CANCELLED_REQUESTS[request_id]=main.time.monotonic()
    monkeypatch.setattr(main.voice,'guard',lambda _request:None)
    async def retry(body,http_request):
        assert body.request_id==request_id and body._explicit_retry
        assert not main.cancelled_request(request_id)
        return {'request_id':request_id,'reply':'retried'}
    monkeypatch.setattr(main,'chat',retry)
    response=api.post('/api/chat/requests/'+request_id+'/retry')
    assert response.status_code==200 and response.json()['reply']=='retried'

def test_cancelled_request_id_is_rejected_before_context_preflight(api,monkeypatch):
    from backend.ai_setup import Selection
    saved=create(api,'Reject cancelled request before retrieval',meta={'local_only':True})
    request_id=str(uuid.uuid4());scoped=[];semantic=[];model_calls=[]
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(main.chat_workspace,'scoped_context',lambda *args:scoped.append(True) or {'scoped':True,'local_only':True,'references':[],'retrieval':'semantic'})
    async def semantic_context(scope,*args):semantic.append(True);return scope
    monkeypatch.setattr(main.chat_workspace,'semantic_context',semantic_context)
    async def unexpected(*args,**kwargs):model_calls.append(True);return {'message':{'content':'must not run'}}
    monkeypatch.setattr(main,'ollama_request',unexpected)
    assert api.post('/api/chat/requests/'+request_id+'/cancel').json()['status']=='cancelled'
    response=api.post('/api/chat',json={
        'request_id':request_id,'workspace_chat_id':saved['id'],'local_only':True,'use_local_context':True,
        'messages':[{'role':'user','content':'This cancelled request must not retrieve context.'}],
    })
    assert response.status_code==409 and 'cancelled before it started' in response.json()['detail'].lower()
    assert scoped==semantic==model_calls==[] and request_id not in main.ACTIVE_REQUESTS

def test_cancel_during_context_preflight_stops_the_active_request(api,monkeypatch):
    from starlette.requests import Request
    saved=create(api,'Cancel context preflight',meta={'local_only':True})
    request_id=str(uuid.uuid4())
    monkeypatch.setattr(main.chat_workspace,'scoped_context',lambda *args:{'scoped':True,'local_only':True,'references':[],'retrieval':'semantic'})
    from backend.ai_setup import Selection
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    model_calls=[]
    async def unexpected(*args,**kwargs):model_calls.append(True);return {'message':{'content':'must not run'}}
    monkeypatch.setattr(main,'ollama_request',unexpected)
    async def exercise():
        started=asyncio.Event();cancelled=asyncio.Event()
        async def delayed_context(scope,*args):
            started.set()
            try:await asyncio.Event().wait()
            finally:cancelled.set()
            return scope
        monkeypatch.setattr(main.chat_workspace,'semantic_context',delayed_context)
        scope={'type':'http','scheme':'http','server':('testserver',80),'client':('127.0.0.1',12345),'method':'POST','path':'/api/chat','headers':[],'query_string':b''}
        request=Request(scope)
        body=main.ChatRequest(request_id=request_id,workspace_chat_id=saved['id'],local_only=True,use_local_context=True,messages=[{'role':'user','content':'cancel during local retrieval'}])
        pending=asyncio.create_task(main.chat(body,request))
        await asyncio.wait_for(started.wait(),5)
        stopped=await main.cancel_chat_request(request_id,request)
        assert stopped['status']=='cancelled'
        await asyncio.wait_for(cancelled.wait(),5)
        with pytest.raises(main.HTTPException) as cancelled_response:await asyncio.wait_for(pending,5)
        assert cancelled_response.value.status_code==409
        await asyncio.sleep(0)
        assert model_calls==[]
        assert request_id not in main.ACTIVE_REQUESTS
        assert request_id in main.CANCELLED_REQUESTS
        durable=chat_workspace.get_inference_request(request_id,main.RUNTIME_ID)
        assert durable and durable['status']=='cancelled'
        with chat_workspace.store() as c:
            row=c.execute('SELECT user_message_id,request_input,error FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        assert row['user_message_id']=='' and row['request_input']==''
        assert row['error']=='Request cancelled before inference began.'
    asyncio.run(exercise())

def test_cancel_provider_operation_without_cancelling_asgi_handler(api,monkeypatch):
    from starlette.requests import Request
    from backend.ai_setup import Selection
    saved=create(api,'Provider operation cancellation',meta={'local_only':True,'auto_save':'always'})
    request_id,user_id=str(uuid.uuid4()),str(uuid.uuid4())
    monkeypatch.setattr(main.ai_setup,'selection',lambda:Selection(provider='local',model='llama3.2:latest'))
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(main.voice,'guard',lambda _request:None)
    async def exercise():
        started=asyncio.Event();cancelled=asyncio.Event()
        async def delayed_provider(*args,**kwargs):
            started.set()
            try:await asyncio.Event().wait()
            finally:cancelled.set()
            return {'message':{'content':'must not finish'}}
        monkeypatch.setattr(main,'ollama_request',delayed_provider)
        scope={'type':'http','scheme':'http','server':('testserver',80),'client':('127.0.0.1',12345),'method':'POST','path':'/api/chat','headers':[],'query_string':b''}
        request=Request(scope)
        body=main.ChatRequest(request_id=request_id,user_message_id=user_id,workspace_chat_id=saved['id'],local_only=True,messages=[{'role':'user','content':'cancel provider operation'}])
        pending=asyncio.create_task(main.chat(body,request))
        await asyncio.wait_for(started.wait(),5)
        stopped=await main.cancel_chat_request(request_id,request)
        assert stopped=={'request_id':request_id,'status':'cancelling'}
        await asyncio.wait_for(cancelled.wait(),5)
        with pytest.raises(main.HTTPException) as cancelled_response:await asyncio.wait_for(pending,5)
        assert cancelled_response.value.status_code==409
        assert request_id not in main.ACTIVE_REQUESTS
        assert request_id not in main.ACTIVE_REQUEST_OPERATIONS
        durable=chat_workspace.get_inference_request(request_id,main.RUNTIME_ID)
        assert durable and durable['status']=='cancelled'
    asyncio.run(exercise())

def test_native_token_on_chat_workspace(api,monkeypatch):
    monkeypatch.setenv('VAIKUNTH_RUNTIME_TOKEN','fixture-only-token');monkeypatch.setenv('VAIKUNTH_ALLOWED_ORIGIN','http://tauri.localhost')
    assert api.get(P+'/library').status_code==403
    assert api.get(P+'/library',headers={'X-Vaikunth-Token':'wrong'}).status_code==403
    assert api.get(P+'/library',headers={'Origin':'http://tauri.localhost','X-Vaikunth-Token':'fixture-only-token'}).status_code==200
    assert api.get(P+'/library',headers={'Origin':'https://evil.example','X-Vaikunth-Token':'fixture-only-token'}).status_code==403

def test_smart_collections_template_and_atomic_bulk(api):
    r=api.post(P+'/folders/template',json={'name':'Development'});assert r.status_code==201 and r.json()['folders_created']==7
    root=r.json()['id'];assert len(api.get(P+'/library').json()['folders'])==7
    a=create(api,'First',meta={'folder':root});b=create(api,'Second')
    q=api.post(P+'/collections',json={'name':'First chats','query':'First'});assert q.status_code==201
    assert api.get(P+'/library').json()['collections'][0]['query']=='First'
    assert len(api.get(P+'/library',params={'query':'First'}).json()['chats'])==1
    p={'items':[{'id':a['id'],'revision':a['revision']},{'id':b['id'],'revision':'stale'}],'action':'favorite'}
    assert api.post(P+'/bulk',json=p).status_code==409
    assert not api.get(P+'/chats/'+a['id']).json()['meta']['favorite']
    p['items'][1]['revision']=b['revision'];assert api.post(P+'/bulk',json=p).json()['changed']==2
    assert len(api.get(P+'/library',params={'view':'favorites'}).json()['chats'])==2
