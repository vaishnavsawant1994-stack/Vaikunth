from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient

from backend import main, setup_platform as sp


def make_client(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    return TestClient(main.app)


def add_reminder(title, due, status='active'):
    record = sp.Record(module='automation', kind='reminder', title=title, content=title, due=due, status=status)
    ident, at = str(uuid.uuid4()), sp.now()
    with sp.db() as db:
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (ident, record.module, record.model_dump_json(), at, at))
    return ident


def test_due_reminder_snooze_updates_canonical_record_and_replays_safely(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    ident = add_reminder('Synthetic reminder', (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
    key = str(uuid.uuid4())
    body = {'minutes': 10, 'idempotency_key': key}

    response = client.post(f'/api/setup/automation/{ident}/snooze', json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    due = datetime.fromisoformat(result['due'])
    assert 9.9 < (due - datetime.now(timezone.utc)).total_seconds() / 60 < 10.1
    assert result['replayed'] is False
    assert client.post(f'/api/setup/automation/{ident}/snooze', json=body).json() == {**result, 'replayed': True}
    changed = client.post(f'/api/setup/automation/{ident}/snooze', json={**body, 'minutes': 15})
    assert changed.status_code == 409
    assert all(item['id'] != ident for item in client.get('/api/setup/automation/due').json()['records'])
    saved = client.get('/api/setup/records', params={'module': 'automation', 'record_id': ident}).json()['records'][0]
    assert saved['title'] == 'Synthetic reminder' and saved['status'] == 'active' and saved['due'] == result['due']


def test_snooze_rejects_future_and_inactive_reminders(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    future = add_reminder('Future reminder', (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())
    done = add_reminder('Completed reminder', (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), 'done')
    body = {'minutes': 5, 'idempotency_key': str(uuid.uuid4())}
    assert client.post(f'/api/setup/automation/{future}/snooze', json=body).status_code == 409
    assert client.post(f'/api/setup/automation/{done}/snooze', json={**body, 'idempotency_key': str(uuid.uuid4())}).status_code == 409
    assert client.post(f'/api/setup/automation/{future}/snooze', json={**body, 'minutes': 999}).status_code == 422
