from datetime import datetime, timedelta, timezone
import hashlib
import json
import uuid

from fastapi.testclient import TestClient

from backend import main, reminder_scheduler, setup_platform as sp


def add_reminder(client, title, due):
    record = sp.Record(module='automation', kind='reminder', title=title, content=title, due=due)
    with sp.db() as db:
        ident = str(uuid.uuid4())
        at = sp.now()
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (ident, record.module, record.model_dump_json(), at, at))
    return ident


def test_notification_centre_history_contains_only_acknowledged_local_schedule_events(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    client = TestClient(main.app)
    due = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    reminder_id = add_reminder(client, 'Delivered QA reminder', due)
    timer = sp.Record(module='automation', kind='timer', title='Undelivered QA timer', content='must stay out until delivered', due=due)
    timer_id = str(uuid.uuid4()); at = sp.now()
    with sp.db() as db:
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (timer_id, timer.module, timer.model_dump_json(), at, at))

    owner = str(uuid.uuid4())
    claims = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner}).json()['claims']
    reminder_claim = next(item for item in claims if item['kind'] == 'reminder')
    timer_claim = next(item for item in claims if item['kind'] == 'timer')
    assert client.post('/api/scheduler/reminders/ack', json={'owner_id': owner, 'event_id': reminder_claim['event_id']}).status_code == 200
    assert client.post('/api/scheduler/reminders/release', json={'owner_id': owner, 'event_id': timer_claim['event_id']}).status_code == 200

    response = client.get('/api/scheduler/reminders/history?limit=10')
    assert response.status_code == 200
    body = response.json()['notifications']
    assert len(body) == 1
    assert body[0] == {
        'event_id': reminder_claim['event_id'],
        'record_id': reminder_id,
        'module': 'automation',
        'kind': 'reminder',
        'title': 'Delivered QA reminder',
        'content': 'Delivered QA reminder',
        'due': due,
        'delivered_at': body[0]['delivered_at'],
    }
    assert body[0]['delivered_at']
    assert response.json()['retention_days']==90
    assert client.get('/api/scheduler/reminders/history?limit=0').status_code == 422
    assert client.get('/api/scheduler/reminders/history?limit=101').status_code == 422


def test_notification_centre_clear_and_dismiss_preserve_scheduler_idempotency(monkeypatch,tmp_path):
    monkeypatch.setattr(sp,'ROOT',tmp_path/'setup')
    client=TestClient(main.app)
    due=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
    add_reminder(client,'Clearable delivered reminder',due)
    owner=str(uuid.uuid4())
    claims=client.post('/api/scheduler/reminders/claim',json={'owner_id':owner}).json()['claims']
    event_id=claims[0]['event_id']
    assert client.post('/api/scheduler/reminders/ack',json={'owner_id':owner,'event_id':event_id}).status_code==200
    assert client.get('/api/scheduler/reminders/history').json()['notifications'][0]['event_id']==event_id
    assert client.post('/api/scheduler/reminders/history/dismiss',json={'event_id':event_id}).status_code==204
    assert client.get('/api/scheduler/reminders/history').json()['notifications']==[]
    assert client.post('/api/scheduler/reminders/claim',json={'owner_id':str(uuid.uuid4())}).json()['claims']==[]
    assert client.post('/api/scheduler/reminders/history/clear').json()['cleared']==0
    add_reminder(client,'Bulk clear reminder',due)
    owner2=str(uuid.uuid4())
    second=client.post('/api/scheduler/reminders/claim',json={'owner_id':owner2}).json()['claims'][0]
    assert client.post('/api/scheduler/reminders/ack',json={'owner_id':owner2,'event_id':second['event_id']}).status_code==200
    assert client.post('/api/scheduler/reminders/history/clear').json()['cleared']==1
    assert client.get('/api/scheduler/reminders/history').json()['notifications']==[]
    assert client.post('/api/scheduler/reminders/claim',json={'owner_id':str(uuid.uuid4())}).json()['claims']==[]
    with sp.db() as db:
        assert db.execute('SELECT delivered_at FROM reminder_delivery_claims WHERE event_id=?',(event_id,)).fetchone()['delivered_at']


