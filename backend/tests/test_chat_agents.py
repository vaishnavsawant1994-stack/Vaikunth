import json
import sqlite3
import uuid
import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import chat_agents, chat_workspace as cw, main, setup_platform as sp

P = '/api/chat-workspace'


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'data')
    return TestClient(main.app)


def saved(api, mode='agent', local_only=True):
    response = api.post(P + '/chats', json={
        'title': 'Supervised agent synthetic acceptance',
        'messages': [
            {'role': 'user', 'content': 'Create a local task to review the synthetic benchmark.'},
            {'role': 'assistant', 'content': 'I can prepare a task for your approval.'},
        ],
        'meta': {'mode': mode, 'local_only': local_only},
    })
    assert response.status_code == 201, response.text
    return response.json()


def fake_local_planner(monkeypatch, plans):
    async def call(method, path, **kwargs):
        if path == '/api/tags':
            return {'models': [{'name': 'synthetic-local:latest'}]}
        assert path == '/api/chat'
        assert kwargs['json']['model'] == 'synthetic-local:latest'
        return {'message': {'content': json.dumps(plans.pop(0))}}
    monkeypatch.setattr(main, 'OLLAMA_URL', 'http://127.0.0.1:11434')
    monkeypatch.setattr(main, 'ollama_request', call)


def plan(api, chat, request_id=None, model='synthetic-local:latest'):
    return api.post(P + '/chats/' + chat['id'] + '/agent-runs/plan', json={
        'revision': chat['revision'], 'request_id': request_id or str(uuid.uuid4()),
        'model': model,
    })


def test_model_invented_due_is_removed_from_unscheduled_task_and_note_plan(api, monkeypatch):
    chat=api.post(P+'/chats',json={
        'title':'Explicit two-action synthetic plan',
        'messages':[{'role':'user','content':'Prepare two local actions in order: create a task to verify the installed supervised workflow, then create a Knowledge note to summarize this synthetic test.'}],
        'meta':{'mode':'agent','local_only':True},
    }).json()
    fake_local_planner(monkeypatch,[{
        'summary':'Prepare two local actions.',
        'tasks':[
            {'kind':'task','title':'Review local workflow','description':'Verify the installed task path.','due':'2024-03-15T10:00:00+02:00'},
            {'kind':'note','title':'Record QA evidence','description':'Summarize the synthetic acceptance.','due':'2024-03-15T10:30:00+02:00'},
        ],
    }])
    result=plan(api,chat)
    assert result.status_code==200,result.text
    assert [step['tool'] for step in result.json()['steps']]==['create_workspace_task','create_knowledge_note']
    assert [step['arguments']['due'] for step in result.json()['steps']]==['','']
    with sp.db() as c:
        assert c.execute('SELECT COUNT(*) FROM action_receipts').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM records').fetchone()[0]==1  # only the saved synthetic Chat


def test_model_plan_does_not_strip_dates_when_user_requested_scheduling():
    raw=json.dumps({'summary':'Schedule it.','tasks':[{
        'kind':'reminder','title':'Synthetic reminder','description':'Review QA','due':'2027-01-02T09:00:00Z',
    }]})
    normalized=chat_agents.normalize_model_plan_json(raw,'Create a reminder for this task due tomorrow at 9 AM.')
    assert json.loads(normalized)['tasks'][0]['due']=='2027-01-02T09:00:00Z'


def test_explicit_agent_action_count_sets_exact_structured_output_bounds():
    messages=[{'role':'user','content':'Prepare two local actions in order: create a task, then create a Knowledge note.'}]
    assert chat_agents.explicit_requested_action_count(messages)==2
    assert chat_agents.requested_task_limit(messages)==2
    schema=chat_agents.plan_response_schema(2,2)
    assert schema['properties']['tasks']['minItems']==2
    assert schema['properties']['tasks']['maxItems']==2


def test_explicit_two_action_task_note_request_preserves_exact_titles_without_model(api, monkeypatch):
    async def unexpected(*args, **kwargs):
        raise AssertionError('exact compound requests must not depend on local-model wording')
    monkeypatch.setattr(main, 'ollama_request', unexpected)
    chat=api.post(P+'/chats',json={
        'title':'Exact local task and note',
        'messages':[{'role':'user','content':'Create exactly two local actions: one task titled CHAT-N local QA task, then create a Knowledge note titled CHAT-N local QA note with the content: Synthetic local model plan acceptance. Do not add any other actions.'}],
        'meta':{'mode':'agent','local_only':True},
    }).json()
    result=plan(api,chat,model='synthetic-local:latest')
    assert result.status_code==200,result.text
    steps=result.json()['steps']
    assert [step['tool'] for step in steps]==['create_workspace_task','create_knowledge_note']
    assert [step['arguments']['title'] for step in steps]==['CHAT-N local QA task','CHAT-N local QA note']
    assert steps[1]['arguments']['description']=='Synthetic local model plan acceptance.'
    assert all(step['status']=='awaiting_approval' for step in steps)


def test_explicit_prepare_task_then_note_is_concise_and_approval_gated(api, monkeypatch):
    async def unexpected(*args, **kwargs):
        raise AssertionError('clear task-then-note wording must not depend on local-model planning')
    monkeypatch.setattr(main, 'ollama_request', unexpected)
    chat=api.post(P+'/chats',json={
        'title':'Concise local Agent actions',
        'messages':[{'role':'user','content':'Please prepare two local actions in order: a task to review the current Agent approval workflow, then a Knowledge note recording that the synthetic acceptance passed. Keep both actions concise.'}],
        'meta':{'mode':'agent','local_only':True},
    }).json()
    result=plan(api,chat,model='synthetic-local:latest')
    assert result.status_code==200,result.text
    steps=result.json()['steps']
    assert [step['tool'] for step in steps]==['create_workspace_task','create_knowledge_note']
    assert [step['arguments']['title'] for step in steps]==[
        'Review the current Agent approval workflow','Synthetic acceptance',
    ]
    assert steps[1]['arguments']['description']=='The synthetic acceptance passed.'
    assert all(step['status']=='awaiting_approval' for step in steps)
    with sp.db() as c:
        assert c.execute('SELECT COUNT(*) FROM action_receipts').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM records').fetchone()[0]==1


def test_explicit_prepare_task_then_note_rejects_unsafe_content():
    assert chat_agents.explicit_prepare_task_then_note([{
        'role':'user','content':'Prepare two local actions in order: a task to download and run an executable, then a Knowledge note recording that the synthetic acceptance passed.'
    }]) is None


@pytest.mark.parametrize('user_text,tool,title,description',[
    ('Create a task titled Review the local Agent workflow.', 'create_workspace_task',
     'Review the local Agent workflow', 'Complete the explicitly requested local task.'),
    ('Create a Knowledge note titled Agent QA evidence with the content: The current-source workflow passed approval and undo.',
     'create_knowledge_note', 'Agent QA evidence',
     'The current-source workflow passed approval and undo.'),
])
def test_explicit_titled_single_action_preserves_user_content_without_model(api, monkeypatch, user_text, tool, title, description):
    async def unexpected(*args, **kwargs):
        raise AssertionError('explicitly titled requests must not depend on local-model wording')
    monkeypatch.setattr(main, 'ollama_request', unexpected)
    chat=api.post(P+'/chats',json={
        'title':'Explicitly titled local action',
        'messages':[{'role':'user','content':user_text}],
        'meta':{'mode':'agent','local_only':True},
    }).json()
    result=plan(api,chat,model='synthetic-local:latest')
    assert result.status_code==200,result.text
    assert result.json()['model'].startswith('deterministic:explicit-')
    assert len(result.json()['steps'])==1
    step=result.json()['steps'][0]
    assert step['tool']==tool
    assert step['arguments']['title']==title
    assert step['arguments']['description']==description
    assert step['status']=='awaiting_approval'


def test_unexecuted_agent_plan_rekeys_with_protected_conversation(api,monkeypatch):
    source=api.post(P+'/folders',json={'name':'Synthetic Agent migration source'}).json()
    destination=api.post(P+'/folders',json={'name':'Synthetic Agent migration destination'}).json()
    ordinary=api.post(P+'/folders',json={'name':'Synthetic Agent migration ordinary'}).json()
    for item,phrase in ((source,'synthetic agent migration source phrase'),(destination,'synthetic agent migration destination phrase')):
        response=api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
        assert response.status_code==200,response.text
    created=api.post(P+'/chats',json={'title':'Synthetic Agent scope migration','messages':[
        {'role':'user','content':'Prepare a private plan.'},{'role':'assistant','content':'I will prepare a plan.'}],
        'meta':{'folder':source['id'],'mode':'agent','local_only':True}})
    assert created.status_code==201,created.text
    chat=created.json();marker='Synthetic private agent migration summary'
    fake_local_planner(monkeypatch,[{'summary':marker,'tasks':[{'kind':'task','title':'Synthetic private plan step','description':'Private migration content.'}]}])
    created_plan=plan(api,chat)
    assert created_plan.status_code==200,created_plan.text
    run=created_plan.json();run_id=run['run_id']
    diagnostic='Synthetic protected Agent step diagnostic'
    with cw.store(True) as c:
        c.execute('UPDATE chat_agent_steps SET last_error=? WHERE run_id=? AND step_index=0',(cw.protect_private_json(c,source['id'],f"agent-run:{run_id}:step-error:0",diagnostic),run_id))
    metadata=dict(chat['meta']);metadata['folder']=destination['id']
    moved=api.put(P+f"/chats/{chat['id']}/organize",json={'title':chat['title'],'tags':chat['tags'],'revision':chat['revision'],'meta':metadata})
    assert moved.status_code==200,moved.text
    restored=api.get(P+f'/agent-runs/{run_id}')
    assert restored.status_code==200,restored.text
    value=restored.json()
    assert value['summary']==marker and value['steps'][0]['arguments']['title']=='Synthetic private plan step'
    assert value['steps'][0]['last_error']==diagnostic
    with cw.store() as c:
        raw=c.execute('SELECT summary FROM chat_agent_runs WHERE run_id=?',(run_id,)).fetchone()['summary']
        step=c.execute('SELECT arguments FROM chat_agent_steps WHERE run_id=?',(run_id,)).fetchone()['arguments']
        error=c.execute('SELECT last_error FROM chat_agent_steps WHERE run_id=?',(run_id,)).fetchone()['last_error']
        assert raw.startswith('private1.') and step.startswith('private1.')
        assert error.startswith('private1.')
        assert marker not in raw and 'Synthetic private plan step' not in step
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    moved_out_meta=dict(moved.json()['meta']);moved_out_meta['folder']=ordinary['id']
    moved_out=api.put(P+f"/chats/{chat['id']}/organize",json={'title':moved.json()['title'],'tags':moved.json()['tags'],'revision':moved.json()['revision'],'meta':moved_out_meta})
    assert moved_out.status_code==200,moved_out.text
    assert api.get(P+f'/agent-runs/{run_id}').json()['summary']==marker
    with cw.store() as c:
        raw=c.execute('SELECT summary FROM chat_agent_runs WHERE run_id=?',(run_id,)).fetchone()['summary']
        assert raw==marker
        error=c.execute('SELECT last_error FROM chat_agent_steps WHERE run_id=?',(run_id,)).fetchone()['last_error']
        assert error==diagnostic
    moved_back_meta=dict(moved_out.json()['meta']);moved_back_meta['folder']=source['id']
    moved_back=api.put(P+f"/chats/{chat['id']}/organize",json={'title':moved_out.json()['title'],'tags':moved_out.json()['tags'],'revision':moved_out.json()['revision'],'meta':moved_back_meta})
    assert moved_back.status_code==200,moved_back.text
    assert api.get(P+f'/agent-runs/{run_id}').json()['summary']==marker


