from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient

from backend import main, setup_platform as sp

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