def test_notification_retention_preference_filters_old_history_and_is_validated(monkeypatch,tmp_path):
    monkeypatch.setattr(sp,'ROOT',tmp_path/'setup')
    client=TestClient(main.app)
    due=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
    reminder_id=add_reminder(client,'Old delivered reminder',due)
    owner=str(uuid.uuid4())
    claim=client.post('/api/scheduler/reminders/claim',json={'owner_id':owner}).json()['claims'][0]
    assert client.post('/api/scheduler/reminders/ack',json={'owner_id':owner,'event_id':claim['event_id']}).status_code==200
    with sp.db() as db: db.execute('UPDATE reminder_delivery_claims SET delivered_at=? WHERE event_id=?',((datetime.now(timezone.utc)-timedelta(days=60)).isoformat(),claim['event_id']))
    assert client.put('/api/scheduler/reminders/history/preferences',json={'retention_days':30}).json()=={'retention_days':30}
    assert client.get('/api/scheduler/reminders/history').json()['retention_days']==30
    assert client.get('/api/scheduler/reminders/history').json()['notifications']==[]
    assert client.put('/api/scheduler/reminders/history/preferences',json={'retention_days':0}).status_code==200
    assert client.get('/api/scheduler/reminders/history').json()['notifications'][0]['record_id']==reminder_id
    assert client.put('/api/scheduler/reminders/history/preferences',json={'retention_days':366}).status_code==422
    assert client.put('/api/scheduler/reminders/history/preferences',json={'retention_days':-1}).status_code==422


def test_due_calendar_event_uses_private_idempotent_delivery_claim(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    client = TestClient(main.app)
    due = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    event = sp.Record(module='communication', kind='calendar_event', title='Private planning title', content='Private event notes', due=due)
    event_id = str(uuid.uuid4())
    at = sp.now()
    with sp.db() as db:
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (event_id, event.module, event.model_dump_json(), at, at))
        # Other communication records do not become scheduler events.
        meeting = sp.Record(module='communication', kind='meeting', title='Private meeting', content='Attendee details', due=due)
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (str(uuid.uuid4()), meeting.module, meeting.model_dump_json(), at, at))

    owner = str(uuid.uuid4())
    claims = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner}).json()['claims']
    assert len(claims) == 1
    assert claims[0]['kind'] == 'calendar_event'
    assert set(claims[0]) == {'event_id', 'kind'}
    assert event_id not in repr(claims)
    assert 'Private planning title' not in repr(claims)
    assert 'Private event notes' not in repr(claims)
    assert client.post('/api/scheduler/reminders/ack', json={'owner_id': owner, 'event_id': claims[0]['event_id']}).status_code == 200
    assert client.post('/api/scheduler/reminders/claim', json={'owner_id': str(uuid.uuid4())}).json()['claims'] == []


def test_recurring_calendar_event_gets_one_claim_per_latest_occurrence(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    class FixedDateTime(datetime):
        current = datetime(2027, 1, 15, 10, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz=None):
            return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)

    monkeypatch.setattr(reminder_scheduler, 'datetime', FixedDateTime)
    client = TestClient(main.app)
    due = '2027-01-01T09:00:00+00:00'
    event = sp.Record(module='communication', kind='calendar_event', title='Weekly planning', content='Private agenda', due=due, repeat_days=7)
    event_id = str(uuid.uuid4())
    at = sp.now()
    with sp.db() as db:
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (event_id, event.module, event.model_dump_json(), at, at))

    owner = str(uuid.uuid4())
    first = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner}).json()['claims']
    assert len(first) == 1
    assert first[0]['kind'] == 'calendar_event'
    first_occurrence = hashlib.sha256(f"{event_id}\0{datetime(2027, 1, 15, 9, tzinfo=timezone.utc).isoformat()}".encode()).hexdigest()
    assert first[0]['event_id'] == first_occurrence
    assert client.post('/api/scheduler/reminders/ack', json={'owner_id': owner, 'event_id': first_occurrence}).status_code == 200

    FixedDateTime.current = datetime(2027, 1, 22, 10, tzinfo=timezone.utc)
    second_owner = str(uuid.uuid4())
    second = client.post('/api/scheduler/reminders/claim', json={'owner_id': second_owner}).json()['claims']
    second_occurrence = hashlib.sha256(f"{event_id}\0{datetime(2027, 1, 22, 9, tzinfo=timezone.utc).isoformat()}".encode()).hexdigest()
    assert second == [{'event_id': second_occurrence, 'kind': 'calendar_event'}]
    assert client.post('/api/scheduler/reminders/ack', json={'owner_id': second_owner, 'event_id': second_occurrence}).status_code == 200