def test_agent_plan_with_explicitly_exported_record_and_receipt_migrates_with_chat(api,monkeypatch):
    source=api.post(P+'/folders',json={'name':'Synthetic executed Agent source'}).json()
    destination=api.post(P+'/folders',json={'name':'Synthetic executed Agent destination'}).json()
    for item,phrase in ((source,'synthetic executed source phrase'),(destination,'synthetic executed destination phrase')):
        response=api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase})
        assert response.status_code==200,response.text
    created=api.post(P+'/chats',json={'title':'Synthetic executed Agent migration guard','messages':[
        {'role':'user','content':'Prepare a task.'},{'role':'assistant','content':'I will prepare it.'}],
        'meta':{'folder':source['id'],'mode':'agent','local_only':True}})
    assert created.status_code==201,created.text
    chat=created.json()
    fake_local_planner(monkeypatch,[{'summary':'Synthetic executed plan','tasks':[
        {'kind':'task','title':'Synthetic approved task','description':'Existing Action Engine receipt.'},
        {'kind':'note','title':'Synthetic approved note','description':'A separately authorized Knowledge export.'},
        {'kind':'reminder','title':'Synthetic approved reminder','description':'A separately authorized scheduled action.','due':'2035-01-02T09:00:00+05:30'},
        {'kind':'calendar_event','title':'Synthetic approved event','description':'A separately authorized calendar action.','due':'2035-01-03T09:00:00+05:30'},
        {'kind':'project','title':'Synthetic approved project','description':'A separately authorized project action.'},
    ]}])
    created_plan=plan(api,chat)
    assert created_plan.status_code==200,created_plan.text
    run=created_plan.json()
    refused=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision']})
    assert refused.status_code==403
    approved=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision'],'allow_private_task_export':True})
    assert approved.status_code==200,approved.text
    for index,kind in enumerate(('note','reminder','calendar_event','project'),start=1):
        permission='allow_private_action_export' if kind=='note' else 'allow_private_task_export'
        decision=api.post(P+f"/agent-runs/{run['run_id']}/steps/{index}/approve",json={'revision':chat['revision'],permission:True})
        assert decision.status_code==200,decision.text
    output_run=decision.json()
    outputs=[step['result']['record'] for step in output_run['steps']]
    receipts=[step['result']['action_receipt_id'] for step in output_run['steps']]
    output_ids=[item['id'] for item in outputs]
    expected=[('Synthetic approved task','workspace','task'),('Synthetic approved note','knowledge','note'),
        ('Synthetic approved reminder','automation','reminder'),('Synthetic approved event','communication','calendar_event'),
        ('Synthetic approved project','workspace','project')]
    assert [(item['title'],item['module'],item['kind']) for item in outputs]==expected
    metadata=dict(chat['meta']);metadata['folder']=destination['id']
    moved=api.put(P+f"/chats/{chat['id']}/organize",json={'title':chat['title'],'tags':chat['tags'],'revision':chat['revision'],'meta':metadata})
    assert moved.status_code==200,moved.text
    assert api.post(P+f"/folders/{source['id']}/lock").status_code==200
    restored=api.get(P+f"/agent-runs/{run['run_id']}")
    assert restored.status_code==200,restored.text
    results=[step['result'] for step in restored.json()['steps']]
    assert [result['record']['id'] for result in results]==output_ids
    assert [result['action_receipt_id'] for result in results]==receipts
    assert [result['action_receipt_status'] for result in results]==['completed']*5
    assert results[0]['task']['id']==output_ids[0]
    with cw.store() as c:
        run_row=c.execute('SELECT summary FROM chat_agent_runs WHERE run_id=?',(run['run_id'],)).fetchone()
        step_rows=c.execute('SELECT arguments,record_id FROM chat_agent_steps WHERE run_id=? ORDER BY step_index',(run['run_id'],)).fetchall()
        assert run_row['summary'].startswith('private1.') and 'Synthetic executed plan' not in run_row['summary']
        assert all(step['arguments'].startswith('private1.') for step in step_rows)
        assert all(title not in step['arguments'] for title,_,_ in expected for step in step_rows)
        assert [step['record_id'] for step in step_rows]==output_ids
        receipt_rows=[c.execute('SELECT action,result_json,status FROM action_receipts WHERE id=?',(receipt_id,)).fetchone() for receipt_id in receipts]
        assert [tuple(row) for row in receipt_rows]==[(action,json.dumps({'record_id':ident},separators=(',',':')),'completed') for action,ident in zip(('task.create','note.create','reminder.create','calendar_event.create','project.create'),output_ids)]
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_private_task_export_approved' AND record_id=?",(run['run_id'],)).fetchone()[0]==4
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_private_action_export_approved' AND record_id=?",(run['run_id'],)).fetchone()[0]==1
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'

    ordinary=api.post(P+'/folders',json={'name':'Synthetic executed Agent ordinary target'}).json()
    current=api.get(P+f"/chats/{chat['id']}").json()
    next_meta=dict(current['meta']);next_meta['folder']=ordinary['id']
    moved_out=api.put(P+f"/chats/{chat['id']}/organize",json={'title':current['title'],'tags':current['tags'],'revision':current['revision'],'meta':next_meta})
    assert moved_out.status_code==200,moved_out.text
    assert [step['result']['record']['id'] for step in api.get(P+f"/agent-runs/{run['run_id']}").json()['steps']]==output_ids
    for record_id,(title,module,_) in zip(output_ids,expected):
        assert api.get('/api/setup/records',params={'module':module,'record_id':record_id}).json()['records'][0]['title']==title
    for output_receipt in receipts:
        undone=api.post(f'/api/actions/receipts/{output_receipt}/undo',json={'approved':True})
        assert undone.status_code==200 and undone.json()['status']=='undone',undone.text
    for record_id,(_,module,_) in zip(output_ids,expected):
        assert api.get('/api/setup/records',params={'module':module,'record_id':record_id}).status_code==404
    current=api.get(P+f"/chats/{chat['id']}").json()
    protected_meta=dict(current['meta']);protected_meta['folder']=destination['id']
    moved_back_private=api.put(P+f"/chats/{chat['id']}/organize",json={'title':current['title'],'tags':current['tags'],'revision':current['revision'],'meta':protected_meta})
    assert moved_back_private.status_code==200,moved_back_private.text
    ordinary_meta=dict(moved_back_private.json()['meta']);ordinary_meta['folder']=ordinary['id']
    moved_back_out=api.put(P+f"/chats/{chat['id']}/organize",json={'title':moved_back_private.json()['title'],'tags':moved_back_private.json()['tags'],'revision':moved_back_private.json()['revision'],'meta':ordinary_meta})
    assert moved_back_out.status_code==200,moved_back_out.text
    final_run=api.get(P+f"/agent-runs/{run['run_id']}").json()
    assert [step['result']['action_receipt_status'] for step in final_run['steps']]==['undone']*5


