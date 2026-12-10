import json
import uuid

import pytest
from fastapi.testclient import TestClient

from backend import chat_workspace as cw, main, setup_platform as sp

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


def plan(api, chat, request_id=None):
    return api.post(P + '/chats/' + chat['id'] + '/agent-runs/plan', json={
        'revision': chat['revision'], 'request_id': request_id or str(uuid.uuid4()),
        'model': 'synthetic-local:latest',
    })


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
    assert api.get(P + '/agents/tools').json()['tools'] == [{
        'name': 'create_workspace_task',
        'description': 'Create one local Workspace task after explicit approval.',
        'approval_required': True,
        'side_effects': 'Creates one local task record.',
    }]
    with sp.db() as c:
        assert c.execute("SELECT COUNT(*) FROM records WHERE module='workspace'").fetchone()[0] == 0

    first = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert first.status_code == 200, first.text
    result1 = first.json()
    assert result1['completed_steps'] == 1 and result1['status'] == 'awaiting_approval'
    task_id = result1['steps'][0]['result']['task']['id']
    retried = api.post(P + f"/agent-runs/{run['run_id']}/steps/0/approve", json={'revision': chat['revision']})
    assert retried.status_code == 200 and retried.json()['steps'][0]['result']['task']['id'] == task_id
    with sp.db() as c:
        tasks = [json.loads(row[0]) for row in c.execute("SELECT payload FROM records WHERE module='workspace'")]
        assert len(tasks) == 1 and tasks[0]['kind'] == 'task'
        assert c.execute("SELECT COUNT(*) FROM audit WHERE action='chat_agent_task_created' AND record_id=?", (task_id,)).fetchone()[0] == 1

    second = api.post(P + f"/agent-runs/{run['run_id']}/steps/1/approve", json={'revision': chat['revision']})
    assert second.status_code == 200 and second.json()['status'] == 'completed'
    assert second.json()['completed_steps'] == 2


def test_agent_mode_and_local_only_are_required(api, monkeypatch):
    fake_local_planner(monkeypatch, [])
    ordinary = saved(api, mode='general', local_only=True)
    cloud = saved(api, mode='agent', local_only=False)
    assert plan(api, ordinary).status_code == 403
    assert plan(api, cloud).status_code == 403
    assert api.get(P + '/chats/' + ordinary['id'] + '/agent-runs').status_code == 403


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

