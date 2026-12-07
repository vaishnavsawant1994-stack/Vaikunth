import json
import pytest
from fastapi.testclient import TestClient
from backend import main, setup_platform as sp
from backend.chat_workspace import scoped_context

@pytest.fixture
def api(tmp_path,monkeypatch):
    monkeypatch.setattr(sp,'ROOT',tmp_path/'data')
    return TestClient(main.app)

P='/api/chat-workspace'
def create(api,title='Example',meta=None):
    r=api.post(P+'/chats',json={'title':title,'messages':[{'role':'user','content':'hello there'},{'role':'assistant','content':'hi'}],'meta':meta or {}})
    assert r.status_code==201,r.text
    return r.json()
def folder(api,name,parent=''):
    r=api.post(P+'/folders',json={'name':name,'parent':parent,'instructions':'Project '+name})
    assert r.status_code==201,r.text
    return r.json()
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

def test_nested_folders_and_cycles(api):
    a=folder(api,'Parent');b=folder(api,'Child',a['id']);c=create(api,meta={'folder':b['id']})
    assert api.get(P+'/library',params={'folder_id':b['id']}).json()['chats'][0]['id']==c['id']
    assert api.put(P+'/folders/'+a['id'],json={'name':'Parent','parent':b['id']}).status_code==409
    assert api.delete(P+'/folders/'+a['id']).status_code==409
    assert api.delete(P+'/folders/'+b['id']).status_code==409
    assert organize(api,c,folder='').status_code==200
    assert api.delete(P+'/folders/'+b['id']).status_code==200

def test_save_update_revision_and_search(api):
    c=create(api);payload={'title':'New name','messages':[{'role':'user','content':'unique search text'}],'revision':c['revision'],'meta':c['meta']}
    r=api.put(P+'/chats/'+c['id'],json=payload);assert r.status_code==200,r.text
    assert api.put(P+'/chats/'+c['id'],json=payload).status_code==409
    assert api.get(P+'/library',params={'query':'unique search'}).json()['chats'][0]['id']==c['id']
    assert len(api.get(P+'/library').json()['chats'])==1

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

def test_branch_and_duplicate(api):
    c=create(api);r=api.post(P+'/chats/'+c['id']+'/fork',json={'title':'Branch','through':1});assert r.status_code==201,r.text
    assert r.json()['id']!=c['id'] and len(r.json()['messages'])==1
    assert len(api.get(P+'/chats/'+c['id']).json()['messages'])==2
    assert api.post(P+'/chats/'+c['id']+'/fork',json={'title':'Bad','through':3}).status_code==422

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
    got=api.get(P+'/chats/'+i).json();assert got['meta']['folder']==child['id'] and got['meta']['project']==pr
    versions=api.get(P+'/chats/'+i+'/versions').json()['versions']
    restore=api.post(P+'/chats/'+i+'/versions/'+versions[0]['id']+'/restore',json={'revision':got['revision']});assert restore.status_code==200,restore.text
    assert restore.json()['messages']==c['messages']
    assert len(api.get(P+'/chats/'+i+'/versions').json()['versions'])==2

def test_version_restore_conflict_and_bookmark_bounds(api):
    c=create(api);i=c['id'];assert organize(api,c,bookmarks=[99]).status_code==422
    r=api.put(P+'/chats/'+i,json={'title':c['title'],'messages':[{'role':'user','content':'new message'}],'revision':c['revision'],'meta':c['meta']});assert r.status_code==200
    v=api.get(P+'/chats/'+i+'/versions').json()['versions'][0]
    assert api.post(P+'/chats/'+i+'/versions/'+v['id']+'/restore',json={'revision':c['revision']}).status_code==409
    other=create(api,'Other');assert api.post(P+'/chats/'+other['id']+'/versions/'+v['id']+'/restore',json={'revision':other['revision']}).status_code==404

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
    assert 'Project Allowed' in seen[-1]['messages'][0]['content'] and 'Forbidden' not in seen[-1]['messages'][0]['content']
    assert api.post('/api/chat',json={**p,'local_model':'not-installed'}).status_code==409
    assert api.post('/api/chat',json={'messages':p['messages'],'local_only':True}).status_code==403
    r=api.post('/api/chat',json={'messages':p['messages'],'workspace_folder_id':f['id'],'local_model':'local:3b','use_local_context':True});assert r.status_code==200 and r.json()['context_sources']==[f['id']]

def test_preferences_import_merge_and_unlink(api):
    assert api.get(P+'/preferences').json()=={'auto_save':False}
    assert api.put(P+'/preferences',json={'auto_save':True}).status_code==200
    assert api.get(P+'/preferences').json()['auto_save'] is True
    p=link(api,'project','Project');c=create(api,meta={'project':p});other=create(api,'Other')
    assert api.post(P+'/chats/'+c['id']+'/merge',json={'other':other['id'],'title':'Combined'}).status_code==409
    assert api.delete('/api/setup/records/'+p).status_code==200
    c=api.get(P+'/chats/'+c['id']).json();assert c['meta']['project']==''
    r=api.post(P+'/chats/'+c['id']+'/merge',json={'other':other['id'],'title':'Combined'});assert r.status_code==201 and len(r.json()['messages'])==4
    f=folder(api,'Original');payload={'version':1,'title':'Imported','messages':c['messages'],'meta':{**c['meta'],'folder':f['id'],'local_only':False}}
    r=api.post(P+'/import',json=payload);assert r.status_code==201 and not r.json()['meta']['folder'] and r.json()['meta']['local_only']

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