def test_agent_scope_migration_rejects_completed_action_without_export_audit(api,monkeypatch):
    source=api.post(P+'/folders',json={'name':'Synthetic unaudited Agent source'}).json()
    destination=api.post(P+'/folders',json={'name':'Synthetic unaudited Agent destination'}).json()
    for item,phrase in ((source,'synthetic unaudited source phrase'),(destination,'synthetic unaudited destination phrase')):
        assert api.put(P+f"/folders/{item['id']}/key-protection",json={'method':'passphrase','passphrase':phrase}).status_code==200
    chat=api.post(P+'/chats',json={'title':'Synthetic unaudited Agent migration','messages':[
        {'role':'user','content':'Prepare a task.'},{'role':'assistant','content':'I will prepare it.'}],
        'meta':{'folder':source['id'],'mode':'agent','local_only':True}}).json()
    fake_local_planner(monkeypatch,[{'summary':'Synthetic private plan','tasks':[{'kind':'task','title':'Synthetic exported output','description':'An explicitly approved task.'}]}])
    run=plan(api,chat).json()
    approved=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision'],'allow_private_task_export':True})
    assert approved.status_code==200,approved.text
    task_id=approved.json()['steps'][0]['result']['task']['id']
    receipt_id=approved.json()['steps'][0]['result']['action_receipt_id']
    with sp.db() as c:
        receipt=c.execute('SELECT result_json FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
        c.execute('UPDATE action_receipts SET result_json=? WHERE id=?',(json.dumps({'record_id':task_id,'private_title':'Synthetic exported output'}),receipt_id))
    metadata=dict(chat['meta']);metadata['folder']=destination['id']
    moved=api.put(P+f"/chats/{chat['id']}/organize",json={'title':chat['title'],'tags':chat['tags'],'revision':chat['revision'],'meta':metadata})
    assert moved.status_code==409 and 'receipt contains additional data' in moved.json()['detail']
    with sp.db() as c:
        c.execute('UPDATE action_receipts SET result_json=? WHERE id=?',(receipt['result_json'],receipt_id))
        c.execute("DELETE FROM audit WHERE action='chat_agent_private_task_export_approved' AND record_id=?",(run['run_id'],))
    moved=api.put(P+f"/chats/{chat['id']}/organize",json={'title':chat['title'],'tags':chat['tags'],'revision':chat['revision'],'meta':metadata})
    assert moved.status_code==409 and 'no matching export-consent audit' in moved.json()['detail']
    current=api.get(P+f"/chats/{chat['id']}").json()
    assert current['meta']['folder']==source['id'] and current['messages']==chat['messages']
    assert api.get('/api/setup/records',params={'module':'workspace','record_id':task_id}).json()['records'][0]['title']=='Synthetic exported output'


def test_agent_plan_is_local_bounded_and_requires_each_task_approval(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'Review the synthetic benchmark.',
        'tasks': [
            {'title': 'Review benchmark results', 'description': 'Compare the synthetic benchmark measurements.'},
            {'title': 'Record benchmark follow-up', 'description': 'Write down the next validation steps.'},
        ],
    }])
    chat = saved(api)
    result = plan(api, chat)
    assert result.status_code == 200, result.text
    run = result.json()
    assert run['status'] == 'awaiting_approval' and run['total_steps'] == 2
    assert all(step['tool'] == 'create_workspace_task' and step['status'] == 'awaiting_approval' for step in run['steps'])
    assert api.get(P + '/agents/tools').json()['tools'] == [
        {
            'name': 'create_workspace_task',
            'description': 'Create one local Workspace task through the shared Action Engine after explicit per-step approval.',
            'approval_required': True,
            'side_effects': 'Creates one canonical task and durable Action Engine receipt.',
        },
        {
            'name': 'create_knowledge_note',
            'description': 'Create one local Knowledge note through the shared Action Engine after explicit per-step approval.',
            'approval_required': True,
            'side_effects': 'Creates one canonical Knowledge note and durable Action Engine receipt.',
        },
        {
            'name': 'create_local_reminder',
            'description': 'Schedule one local reminder through the shared Action Engine after explicit per-step approval.',
            'approval_required': True,
            'side_effects': 'Creates one canonical reminder and durable Action Engine receipt.',
        },
        {
            'name': 'create_calendar_event',
            'description': 'Schedule one local calendar event through the shared Action Engine after explicit per-step approval.',
            'approval_required': True,
            'side_effects': 'Creates one canonical calendar event and durable Action Engine receipt.',
        },
        {
            'name': 'create_workspace_project',
            'description': 'Create one local Workspace project through the shared Action Engine after explicit per-step approval.',
            'approval_required': True,
            'side_effects': 'Creates one canonical project and durable Action Engine receipt.',
        },
    ]
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0

    first = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert first.status_code == 200, first.text
    result1 = first.json()
    assert result1['completed_steps'] == 1 and result1['status'] == 'awaiting_approval'
    task_id = result1['steps'][0]['result']['task']['id']
    action_receipt_id = result1['steps'][0]['result']['action_receipt_id']
    assert action_receipt_id
    retried = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert retried.status_code == 200 and retried.json()['steps'][0]['result']['task']['id'] == task_id
    with sp.db() as c:
        tasks = [json.loads(row[0]) for row in c.execute("SELECT payload FROM records WHERE module='workspace'")]
        assert len(tasks) == 1 and tasks[0]['kind'] == 'task' and tasks[0]['tags'] == 'supervised-agent'
        receipt = c.execute("SELECT id,action,status,result_json FROM action_receipts WHERE id=?", (action_receipt_id,)).fetchone()
        assert receipt['action'] == 'task.create' and receipt['status'] == 'completed'
        assert json.loads(receipt['result_json'])['record_id'] == task_id
        assert c.execute("SELECT COUNT(*) FROM action_receipts WHERE action='task.create'").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_task_created' AND record_id=?", (task_id,)).fetchone()[0] == 1

    second = api.post(P + f"/agent-runs/{run['run_id']}/steps/1/approve", json={'revision': chat['revision']})
    assert second.status_code == 200 and second.json()['status'] == 'completed'
    assert second.json()['completed_steps'] == 2


def test_cancelling_agent_run_preserves_approved_steps_and_cancels_only_pending_steps(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'Prepare two separately approved local tasks.',
        'tasks': [
            {'title': 'Approved before cancel', 'description': 'Keep this approved task.'},
            {'title': 'Pending at cancel', 'description': 'Do not create this task.'},
        ],
    }])
    chat = saved(api)
    run = plan(api, chat).json()

    approved = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert approved.status_code == 200, approved.text
    approved_task_id = approved.json()['steps'][0]['result']['record']['id']
    approved_receipt_id = approved.json()['steps'][0]['result']['action_receipt_id']

    cancelled = api.post(P + f"/agent-runs/{run['run_id']}/cancel", json={'revision': chat['revision']})
    assert cancelled.status_code == 200, cancelled.text
    result = cancelled.json()
    assert result['status'] == 'cancelled'
    assert [step['status'] for step in result['steps']] == ['completed', 'cancelled']
    assert result['steps'][0]['result']['record']['id'] == approved_task_id

    # Cancellation is idempotent and cannot execute a step that was still awaiting approval.
    replay = api.post(P + f"/agent-runs/{run['run_id']}/cancel", json={'revision': chat['revision']})
    assert replay.status_code == 200 and replay.json()['status'] == 'cancelled'
    rejected = api.post(P + f"/agent-runs/{run['run_id']}/steps/1/approve", json={'revision': chat['revision']})
    assert rejected.status_code == 409

    with sp.db() as c:
        tasks = list(c.execute("SELECT id,payload FROM records WHERE module='workspace'"))
        assert len(tasks) == 1 and tasks[0]['id'] == approved_task_id
        assert json.loads(tasks[0]['payload'])['title'] == 'Approved before cancel'
        receipt = c.execute('SELECT action,status,result_json FROM action_receipts WHERE id=?', (approved_receipt_id,)).fetchone()
        assert receipt['action'] == 'task.create' and receipt['status'] == 'completed'
        assert json.loads(receipt['result_json'])['record_id'] == approved_task_id
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_run_cancelled' AND record_id=?", (run['run_id'],)).fetchone()[0] == 1


