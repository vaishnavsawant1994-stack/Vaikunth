from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend import main, setup_platform as sp, ai_setup, voice


@pytest.fixture
def calendar_client(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, 'ROOT', tmp_path / 'setup')
    monkeypatch.setattr(ai_setup, 'ROOT', tmp_path / 'ai')
    credentials = {}

    class TestKeyring:
        def get_password(self, service, username):
            return credentials.get((service, username))

        def set_password(self, service, username, value):
            credentials[(service, username)] = value

        def delete_password(self, service, username):
            credentials.pop((service, username), None)

    monkeypatch.setattr(voice, 'keyring', lambda: TestKeyring())
    return TestClient(main.app)


def test_calendar_meeting_plan_uses_canonical_communication_record(calendar_client):
    due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    payload = {
        'module': 'communication',
        'kind': 'meeting',
        'title': 'Synthetic planning review',
        'content': 'Agenda: review the local calendar workflow',
        'tags': 'QA attendee, Product attendee',
        'due': due,
    }

    created = calendar_client.post('/api/setup/records', json=payload)
    assert created.status_code == 201, created.text
    meeting = created.json()
    assert meeting['module'] == 'communication'
    assert meeting['kind'] == 'meeting'
    assert meeting['title'] == payload['title']
    assert meeting['content'] == payload['content']
    assert meeting['tags'] == payload['tags']
    assert datetime.fromisoformat(meeting['due']) == datetime.fromisoformat(due)

    listed = calendar_client.get('/api/setup/records', params={
        'module': 'communication', 'kind': 'meeting', 'limit': 300,
    })
    assert listed.status_code == 200
    assert [item['id'] for item in listed.json()['records']] == [meeting['id']]

    updated = calendar_client.put('/api/setup/records/' + meeting['id'], json={
        **payload,
        'content': 'Agenda: decide owners and next steps',
    })
    assert updated.status_code == 200, updated.text
    assert updated.json()['content'] == 'Agenda: decide owners and next steps'

    deleted = calendar_client.delete('/api/setup/records/' + meeting['id'])
    assert deleted.status_code == 200, deleted.text
    assert calendar_client.get('/api/setup/records', params={
        'module': 'communication', 'kind': 'meeting', 'limit': 300,
    }).json()['records'] == []
