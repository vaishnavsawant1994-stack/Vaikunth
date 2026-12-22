from datetime import datetime, timedelta, timezone
import json
import uuid
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from backend import main, setup_platform as sp, universal_actions

def client(monkeypatch,tmp_path):
    monkeypatch.setattr(sp,'ROOT',tmp_path/'setup')
    return TestClient(main.app)

def test_preview_interprets_supported_commands_without_writing_records(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    before=c.get('/api/setup/status').json()['counts']
    response=c.post('/api/actions/preview',json={'instruction':'create task: Finish the Vaikunth checklist'})
    assert response.status_code==200,response.text
    assert response.json()['action']=='task.create'
    assert response.json()['title']=='Finish the Vaikunth checklist'
    assert response.json()['confirmation_required'] is True
    assert c.get('/api/setup/status').json()['counts']==before
    assert c.post('/api/actions/preview',json={'instruction':'run PowerShell and download a file'}).status_code==422

def test_action_desk_interprets_everyday_phrasing_as_reviewable_typed_previews(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    before=c.get('/api/setup/status').json()['counts']
    examples=(
        ('Could you add a task named Submit the invoice?','task.create','Submit the invoice'),
        ('I need to call the dentist.','task.create','call the dentist'),
        ('Please make a to-do list named QA checklist.','list.create','QA checklist'),
        ('Start a project called Release readiness.','project.create','Release readiness'),
        ('Jot down a note that the build passed.','note.create','the build passed'),
    )
    for instruction,action,title in examples:
        response=c.post('/api/actions/preview',json={'instruction':instruction})
        assert response.status_code==200,response.text
        assert response.json()['action']==action and response.json()['title']==title
        assert response.json()['confirmation_required'] is True
    timed=c.post('/api/actions/preview',json={
        'instruction':'Please create a task called Send the report due tomorrow at 9 AM.',
        'timezone':'Asia/Kolkata',
    })
    assert timed.status_code==200,timed.text
    due=datetime.fromisoformat(timed.json()['due']).astimezone(ZoneInfo('Asia/Kolkata'))
    assert timed.json()['action']=='task.create' and timed.json()['title']=='Send the report'
    assert (due.date()-datetime.now(ZoneInfo('Asia/Kolkata')).date()).days==1 and (due.hour,due.minute)==(9,0)
    assert c.post('/api/actions/preview',json={'instruction':'Please create a task called Report due in 366 days.'}).status_code==422
    assert c.post('/api/actions/preview',json={'instruction':'Please execute this shell command: delete all files'}).status_code==422
    assert c.get('/api/setup/status').json()['counts']==before

def test_compound_action_preview_requires_complete_supported_sequence_and_writes_nothing(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    before=c.get('/api/setup/status').json()['counts']
    response=c.post('/api/actions/compound/preview',json={'instruction':'create task: Prepare build then create note: QA passed'})
    assert response.status_code==200,response.text
    body=response.json()
    assert body['confirmation_required'] is True and body['execution_mode']=='ordered-resumable'
    assert [item['action'] for item in body['actions']]==['task.create','note.create']
    assert [item['title'] for item in body['actions']]==['Prepare build','QA passed']
    assert c.get('/api/setup/status').json()['counts']==before
    assert c.post('/api/actions/compound/preview',json={'instruction':'create task: Prepare build then run PowerShell'}).status_code==422
    assert c.post('/api/actions/compound/preview',json={'instruction':'open Notepad then create task: Prepare build'}).status_code==422
    assert c.get('/api/setup/status').json()['counts']==before

def test_compound_action_preview_rejects_repeated_update_target_before_approval(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Compound target','content':'Keep unchanged'}).json()
    before=c.get('/api/setup/status').json()['counts']
    response=c.post('/api/actions/compound/preview',json={'instruction':'complete task: Compound target then rename task: Compound target to: New target'})
    assert response.status_code==422
    assert 'same existing record more than once' in response.json()['detail']
    stored=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert stored['title']=='Compound target' and stored['status']=='active'
    assert c.get('/api/setup/status').json()['counts']==before

def test_compound_action_execution_resumes_without_duplicate_records(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    plan=c.post('/api/actions/compound/preview',json={'instruction':'create task: Prepare build then create note: QA passed'}).json()['actions']
    key=str(uuid.uuid4());body={'actions':plan,'idempotency_key':key,'approved':False}
    assert c.post('/api/actions/compound/execute',json=body).status_code==403
    body['approved']=True
    original=universal_actions.execute;calls={'n':0}
    def fail_second_once(action,http_request):
        calls['n']+=1
        if calls['n']==2:raise universal_actions.HTTPException(503,'Synthetic transient interruption.')
        return original(action,http_request)
    monkeypatch.setattr(universal_actions,'execute',fail_second_once)
    first=c.post('/api/actions/compound/execute',json=body)
    assert first.status_code==200,first.text
    result=first.json()
    assert result['status']=='partial' and result['failed_index']==1 and result['retryable'] is True
    assert len(result['completed'])==1 and result['completed'][0]['record']['title']=='Prepare build'
    monkeypatch.setattr(universal_actions,'execute',original)
    retry=c.post('/api/actions/compound/execute',json=body)
    assert retry.status_code==200,retry.text
    completed=retry.json()
    assert completed['status']=='completed' and completed['failed_index'] is None
    assert len(completed['completed'])==2 and completed['completed'][0]['replayed'] is True
    records=c.get('/api/setup/records',params={'module':'workspace'}).json()['records']+c.get('/api/setup/records',params={'module':'knowledge'}).json()['records']
    assert sorted(record['title'] for record in records)==['Prepare build','QA passed']

def test_compound_action_resolves_approved_project_dependency_without_duplicate_records(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    before=c.get('/api/setup/status').json()['counts']
    preview=c.post('/api/actions/compound/preview',json={
        'instruction':'create project: Build bridge then create milestone: First review for project: Build bridge'
    })
    assert preview.status_code==200,preview.text
    actions=preview.json()['actions']
    assert [item['action'] for item in actions]==['project.create','milestone.create']
    assert actions[1]['depends_on_index']==0 and actions[1]['project_id']==''
    assert c.get('/api/setup/status').json()['counts']==before
    key=str(uuid.uuid4())
    body={'actions':actions,'idempotency_key':key,'approved':False}
    assert c.post('/api/actions/compound/execute',json=body).status_code==403
    body['approved']=True
    first=c.post('/api/actions/compound/execute',json=body)
    assert first.status_code==200,first.text
    result=first.json()
    assert result['status']=='completed' and len(result['completed'])==2
    project_id=result['completed'][0]['record']['id']
    milestone=result['completed'][1]['record']
    assert milestone['project_id']==project_id
    retry=c.post('/api/actions/compound/execute',json=body)
    assert retry.status_code==200,retry.text
    assert retry.json()['status']=='completed'
    assert [item['replayed'] for item in retry.json()['completed']]==[True,True]
    workspace=c.get('/api/setup/records',params={'module':'workspace'}).json()['records']
    assert sum(item['kind']=='project' and item['title']=='Build bridge' for item in workspace)==1
    assert sum(item['kind']=='milestone' and item['title']=='First review' and item['project_id']==project_id for item in workspace)==1

def test_compound_project_dependency_resumes_after_milestone_failure(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    actions=c.post('/api/actions/compound/preview',json={
        'instruction':'create project: Retry bridge then create milestone: Retry review for project: Retry bridge'
    }).json()['actions']
    key=str(uuid.uuid4())
    body={'actions':actions,'idempotency_key':key,'approved':True}
    original=universal_actions.execute
    calls={'count':0}
    def fail_dependent_once(action,http_request):
        calls['count']+=1
        if calls['count']==2:
            raise universal_actions.HTTPException(503,'Synthetic transient dependency failure.')
        return original(action,http_request)
    monkeypatch.setattr(universal_actions,'execute',fail_dependent_once)
    interrupted=c.post('/api/actions/compound/execute',json=body)
    assert interrupted.status_code==200,interrupted.text
    assert interrupted.json()['status']=='partial'
    assert interrupted.json()['failed_index']==1
    assert len(interrupted.json()['completed'])==1
    project_id=interrupted.json()['completed'][0]['record']['id']
    monkeypatch.setattr(universal_actions,'execute',original)
    resumed=c.post('/api/actions/compound/execute',json=body)
    assert resumed.status_code==200,resumed.text
    result=resumed.json()
    assert result['status']=='completed' and [item['replayed'] for item in result['completed']]==[True,False]
    assert result['completed'][1]['record']['project_id']==project_id
    workspace=c.get('/api/setup/records',params={'module':'workspace'}).json()['records']
    assert sum(item['kind']=='project' and item['title']=='Retry bridge' for item in workspace)==1
    assert sum(item['kind']=='milestone' and item['title']=='Retry review' and item['project_id']==project_id for item in workspace)==1

def test_compound_action_links_tasks_to_preceding_project_list_or_task(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    cases=(
        ('create project: Dependent project then create task: Project task in project: Dependent project','project.create','task.create','project_id'),
        ('create list: Dependent list then create task: List task in list: Dependent list','list.create','task.create','parent_id'),
        ('create task: Parent task then create subtask: Child task under task: Parent task','task.create','task.create','parent_id'),
    )
    for instruction,parent_action,child_action,relationship_field in cases:
        preview=c.post('/api/actions/compound/preview',json={'instruction':instruction})
        assert preview.status_code==200,preview.text
        actions=preview.json()['actions']
        assert [item['action'] for item in actions]==[parent_action,child_action]
        assert actions[1]['depends_on_index']==0
        key=str(uuid.uuid4())
        request={'actions':actions,'idempotency_key':key,'approved':True}
        if parent_action=='list.create':
            original=universal_actions.execute
            calls={'count':0}
            def fail_list_child_once(action,http_request):
                calls['count']+=1
                if calls['count']==2:raise universal_actions.HTTPException(503,'Synthetic dependent task interruption.')
                return original(action,http_request)
            monkeypatch.setattr(universal_actions,'execute',fail_list_child_once)
            interrupted=c.post('/api/actions/compound/execute',json=request)
            assert interrupted.status_code==200 and interrupted.json()['status']=='partial'
            assert interrupted.json()['completed'][0]['record']['kind']=='list'
            monkeypatch.setattr(universal_actions,'execute',original)
        execute=c.post('/api/actions/compound/execute',json=request)
        assert execute.status_code==200,execute.text
        completed=execute.json()['completed']
        assert execute.json()['status']=='completed' and len(completed)==2, (instruction,execute.json())
        parent_id=completed[0]['record']['id']
        assert completed[1]['record'][relationship_field]==parent_id
        retry=c.post('/api/actions/compound/execute',json={'actions':actions,'idempotency_key':key,'approved':True})
        assert retry.status_code==200 and [item['replayed'] for item in retry.json()['completed']]==[True,True]
    workspace=c.get('/api/setup/records',params={'module':'workspace'}).json()['records']
    assert sum(item['kind']=='project' and item['title']=='Dependent project' for item in workspace)==1
    assert sum(item['kind']=='list' and item['title']=='Dependent list' for item in workspace)==1
    assert sum(item['title']=='Project task' and bool(item['project_id']) for item in workspace)==1
    assert sum(item['title']=='List task' and bool(item['parent_id']) for item in workspace)==1
    assert sum(item['title']=='Parent task' for item in workspace)==1
    assert sum(item['title']=='Child task' and bool(item['parent_id']) for item in workspace)==1

def test_compound_dependency_rejects_parent_title_mismatch_before_any_write(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    preview=c.post('/api/actions/compound/preview',json={'instruction':'create list: Approved list then create task: Child task in list: Approved list'})
    assert preview.status_code==200,preview.text
    actions=preview.json()['actions']
    actions[1]['parent_title']='list: Different list'
    before=c.get('/api/setup/status').json()['counts']
    result=c.post('/api/actions/compound/execute',json={'actions':actions,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert result.status_code==422
    assert c.get('/api/setup/status').json()['counts']==before

def test_compound_execution_rejects_tampered_repeated_target_before_any_write(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Execution target','content':'Original description'}).json()
    complete=c.post('/api/actions/preview',json={'instruction':'complete task: Execution target'}).json()
    rename=c.post('/api/actions/preview',json={'instruction':'rename task: Execution target to: Changed target'}).json()
    before=c.get('/api/setup/status').json()['counts']
    response=c.post('/api/actions/compound/execute',json={'actions':[complete,rename],'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert response.status_code==422
    assert 'same existing record more than once' in response.json()['detail']
    stored=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert stored['title']=='Execution target' and stored['status']=='active'
    assert c.get('/api/setup/status').json()['counts']==before

def test_action_desk_creates_canonical_list_with_approval_retry_and_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    before=c.get('/api/setup/status').json()['counts']
    preview=c.post('/api/actions/preview',json={'instruction':'create to-do list: Release checks'})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='list.create' and plan['title']=='Release checks'
    assert c.get('/api/setup/status').json()['counts']==before
    key=str(uuid.uuid4());request={**plan,'idempotency_key':key,'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True
    created=c.post('/api/actions/execute',json=request)
    assert created.status_code==201,created.text
    record=created.json()['record'];assert record['module']=='workspace' and record['kind']=='list'
    retry=c.post('/api/actions/execute',json=request)
    assert retry.status_code==201 and retry.json()['replayed'] and retry.json()['record']['id']==record['id']
    undo=c.post('/api/actions/receipts/'+created.json()['receipt_id']+'/undo',json={'approved':True})
    assert undo.status_code==200
    assert c.get('/api/setup/records',params={'module':'workspace'}).json()['records']==[]

def test_action_desk_renames_list_without_changing_linked_task_identity_and_supports_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    listing=c.post('/api/setup/records',json={'module':'workspace','kind':'list','title':'QA Queue','content':'Synthetic list'}).json()
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Run browser checks','content':'Synthetic child','parent_id':listing['id']}).json()
    preview=c.post('/api/actions/preview',json={'instruction':'rename to-do list: QA Queue to: Release QA Queue'})
    assert preview.status_code==200,preview.text
    plan=preview.json()
    assert plan['action']=='list.rename' and plan['target_id']==listing['id'] and plan['content']=='Release QA Queue'
    request={**plan,'idempotency_key':str(uuid.uuid4()),'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True
    result=c.post('/api/actions/execute',json=request)
    assert result.status_code==201,result.text
    updated=result.json()['record']
    assert updated['id']==listing['id'] and updated['title']=='Release QA Queue'
    child=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert child['parent_id']==listing['id']
    replay=c.post('/api/actions/execute',json=request)
    assert replay.status_code==201 and replay.json()['replayed'] is True
    receipt=result.json()['receipt_id']
    undone=c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True})
    assert undone.status_code==200
    restored=c.get('/api/setup/records',params={'module':'workspace','record_id':listing['id']}).json()['records'][0]
    child=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert restored['title']=='QA Queue' and child['parent_id']==listing['id']

def test_action_desk_list_rename_rejects_ambiguous_stale_and_changed_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    listing=c.post('/api/setup/records',json={'module':'workspace','kind':'list','title':'QA Queue','content':'Original'}).json()
    duplicate=c.post('/api/setup/records',json={'module':'workspace','kind':'list','title':'QA Queue','content':'Duplicate'}).json()
    assert c.post('/api/actions/preview',json={'instruction':'rename list: QA Queue to: Release Queue'}).status_code==409
    assert c.delete('/api/setup/records/'+duplicate['id']).status_code==200
    plan=c.post('/api/actions/preview',json={'instruction':'rename list: QA Queue to: Release Queue'}).json()
    changed={key:value for key,value in listing.items() if key in sp.Record.model_fields};changed['content']='Changed after preview'
    assert c.put('/api/setup/records/'+listing['id'],json=changed).status_code==200
    stale=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert stale.status_code==409
    refreshed=c.post('/api/actions/preview',json={'instruction':'rename list: QA Queue to: Release Queue'}).json()
    applied=c.post('/api/actions/execute',json={**refreshed,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert applied.status_code==201,applied.text
    record=applied.json()['record'];later={key:value for key,value in record.items() if key in sp.Record.model_fields};later['content']='Later edit'
    assert c.put('/api/setup/records/'+listing['id'],json=later).status_code==200
    assert c.post('/api/actions/receipts/'+applied.json()['receipt_id']+'/undo',json={'approved':True}).status_code==409
    final=c.get('/api/setup/records',params={'module':'workspace','record_id':listing['id']}).json()['records'][0]
    assert final['title']=='Release Queue' and final['content']=='Later edit'

def test_action_desk_appends_to_exact_note_idempotently_and_undo_restores_content(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    note=c.post('/api/setup/records',json={'module':'knowledge','kind':'note','title':'Release log','content':'Initial entry'}).json()
    before=c.get('/api/setup/status').json()['counts']
    preview=c.post('/api/actions/preview',json={'instruction':'Append to note: Release log with content: QA passed.'})
    assert preview.status_code==200,preview.text
    plan=preview.json()
    assert plan['action']=='note.append' and plan['target_id']==note['id'] and plan['target_title']=='Release log'
    assert plan['title']=='Release log' and plan['content']=='QA passed.'
    assert c.get('/api/setup/status').json()['counts']==before
    request={**plan,'idempotency_key':str(uuid.uuid4()),'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True
    result=c.post('/api/actions/execute',json=request)
    assert result.status_code==201,result.text
    updated=result.json()['record']
    assert updated['id']==note['id'] and updated['content']=='Initial entry\nQA passed.'
    replay=c.post('/api/actions/execute',json=request)
    assert replay.status_code==201 and replay.json()['replayed'] is True
    with sp.db() as db:
        stored=db.execute('SELECT result_json FROM action_receipts WHERE id=?',(result.json()['receipt_id'],)).fetchone()[0]
    assert 'Initial entry' not in stored and 'QA passed.' not in stored
    undone=c.post('/api/actions/receipts/'+result.json()['receipt_id']+'/undo',json={'approved':True})
    assert undone.status_code==200
    restored=c.get('/api/setup/records',params={'module':'knowledge','record_id':note['id']}).json()['records'][0]
    assert restored['content']=='Initial entry'
    assert c.post('/api/actions/execute',json=request).json()['status']=='undone'

def test_action_desk_note_append_rejects_ambiguous_stale_and_changed_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    note=c.post('/api/setup/records',json={'module':'knowledge','kind':'note','title':'Release log','content':'Initial'}).json()
    duplicate=c.post('/api/setup/records',json={'module':'knowledge','kind':'note','title':'Release log','content':'Other'}).json()
    instruction='Append to note: Release log with content: Second entry'
    assert c.post('/api/actions/preview',json={'instruction':instruction}).status_code==409
    assert c.delete('/api/setup/records/'+duplicate['id']).status_code==200
    plan=c.post('/api/actions/preview',json={'instruction':instruction}).json()
    edited={key:value for key,value in note.items() if key in sp.Record.model_fields};edited['content']='Changed before approval'
    assert c.put('/api/setup/records/'+note['id'],json=edited).status_code==200
    stale=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert stale.status_code==409
    fresh=c.post('/api/actions/preview',json={'instruction':instruction}).json()
    applied=c.post('/api/actions/execute',json={**fresh,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert applied.status_code==201,applied.text
    current=applied.json()['record'];later={key:value for key,value in current.items() if key in sp.Record.model_fields};later['content']=current['content']+'\nExternal edit'
    assert c.put('/api/setup/records/'+note['id'],json=later).status_code==200
    undo=c.post('/api/actions/receipts/'+applied.json()['receipt_id']+'/undo',json={'approved':True})
    assert undo.status_code==409
    final=c.get('/api/setup/records',params={'module':'knowledge','record_id':note['id']}).json()['records'][0]
    assert final['content']=='Changed before approval\nSecond entry\nExternal edit'

def test_action_desk_note_append_enforces_canonical_content_limit(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    note=c.post('/api/setup/records',json={'module':'knowledge','kind':'note','title':'Full note','content':'x'*50000})
    assert note.status_code==201,note.text
    plan=c.post('/api/actions/preview',json={'instruction':'Append to note: Full note with content: y'})
    assert plan.status_code==200,plan.text
    result=c.post('/api/actions/execute',json={**plan.json(),'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert result.status_code==422
    saved=c.get('/api/setup/records',params={'module':'knowledge','record_id':note.json()['id']}).json()['records'][0]
    assert len(saved['content'])==50000 and saved['content']=='x'*50000
    with sp.db() as db:assert db.execute("SELECT COUNT(*) FROM action_receipts WHERE action='note.append'").fetchone()[0]==0

def test_action_desk_can_target_an_exact_list_or_top_level_task(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    listing=c.post('/api/setup/records',json={'module':'workspace','kind':'list','title':'Release list','content':'Synthetic parent list'}).json()
    task_preview=c.post('/api/actions/preview',json={'instruction':'create task: Verify installer in list: Release list'})
    assert task_preview.status_code==200,task_preview.text
    plan=task_preview.json()
    assert plan['parent_id']==listing['id'] and plan['parent_title']=='Release list'
    action={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True}
    result=c.post('/api/actions/execute',json=action)
    assert result.status_code==201,result.text
    assert result.json()['record']['parent_id']==listing['id']

    parent=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Prepare release','content':'Synthetic parent task'}).json()
    subtask_preview=c.post('/api/actions/preview',json={'instruction':'create subtask: Check checksums under task: Prepare release'})
    assert subtask_preview.status_code==200,subtask_preview.text
    assert subtask_preview.json()['parent_id']==parent['id']
    subtask=c.post('/api/actions/execute',json={**subtask_preview.json(),'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert subtask.status_code==201,subtask.text
    assert subtask.json()['record']['parent_id']==parent['id']

    c.post('/api/setup/records',json={'module':'workspace','kind':'list','title':'Duplicate list','content':'First'}).raise_for_status()
    c.post('/api/setup/records',json={'module':'workspace','kind':'list','title':'Duplicate list','content':'Second'}).raise_for_status()
    ambiguous=c.post('/api/actions/preview',json={'instruction':'create task: Resolve duplicate names in list: Duplicate list'})
    assert ambiguous.status_code==409
    unknown=c.post('/api/actions/preview',json={'instruction':'create task: Resolve a missing target in list: Missing list'})
    assert unknown.status_code==422

    stale=c.post('/api/actions/preview',json={'instruction':'create task: Recheck release in list: Release list'}).json()
    renamed=c.put('/api/setup/records/'+listing['id'],json={'module':'workspace','kind':'list','title':'Renamed release list','content':'Synthetic parent list'})
    assert renamed.status_code==200,renamed.text
    stale_result=c.post('/api/actions/execute',json={**stale,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert stale_result.status_code==409

def test_action_desk_links_task_to_exact_project_and_undo_preserves_relationships(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Launch workspace','content':'Synthetic project'}).json()
    preview=c.post('/api/actions/preview',json={'instruction':'create task: Prepare demo in project: Launch workspace'})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['project_id']==project['id'] and plan['project_title']=='Launch workspace'
    assert c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']==[]
    key=str(uuid.uuid4());request={**plan,'idempotency_key':key,'approved':True}
    result=c.post('/api/actions/execute',json=request);assert result.status_code==201,result.text
    task=result.json()['record'];assert task['project_id']==project['id']
    filtered=c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']
    assert [item['id'] for item in filtered]==[task['id']]
    retry=c.post('/api/actions/execute',json=request);assert retry.status_code==201 and retry.json()['replayed'] and retry.json()['record']['id']==task['id']
    assert c.delete('/api/setup/records/'+project['id']).status_code==409
    project_update={k:v for k,v in project.items() if k in sp.Record.model_fields};project_update['status']='archived'
    assert c.put('/api/setup/records/'+project['id'],json=project_update).status_code==409
    undone=c.post('/api/actions/receipts/'+result.json()['receipt_id']+'/undo',json={'approved':True});assert undone.status_code==200
    assert c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']==[]
    assert c.delete('/api/setup/records/'+project['id']).status_code==200

def test_action_desk_rejects_project_renamed_after_task_preview(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Initial project','content':'Synthetic project'}).json()
    plan=c.post('/api/actions/preview',json={'instruction':'create task: Prepare demo in project: Initial project'}).json()
    changed={k:v for k,v in project.items() if k in sp.Record.model_fields};changed['title']='Renamed project'
    assert c.put('/api/setup/records/'+project['id'],json=changed).status_code==200
    response=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert response.status_code==409
    assert c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']==[]

def test_action_desk_creates_a_dated_project_milestone_with_receipt_and_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Release workspace','content':'Synthetic project'}).json()
    due=(datetime.now(timezone.utc)+timedelta(days=4)).isoformat()
    preview=c.post('/api/actions/preview',json={'instruction':f'create milestone: Release candidate for project: Release workspace due at {due}'})
    assert preview.status_code==200,preview.text
    plan=preview.json()
    assert plan['action']=='milestone.create' and plan['project_id']==project['id'] and plan['project_title']==project['title']
    assert plan['due'] and datetime.fromisoformat(plan['due'])>datetime.now(timezone.utc)
    key=str(uuid.uuid4());request={**plan,'idempotency_key':key,'approved':True}
    created=c.post('/api/actions/execute',json=request)
    assert created.status_code==201,created.text
    record=created.json()['record']
    assert record['kind']=='milestone' and record['project_id']==project['id'] and record['due']==plan['due']
    listed=c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']
    assert [item['id'] for item in listed]==[record['id']]
    replay=c.post('/api/actions/execute',json=request)
    assert replay.status_code==201 and replay.json()['replayed'] and replay.json()['record']['id']==record['id']
    assert c.delete('/api/setup/records/'+project['id']).status_code==409
    undone=c.post('/api/actions/receipts/'+created.json()['receipt_id']+'/undo',json={'approved':True})
    assert undone.status_code==200
    assert c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']==[]
    assert c.delete('/api/setup/records/'+project['id']).status_code==200

def test_action_desk_rejects_ambiguous_or_stale_milestone_project(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Initial milestone project','content':'Synthetic project'}).json()
    plan=c.post('/api/actions/preview',json={'instruction':'add milestone: Verify package for project: Initial milestone project'}).json()
    changed={key:value for key,value in project.items() if key in sp.Record.model_fields};changed['title']='Renamed milestone project'
    assert c.put('/api/setup/records/'+project['id'],json=changed).status_code==200
    response=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert response.status_code==409
    assert c.post('/api/actions/preview',json={'instruction':'create milestone: Missing link for project: Unknown project'}).status_code==422
    assert c.post('/api/actions/preview',json={'instruction':'create milestone: Bad date for project: Renamed milestone project due at 2020-01-01T10:00:00Z'}).status_code==422

def test_action_desk_completes_task_with_idempotent_receipt_and_safe_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Prepare release notes','content':'Synthetic task','status':'review'}).json()
    preview=c.post('/api/actions/preview',json={'instruction':'complete task: Prepare release notes'});assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='task.complete' and plan['target_id']==task['id'] and plan['target_title']==task['title']
    assert c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]['status']=='review'
    key=str(uuid.uuid4());denied=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':False});assert denied.status_code==403
    result=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert result.status_code==201,result.text
    assert result.json()['record']['id']==task['id'] and result.json()['record']['status']=='done'
    retry=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert retry.status_code==201 and retry.json()['replayed'] and retry.json()['record']['id']==task['id']
    receipt=result.json()['receipt_id'];undo=c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True});assert undo.status_code==200
    assert c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]['status']=='review'
    assert c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True}).json()['replayed'] is True
    assert c.get('/api/actions/receipts').json()['receipts'][0]['record_id']==task['id']

def test_action_desk_cancels_exact_reminder_and_can_restore_it_safely(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    due=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
    reminder=c.post('/api/setup/records',json={'module':'automation','kind':'reminder','title':'Call the dentist','content':'Call the dentist','due':due,'repeat_days':7}).json()
    preview=c.post('/api/actions/preview',json={'instruction':'cancel reminder: Call the dentist'})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='reminder.cancel' and plan['target_id']==reminder['id'] and plan['target_title']==reminder['title']
    assert c.get('/api/setup/records',params={'module':'automation','record_id':reminder['id']}).json()['records'][0]['status']=='active'
    key=str(uuid.uuid4());request={**plan,'idempotency_key':key,'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True
    result=c.post('/api/actions/execute',json=request);assert result.status_code==201,result.text
    archived=result.json()['record'];assert archived['id']==reminder['id'] and archived['status']=='archived' and archived['repeat_days']==7 and archived['due']==due
    replay=c.post('/api/actions/execute',json=request)
    assert replay.status_code==201 and replay.json()['replayed'] and replay.json()['record']['id']==reminder['id']
    assert c.post('/api/scheduler/reminders/claim',json={'owner_id':str(uuid.uuid4())}).json()['claims']==[]
    receipt=result.json()['receipt_id'];undo=c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True})
    assert undo.status_code==200 and undo.json()['status']=='undone'
    restored=c.get('/api/setup/records',params={'module':'automation','record_id':reminder['id']}).json()['records'][0]
    assert restored['status']=='active' and restored['due']==due and restored['repeat_days']==7
    claims=c.post('/api/scheduler/reminders/claim',json={'owner_id':str(uuid.uuid4())}).json()['claims']
    assert len(claims)==1 and claims[0]['kind']=='reminder'
    assert c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True}).json()['replayed'] is True

def test_action_desk_cancellation_requires_unique_exact_current_reminder(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path);due=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    assert c.post('/api/actions/preview',json={'instruction':'cancel reminder: Missing reminder'}).status_code==422
    first=c.post('/api/setup/records',json={'module':'automation','kind':'reminder','title':'Review budget','content':'Review budget','due':due}).json()
    assert c.post('/api/actions/preview',json={'instruction':'cancel reminder: review budget'}).json()['target_id']==first['id']
    second=c.post('/api/setup/records',json={'module':'automation','kind':'reminder','title':'Review budget','content':'Another reminder','due':due}).json()
    assert c.post('/api/actions/preview',json={'instruction':'cancel reminder: Review budget'}).status_code==409
    edited={key:value for key,value in first.items() if key in sp.Record.model_fields};edited['content']='Changed after preview'
    # Duplicate titles are intentionally ambiguous until one is removed.
    assert c.delete('/api/setup/records/'+second['id']).status_code==200
    stale=c.post('/api/actions/preview',json={'instruction':'cancel reminder: Review budget'}).json()
    assert c.put('/api/setup/records/'+first['id'],json=edited).status_code==200
    result=c.post('/api/actions/execute',json={**stale,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert result.status_code==409
    assert c.get('/api/setup/records',params={'module':'automation','record_id':first['id']}).json()['records'][0]['status']=='active'

def test_action_desk_reschedules_exact_reminder_with_retry_and_safe_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    old_due=(datetime.now(timezone.utc)+timedelta(days=3)).isoformat();new_due=(datetime.now(timezone.utc)+timedelta(days=9)).isoformat()
    reminder=c.post('/api/setup/records',json={'module':'automation','kind':'reminder','title':'Take medication','content':'Synthetic reminder','due':old_due,'repeat_days':7}).json()
    preview=c.post('/api/actions/preview',json={'instruction':f'reschedule reminder: Take medication to {new_due}'})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='reminder.reschedule' and plan['target_id']==reminder['id'] and plan['target_title']==reminder['title']
    assert plan['due']==datetime.fromisoformat(new_due).astimezone(timezone.utc).isoformat()
    assert c.get('/api/setup/records',params={'module':'automation','record_id':reminder['id']}).json()['records'][0]['due']==old_due
    key=str(uuid.uuid4());request={**plan,'idempotency_key':key,'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True;result=c.post('/api/actions/execute',json=request)
    assert result.status_code==201,result.text
    updated=result.json()['record'];assert updated['id']==reminder['id'] and updated['due']==plan['due'] and updated['repeat_days']==7
    retry=c.post('/api/actions/execute',json=request)
    assert retry.status_code==201 and retry.json()['replayed'] and retry.json()['record']['id']==reminder['id']
    receipt=result.json()['receipt_id'];undo=c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True})
    assert undo.status_code==200 and undo.json()['status']=='undone'
    restored=c.get('/api/setup/records',params={'module':'automation','record_id':reminder['id']}).json()['records'][0]
    assert restored['due']==old_due and restored['repeat_days']==7 and restored['status']=='active'

def test_action_desk_reschedule_rejects_ambiguous_and_stale_reminders(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path);due=(datetime.now(timezone.utc)+timedelta(days=3)).isoformat();new_due=(datetime.now(timezone.utc)+timedelta(days=6)).isoformat()
    first=c.post('/api/setup/records',json={'module':'automation','kind':'reminder','title':'Water plants','content':'Synthetic reminder','due':due}).json()
    second=c.post('/api/setup/records',json={'module':'automation','kind':'reminder','title':'Water plants','content':'Other synthetic reminder','due':due}).json()
    instruction=f'reschedule reminder: Water plants to {new_due}'
    assert c.post('/api/actions/preview',json={'instruction':instruction}).status_code==409
    assert c.delete('/api/setup/records/'+second['id']).status_code==200
    plan=c.post('/api/actions/preview',json={'instruction':instruction}).json()
    edited={key:value for key,value in first.items() if key in sp.Record.model_fields};edited['content']='Changed after preview'
    assert c.put('/api/setup/records/'+first['id'],json=edited).status_code==200
    result=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert result.status_code==409
    current=c.get('/api/setup/records',params={'module':'automation','record_id':first['id']}).json()['records'][0]
    assert current['due']==due and current['content']=='Changed after preview'

def test_action_desk_reschedules_exact_task_with_revision_check_retry_and_safe_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Prepare release','content':'Synthetic task'}).json()
    local_due=(datetime.now(timezone.utc)+timedelta(days=4)).astimezone(timezone(timedelta(hours=5,minutes=30)))
    preview=c.post('/api/actions/preview',json={'instruction':f'reschedule task: Prepare release to {local_due.isoformat()}'})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='task.reschedule' and plan['target_id']==task['id']
    assert datetime.fromisoformat(plan['due'])==local_due.astimezone(timezone.utc)
    invalid={**plan,'due':'2020-01-01T09:00:00+00:00','idempotency_key':str(uuid.uuid4()),'approved':True}
    assert c.post('/api/actions/execute',json=invalid).status_code==422
    key=str(uuid.uuid4());request={**plan,'idempotency_key':key,'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True
    result=c.post('/api/actions/execute',json=request);assert result.status_code==201,result.text
    updated=result.json()['record'];assert updated['id']==task['id'] and updated['due']==plan['due']
    replay=c.post('/api/actions/execute',json=request)
    assert replay.status_code==201 and replay.json()['replayed'] and replay.json()['record']['id']==task['id']
    receipt=result.json()['receipt_id'];undo=c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True})
    assert undo.status_code==200
    restored=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert restored['due']==task['due']
    assert c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True}).json()['replayed'] is True

def test_action_desk_reschedule_rejects_stale_task_and_changed_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Review build','content':'Synthetic task'}).json()
    due=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat()
    plan=c.post('/api/actions/preview',json={'instruction':f'move task: Review build due at {due}'}).json()
    changed={key:value for key,value in task.items() if key in sp.Record.model_fields};changed['content']='Edited after preview'
    assert c.put('/api/setup/records/'+task['id'],json=changed).status_code==200
    stale=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert stale.status_code==409
    assert c.post('/api/actions/preview',json={'instruction':'reschedule task: Review build to 2030-01-01T09:00'}).status_code==422
    refreshed=c.post('/api/actions/preview',json={'instruction':f'reschedule task: Review build to {due}'}).json()
    applied=c.post('/api/actions/execute',json={**refreshed,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert applied.status_code==201,applied.text
    updated=applied.json()['record'];changed={key:value for key,value in updated.items() if key in sp.Record.model_fields};changed['content']='Edited after schedule'
    assert c.put('/api/setup/records/'+task['id'],json=changed).status_code==200
    undo=c.post('/api/actions/receipts/'+applied.json()['receipt_id']+'/undo',json={'approved':True})
    assert undo.status_code==409
    final=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert final['due']==updated['due'] and final['content']=='Edited after schedule'

def test_action_desk_renames_exact_task_with_revision_protection_retry_and_safe_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Draft report','content':'Keep this description','status':'review'}).json()
    preview=c.post('/api/actions/preview',json={'instruction':'rename task: Draft report to: Finalize quarterly report'})
    assert preview.status_code==200,preview.text
    plan=preview.json()
    assert plan['action']=='task.rename' and plan['target_id']==task['id']
    assert plan['target_title']==task['title'] and plan['content']=='Finalize quarterly report'
    unchanged=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert unchanged['title']=='Draft report' and unchanged['content']=='Keep this description'
    key=str(uuid.uuid4());request={**plan,'idempotency_key':key,'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True
    result=c.post('/api/actions/execute',json=request)
    assert result.status_code==201,result.text
    updated=result.json()['record']
    assert updated['id']==task['id'] and updated['title']=='Finalize quarterly report'
    assert updated['content']=='Keep this description' and updated['status']=='review'
    retry=c.post('/api/actions/execute',json=request)
    assert retry.status_code==201 and retry.json()['replayed'] is True
    assert retry.json()['record']['id']==task['id']
    receipt=result.json()['receipt_id']
    undone=c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True})
    assert undone.status_code==200 and undone.json()['replayed'] is False
    restored=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert restored['title']=='Draft report' and restored['content']=='Keep this description'
    assert c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True}).json()['replayed'] is True

def test_action_desk_renames_exact_project_with_revision_protection_retry_and_safe_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Vaikunth roadmap','content':'Keep this project description'}).json()
    preview=c.post('/api/actions/preview',json={'instruction':'rename project: Vaikunth roadmap to: Vaikunth v0.8 roadmap'})
    assert preview.status_code==200,preview.text
    plan=preview.json()
    assert plan['action']=='project.rename' and plan['target_id']==project['id']
    assert plan['target_title']==project['title'] and plan['content']=='Vaikunth v0.8 roadmap'
    unchanged=c.get('/api/setup/records',params={'module':'workspace','record_id':project['id']}).json()['records'][0]
    assert unchanged['title']=='Vaikunth roadmap' and unchanged['content']=='Keep this project description'
    request={**plan,'idempotency_key':str(uuid.uuid4()),'approved':False}
    assert c.post('/api/actions/execute',json=request).status_code==403
    request['approved']=True
    result=c.post('/api/actions/execute',json=request)
    assert result.status_code==201,result.text
    updated=result.json()['record']
    assert updated['id']==project['id'] and updated['title']=='Vaikunth v0.8 roadmap'
    assert updated['content']=='Keep this project description'
    retry=c.post('/api/actions/execute',json=request)
    assert retry.status_code==201 and retry.json()['replayed'] is True
    receipt=result.json()['receipt_id']
    undone=c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True})
    assert undone.status_code==200 and undone.json()['replayed'] is False
    restored=c.get('/api/setup/records',params={'module':'workspace','record_id':project['id']}).json()['records'][0]
    assert restored['title']=='Vaikunth roadmap' and restored['content']=='Keep this project description'
    assert c.post('/api/actions/receipts/'+receipt+'/undo',json={'approved':True}).json()['replayed'] is True

def test_action_desk_project_rename_rejects_stale_target_and_changed_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Synthetic project','content':'Original'}).json()
    plan=c.post('/api/actions/preview',json={'instruction':'rename project: Synthetic project to: Renamed synthetic project'}).json()
    changed={key:value for key,value in project.items() if key in sp.Record.model_fields};changed['content']='Edited after preview'
    assert c.put('/api/setup/records/'+project['id'],json=changed).status_code==200
    stale=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert stale.status_code==409
    refreshed=c.post('/api/actions/preview',json={'instruction':'rename project: Synthetic project to: Renamed synthetic project'}).json()
    applied=c.post('/api/actions/execute',json={**refreshed,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert applied.status_code==201,applied.text
    changed={key:value for key,value in applied.json()['record'].items() if key in sp.Record.model_fields};changed['content']='Edited after rename'
    assert c.put('/api/setup/records/'+project['id'],json=changed).status_code==200
    undo=c.post('/api/actions/receipts/'+applied.json()['receipt_id']+'/undo',json={'approved':True})
    assert undo.status_code==409
    final=c.get('/api/setup/records',params={'module':'workspace','record_id':project['id']}).json()['records'][0]
    assert final['title']=='Renamed synthetic project' and final['content']=='Edited after rename'

def test_project_rename_parser_accepts_short_new_titles_and_old_titles_containing_to(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Research to Market','content':'Synthetic'}).json()
    preview=c.post('/api/actions/preview',json={'instruction':'rename project: Research to Market to: Q'})
    assert preview.status_code==200,preview.text
    plan=preview.json()
    assert plan['action']=='project.rename'
    assert plan['target_id']==project['id']
    assert plan['target_title']=='Research to Market'
    assert plan['content']=='Q'

def test_action_desk_project_rename_receipt_survives_encrypted_backup_restore(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    project=c.post('/api/setup/records',json={'module':'workspace','kind':'project','title':'Backup project','content':'Synthetic'}).json()
    plan=c.post('/api/actions/preview',json={'instruction':'rename project: Backup project to: Restored project'}).json()
    request={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True}
    renamed=c.post('/api/actions/execute',json=request)
    assert renamed.status_code==201,renamed.text
    password='synthetic project rename backup'
    exported=c.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    monkeypatch.setattr(sp,'ROOT',tmp_path/'project-rename-restore')
    restored=c.post('/api/setup/backup/restore',json={'password':password,'envelope':exported.json()['envelope'],'confirm':True})
    assert restored.status_code==200,restored.text
    records=c.get('/api/setup/records',params={'module':'workspace','record_id':project['id']}).json()['records']
    assert len(records)==1 and records[0]['title']=='Restored project'
    with sp.db() as db:
        receipt=db.execute("SELECT action,status,result_json FROM action_receipts WHERE action='project.rename'").fetchone()
        assert receipt['status']=='completed'
        payload=json.loads(receipt['result_json'])
        assert payload['record_id']==project['id'] and payload['previous_title']=='Backup project' and payload['applied_title']=='Restored project'
    replay=c.post('/api/actions/execute',json=request)
    assert replay.status_code==201 and replay.json()['replayed'] is True
    assert replay.json()['record']['id']==project['id'] and replay.json()['record']['title']=='Restored project'

def test_action_desk_rename_rejects_stale_ambiguous_and_changed_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Draft report','content':'Original'}).json()
    assert c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Draft report','content':'Duplicate'}).status_code==201
    ambiguous=c.post('/api/actions/preview',json={'instruction':'rename task: Draft report to: Finalize report'})
    assert ambiguous.status_code==409
    duplicate=c.get('/api/setup/records',params={'module':'workspace'}).json()['records']
    duplicate=next(row for row in duplicate if row['id']!=task['id'])
    c.delete('/api/setup/records/'+duplicate['id'])
    plan=c.post('/api/actions/preview',json={'instruction':'rename task: Draft report to: Finalize report'}).json()
    edited={key:value for key,value in task.items() if key in sp.Record.model_fields};edited['content']='Changed after preview'
    assert c.put('/api/setup/records/'+task['id'],json=edited).status_code==200
    stale=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert stale.status_code==409
    refreshed=c.post('/api/actions/preview',json={'instruction':'rename task: Draft report to: Finalize report'}).json()
    applied=c.post('/api/actions/execute',json={**refreshed,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert applied.status_code==201,applied.text
    record=applied.json()['record'];changed={key:value for key,value in record.items() if key in sp.Record.model_fields};changed['content']='Later edit'
    assert c.put('/api/setup/records/'+task['id'],json=changed).status_code==200
    undo=c.post('/api/actions/receipts/'+applied.json()['receipt_id']+'/undo',json={'approved':True})
    assert undo.status_code==409
    final=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert final['title']=='Finalize report' and final['content']=='Later edit'

def test_action_desk_creates_task_with_timezone_normalized_due_time(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    local_due=(datetime.now(timezone.utc)+timedelta(days=2)).astimezone(timezone(timedelta(hours=5,minutes=30)))
    plan=c.post('/api/actions/preview',json={'instruction':f'create task: Prepare launch due at {local_due.isoformat()}'})
    assert plan.status_code==200,plan.text
    payload=plan.json();assert payload['action']=='task.create' and payload['due'].endswith('+00:00')
    assert datetime.fromisoformat(payload['due'])==local_due.astimezone(timezone.utc)
    result=c.post('/api/actions/execute',json={**payload,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert result.status_code==201 and result.json()['record']['due']==payload['due']
    assert c.post('/api/actions/preview',json={'instruction':'create task: Prepare launch due at 2030-04-01T09:00'}).status_code==422
    past=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
    assert c.post('/api/actions/preview',json={'instruction':f'create task: Past target due at {past}'}).status_code==422

def test_action_desk_creates_recurring_reminder_on_canonical_record(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    local_due=(datetime.now(timezone.utc)+timedelta(days=2)).astimezone(timezone(timedelta(hours=5,minutes=30)))
    instruction=f'remind me to review project progress every 7 days starting at {local_due.isoformat()}'
    preview=c.post('/api/actions/preview',json={'instruction':instruction})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='reminder.create' and plan['repeat_days']==7
    assert datetime.fromisoformat(plan['due'])==local_due.astimezone(timezone.utc)
    result=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert result.status_code==201,result.text
    reminder=result.json()['record'];assert reminder['repeat_days']==7 and reminder['due']==plan['due']
    assert c.post('/api/actions/preview',json={'instruction':'remind me to review project progress every 0 days starting at '+local_due.isoformat()}).status_code==422
    assert c.post('/api/actions/preview',json={'instruction':'remind me to review project progress every 366 days starting at '+local_due.isoformat()}).status_code==422

def test_action_desk_parses_tomorrow_reminder_in_browser_timezone(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    response=c.post('/api/actions/preview',json={'instruction':'Remind me to take medication tomorrow at 9:15 AM.','timezone':'Asia/Kolkata'})
    assert response.status_code==200,response.text
    plan=response.json();local_due=datetime.fromisoformat(plan['due']).astimezone(ZoneInfo('Asia/Kolkata'))
    expected=(datetime.now(ZoneInfo('Asia/Kolkata'))+timedelta(days=1)).date()
    assert plan['action']=='reminder.create' and plan['title']=='take medication'
    assert (local_due.date(),local_due.hour,local_due.minute)==(expected,9,15)
    assert c.post('/api/actions/preview',json={'instruction':'Remind me to walk tomorrow at 9 PM','timezone':'Not/A_Real_Zone'}).status_code==422

def test_action_desk_parses_spoken_dotted_meridiem_from_local_dictation(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    response=c.post('/api/actions/preview',json={'instruction':'Remind me to review Vaikunthar tomorrow at 9 a.m.','timezone':'Asia/Kolkata'})
    assert response.status_code==200,response.text
    plan=response.json();local_due=datetime.fromisoformat(plan['due']).astimezone(ZoneInfo('Asia/Kolkata'))
    expected=(datetime.now(ZoneInfo('Asia/Kolkata'))+timedelta(days=1)).date()
    assert plan['action']=='reminder.create' and plan['title']=='review Vaikunthar'
    assert (local_due.date(),local_due.hour,local_due.minute)==(expected,9,0)

def test_action_desk_parses_relative_day_reminders_and_bounds_the_interval(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    before=datetime.now(timezone.utc)
    response=c.post('/api/actions/preview',json={'instruction':'remind me to water the plants in 3 days'})
    assert response.status_code==200,response.text
    plan=response.json();due=datetime.fromisoformat(plan['due'])
    assert plan['title']=='water the plants' and timedelta(days=3)<=due-before<=timedelta(days=3,seconds=2)
    assert c.post('/api/actions/preview',json={'instruction':'remind me to water the plants in 366 days'}).status_code==422

def test_action_desk_schedules_calendar_event_for_tomorrow_in_local_timezone(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    response=c.post('/api/actions/preview',json={'instruction':'schedule event: Vaikunth planning tomorrow at 2:30 PM','timezone':'Asia/Kolkata'})
    assert response.status_code==200,response.text
    plan=response.json();local_due=datetime.fromisoformat(plan['due']).astimezone(ZoneInfo('Asia/Kolkata'))
    assert plan['action']=='calendar_event.create' and plan['title']=='Vaikunth planning'
    assert local_due.date()==(datetime.now(ZoneInfo('Asia/Kolkata'))+timedelta(days=1)).date()
    assert (local_due.hour,local_due.minute)==(14,30)

def test_action_desk_rejects_nonexistent_and_ambiguous_local_reminder_times(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    class FrozenDateTime(datetime):
        frozen=datetime(2026,3,7,12,tzinfo=ZoneInfo('America/New_York'))
        @classmethod
        def now(cls,tz=None):return cls.frozen.astimezone(tz) if tz else cls.frozen.replace(tzinfo=None)
    monkeypatch.setattr(universal_actions,'datetime',FrozenDateTime)
    missing=c.post('/api/actions/preview',json={'instruction':'remind me to take a break tomorrow at 2:30 AM','timezone':'America/New_York'})
    assert missing.status_code==422 and 'does not exist' in missing.json()['detail']
    FrozenDateTime.frozen=datetime(2026,10,31,12,tzinfo=ZoneInfo('America/New_York'))
    repeated=c.post('/api/actions/preview',json={'instruction':'remind me to take a break tomorrow at 1:30 AM','timezone':'America/New_York'})
    assert repeated.status_code==422 and 'occurs twice' in repeated.json()['detail']

def test_action_desk_completion_requires_unique_unchanged_task_and_undo_checks_revision(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Unique review task','content':'Original'}).json()
    plan=c.post('/api/actions/preview',json={'instruction':'finish task: Unique review task'}).json()
    changed={k:v for k,v in task.items() if k in sp.Record.model_fields};changed['content']='Edited after preview'
    assert c.put('/api/setup/records/'+task['id'],json=changed).status_code==200
    stale=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True});assert stale.status_code==409
    active=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Duplicate completion target','content':'First'}).json()
    c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Duplicate completion target','content':'Second'})
    assert c.post('/api/actions/preview',json={'instruction':'complete task: Duplicate completion target'}).status_code==409
    unique=c.post('/api/actions/preview',json={'instruction':'complete task: Unique review task'}).json()
    done=c.post('/api/actions/execute',json={**unique,'idempotency_key':str(uuid.uuid4()),'approved':True}).json()
    current=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    edit={k:v for k,v in current.items() if k in sp.Record.model_fields};edit['content']='Changed after completion'
    assert c.put('/api/setup/records/'+task['id'],json=edit).status_code==200
    assert c.post('/api/actions/receipts/'+done['receipt_id']+'/undo',json={'approved':True}).status_code==409
    after=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert after['status']=='done' and after['content']=='Changed after completion'

def test_action_completion_undo_survives_encrypted_backup_restore(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    task=c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Restorable task completion','content':'Synthetic'}).json()
    plan=c.post('/api/actions/preview',json={'instruction':'complete task: Restorable task completion'}).json()
    completed=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True}).json()
    password='synthetic task completion backup'
    exported=c.post('/api/setup/backup/export',json={'password':password});assert exported.status_code==200,exported.text
    monkeypatch.setattr(sp,'ROOT',tmp_path/'completion-restore')
    backup=sp.decrypt(exported.json()['envelope'],password)
    receipt_payload=json.loads(backup['action_receipts'][0]['result_json']);receipt_payload['applied_hash']='0'*64
    backup['action_receipts'][0]['result_json']=json.dumps(receipt_payload,separators=(',',':'))
    malformed=sp.encrypt(json.dumps(backup,separators=(',',':')).encode(),password)
    invalid=c.post('/api/setup/backup/restore',json={'password':password,'envelope':malformed,'confirm':True})
    assert invalid.status_code==422
    restored=c.post('/api/setup/backup/restore',json={'password':password,'envelope':exported.json()['envelope'],'confirm':True})
    assert restored.status_code==200,restored.text
    task_after=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert task_after['status']=='done'
    undo=c.post('/api/actions/receipts/'+completed['receipt_id']+'/undo',json={'approved':True})
    assert undo.status_code==200,undo.text
    assert c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]['status']=='active'

def test_action_desk_creates_canonical_workspace_project(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    preview=c.post('/api/actions/preview',json={'instruction':'create project: Release readiness'});assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='project.create' and plan['title']=='Release readiness'
    result=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
    assert result.status_code==201,result.text
    project=result.json()['record'];assert (project['module'],project['kind'],project['title'])==('workspace','project','Release readiness')
    undo=c.post('/api/actions/receipts/'+result.json()['receipt_id']+'/undo',json={'approved':True})
    assert undo.status_code==200,undo.text
    assert c.get('/api/setup/records?module=workspace&query=Release%20readiness').json()['records']==[]

def test_action_desk_creates_canonical_knowledge_document_with_explicit_approval_and_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    preview=c.post('/api/actions/preview',json={'instruction':'create document: Design review brief with content: Decisions\n- Keep the local-first architecture\nNext: validate on Windows'})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='document.create' and plan['title']=='Design review brief'
    assert plan['content']=='Decisions\n- Keep the local-first architecture\nNext: validate on Windows'
    before=c.get('/api/setup/records',params={'module':'knowledge','kind':'document'}).json()['records'];assert not before
    denied=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':False});assert denied.status_code==403
    key=str(uuid.uuid4());result=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert result.status_code==201,result.text
    document=result.json()['record'];assert (document['module'],document['kind'],document['title'],document['content'])==('knowledge','document','Design review brief',plan['content'])
    retry=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert retry.status_code==201 and retry.json()['replayed'] and retry.json()['record']['id']==document['id']
    assert c.get('/api/setup/records',params={'module':'knowledge','kind':'document'}).json()['records'][0]['id']==document['id']
    undo=c.post('/api/actions/receipts/'+result.json()['receipt_id']+'/undo',json={'approved':True});assert undo.status_code==200
    assert c.get('/api/setup/records',params={'module':'knowledge','kind':'document'}).json()['records']==[]

def test_action_desk_remembers_canonical_preference_only_after_approval_and_supports_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    instruction='remember preference: I prefer concise synthetic QA summaries'
    preview=c.post('/api/actions/preview',json={'instruction':instruction})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert (plan['action'],plan['title'],plan['content'])==('preference.remember','I prefer concise synthetic QA summaries','I prefer concise synthetic QA summaries')
    assert c.get('/api/setup/records',params={'module':'memory','kind':'preference'}).json()['records']==[]
    key=str(uuid.uuid4())
    denied=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':False});assert denied.status_code==403
    assert c.get('/api/setup/records',params={'module':'memory','kind':'preference'}).json()['records']==[]
    result=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert result.status_code==201,result.text
    preference=result.json()['record'];assert (preference['module'],preference['kind'],preference['content'])==('memory','preference',plan['content'])
    retry=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert retry.status_code==201 and retry.json()['replayed'] and retry.json()['record']['id']==preference['id']
    undo=c.post('/api/actions/receipts/'+result.json()['receipt_id']+'/undo',json={'approved':True});assert undo.status_code==200
    assert c.get('/api/setup/records',params={'module':'memory','kind':'preference'}).json()['records']==[]

def test_action_desk_creates_bounded_countdown_timer(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    preview=c.post('/api/actions/preview',json={'instruction':'set timer for 15 minutes to Stretch break'});assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='timer.create' and plan['title']=='Stretch break'
    due=datetime.fromisoformat(plan['due'].replace('Z','+00:00'))
    assert timedelta(minutes=14)<due-datetime.now(timezone.utc)<timedelta(minutes=16)
    request={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True}
    result=c.post('/api/actions/execute',json=request)
    assert result.status_code==201,result.text
    timer=result.json()['record'];assert (timer['module'],timer['kind'],timer['title'])==('automation','timer','Stretch break')
    assert timer['repeat_days']==0 and timer['due']==plan['due']
    replay=c.post('/api/actions/execute',json=request);assert replay.status_code==201 and replay.json()['replayed'] is True and replay.json()['record']['id']==timer['id']
    assert c.get('/api/setup/automation/due').json()['records']==[]
    undo=c.post('/api/actions/receipts/'+result.json()['receipt_id']+'/undo',json={'approved':True});assert undo.status_code==200
    assert c.get('/api/setup/records?module=automation&query=Stretch%20break').json()['records']==[]
    for instruction in ('set timer for 0 minutes','set timer for 1441 minutes','set timer for 25 hours'):
        assert c.post('/api/actions/preview',json={'instruction':instruction}).status_code==422

def test_action_desk_creates_approved_canonical_alarm(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    local_due=(datetime.now(timezone.utc)+timedelta(days=2)).astimezone(timezone(timedelta(hours=5,minutes=30)))
    instruction=f'set alarm for {local_due.isoformat()} called Wake up'
    preview=c.post('/api/actions/preview',json={'instruction':instruction})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='alarm.create' and plan['title']=='Wake up'
    assert datetime.fromisoformat(plan['due'])==local_due.astimezone(timezone.utc)
    assert c.get('/api/setup/records',params={'module':'automation','kind':'alarm'}).json()['records']==[]
    key=str(uuid.uuid4())
    assert c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':False}).status_code==403
    created=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True})
    assert created.status_code==201,created.text
    alarm=created.json()['record'];assert (alarm['module'],alarm['kind'],alarm['title'],alarm['due'])==('automation','alarm','Wake up',plan['due'])
    replay=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True})
    assert replay.status_code==201 and replay.json()['replayed'] and replay.json()['record']['id']==alarm['id']
    assert c.post('/api/actions/execute',json={**plan,'repeat_days':1,'idempotency_key':str(uuid.uuid4()),'approved':True}).status_code==422
    assert c.post('/api/actions/receipts/'+created.json()['receipt_id']+'/undo',json={'approved':True}).status_code==200
    assert c.get('/api/setup/records',params={'module':'automation','kind':'alarm'}).json()['records']==[]
    assert c.post('/api/actions/preview',json={'instruction':'set alarm for 2020-01-01T09:00Z called Wake up'}).status_code==422

def test_action_desk_schedules_canonical_calendar_event_with_approval_and_undo(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    due=(datetime.now(timezone.utc)+timedelta(days=2)).replace(microsecond=0).isoformat()
    instruction=f'schedule event: Vaikunth planning at {due}'
    preview=c.post('/api/actions/preview',json={'instruction':instruction});assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='calendar_event.create' and plan['title']=='Vaikunth planning'
    assert plan['due']==datetime.fromisoformat(due).astimezone(timezone.utc).isoformat()
    denied=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':False});assert denied.status_code==403
    key=str(uuid.uuid4());result=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert result.status_code==201,result.text
    event=result.json()['record'];assert (event['module'],event['kind'],event['title'])==('communication','calendar_event','Vaikunth planning')
    assert c.get('/api/setup/records',params={'module':'communication','kind':'calendar_event'}).json()['records'][0]['id']==event['id']
    retry=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True});assert retry.json()['replayed'] and retry.json()['record']['id']==event['id']
    assert c.post('/api/actions/receipts/'+result.json()['receipt_id']+'/undo',json={'approved':True}).status_code==200
    assert c.get('/api/setup/records',params={'module':'communication','kind':'calendar_event'}).json()['records']==[]
    bad=c.post('/api/actions/preview',json={'instruction':'schedule event: Past event at 2020-01-01T12:00:00Z'});assert bad.status_code==422

def test_execute_creates_one_canonical_task_and_replay_is_idempotent(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path);key=str(uuid.uuid4())
    action={'action':'task.create','title':'Finish the Vaikunth checklist','content':'Finish the Vaikunth checklist','due':'','confirmation_required':True,'idempotency_key':key,'approved':True}
    first=c.post('/api/actions/execute',json=action)
    replay=c.post('/api/actions/execute',json=action)
    assert first.status_code==201,first.text
    assert replay.status_code==201,replay.text
    assert replay.json()['replayed'] is True
    assert first.json()['record']['id']==replay.json()['record']['id']
    records=c.get('/api/setup/records',params={'module':'workspace','kind':'task'}).json()['records']
    assert len(records)==1 and records[0]['id']==first.json()['record']['id']
    changed={**action,'title':'Different task','content':'Different task'}
    assert c.post('/api/actions/execute',json=changed).status_code==409

def test_execute_needs_explicit_approval_and_reminder_due_time(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    common={'title':'Prepare meeting','content':'Prepare meeting','confirmation_required':True,'idempotency_key':str(uuid.uuid4())}
    assert c.post('/api/actions/execute',json={'action':'task.create',**common,'approved':False}).status_code==403
    assert c.post('/api/actions/execute',json={'action':'reminder.create',**common,'approved':True}).status_code==422
    due=(datetime.now(timezone.utc)+timedelta(minutes=5)).replace(microsecond=0).isoformat()
    assert c.post('/api/actions/execute',json={'action':'reminder.create',**common,'due':due,'approved':True}).status_code==201

def test_notepad_action_uses_approved_idempotent_receipt_and_single_native_claim(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    preview=c.post('/api/actions/preview',json={'instruction':'open Notepad'})
    assert preview.status_code==200,preview.text
    plan=preview.json();assert plan['action']=='application.open' and plan['title']=='Notepad'
    assert 'may restore existing tabs or files' in plan['content']
    assert 'passes no file path or file contents' in plan['content']
    for unsafe in ('open notepad.exe','open Notepad C:\\secret.txt','open Notepad --help','open Calculator.exe','open Calculator C:\\secret.txt','open Calculator --help','open ../../calc.exe'):
        assert c.post('/api/actions/preview',json={'instruction':unsafe}).status_code==422
    key=str(uuid.uuid4())
    assert c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':False}).status_code==403
    tampered={**plan,'title':'C:\\Users\\owner\\evil.exe'}
    assert c.post('/api/actions/execute',json={**tampered,'idempotency_key':str(uuid.uuid4()),'approved':True}).status_code==422
    accepted=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True})
    assert accepted.status_code==201,accepted.text
    result=accepted.json();assert result['record']['kind']=='application' and result['native_launch']=={'app_id':'notepad','status':'pending'}
    replay=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True})
    assert replay.status_code==201 and replay.json()['replayed'] is True and replay.json()['receipt_id']==result['receipt_id']
    claim_path=f"/api/actions/receipts/{result['receipt_id']}/native-launch/claim"
    first_claim=c.post(claim_path,json={});assert first_claim.status_code==200 and first_claim.json()=={'should_launch':True,'app_id':'notepad','status':'launching'}
    retry_claim=c.post(claim_path,json={});assert retry_claim.status_code==200 and retry_claim.json()['should_launch'] is False and retry_claim.json()['status']=='launching'
    complete_path=f"/api/actions/receipts/{result['receipt_id']}/native-launch/complete"
    complete=c.post(complete_path,json={'status':'launched','process_id':1234});assert complete.status_code==200 and complete.json()['status']=='launched'
    assert c.post(complete_path,json={'status':'launched','process_id':1234}).json()['replayed'] is True
    assert c.post(claim_path,json={}).json()['should_launch'] is False
    with sp.db() as db:
        row=db.execute('SELECT action,result_json FROM action_receipts WHERE id=?',(result['receipt_id'],)).fetchone()
        assert row['action']=='application.open' and json.loads(row['result_json'])['native_launch']['process_id']==1234
        assert db.execute("SELECT COUNT(*) FROM action_receipts WHERE action='application.open'").fetchone()[0]==1
    assert c.post(f"/api/actions/receipts/{result['receipt_id']}/undo",json={'approved':True}).status_code==409

def test_calculator_action_is_allowlisted_idempotent_and_uses_a_single_native_claim(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    preview=c.post('/api/actions/preview',json={'instruction':'open Calculator'})
    assert preview.status_code==200,preview.text
    plan=preview.json()
    assert plan['action']=='application.open' and plan['title']=='Calculator'
    assert 'passes no file path, expression, or other input' in plan['content']
    key=str(uuid.uuid4())
    rejected=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':False})
    assert rejected.status_code==403
    accepted=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True})
    assert accepted.status_code==201,accepted.text
    result=accepted.json()
    assert result['record']['title']=='Calculator'
    assert result['native_launch']=={'app_id':'calculator','status':'pending'}
    replay=c.post('/api/actions/execute',json={**plan,'idempotency_key':key,'approved':True})
    assert replay.status_code==201 and replay.json()['replayed'] is True
    assert replay.json()['record']['title']=='Calculator'
    tampered_notepad=c.post('/api/actions/execute',json={**plan,'title':'Notepad','content':'Open Windows Notepad. Depending on its settings, it may restore existing tabs or files. Vaikunth passes no file path or file contents.','idempotency_key':key,'approved':True})
    assert tampered_notepad.status_code==409
    claim_path=f"/api/actions/receipts/{result['receipt_id']}/native-launch/claim"
    first=c.post(claim_path,json={})
    assert first.status_code==200 and first.json()=={'should_launch':True,'app_id':'calculator','status':'launching'}
    retry=c.post(claim_path,json={})
    assert retry.status_code==200 and retry.json()=={'should_launch':False,'app_id':'calculator','status':'launching','process_id':0}
    completed=c.post(f"/api/actions/receipts/{result['receipt_id']}/native-launch/complete",json={'status':'launched','process_id':321})
    assert completed.status_code==200 and completed.json()['status']=='launched'
    row=next(item for item in c.get('/api/actions/receipts').json()['receipts'] if item['id']==result['receipt_id'])
    assert row['native_launch_app_id']=='calculator' and row['native_launch_status']=='launched'

def test_native_launch_claim_is_marked_interrupted_after_backend_restart(monkeypatch,tmp_path):
    first=client(monkeypatch,tmp_path)
    with first as c:
        plan=c.post('/api/actions/preview',json={'instruction':'open Notepad'}).json()
        created=c.post('/api/actions/execute',json={**plan,'idempotency_key':str(uuid.uuid4()),'approved':True})
        assert created.status_code==201,created.text
        receipt_id=created.json()['receipt_id']
        claim=c.post(f'/api/actions/receipts/{receipt_id}/native-launch/claim',json={})
        assert claim.status_code==200 and claim.json()['status']=='launching'

    # A new TestClient lifespan represents a backend process restart. The old
    # launch may have succeeded before the old process exited, so never replay it.
    second=client(monkeypatch,tmp_path)
    with second as c:
        history=c.get('/api/actions/receipts').json()['receipts']
        recovered=next(row for row in history if row['id']==receipt_id)
        assert recovered['native_launch_status']=='interrupted'
        retry=c.post(f'/api/actions/receipts/{receipt_id}/native-launch/claim',json={})
        assert retry.status_code==200
        assert retry.json()=={'should_launch':False,'app_id':'notepad','status':'interrupted','process_id':0}
        with sp.db() as db:
            receipt=db.execute('SELECT result_json FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
            assert json.loads(receipt['result_json'])['native_launch']=={'app_id':'notepad','status':'interrupted'}

def test_v3_action_receipt_backup_validation_covers_the_complete_registry():
    now=datetime.now(timezone.utc).isoformat();rows=[];record_map={};actions=[
        'task.create','note.create','document.create','preference.remember','reminder.create','alarm.create',
        'list.create','project.create','milestone.create','timer.create','calendar_event.create','application.open',
    ]
    for action in actions:
        ident=str(uuid.uuid4());key=str(uuid.uuid4())
        payload={'record_id':'','native_launch':{'app_id':'notepad','status':'pending'}} if action=='application.open' else {'record_id':str(uuid.uuid4())}
        rows.append({'id':ident,'idempotency_key':key,'action':action,'payload_hash':'a'*64,
            'result_json':json.dumps(payload,separators=(',',':')),'status':'completed','created':now,'updated':now})
    task_id=str(uuid.uuid4());task=sp.Record(module='workspace',kind='task',title='Restored done task',content='Synthetic',status='done')
    task_hash=__import__('hashlib').sha256(task.model_dump_json().encode()).hexdigest()
    record_map[task_id]=task
    rows.append({'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),'action':'task.complete','payload_hash':'b'*64,
        'result_json':json.dumps({'record_id':task_id,'previous_status':'active','applied_hash':task_hash},separators=(',',':')),
        'status':'completed','created':now,'updated':now})
    scheduled=task.model_copy(update={'due':(datetime.now(timezone.utc)+timedelta(days=3)).isoformat()})
    scheduled_hash=__import__('hashlib').sha256(scheduled.model_dump_json().encode()).hexdigest();scheduled_id=str(uuid.uuid4());record_map[scheduled_id]=scheduled
    rows.append({'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),'action':'task.reschedule','payload_hash':'c'*64,
        'result_json':json.dumps({'record_id':scheduled_id,'previous_due':'','applied_due':scheduled.due,'applied_hash':scheduled_hash},separators=(',',':')),
        'status':'completed','created':now,'updated':now})
    renamed=task.model_copy(update={'title':'Renamed restored task'});renamed_hash=__import__('hashlib').sha256(renamed.model_dump_json().encode()).hexdigest();renamed_id=str(uuid.uuid4());record_map[renamed_id]=renamed
    rows.append({'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),'action':'task.rename','payload_hash':'d'*64,
        'result_json':json.dumps({'record_id':renamed_id,'previous_title':'Restored done task','applied_title':renamed.title,'applied_hash':renamed_hash},separators=(',',':')),
        'status':'completed','created':now,'updated':now})
    previous_list_title='Old '+'l'*156;applied_list_title='New '+'n'*156
    renamed_list=sp.Record(module='workspace',kind='list',title=applied_list_title,content='Synthetic');renamed_list_hash=__import__('hashlib').sha256(renamed_list.model_dump_json().encode()).hexdigest();renamed_list_id=str(uuid.uuid4());record_map[renamed_list_id]=renamed_list
    rows.append({'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),'action':'list.rename','payload_hash':'e'*64,
        'result_json':json.dumps({'record_id':renamed_list_id,'previous_title':previous_list_title,'applied_title':renamed_list.title,'applied_hash':renamed_list_hash},separators=(',',':')),
        'status':'completed','created':now,'updated':now})
    appended_note=sp.Record(module='knowledge',kind='note',title='Restored append note',content='Old entry\nNew entry');appended_hash=__import__('hashlib').sha256(appended_note.model_dump_json().encode()).hexdigest();appended_id=str(uuid.uuid4());record_map[appended_id]=appended_note
    rows.append({'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),'action':'note.append','payload_hash':'f'*64,
        'result_json':json.dumps({'record_id':appended_id,'previous_length':len('Old entry'),'applied_hash':appended_hash},separators=(',',':')),
        'status':'completed','created':now,'updated':now})
    cancelled=sp.Record(module='automation',kind='reminder',title='Restored reminder',content='Synthetic reminder',due=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),status='archived')
    cancelled_hash=__import__('hashlib').sha256(cancelled.model_dump_json().encode()).hexdigest();cancelled_id=str(uuid.uuid4());record_map[cancelled_id]=cancelled
    rows.append({'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),'action':'reminder.cancel','payload_hash':'1'*64,
        'result_json':json.dumps({'record_id':cancelled_id,'previous_status':'active','applied_hash':cancelled_hash},separators=(',',':')),
        'status':'completed','created':now,'updated':now})
    rescheduled_reminder=sp.Record(module='automation',kind='reminder',title='Rescheduled reminder',content='Synthetic reminder',due=(datetime.now(timezone.utc)+timedelta(days=5)).isoformat(),repeat_days=7)
    reminder_before=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat();rescheduled_hash=__import__('hashlib').sha256(rescheduled_reminder.model_dump_json().encode()).hexdigest();rescheduled_id=str(uuid.uuid4());record_map[rescheduled_id]=rescheduled_reminder
    rows.append({'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),'action':'reminder.reschedule','payload_hash':'2'*64,
        'result_json':json.dumps({'record_id':rescheduled_id,'previous_due':reminder_before,'applied_due':rescheduled_reminder.due,'applied_hash':rescheduled_hash},separators=(',',':')),
        'status':'completed','created':now,'updated':now})
    restored=sp.validate_backup_action_receipts(rows,record_map)
    assert {row['action'] for row in restored}==set(actions+['task.complete','task.reschedule','task.rename','list.rename','note.append','reminder.cancel','reminder.reschedule'])
    bad_append=next(row.copy() for row in rows if row['action']=='note.append');bad_append['result_json']=json.dumps({'record_id':appended_id,'previous_length':len(appended_note.content),'applied_hash':appended_hash})
    with __import__('pytest').raises(ValueError):sp.validate_backup_action_receipts([bad_append],record_map)
    app_receipt=next(row for row in restored if row['action']=='application.open')
    launch=json.loads(app_receipt['result_json'])['native_launch']
    assert launch['status']=='interrupted'
    calculator={**app_receipt,'id':str(uuid.uuid4()),'idempotency_key':str(uuid.uuid4()),
        'result_json':json.dumps({'record_id':'','native_launch':{'app_id':'calculator','status':'pending'}},separators=(',',':'))}
    restored_calculator=sp.validate_backup_action_receipts([calculator],{})
    assert json.loads(restored_calculator[0]['result_json'])['native_launch']=={'app_id':'calculator','status':'interrupted','process_id':0}
    calculator['result_json']=json.dumps({'record_id':'','native_launch':{'app_id':'arbitrary','status':'pending'}},separators=(',',':'))
    with __import__('pytest').raises(ValueError):sp.validate_backup_action_receipts([calculator],{})

def test_action_receipt_undo_removes_only_its_record_and_is_idempotent(monkeypatch,tmp_path):
    c=client(monkeypatch,tmp_path)
    action={'action':'note.create','title':'Meeting note','content':'Synthetic meeting note','due':'','confirmation_required':True,'idempotency_key':str(uuid.uuid4()),'approved':True}
    result=c.post('/api/actions/execute',json=action).json();record_id=result['record']['id']
    receipt_id=result['receipt_id']
    with sp.db() as db:
        stored=db.execute('SELECT result_json FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()[0]
    assert 'Synthetic meeting note' not in stored
    assert c.post(f'/api/actions/receipts/{receipt_id}/undo',json={'approved':False}).status_code==403
    assert c.post(f'/api/actions/receipts/{receipt_id}/undo',json={'approved':True}).json()['status']=='undone'
    assert c.post(f'/api/actions/receipts/{receipt_id}/undo',json={'approved':True}).json()['replayed'] is True
    assert c.get('/api/setup/records',params={'module':'knowledge','record_id':record_id}).status_code==404
    assert c.get('/api/actions/receipts').json()['receipts'][0]['status']=='undone'