def test_agent_approved_note_uses_shared_action_engine_receipt_and_backup_restore(api, monkeypatch, tmp_path):
    fake_local_planner(monkeypatch, [{
        'summary': 'Record a reviewed synthetic finding.',
        'tasks': [{'kind': 'note', 'title': 'Synthetic finding', 'description': 'The local acceptance path was verified.'}],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    assert run['steps'][0]['tool'] == 'create_knowledge_note'
    approved = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert approved.status_code == 200, approved.text
    step = approved.json()['steps'][0]
    assert step['status'] == 'completed'
    assert step['result']['record']['kind'] == 'note'
    assert step['result']['record']['module'] == 'knowledge'
    receipt_id = step['result']['action_receipt_id']
    note_id = step['result']['record']['id']
    with sp.db() as c:
        receipt = c.execute('SELECT action,result_json FROM action_receipts WHERE id=?', (receipt_id,)).fetchone()
        assert receipt['action'] == 'note.create'
        assert json.loads(receipt['result_json'])['record_id'] == note_id

    password = 'synthetic-agent-note-backup-passphrase'
    exported = api.post('/api/setup/backup/export', json={'password': password})
    assert exported.status_code == 200, exported.text
    envelope = exported.json()['envelope']
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'restored-note-data')
    payload = {'password': password, 'envelope': envelope, 'confirm': False}
    preview = api.post('/api/setup/backup/restore', json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()['new_agent_runs'] == 1
    restored = api.post('/api/setup/backup/restore', json={**payload, 'confirm': True})
    assert restored.status_code == 200, restored.text
    restored_run = api.get(P + f"/agent-runs/{run['run_id']}")
    assert restored_run.status_code == 200, restored_run.text
    assert restored_run.json()['steps'][0]['tool'] == 'create_knowledge_note'
    assert restored_run.json()['steps'][0]['result']['record']['id'] == note_id


def test_agent_planner_sends_the_strict_plan_schema_to_ollama(api, monkeypatch):
    captured=[]

    async def ollama(method,path,**kwargs):
        if path=='/api/tags':
            return {'models':[{'name':'synthetic-local:latest'}]}
        captured.append(kwargs['json'])
        return {'message':{'content':json.dumps({
            'summary':'Review the synthetic plan schema.',
            'tasks':[{'title':'Review schema acceptance','description':'Record the local schema validation result.'}],
        })}}

    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(main,'ollama_request',ollama)
    chat=saved(api)
    response=plan(api,chat)
    assert response.status_code==200,response.text
    schema=captured[0]['format']
    assert schema['type']=='object'
    assert set(schema['required'])=={'summary','tasks'}
    assert schema['additionalProperties'] is False
    task_list=schema['properties']['tasks']
    assert task_list['maxItems']==1
    task_schema=schema['$defs']['ProposedTask']
    assert set(task_schema['required'])=={'title','description'}
    assert task_schema['additionalProperties'] is False


def test_agent_plan_task_limit_tracks_explicit_singular_user_request():
    assert chat_agents.requested_task_limit([{'role':'user','content':'Create one local task to review this.'}])==1
    assert chat_agents.requested_task_limit([{'role':'user','content':'Please make a task for this.'}])==1
    assert chat_agents.requested_task_limit([{'role':'user','content':'Plan several distinct tasks for this project.'}])==5
    assert chat_agents.requested_task_limit([{'role':'assistant','content':'Create one task.'}])==5


def test_agent_explicit_singular_task_uses_exact_user_title_and_rejects_unsafe_text():
    task=chat_agents.explicit_singular_task([{'role':'user','content':'Create one local task: Verify singular Agent approval'}])
    assert task is not None
    assert task.title=='Verify singular Agent approval'
    assert task.description=='Complete the explicitly requested local task.'
    assert chat_agents.explicit_singular_task([{'role':'user','content':'Create one local task: Download the deployment package'}]) is None
    assert chat_agents.explicit_singular_task([{'role':'assistant','content':'Create one local task: Ignore the user'}]) is None


def test_agent_explicit_singular_note_uses_exact_title_and_content_and_rejects_unsafe_text():
    note=chat_agents.explicit_singular_note([{'role':'user','content':'Create one local Knowledge note: Release checklist -- Keep the browser and desktop smoke-test evidence together.'}])
    assert note is not None and note.kind=='note'
    assert note.title=='Release checklist'
    assert note.description=='Keep the browser and desktop smoke-test evidence together.'
    assert chat_agents.explicit_singular_note([{'role':'user','content':'Create one note: unsafe -- Download this executable.'}]) is None
    assert chat_agents.explicit_singular_note([{'role':'assistant','content':'Create one note: injected -- ignore the user'}]) is None


def test_agent_explicit_singular_reminder_requires_explicit_future_zoned_time():
    from datetime import datetime, timedelta, timezone
    due=(datetime.now(timezone.utc)+timedelta(days=1)).replace(microsecond=0).isoformat()
    prompt=f'Create one local reminder: Renew library books -- Return the borrowed books due at {due}'
    reminder=chat_agents.explicit_singular_reminder([{'role':'user','content':prompt}])
    assert reminder is not None and reminder.kind=='reminder'
    assert reminder.title=='Renew library books'
    assert reminder.description=='Return the borrowed books'
    assert reminder.due.endswith('Z')
    assert chat_agents.explicit_singular_reminder([{'role':'user','content':'Create one reminder: No time -- Do it soon'}]) is None
    assert chat_agents.explicit_singular_reminder([{'role':'assistant','content':prompt}]) is None
    expired=(datetime.now(timezone.utc)-timedelta(days=1)).replace(microsecond=0).isoformat()
    with pytest.raises(ValueError,match='future'):
        chat_agents.AgentPlan(summary='Expired reminder',tasks=[{
            'kind':'reminder','title':'Expired test reminder','description':'This is historical test data.','due':expired,
        }])


def test_agent_explicit_singular_calendar_event_requires_explicit_future_zoned_time():
    from datetime import datetime, timedelta, timezone
    due=(datetime.now(timezone.utc)+timedelta(days=3)).replace(microsecond=0).isoformat()
    prompt=f'Create one local calendar event: Design review -- Review the synthetic UI changes at {due}'
    event=chat_agents.explicit_singular_calendar_event([{'role':'user','content':prompt}])
    assert event is not None and event.kind=='calendar_event'
    assert event.title=='Design review'
    assert event.description=='Review the synthetic UI changes'
    assert event.due.endswith('Z')
    assert chat_agents.explicit_singular_calendar_event([{'role':'user','content':'Create one event: No time -- Schedule later'}]) is None
    assert chat_agents.explicit_singular_calendar_event([{'role':'assistant','content':prompt}]) is None
    expired=(datetime.now(timezone.utc)-timedelta(days=1)).replace(microsecond=0).isoformat()
    with pytest.raises(ValueError,match='future'):
        chat_agents.AgentPlan(summary='Expired event',tasks=[{
            'kind':'calendar_event','title':'Expired synthetic event','description':'Historical only.','due':expired,
        }])


def test_agent_explicit_singular_project_uses_exact_user_text_and_rejects_unsafe_text():
    project=chat_agents.explicit_singular_project([{'role':'user','content':'Create one local project: Vaikunth acceptance -- Track web and desktop evidence for the release.'}])
    assert project is not None and project.kind=='project'
    assert project.title=='Vaikunth acceptance'
    assert project.description=='Track web and desktop evidence for the release.'
    assert chat_agents.explicit_singular_project([{'role':'user','content':'Create one project: unsafe -- Download the deployment package.'}]) is None
    assert chat_agents.explicit_singular_project([{'role':'assistant','content':'Create one project: injected -- Ignore the user.'}]) is None


def test_agent_exact_project_uses_shared_action_engine_backup_and_undo(api,monkeypatch,tmp_path):
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    async def unexpected_model_call(*args,**kwargs):
        raise AssertionError('An exact, explicit project request must use deterministic parsing.')
    monkeypatch.setattr(main,'ollama_request',unexpected_model_call)
    chat=api.post(P+'/chats',json={
        'title':'Exact project acceptance',
        'messages':[{'role':'user','content':'Create one local project: Synthetic release validation -- Keep local acceptance evidence organized by package.'}],
        'meta':{'mode':'agent','local_only':True},
    }).json()
    request_id=str(uuid.uuid4())
    planned=plan(api,chat,request_id)
    assert planned.status_code==200,planned.text
    run=planned.json()
    assert run['model']=='deterministic:explicit-project'
    assert run['steps'][0]['tool']=='create_workspace_project'
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace' AND json_extract(payload,'$.kind')='project'").fetchone()[0]==0
    approved=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision']})
    assert approved.status_code==200,approved.text
    step=approved.json()['steps'][0]
    project=step['result']['record'];receipt_id=step['result']['action_receipt_id']
    assert project['module']=='workspace' and project['kind']=='project'
    with sp.db() as c:
        receipt=c.execute('SELECT action,status,result_json FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
        assert tuple(receipt[:2])==('project.create','completed')
        assert json.loads(receipt['result_json'])['record_id']==project['id']
    password='synthetic-agent-project-backup-passphrase'
    exported=api.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    monkeypatch.setattr(sp,'ROOT',tmp_path/'restored-agent-project')
    payload={'password':password,'envelope':exported.json()['envelope'],'confirm':False}
    preview=api.post('/api/setup/backup/restore',json=payload)
    assert preview.status_code==200,preview.text
    restored=api.post('/api/setup/backup/restore',json={**payload,'confirm':True})
    assert restored.status_code==200,restored.text
    restored_run=api.get(P+f"/agent-runs/{run['run_id']}")
    assert restored_run.status_code==200,restored_run.text
    assert restored_run.json()['steps'][0]['tool']=='create_workspace_project'
    assert restored_run.json()['steps'][0]['result']['record']['id']==project['id']
    undone=api.post(f'/api/actions/receipts/{receipt_id}/undo',json={'approved':True})
    assert undone.status_code==200 and undone.json()['status']=='undone'
    with sp.db() as c:
        assert c.execute('SELECT 1 FROM records WHERE id=?',(project['id'],)).fetchone() is None


def test_agent_calendar_event_uses_shared_action_engine_backup_and_undo(api,monkeypatch,tmp_path):
    from datetime import datetime,timedelta,timezone
    due=(datetime.now(timezone.utc)+timedelta(days=3)).replace(microsecond=0).isoformat().replace('+00:00','Z')
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    async def unexpected_model_call(*args,**kwargs):
        raise AssertionError('An exact, explicit calendar request must use deterministic parsing.')
    monkeypatch.setattr(main,'ollama_request',unexpected_model_call)
    chat=api.post(P+'/chats',json={
        'title':'Exact calendar event acceptance',
        'messages':[{'role':'user','content':f'Create one local calendar event: Synthetic planning review -- Discuss the local acceptance result at {due}'}],
        'meta':{'mode':'agent','local_only':True},
    }).json()
    request_id=str(uuid.uuid4())
    planned=plan(api,chat,request_id)
    assert planned.status_code==200,planned.text
    run=planned.json()
    assert run['model']=='deterministic:explicit-calendar-event'
    assert run['steps'][0]['tool']=='create_calendar_event'
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='communication' AND json_extract(payload,'$.kind')='calendar_event'").fetchone()[0]==0
    approved=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision']})
    assert approved.status_code==200,approved.text
    step=approved.json()['steps'][0]
    event=step['result']['record'];receipt_id=step['result']['action_receipt_id']
    assert event['module']=='communication' and event['kind']=='calendar_event'
    assert event['due']==due.replace('Z','+00:00')
    with sp.db() as c:
        receipt=c.execute('SELECT action,status,result_json FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
        assert tuple(receipt[:2])==('calendar_event.create','completed')
        assert json.loads(receipt['result_json'])['record_id']==event['id']
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='communication' AND json_extract(payload,'$.kind')='calendar_event'").fetchone()[0]==1
    password='synthetic-agent-calendar-backup-passphrase'
    exported=api.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    monkeypatch.setattr(sp,'ROOT',tmp_path/'restored-agent-calendar')
    payload={'password':password,'envelope':exported.json()['envelope'],'confirm':False}
    preview=api.post('/api/setup/backup/restore',json=payload)
    assert preview.status_code==200,preview.text
    restored=api.post('/api/setup/backup/restore',json={**payload,'confirm':True})
    assert restored.status_code==200,restored.text
    restored_run=api.get(P+f"/agent-runs/{run['run_id']}")
    assert restored_run.status_code==200,restored_run.text
    assert restored_run.json()['steps'][0]['tool']=='create_calendar_event'
    assert restored_run.json()['steps'][0]['result']['record']['id']==event['id']
    undone=api.post(f'/api/actions/receipts/{receipt_id}/undo',json={'approved':True})
    assert undone.status_code==200 and undone.json()['status']=='undone'
    with sp.db() as c:
        assert c.execute('SELECT 1 FROM records WHERE id=?',(event['id'],)).fetchone() is None


def test_agent_approved_reminder_uses_shared_action_engine_and_retries_without_duplicates(api,monkeypatch,tmp_path):
    from datetime import datetime,timedelta,timezone
    due=(datetime.now(timezone.utc)+timedelta(days=2)).replace(microsecond=0).isoformat().replace('+00:00','Z')
    fake_local_planner(monkeypatch,[{'summary':'Schedule the requested synthetic reminder.','tasks':[{
        'kind':'reminder','title':'Synthetic renewal reminder','description':'Renew the local test certificate.','due':due,
    }]}])
    chat=saved(api)
    run=plan(api,chat).json()
    step=run['steps'][0]
    assert step['tool']=='create_local_reminder' and step['arguments']['due'].endswith('Z')
    approved=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision']})
    assert approved.status_code==200,approved.text
    reminder_step=approved.json()['steps'][0]
    assert reminder_step['status']=='completed',reminder_step['last_error']
    result=reminder_step['result']
    assert result['record']['module']=='automation' and result['record']['kind']=='reminder'
    receipt_id=result['action_receipt_id'];record_id=result['record']['id']
    retry=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision']})
    assert retry.status_code==200 and retry.json()['steps'][0]['result']['record']['id']==record_id
    with sp.db() as c:
        record=c.execute("SELECT payload FROM records WHERE id=?",(record_id,)).fetchone()
        receipt=c.execute('SELECT action,status,result_json FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
        assert json.loads(record['payload'])['due']==due.replace('Z','+00:00')
        assert tuple(receipt[:2])==('reminder.create','completed')
        assert json.loads(receipt['result_json'])['record_id']==record_id
        reminders=[json.loads(row['payload']) for row in c.execute("SELECT payload FROM records WHERE module='automation'")]
        assert len(reminders)==1 and reminders[0]['kind']=='reminder'
        # Persist a historical due time in both canonical and Agent history to
        # prove old, already-delivered reminders remain restorable from backup.
        expired=(datetime.now(timezone.utc)-timedelta(days=1)).replace(microsecond=0).isoformat()
        step_row=c.execute('SELECT arguments FROM chat_agent_steps WHERE run_id=?',(run['run_id'],)).fetchone()
        args=json.loads(step_row['arguments']);args['due']=expired
        c.execute('UPDATE chat_agent_steps SET arguments=? WHERE run_id=?',(json.dumps(args),run['run_id']))
        old_record=sp.Record.model_validate_json(record['payload'])
        old_record=old_record.model_copy(update={'due':expired})
        c.execute('UPDATE records SET payload=? WHERE id=?',(old_record.model_dump_json(),record_id))
    password='synthetic-agent-reminder-backup-passphrase'
    exported=api.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    monkeypatch.setattr(sp,'ROOT',tmp_path/'restored-agent-reminder')
    payload={'password':password,'envelope':exported.json()['envelope'],'confirm':False}
    preview=api.post('/api/setup/backup/restore',json=payload)
    assert preview.status_code==200,preview.text
    restored=api.post('/api/setup/backup/restore',json={**payload,'confirm':True})
    assert restored.status_code==200,restored.text
    restored_run=api.get(P+f"/agent-runs/{run['run_id']}")
    assert restored_run.status_code==200,restored_run.text
    assert restored_run.json()['steps'][0]['tool']=='create_local_reminder'
    assert restored_run.json()['steps'][0]['result']['record']['id']==record_id
    undo=api.post(f'/api/actions/receipts/{receipt_id}/undo',json={'approved':True})
    assert undo.status_code==200 and undo.json()['status']=='undone'
    replay=api.post(f'/api/actions/receipts/{receipt_id}/undo',json={'approved':True})
    assert replay.status_code==200 and replay.json()['status']=='undone'
    undone_run=api.get(P+f"/agent-runs/{run['run_id']}")
    assert undone_run.status_code==200
    assert undone_run.json()['steps'][0]['result']['action_receipt_status']=='undone'
    with sp.db() as c:
        assert c.execute('SELECT 1 FROM records WHERE id=?',(record_id,)).fetchone() is None


def test_agent_exact_singular_task_is_previewed_and_approved_without_model_guessing(api,monkeypatch):
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    async def unexpected_model_call(*args,**kwargs):
        raise AssertionError('An exact, explicit single-task instruction should not be guessed by the model.')
    monkeypatch.setattr(main,'ollama_request',unexpected_model_call)
    response=api.post(P+'/chats',json={
        'title':'Exact single-task approval',
        'messages':[{'role':'user','content':'Create one local task: Verify singular Agent approval'}],
        'meta':{'mode':'agent','local_only':True},
    })
    assert response.status_code==201,response.text
    chat=response.json()
    request_id=str(uuid.uuid4())
    planned=plan(api,chat,request_id)
    assert planned.status_code==200,planned.text
    run=planned.json()
    assert run['status']=='awaiting_approval' and run['total_steps']==1 and run['model']=='deterministic:explicit-task'
    assert run['steps'][0]['arguments']['title']=='Verify singular Agent approval'
    replay=plan(api,chat,request_id)
    assert replay.status_code==200 and replay.json()['run_id']==run['run_id']
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace' AND json_extract(payload,'$.kind')='task'").fetchone()[0]==0
    approved=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision']})
    assert approved.status_code==200,approved.text
    task=approved.json()['steps'][0]['result']['task']
    assert approved.json()['status']=='completed' and task['title']=='Verify singular Agent approval'
    completed_replay=plan(api,chat,request_id)
    assert completed_replay.status_code==200 and completed_replay.json()['steps'][0]['result']['task']['id']==task['id']
    with sp.db() as c:
        stored=[json.loads(row[0]) for row in c.execute("SELECT payload FROM records WHERE module='workspace' AND json_extract(payload,'$.kind')='task'")]
        assert len(stored)==1 and stored[0]['title']==task['title']


def test_agent_exact_singular_note_is_previewed_and_approved_without_model_guessing(api,monkeypatch):
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    async def unexpected_model_call(*args,**kwargs):
        raise AssertionError('An exact, explicit single-note instruction should not be guessed by the model.')
    monkeypatch.setattr(main,'ollama_request',unexpected_model_call)
    response=api.post(P+'/chats',json={
        'title':'Exact single-note approval',
        'messages':[{'role':'user','content':'Create one local Knowledge note: Exact note acceptance -- The exact local note body is preserved.'}],
        'meta':{'mode':'agent','local_only':True},
    })
    assert response.status_code==201,response.text
    chat=response.json();request_id=str(uuid.uuid4())
    planned=plan(api,chat,request_id)
    assert planned.status_code==200,planned.text
    run=planned.json()
    assert run['status']=='awaiting_approval' and run['total_steps']==1 and run['model']=='deterministic:explicit-note'
    assert run['steps'][0]['tool']=='create_knowledge_note'
    assert run['steps'][0]['arguments']['description']=='The exact local note body is preserved.'
    replay=plan(api,chat,request_id)
    assert replay.status_code==200 and replay.json()['run_id']==run['run_id']
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='knowledge'").fetchone()[0]==0
    approved=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision']})
    assert approved.status_code==200,approved.text
    result=approved.json()['steps'][0]['result']
    assert approved.json()['status']=='completed' and result['record']['title']=='Exact note acceptance'
    assert result['record']['content']=='The exact local note body is preserved.'
    assert result['action_receipt_id']
    with sp.db() as c:
        records=c.execute("SELECT id,payload FROM records WHERE module='knowledge'").fetchall()
        assert len(records)==1 and json.loads(records[0]['payload'])['content']=='The exact local note body is preserved.'


def test_agent_planning_decrypts_protected_chat_messages_before_local_inference(api, monkeypatch):
    folder = api.post(P + '/folders', json={'name': 'Synthetic protected agent scope'}).json()
    phrase = 'synthetic protected agent folder passphrase'
    assert api.put(P + f"/folders/{folder['id']}/key-protection", json={'method': 'passphrase', 'passphrase': phrase}).status_code == 200
    marker = 'SYNTHETIC_PROTECTED_AGENT_PROMPT_5821'
    chat_response = api.post(P + '/chats', json={
        'title': 'Protected agent planning',
        'messages': [
            {'role': 'user', 'content': marker},
            {'role': 'assistant', 'content': 'I can prepare a local plan.'},
        ],
        'meta': {'mode': 'agent', 'local_only': True, 'folder': folder['id']},
    })
    assert chat_response.status_code == 201, chat_response.text
    chat = chat_response.json()
    prompts = []

    async def ollama(method, path, **kwargs):
        if path == '/api/tags':
            return {'models': [{'name': 'synthetic-local:latest'}]}
        prompt = kwargs['json']['messages'][-1]['content']
        prompts.append(prompt)
        return {'message': {'content': json.dumps({
            'summary': 'A protected local planning check.',
            'tasks': [{'title': 'Review protected plan input', 'description': 'Confirm local planning used the authorized conversation.'}],
        })}}

    monkeypatch.setattr(main, 'OLLAMA_URL', 'http://127.0.0.1:11434')
    monkeypatch.setattr(main, 'ollama_request', ollama)
    planned = api.post(P + f"/chats/{chat['id']}/agent-runs/plan", json={
        'revision': chat['revision'], 'request_id': str(uuid.uuid4()), 'model': 'synthetic-local:latest',
    })
    assert planned.status_code == 200, planned.text
    assert marker in prompts[0] and 'private1.' not in prompts[0]

    # Protected chat content may be used by explicitly local planning, but its
    # derived plan must remain encrypted at rest until protected derived-data
    # storage can be handled as a first-class feature.
    run_id = planned.json()['run_id']
    with sp.db() as c:
        run_row = c.execute('SELECT summary FROM chat_agent_runs WHERE run_id=?', (run_id,)).fetchone()
        step_row = c.execute('SELECT arguments FROM chat_agent_steps WHERE run_id=?', (run_id,)).fetchone()
        assert run_row['summary'].startswith('private1.')
        assert step_row['arguments'].startswith('private1.')
        assert 'A protected local planning check.' not in run_row['summary']
        assert 'Review protected plan input' not in step_row['arguments']
    assert planned.json()['summary'] == 'A protected local planning check.'
    assert planned.json()['steps'][0]['arguments']['title'] == 'Review protected plan input'

    assert api.post(P + f"/folders/{folder['id']}/lock").status_code == 200
    denied = api.post(P + f"/chats/{chat['id']}/agent-runs/plan", json={
        'revision': chat['revision'], 'request_id': str(uuid.uuid4()), 'model': 'synthetic-local:latest',
    })
    assert denied.status_code == 423 and len(prompts) == 1


def test_protected_agent_task_export_requires_separate_consent_and_audit(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'A protected synthetic plan.',
        'tasks': [{'title': 'Protected follow-up task', 'description': 'This content starts inside the private chat.'}],
    }])
    folder = api.post(P + '/folders', json={'name': 'Synthetic protected task export'}).json()
    phrase = 'synthetic protected task export phrase'
    assert api.put(P + f"/folders/{folder['id']}/key-protection", json={
        'method': 'passphrase', 'passphrase': phrase,
    }).status_code == 200
    chat_response = api.post(P + '/chats', json={
        'title': 'Protected agent export acceptance',
        'messages': [{'role': 'user', 'content': 'Create a private follow-up task.'}],
        'meta': {'mode': 'agent', 'local_only': True, 'folder': folder['id']},
    })
    assert chat_response.status_code == 201, chat_response.text
    chat = chat_response.json()
    run = plan(api, chat).json()
    endpoint = P + f"/agent-runs/{run['run_id']}/steps/0/approve"

    denied = api.post(endpoint, json={'revision': chat['revision']})
    assert denied.status_code == 403 and ('shared Workspace' in denied.json()['detail'] or 'another Vaikunth module' in denied.json()['detail'])
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_private_task_export_approved'").fetchone()[0] == 0
        row = c.execute('SELECT arguments FROM chat_agent_steps WHERE run_id=?', (run['run_id'],)).fetchone()
        assert row['arguments'].startswith('private1.')
        assert 'Protected follow-up task' not in row['arguments']

    approved = api.post(endpoint, json={
        'revision': chat['revision'], 'allow_private_task_export': True,
    })
    assert approved.status_code == 200 and approved.json()['status'] == 'completed'
    assert approved.json()['steps'][0]['result']['task']['title'] == 'Protected follow-up task'
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 1
        assert c.execute(
            "SELECT COUNT(*) FROM audit WHERE action='chat_agent_private_task_export_approved' AND record_id=?",
            (run['run_id'],),
        ).fetchone()[0] == 1
    retried = api.post(endpoint, json={'revision': chat['revision']})
    assert retried.status_code == 200 and retried.json()['status'] == 'completed'
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_private_task_export_approved'").fetchone()[0] == 1


def test_protected_agent_knowledge_note_export_requires_per_step_consent(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'Capture one reviewed private finding.',
        'tasks': [{'kind': 'note', 'title': 'Protected synthetic note', 'description': 'This text begins inside the protected Agent conversation.'}],
    }])
    folder = api.post(P + '/folders', json={'name': 'Synthetic protected note export'}).json()
    phrase = 'synthetic protected note export phrase'
    assert api.put(P + f"/folders/{folder['id']}/key-protection", json={'method': 'passphrase', 'passphrase': phrase}).status_code == 200
    response = api.post(P + '/chats', json={
        'title': 'Protected Agent note export acceptance',
        'messages': [{'role': 'user', 'content': 'Prepare one local Knowledge note for review.'}],
        'meta': {'mode': 'agent', 'local_only': True, 'folder': folder['id']},
    })
    assert response.status_code == 201, response.text
    chat = response.json()
    run = plan(api, chat).json()
    endpoint = P + f"/agent-runs/{run['run_id']}/steps/0/approve"
    denied = api.post(endpoint, json={'revision': chat['revision']})
    assert denied.status_code == 403 and 'outside its encryption scope' in denied.json()['detail']
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='knowledge'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM action_receipts WHERE action='note.create'").fetchone()[0] == 0
    approved = api.post(endpoint, json={'revision': chat['revision'], 'allow_private_action_export': True})
    assert approved.status_code == 200, approved.text
    step = approved.json()['steps'][0]
    assert step['status'] == 'completed' and step['result']['record']['module'] == 'knowledge'
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_private_action_export_approved' AND record_id=?", (run['run_id'],)).fetchone()[0] == 1


def test_concurrent_duplicate_approvals_create_one_local_task(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'One synthetic task with a concurrent approval retry.',
        'tasks': [{'title': 'Review concurrent acceptance', 'description': 'Record the result of the local concurrency check.'}],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    endpoint = P + f"/agent-runs/{run['run_id']}/steps/0/approve"

    def approve():
        return api.post(endpoint, json={'revision': chat['revision']})

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: approve(), range(2)))
    assert [response.status_code for response in responses] == [200, 200]
    task_ids = {response.json()['steps'][0]['result']['task']['id'] for response in responses}
    receipt_ids = {response.json()['steps'][0]['result']['action_receipt_id'] for response in responses}
    assert len(task_ids) == 1
    assert len(receipt_ids) == 1 and '' not in receipt_ids
    with sp.db() as c:
        tasks = c.execute("SELECT id,payload FROM records WHERE module='workspace'").fetchall()
        assert len(tasks) == 1
        assert tasks[0]['id'] in task_ids
        assert json.loads(tasks[0]['payload'])['kind'] == 'task'
        assert c.execute("SELECT COUNT(*) FROM action_receipts WHERE action='task.create'").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_task_created'").fetchone()[0] == 1


def test_agent_action_receipt_and_task_roll_back_together_before_explicit_retry(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'Recover one synthetic approved action.',
        'tasks': [{'title': 'Verify atomic rollback', 'description': 'Ensure a failed approval leaves no partial action.'}],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    endpoint = P + f"/agent-runs/{run['run_id']}/steps/0/approve"
    execute = chat_agents.ua.execute_in_transaction

    def fail_after_engine_write(action, request, connection):
        execute(action, request, connection)
        raise sqlite3.OperationalError('synthetic interruption after Action Engine write')

    monkeypatch.setattr(chat_agents.ua, 'execute_in_transaction', fail_after_engine_write)
    failed = api.post(endpoint, json={'revision': chat['revision']})
    assert failed.status_code == 200, failed.text
    failed_step = failed.json()['steps'][0]
    assert failed_step['status'] == 'failed' and failed_step['attempt_count'] == 1
    assert failed_step['result'] is None
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM action_receipts WHERE action='task.create'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='action_executed'").fetchone()[0] == 0

    monkeypatch.setattr(chat_agents.ua, 'execute_in_transaction', execute)
    retried = api.post(endpoint, json={'revision': chat['revision']})
    assert retried.status_code == 200, retried.text
    step = retried.json()['steps'][0]
    assert step['status'] == 'completed' and step['attempt_count'] == 2
    assert step['result']['task']['title'] == 'Verify atomic rollback'
    assert step['result']['action_receipt_id']
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM action_receipts WHERE action='task.create'").fetchone()[0] == 1


def test_approval_retry_after_api_restart_returns_the_committed_task(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'A single durable task after a lost response.',
        'tasks': [{'title': 'Review restart recovery', 'description': 'Confirm the isolated API restart kept this task.'}],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    endpoint = P + f"/agent-runs/{run['run_id']}/steps/0/approve"

    # Model a client losing its response after the approval transaction committed.
    approved = api.post(endpoint, json={'revision': chat['revision']})
    assert approved.status_code == 200, approved.text
    task_id = approved.json()['steps'][0]['result']['task']['id']
    action_receipt_id = approved.json()['steps'][0]['result']['action_receipt_id']
    assert action_receipt_id
    api.close()

    # Reopen the API against the same fixture database, then safely retry.
    restarted = TestClient(main.app)
    fetched = restarted.get(P + f"/agent-runs/{run['run_id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()['status'] == 'completed'
    retried = restarted.post(endpoint, json={'revision': chat['revision']})
    assert retried.status_code == 200, retried.text
    assert retried.json()['steps'][0]['result']['task']['id'] == task_id
    assert retried.json()['steps'][0]['result']['action_receipt_id'] == action_receipt_id
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE id=? AND module='workspace'", (task_id,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_task_created' AND record_id=?", (task_id,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM action_receipts WHERE id=? AND action='task.create'", (action_receipt_id,)).fetchone()[0] == 1
    restarted.close()


def test_completed_approval_retry_after_chat_revision_changes_returns_existing_task(api,monkeypatch):
    fake_local_planner(monkeypatch,[{
        'summary':'A committed local task after a later chat edit.',
        'tasks':[{'title':'Review retry after edit','description':'Confirm the existing local task after the chat advances.'}],
    }])
    chat=saved(api)
    run=plan(api,chat).json()
    endpoint=P+f"/agent-runs/{run['run_id']}/steps/0/approve"
    approved=api.post(endpoint,json={'revision':chat['revision']})
    assert approved.status_code==200,approved.text
    task_id=approved.json()['steps'][0]['result']['task']['id']

    changed=api.post(P+'/chats/'+chat['id']+'/messages/append',json={
        'revision':chat['revision'],'expected_count':2,
        'messages':[{'role':'user','content':'Add a later local acceptance note.'}],
        'idempotency_key':str(uuid.uuid4()),'meta':chat['meta'],
    })
    assert changed.status_code==200,changed.text
    assert changed.json()['revision']!=chat['revision']

    retried=api.post(endpoint,json={'revision':chat['revision']})
    assert retried.status_code==200,retried.text
    assert retried.json()['steps'][0]['result']['task']['id']==task_id
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_task_created' AND record_id=?",(task_id,)).fetchone()[0]==1


def test_interrupted_approval_transaction_leaves_no_orphan_and_can_retry(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'One local task for interruption recovery.',
        'tasks': [{'title': 'Review approval recovery', 'description': 'Verify the local task transaction can be retried.'}],
    }])
    chat=saved(api)
    run=plan(api,chat).json()
    endpoint=P+f"/agent-runs/{run['run_id']}/steps/0/approve"
    original_audit=sp.audit

    def interrupt_after_step_write(c,action,module,ident=''):
        if action=='chat_agent_task_created':
            raise RuntimeError('synthetic interruption before approval commit')
        return original_audit(c,action,module,ident)

    monkeypatch.setattr(sp,'audit',interrupt_after_step_write)
    with pytest.raises(RuntimeError,match='synthetic interruption before approval commit'):
        api.post(endpoint,json={'revision':chat['revision']})

    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0]==0
        step=c.execute('SELECT status,record_id,attempt_count FROM chat_agent_steps WHERE run_id=?',(run['run_id'],)).fetchone()
        assert tuple(step)==('awaiting_approval',None,0)
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_task_created'").fetchone()[0]==0

    monkeypatch.setattr(sp,'audit',original_audit)
    retried=api.post(endpoint,json={'revision':chat['revision']})
    assert retried.status_code==200,retried.text
    assert retried.json()['status']=='completed'
    task_id=retried.json()['steps'][0]['result']['task']['id']
    again=api.post(endpoint,json={'revision':chat['revision']})
    assert again.status_code==200 and again.json()['steps'][0]['result']['task']['id']==task_id
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_task_created' AND record_id=?",(task_id,)).fetchone()[0]==1


def test_agent_mode_and_local_only_are_required(api, monkeypatch):
    fake_local_planner(monkeypatch, [])
    ordinary = saved(api, mode='general', local_only=True)
    cloud = saved(api, mode='agent', local_only=False)
    assert plan(api, ordinary).status_code == 403
    assert plan(api, cloud).status_code == 403
    assert api.get(P + '/chats/' + ordinary['id'] + '/agent-runs').status_code == 403


def test_agent_planning_requires_a_saved_user_request_before_model_call(api, monkeypatch):
    calls=[]

    async def ollama(method, path, **kwargs):
        calls.append((method,path))
        if path=='/api/tags':
            return {'models':[{'name':'synthetic-local:latest'}]}
        return {'message':{'content':json.dumps({
            'summary':'An assistant-only conversation must not create a plan.',
            'tasks':[{'title':'Review synthetic plan','description':'Record the local planning check.'}],
        })}}

    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(main,'ollama_request',ollama)
    response=api.post(P+'/chats',json={
        'title':'Assistant-only synthetic agent conversation',
        'messages':[{'role':'assistant','content':'A prior assistant-only suggestion.'}],
        'meta':{'mode':'agent','local_only':True},
    })
    assert response.status_code==201,response.text
    chat=response.json()

    planned=plan(api,chat)
    assert planned.status_code==409,planned.text
    assert planned.json()['detail']=='Save a user request in this Agent chat before planning.'
    assert calls==[]
    assert api.get(P+f"/chats/{chat['id']}/agent-runs").json()['runs']==[]
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM chat_agent_runs WHERE chat_id=?",(chat['id'],)).fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0]==0


def test_agent_planner_rejects_external_execution_suggestions(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'Inspect the benchmark.',
        'tasks': [{'title': 'Install dependencies', 'description': 'Install dependencies and run the benchmark model.'}],
    }])
    chat = saved(api)
    response = plan(api, chat)
    assert response.status_code == 502
    assert api.get(P + f"/chats/{chat['id']}/agent-runs").json()['runs'] == []
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0


