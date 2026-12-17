from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient

from backend import main, setup_platform as sp


def add_reminder(client, title, due):
    record = sp.Record(module='automation', kind='reminder', title=title, content=title, due=due)
    with sp.db() as db:
        ident = str(uuid.uuid4())
        at = sp.now()
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (ident, record.module, record.model_dump_json(), at, at))
    return ident


def test_reminder_delivery_is_exclusive_and_acknowledgement_is_idempotent(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    client = TestClient(main.app)
    reminder_id = add_reminder(client, 'Synthetic reminder', (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
    owner_a, owner_b = str(uuid.uuid4()), str(uuid.uuid4())

    first = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner_a}).json()['claims']
    assert len(first) == 1
    assert set(first[0]) == {'event_id', 'kind'}
    assert first[0]['kind'] == 'reminder'
    assert reminder_id not in repr(first)
    assert 'Synthetic reminder' not in repr(first)
    assert client.post('/api/scheduler/reminders/claim', json={'owner_id': owner_b}).json()['claims'] == []

    event_id = first[0]['event_id']
    ack = {'owner_id': owner_a, 'event_id': event_id}
    assert client.post('/api/scheduler/reminders/ack', json=ack).json()['replayed'] is False
    assert client.post('/api/scheduler/reminders/ack', json=ack).json()['replayed'] is True
    assert client.post('/api/scheduler/reminders/claim', json={'owner_id': owner_b}).json()['claims'] == []


def test_failed_notification_can_be_released_and_claimed_by_another_window(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    client = TestClient(main.app)
    add_reminder(client, 'Retry after permissions', (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
    owner_a, owner_b = str(uuid.uuid4()), str(uuid.uuid4())
    claim = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner_a}).json()['claims'][0]
    body = {'owner_id': owner_a, 'event_id': claim['event_id']}
    assert client.post('/api/scheduler/reminders/release', json=body).json()['released'] is True
    next_claim = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner_b}).json()['claims']
    assert [item['event_id'] for item in next_claim] == [claim['event_id']]
    assert client.post('/api/scheduler/reminders/ack', json=body).status_code == 409


def test_future_and_completed_reminders_are_not_claimed(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    client = TestClient(main.app)
    add_reminder(client, 'Future reminder', (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())
    completed = add_reminder(client, 'Completed reminder', (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
    with sp.db() as db:
        row = db.execute('SELECT payload FROM records WHERE id=?', (completed,)).fetchone()
        record = sp.Record.model_validate_json(row['payload']).model_copy(update={'status': 'done'})
        db.execute('UPDATE records SET payload=? WHERE id=?', (record.model_dump_json(), completed))
    assert client.post('/api/scheduler/reminders/claim', json={'owner_id': str(uuid.uuid4())}).json()['claims'] == []


def test_due_countdown_timer_is_delivered_and_can_be_dismissed(monkeypatch,tmp_path):
    monkeypatch.setattr(sp,'ROOT',tmp_path/'setup')
    client=TestClient(main.app)
    due=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
    timer=sp.Record(module='automation',kind='timer',title='Synthetic timer',content='Countdown timer',due=due)
    timer_id=str(uuid.uuid4());at=sp.now()
    with sp.db() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(timer_id,timer.module,timer.model_dump_json(),at,at))
    owner=str(uuid.uuid4());claims=client.post('/api/scheduler/reminders/claim',json={'owner_id':owner}).json()['claims']
    assert len(claims)==1 and claims[0]['kind']=='timer'
    assert timer_id not in repr(claims) and 'Synthetic timer' not in repr(claims)
    ack=client.post('/api/scheduler/reminders/ack',json={'owner_id':owner,'event_id':claims[0]['event_id']});assert ack.status_code==200
    dismissed=client.post('/api/setup/automation/'+timer_id+'/complete',json={'expected_due':due});assert dismissed.status_code==200 and dismissed.json()['status']=='done'
    assert client.post('/api/scheduler/reminders/claim',json={'owner_id':str(uuid.uuid4())}).json()['claims']==[]

def test_due_alarm_uses_persistent_notification_claim_and_dismissal(monkeypatch,tmp_path):
    monkeypatch.setattr(sp,'ROOT',tmp_path/'setup')
    client=TestClient(main.app)
    due=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
    alarm=sp.Record(module='automation',kind='alarm',title='Synthetic alarm',content='Local alarm',due=due)
    alarm_id=str(uuid.uuid4());at=sp.now()
    with sp.db() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(alarm_id,alarm.module,alarm.model_dump_json(),at,at))
    owner=str(uuid.uuid4());claims=client.post('/api/scheduler/reminders/claim',json={'owner_id':owner}).json()['claims']
    assert len(claims)==1 and claims[0]['kind']=='alarm'
    assert alarm_id not in repr(claims) and 'Synthetic alarm' not in repr(claims)
    ack=client.post('/api/scheduler/reminders/ack',json={'owner_id':owner,'event_id':claims[0]['event_id']})
    assert ack.status_code==200
    dismissed=client.post('/api/setup/automation/'+alarm_id+'/complete',json={'expected_due':due})
    assert dismissed.status_code==200 and dismissed.json()['kind']=='alarm' and dismissed.json()['status']=='done'
    assert client.post('/api/scheduler/reminders/claim',json={'owner_id':str(uuid.uuid4())}).json()['claims']==[]