def test_recurring_reminder_gets_one_claim_per_latest_occurrence(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    class FixedDateTime(datetime):
        current = datetime(2027, 1, 15, 10, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz=None):
            return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)

    monkeypatch.setattr(reminder_scheduler, 'datetime', FixedDateTime)
    client = TestClient(main.app)
    due = '2027-01-01T09:00:00+00:00'
    reminder = sp.Record(module='automation', kind='reminder', title='Weekly check-in', content='Private text', due=due, repeat_days=7)
    reminder_id = str(uuid.uuid4())
    at = sp.now()
    with sp.db() as db:
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (reminder_id, reminder.module, reminder.model_dump_json(), at, at))

    owner = str(uuid.uuid4())
    first = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner}).json()['claims']
    first_occurrence = hashlib.sha256(f"{reminder_id}\0{datetime(2027, 1, 15, 9, tzinfo=timezone.utc).isoformat()}".encode()).hexdigest()
    assert first == [{'event_id': first_occurrence, 'kind': 'reminder'}]
    assert client.post('/api/scheduler/reminders/ack', json={'owner_id': owner, 'event_id': first_occurrence}).status_code == 200

    FixedDateTime.current = datetime(2027, 1, 22, 10, tzinfo=timezone.utc)
    second_owner = str(uuid.uuid4())
    second = client.post('/api/scheduler/reminders/claim', json={'owner_id': second_owner}).json()['claims']
    second_occurrence = hashlib.sha256(f"{reminder_id}\0{datetime(2027, 1, 22, 9, tzinfo=timezone.utc).isoformat()}".encode()).hexdigest()
    assert second == [{'event_id': second_occurrence, 'kind': 'reminder'}]
    assert client.post('/api/scheduler/reminders/ack', json={'owner_id': second_owner, 'event_id': second_occurrence}).status_code == 200


def test_acknowledgement_rejects_schedule_changed_after_claim_and_releases_lease(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    client = TestClient(main.app)
    original_due = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    reminder_id = add_reminder(client, 'Rescheduled reminder', original_due)
    owner = str(uuid.uuid4())
    claim = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner}).json()['claims'][0]

    with sp.db() as db:
        row = db.execute('SELECT payload FROM records WHERE id=?', (reminder_id,)).fetchone()
        record = sp.Record.model_validate_json(row['payload']).model_copy(update={'due': (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()})
        db.execute('UPDATE records SET payload=? WHERE id=?', (record.model_dump_json(), reminder_id))

    response = client.post('/api/scheduler/reminders/ack', json={'owner_id': owner, 'event_id': claim['event_id']})
    assert response.status_code == 409
    with sp.db() as db:
        receipt = db.execute('SELECT claimed_by,lease_until,delivered_at FROM reminder_delivery_claims WHERE event_id=?', (claim['event_id'],)).fetchone()
        assert receipt['claimed_by'] == ''
        assert receipt['lease_until'] == ''
        assert receipt['delivered_at'] == ''
    assert client.post('/api/scheduler/reminders/claim', json={'owner_id': str(uuid.uuid4())}).json()['claims'] == []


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


def test_expired_delivery_owner_cannot_ack_or_release_after_restart(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    class FixedDateTime(datetime):
        current = datetime(2027, 1, 15, 10, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz=None):
            return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)

    monkeypatch.setattr(reminder_scheduler, 'datetime', FixedDateTime)
    client = TestClient(main.app)
    reminder_id = add_reminder(client, 'Lease recovery', '2027-01-15T09:00:00+00:00')
    owner_a, owner_b = str(uuid.uuid4()), str(uuid.uuid4())
    claim_a = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner_a}).json()['claims'][0]
    body_a = {'owner_id': owner_a, 'event_id': claim_a['event_id']}

    FixedDateTime.current += timedelta(seconds=91)
    assert client.post('/api/scheduler/reminders/ack', json=body_a).status_code == 409
    assert client.post('/api/scheduler/reminders/release', json=body_a).status_code == 409
    claim_b = client.post('/api/scheduler/reminders/claim', json={'owner_id': owner_b}).json()['claims']
    assert claim_b == [claim_a]
    body_b = {'owner_id': owner_b, 'event_id': claim_a['event_id']}
    assert client.post('/api/scheduler/reminders/ack', json=body_b).status_code == 200
    assert client.post('/api/scheduler/reminders/claim', json={'owner_id': str(uuid.uuid4())}).json()['claims'] == []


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


def test_malformed_naive_due_record_does_not_break_valid_due_claims(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    client = TestClient(main.app)
    valid_due = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    malformed_id = add_reminder(client, 'Legacy naive due reminder', valid_due)
    valid_id = add_reminder(client, 'Valid due reminder', valid_due)

    # Simulate a malformed legacy payload that bypassed current Pydantic validation.
    with sp.db() as db:
        payload = json.loads(db.execute('SELECT payload FROM records WHERE id=?', (malformed_id,)).fetchone()['payload'])
        payload['due'] = '2027-01-15T09:00:00'
        db.execute('UPDATE records SET payload=? WHERE id=?', (json.dumps(payload), malformed_id))

    response = client.post('/api/scheduler/reminders/claim', json={'owner_id': str(uuid.uuid4())})
    assert response.status_code == 200
    claims = response.json()['claims']
    assert len(claims) == 1
    assert claims[0]['kind'] == 'reminder'
    assert claims[0]['event_id'] == hashlib.sha256(f'{valid_id}\0{valid_due}'.encode()).hexdigest()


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