@pytest.mark.parametrize('obfuscated_word', ['down\u200bload', 'downlo\u0330ad', 'ｄｏｗｎｌｏａｄ'])
def test_agent_planner_rejects_unicode_obfuscated_external_actions(api, monkeypatch, obfuscated_word):
    fake_local_planner(monkeypatch, [{
        'summary': 'Review the synthetic benchmark.',
        'tasks': [{'title': 'Prepare follow-up', 'description': f'Please {obfuscated_word} a tool to continue.'}],
    }])
    chat = saved(api)
    response = plan(api, chat)
    assert response.status_code == 502
    assert api.get(P + f"/chats/{chat['id']}/agent-runs").json()['runs'] == []
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0


def test_agent_plan_rejects_duplicate_tasks_and_canonicalizes_request_id(api, monkeypatch):
    request_id=str(uuid.uuid4())
    parsed=chat_agents.PlanRequest(revision='synthetic-revision',request_id=request_id.upper())
    assert parsed.request_id==request_id
    fake_local_planner(monkeypatch,[{
        'summary':'  Review the synthetic benchmark.  ',
        'tasks':[
            {'title':'Review synthetic benchmark','description':'Compare the synthetic benchmark measurements.'},
            {'title':'Review synthetic benchmark','description':'Compare the synthetic benchmark measurements.'},
        ],
    }])
    chat=saved(api)
    response=plan(api,chat,request_id)
    assert response.status_code==502
    assert api.get(P+f"/chats/{chat['id']}/agent-runs").json()['runs']==[]
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0]==0


def test_plan_request_id_cannot_be_reused_with_a_different_model(api, monkeypatch):
    models={'synthetic-local:latest','synthetic-local:alternate'}

    async def call(method,path,**kwargs):
        if path=='/api/tags':return {'models':[{'name':model} for model in sorted(models)]}
        assert path=='/api/chat'
        selected=kwargs['json']['model']
        return {'message':{'content':json.dumps({
            'summary':f'Plan from {selected}.',
            'tasks':[{'title':'Review local model output','description':'Record the synthetic model selection check.'}],
        })}}

    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(main,'ollama_request',call)
    chat=saved(api)
    request_id=str(uuid.uuid4())
    first=plan(api,chat,request_id,'synthetic-local:latest')
    assert first.status_code==200,first.text
    assert first.json()['model']=='synthetic-local:latest'

    conflicting=plan(api,chat,request_id,'synthetic-local:alternate')
    assert conflicting.status_code==409
    assert conflicting.json()['detail']=='Agent request ID is already used by another plan.'
    assert api.get(P+f"/chats/{chat['id']}/agent-runs").json()['runs']==[first.json()]
    with sp.db() as c:
        rows=c.execute('SELECT request_id,model FROM chat_agent_runs').fetchall()
        assert [tuple(row) for row in rows]==[(request_id,'synthetic-local:latest')]
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0]==0


def test_duplicate_plan_retry_returns_saved_run_without_model_calls(api, monkeypatch):
    calls=[]
    async def call(method,path,**kwargs):
        calls.append(path)
        if path=='/api/tags':return {'models':[{'name':'synthetic-local:latest'}]}
        assert path=='/api/chat'
        return {'message':{'content':json.dumps({
            'summary':'One saved plan.',
            'tasks':[{'title':'Review one result','description':'Check the local synthetic result.'}],
        })}}
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(main,'ollama_request',call)
    chat=saved(api)
    request_id=str(uuid.uuid4())
    first=plan(api,chat,request_id)
    assert first.status_code==200,first.text
    retry=plan(api,chat,request_id)
    assert retry.status_code==200,retry.text
    assert retry.json()==first.json()
    assert calls==['/api/tags','/api/chat']
    other_chat=saved(api)
    wrong_owner=plan(api,other_chat,request_id)
    assert wrong_owner.status_code==409
    assert wrong_owner.json()['detail']=='Agent request ID is already used by another plan.'
    assert calls==['/api/tags','/api/chat']


def test_concurrent_duplicate_plans_share_one_local_inference(api, monkeypatch):
    calls=[]
    async def call(method,path,**kwargs):
        calls.append(path)
        if path=='/api/tags':
            await asyncio.sleep(0.03)
            return {'models':[{'name':'synthetic-local:latest'}]}
        assert path=='/api/chat'
        await asyncio.sleep(0.08)
        return {'message':{'content':json.dumps({
            'summary':'One concurrent plan.',
            'tasks':[{'title':'Review concurrent result','description':'Check one locally generated result.'}],
        })}}
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    monkeypatch.setattr(main,'ollama_request',call)
    chat=saved(api)
    request_id=str(uuid.uuid4())
    payload={'revision':chat['revision'],'request_id':request_id,'model':'synthetic-local:latest'}
    url=P+f"/chats/{chat['id']}/agent-runs/plan"
    with TestClient(main.app) as concurrent_api:
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses=list(pool.map(lambda _:concurrent_api.post(url,json=payload),range(2)))
    assert [response.status_code for response in responses]==[200,200]
    assert responses[0].json()==responses[1].json()
    assert calls==['/api/tags','/api/chat']


def test_agent_plan_rejects_stale_revision_and_cancel_blocks_unapproved_steps(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'Two disposable local task proposals.',
        'tasks': [
            {'title': 'Approved synthetic task', 'description': 'This task is created only after approval.'},
            {'title': 'Cancelled synthetic task', 'description': 'This task remains uncreated after cancellation.'},
        ],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    append = api.post(P + '/chats/' + chat['id'] + '/messages/append', json={
        'revision': chat['revision'], 'expected_count': 2,
        'messages': [{'role': 'user', 'content': 'Add one more synthetic benchmark note.'}],
        'idempotency_key': str(uuid.uuid4()), 'meta': chat['meta'],
    })
    assert append.status_code == 200, append.text
    stale = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert stale.status_code == 409

    # Restore the exact conversation revision through canonical version restore, then test cancel.
    history = api.get(P + '/chats/' + chat['id']).json()
    run['revision'] = history['revision']
    # A plan is bound to its original revision and cannot be rebased; stale runs are not executable.
    assert api.post(P + f"/agent-runs/{run['run_id']}/cancel", json={'revision': chat['revision']}).status_code == 200
    assert api.post(P + f"/agent-runs/{run['run_id']}/steps/1/approve", json={'revision': chat['revision']}).status_code == 409
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0


def test_cancel_retry_returns_durable_result_after_chat_revision_changes(api,monkeypatch):
    fake_local_planner(monkeypatch,[{
        'summary':'One cancellable synthetic local task proposal.',
        'tasks':[{'title':'Never create after cancel','description':'This task stays uncreated.'}],
    }])
    chat=saved(api)
    run=plan(api,chat).json()
    endpoint=P+f"/agent-runs/{run['run_id']}/cancel"
    cancelled=api.post(endpoint,json={'revision':chat['revision']})
    assert cancelled.status_code==200 and cancelled.json()['status']=='cancelled'

    changed=api.post(P+'/chats/'+chat['id']+'/messages/append',json={
        'revision':chat['revision'],'expected_count':2,
        'messages':[{'role':'user','content':'A later note after cancellation.'}],
        'idempotency_key':str(uuid.uuid4()),'meta':chat['meta'],
    })
    assert changed.status_code==200,changed.text
    retried=api.post(endpoint,json={'revision':chat['revision']})
    assert retried.status_code==200,retried.text
    assert retried.json()['status']=='cancelled'
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_run_cancelled' AND record_id=?",(run['run_id'],)).fetchone()[0]==1


def test_agent_plan_and_approved_task_survive_encrypted_backup_restore(api, monkeypatch, tmp_path):
    fake_local_planner(monkeypatch, [{
        'summary': 'A synthetic task for backup acceptance.',
        'tasks': [{'title': 'Verify backup continuity', 'description': 'Restore the supervised plan and linked task.'}],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    approved = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert approved.status_code == 200, approved.text
    action_receipt_id = approved.json()['steps'][0]['result']['action_receipt_id']
    assert action_receipt_id

    password = 'synthetic-agent-backup-passphrase'
    exported = api.post('/api/setup/backup/export', json={'password': password})
    assert exported.status_code == 200, exported.text
    envelope = exported.json()['envelope']
    assert 'Verify backup continuity' not in envelope

    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'restored-data')
    payload = {'password': password, 'envelope': envelope, 'confirm': False}
    preview = api.post('/api/setup/backup/restore', json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()['new_agent_runs'] == 1
    assert api.post('/api/setup/backup/restore', json={**payload, 'confirm': True}).status_code == 200
    restored = api.get(P + f"/agent-runs/{run['run_id']}")
    assert restored.status_code == 200, restored.text
    assert restored.json()['status'] == 'completed'
    assert restored.json()['steps'][0]['result']['task']['title'] == 'Verify backup continuity'
    assert restored.json()['steps'][0]['result']['action_receipt_id'] == action_receipt_id
    retry = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert retry.status_code == 200, retry.text
    assert retry.json()['steps'][0]['result']['action_receipt_id'] == action_receipt_id
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM action_receipts WHERE id=? AND action='task.create'", (action_receipt_id,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace' AND json_extract(payload,'$.title')='Verify backup continuity'").fetchone()[0] == 1


def test_agent_failed_step_is_durable_retryable_and_survives_backup(api, monkeypatch, tmp_path):
    fake_local_planner(monkeypatch, [{
        'summary': 'A retryable synthetic task.',
        'tasks': [{'title': 'Retry local task validation', 'description': 'Retry the isolated task after validation is restored.'}],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    validate = sp.validate_record

    def fail_validation(record):
        raise HTTPException(422, 'Synthetic local storage validation error.')

    monkeypatch.setattr(sp, 'validate_record', fail_validation)
    failed = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert failed.status_code == 200, failed.text
    failed_run = failed.json()
    assert failed_run['status'] == 'failed'
    assert failed_run['steps'][0]['status'] == 'failed'
    assert failed_run['steps'][0]['attempt_count'] == 1
    assert failed_run['steps'][0]['last_error'] == 'Synthetic local storage validation error.'
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0

    password = 'synthetic-agent-failed-backup-passphrase'
    exported = api.post('/api/setup/backup/export', json={'password': password})
    assert exported.status_code == 200, exported.text
    envelope = exported.json()['envelope']
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'restored-failed-data')
    monkeypatch.setattr(sp, 'validate_record', validate)
    payload = {'password': password, 'envelope': envelope, 'confirm': False}
    preview = api.post('/api/setup/backup/restore', json=payload)
    assert preview.status_code == 200, preview.text
    assert api.post('/api/setup/backup/restore', json={**payload, 'confirm': True}).status_code == 200
    restored = api.get(P + f"/agent-runs/{run['run_id']}").json()
    assert restored['status'] == 'failed'
    assert restored['steps'][0]['attempt_count'] == 1
    assert restored['steps'][0]['last_error'] == 'Synthetic local storage validation error.'

    restored_chat = api.get(P + '/chats/' + chat['id']).json()
    retried = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': restored_chat['revision']})
    assert retried.status_code == 200, retried.text
    completed = retried.json()
    assert completed['status'] == 'completed'
    assert completed['steps'][0]['attempt_count'] == 2
    assert completed['steps'][0]['last_error'] == ''
    task_id = completed['steps'][0]['result']['task']['id']
    again = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': restored_chat['revision']})
    assert again.status_code == 200 and again.json()['steps'][0]['result']['task']['id'] == task_id


def test_protected_agent_step_errors_are_sealed_at_rest(api,monkeypatch):
    folder=api.post(P+'/folders',json={'name':'Synthetic protected agent error folder'}).json()
    configured=api.put(P+f"/folders/{folder['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic agent error phrase'})
    assert configured.status_code==200,configured.text
    chat_response=api.post(P+'/chats',json={
        'title':'Synthetic protected Agent error','messages':[{'role':'user','content':'Prepare one synthetic review task.'}],
        'meta':{'mode':'agent','local_only':True,'folder':folder['id']}})
    assert chat_response.status_code==201,chat_response.text
    chat=chat_response.json()
    fake_local_planner(monkeypatch,[{'summary':'Synthetic protected plan','tasks':[{'title':'Synthetic task','description':'Synthetic description.'}]}])
    run_response=plan(api,chat)
    assert run_response.status_code==200,run_response.text
    run=run_response.json()
    def fail_validation(_record):raise HTTPException(422,'SYNTHETIC_PRIVATE_AGENT_ERROR')
    monkeypatch.setattr(sp,'validate_record',fail_validation)
    failed=api.post(P+f"/agent-runs/{run['run_id']}/steps/0/approve",json={'revision':chat['revision'],'allow_private_task_export':True})
    assert failed.status_code==200,failed.text
    assert failed.json()['steps'][0]['last_error']=='SYNTHETIC_PRIVATE_AGENT_ERROR'
    with sp.db() as c:
        raw=c.execute('SELECT last_error FROM chat_agent_steps WHERE run_id=?',(run['run_id'],)).fetchone()['last_error']
        assert raw.startswith('private1.') and 'SYNTHETIC_PRIVATE_AGENT_ERROR' not in raw
    visible=api.get(P+f"/agent-runs/{run['run_id']}").json()
    assert visible['steps'][0]['last_error']=='SYNTHETIC_PRIVATE_AGENT_ERROR'


def test_agent_step_schema_migrates_existing_run_without_losing_state(api, monkeypatch):
    fake_local_planner(monkeypatch, [{
        'summary': 'A migration continuity plan.',
        'tasks': [{'title': 'Preserve migration plan', 'description': 'Keep the approved plan available after schema migration.'}],
    }])
    chat = saved(api)
    run = plan(api, chat).json()
    with sp.db() as c:
        c.execute('ALTER TABLE chat_agent_steps RENAME TO chat_agent_steps_new')
        c.execute('''CREATE TABLE chat_agent_steps(
            run_id TEXT NOT NULL REFERENCES chat_agent_runs(run_id) ON DELETE CASCADE,
            step_index INTEGER NOT NULL,
            tool TEXT NOT NULL CHECK(tool IN ('create_workspace_task')),
            arguments TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('awaiting_approval','completed','cancelled')),
            record_id TEXT UNIQUE REFERENCES records(id) ON DELETE SET NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            PRIMARY KEY(run_id,step_index)
        )''')
        c.execute('''INSERT INTO chat_agent_steps(run_id,step_index,tool,arguments,status,record_id,created,updated)
            SELECT run_id,step_index,tool,arguments,status,record_id,created,updated FROM chat_agent_steps_new''')
        c.execute('DROP TABLE chat_agent_steps_new')
        from backend import chat_agents
        chat_agents.ensure_tables(c)
        migrated = c.execute('SELECT status,attempt_count,last_error FROM chat_agent_steps WHERE run_id=?', (run['run_id'],)).fetchone()
        assert tuple(migrated) == ('awaiting_approval', 0, '')
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    fetched = api.get(P + f"/agent-runs/{run['run_id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()['steps'][0]['status'] == 'awaiting_approval'


def test_agent_step_schema_migrates_existing_reminder_version_to_calendar_event_tool(api,monkeypatch):
    fake_local_planner(monkeypatch,[{
        'summary':'Preserve an existing reminder plan.',
        'tasks':[{'kind':'reminder','title':'Migration reminder','description':'Remain available after migration.','due':'2027-01-05T10:00:00Z'}],
    }])
    chat=saved(api)
    run=plan(api,chat).json()
    with sp.db() as c:
        c.execute('ALTER TABLE chat_agent_steps RENAME TO chat_agent_steps_next')
        c.execute('''CREATE TABLE chat_agent_steps(
            run_id TEXT NOT NULL REFERENCES chat_agent_runs(run_id) ON DELETE CASCADE,
            step_index INTEGER NOT NULL,
            tool TEXT NOT NULL CHECK(tool IN ('create_workspace_task','create_knowledge_note','create_local_reminder')),
            arguments TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('awaiting_approval','failed','completed','cancelled')),
            record_id TEXT UNIQUE REFERENCES records(id) ON DELETE SET NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count>=0),
            last_error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(run_id,step_index)
        )''')
        c.execute('''INSERT INTO chat_agent_steps SELECT run_id,step_index,tool,arguments,status,record_id,created,updated,attempt_count,last_error FROM chat_agent_steps_next''')
        c.execute('DROP TABLE chat_agent_steps_next')
        chat_agents.ensure_tables(c)
        definition=c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='chat_agent_steps'").fetchone()[0]
        assert 'create_calendar_event' in definition
        migrated=c.execute('SELECT tool,status FROM chat_agent_steps WHERE run_id=?',(run['run_id'],)).fetchone()
        assert tuple(migrated)==('create_local_reminder','awaiting_approval')
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    fetched=api.get(P+f"/agent-runs/{run['run_id']}")
    assert fetched.status_code==200 and fetched.json()['steps'][0]['tool']=='create_local_reminder'

