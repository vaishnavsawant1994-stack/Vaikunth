"""Persistent foreground delivery queue for local reminder notifications."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend import setup_platform as sp, voice

router = APIRouter(prefix='/api/scheduler/reminders', tags=['reminder scheduler'])


class OwnerRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    owner_id: str = Field(min_length=36, max_length=36)

    @field_validator('owner_id')
    @classmethod
    def valid_owner_id(cls, value):
        try:
            return str(uuid.UUID(value))
        except ValueError as exc:
            raise ValueError('Reminder scheduler owner must be a UUID.') from exc


class ClaimRequest(OwnerRequest):
    limit: int = Field(default=20, ge=1, le=50)


class DeliveryRequest(OwnerRequest):
    event_id: str = Field(pattern=r'^[0-9a-f]{64}$')


class NotificationRetention(BaseModel):
    model_config = ConfigDict(extra='forbid')
    retention_days: int = Field(ge=0, le=365)


class DismissNotification(BaseModel):
    model_config = ConfigDict(extra='forbid')
    event_id: str = Field(pattern=r'^[0-9a-f]{64}$')


def _due_events(c):
    # Calendar events share the same durable, exclusive delivery queue as
    # reminders and timers. Keep their private title/content in SQLite; the
    # client receives only the opaque delivery handle and generic kind.
    rows = c.execute("SELECT id,module,payload FROM records WHERE module='automation' OR module='communication'").fetchall()
    now = datetime.now(timezone.utc)
    result = []
    for row in rows:
        try:
            record = sp.Record.model_validate_json(row['payload'])
            if row['module'] == 'communication' and record.kind != 'calendar_event':
                continue
            if row['module'] == 'automation' and record.kind not in {'reminder', 'alarm', 'timer'}:
                continue
            due = datetime.fromisoformat(record.due.replace('Z', '+00:00'))
        except (ValueError, TypeError):
            continue
        if record.status != 'active' or due > now:
            continue
        # Repeating reminders and calendar events retain their original
        # cadence. Deliver only the latest due occurrence after a missed
        # interval rather than flooding the user with every missed occurrence.
        if record.repeat_days and (record.kind == 'reminder' or row['module'] == 'communication'):
            interval = timedelta(days=record.repeat_days)
            due += ((now - due) // interval) * interval
        due_text = due.astimezone(timezone.utc).isoformat()
        event_id = hashlib.sha256(f"{row['id']}\0{due_text}".encode()).hexdigest()
        result.append((due, row['id'], event_id, record.kind))
    return sorted(result)


@router.get('/history')
def notification_history(http_request: Request, limit: int = Query(default=100, ge=1, le=100)):
    """Return the latest locally delivered schedule notifications for the in-app centre."""
    voice.guard(http_request)
    with sp.db() as c:
        preference=c.execute('SELECT retention_days FROM notification_center_preferences WHERE id=1').fetchone()
        retention_days=preference['retention_days'] if preference else 90
        cutoff=(datetime.now(timezone.utc)-timedelta(days=retention_days)).isoformat() if retention_days else ''
        rows = c.execute('''SELECT d.event_id,d.reminder_id,d.due,d.delivered_at,r.module,r.payload
            FROM reminder_delivery_claims d JOIN records r ON r.id=d.reminder_id
            WHERE d.delivered_at!='' AND (?='' OR d.delivered_at>=?)
              AND NOT EXISTS(SELECT 1 FROM notification_center_dismissals x WHERE x.event_id=d.event_id)
            ORDER BY d.delivered_at DESC,d.created DESC LIMIT ?''', (cutoff,cutoff,limit)).fetchall()
    notifications = []
    for row in rows:
        try:
            record = sp.Record.model_validate_json(row['payload'])
        except (ValueError, TypeError):
            continue
        if row['module'] == 'communication' and record.kind != 'calendar_event':
            continue
        if row['module'] == 'automation' and record.kind not in {'reminder', 'alarm', 'timer'}:
            continue
        if row['module'] not in {'automation', 'communication'}:
            continue
        notifications.append({
            'event_id': row['event_id'],
            'record_id': row['reminder_id'],
            'module': row['module'],
            'kind': record.kind,
            'title': record.title,
            'content': record.content[:600],
            'due': row['due'],
            'delivered_at': row['delivered_at'],
        })
    return {'notifications': notifications,'retention_days':retention_days}


@router.put('/history/preferences')
def set_notification_retention(payload: NotificationRetention, http_request: Request):
    """Persist Notification Centre retention without removing scheduler delivery claims."""
    voice.guard(http_request)
    with sp.db() as c:
        c.execute('INSERT INTO notification_center_preferences(id,retention_days) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET retention_days=excluded.retention_days',(payload.retention_days,))
    return {'retention_days':payload.retention_days}


@router.post('/history/dismiss',status_code=204)
def dismiss_notification(payload: DismissNotification,http_request: Request):
    voice.guard(http_request)
    with sp.db() as c:
        exists=c.execute("SELECT 1 FROM reminder_delivery_claims WHERE event_id=? AND delivered_at!=''",(payload.event_id,)).fetchone()
        if not exists:raise HTTPException(404,'Delivered notification was not found.')
        c.execute('INSERT OR IGNORE INTO notification_center_dismissals(event_id,dismissed_at) VALUES(?,?)',(payload.event_id,sp.now()))
    return None


@router.post('/history/clear')
def clear_notification_history(http_request: Request):
    """Hide delivered items while retaining immutable delivery claims for idempotent scheduling."""
    voice.guard(http_request)
    with sp.db() as c:
        before=c.total_changes
        c.execute('''INSERT OR IGNORE INTO notification_center_dismissals(event_id,dismissed_at)
            SELECT event_id,? FROM reminder_delivery_claims WHERE delivered_at!='' ''',(sp.now(),))
        cleared=c.total_changes-before
    return {'cleared':cleared}


@router.post('/claim')
def claim(request: ClaimRequest, http_request: Request):
    """Lease due reminder notifications to one open Vaikunth window at a time."""
    voice.guard(http_request)
    now = datetime.now(timezone.utc)
    lease_until = (now + timedelta(seconds=90)).isoformat()
    claims = []
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        for due, reminder_id, event_id, kind in _due_events(c):
            due_text = due.astimezone(timezone.utc).isoformat()
            c.execute('INSERT OR IGNORE INTO reminder_delivery_claims(event_id,reminder_id,due,created) VALUES (?,?,?,?)', (event_id, reminder_id, due_text, now.isoformat()))
            row = c.execute('SELECT claimed_by,lease_until,delivered_at FROM reminder_delivery_claims WHERE event_id=?', (event_id,)).fetchone()
            if row['delivered_at']:
                continue
            if row['lease_until'] and row['lease_until'] > now.isoformat() and row['claimed_by'] != request.owner_id:
                continue
            c.execute('UPDATE reminder_delivery_claims SET claimed_by=?,lease_until=? WHERE event_id=?', (request.owner_id, lease_until, event_id))
            # The client needs only an opaque event handle for acknowledgement
            # and the generic notification category. Keep private titles, bodies,
            # canonical IDs, and due values inside the local database.
            claims.append({'event_id': event_id, 'kind': kind})
            if len(claims) >= request.limit:
                break
    return {'claims': claims, 'lease_seconds': 90}


@router.post('/ack')
def acknowledge(request: DeliveryRequest, http_request: Request):
    """Persist successful OS/browser notification delivery; safe to retry."""
    voice.guard(http_request)
    stale_schedule = False
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT claimed_by,lease_until,delivered_at,reminder_id,due FROM reminder_delivery_claims WHERE event_id=?', (request.event_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'Reminder delivery claim has expired or was not found.')
        if row['delivered_at']:
            return {'event_id': request.event_id, 'delivered': True, 'replayed': True}
        if row['claimed_by'] != request.owner_id:
            raise HTTPException(409, 'This reminder delivery is leased to another window.')
        if not row['lease_until'] or row['lease_until'] <= datetime.now(timezone.utc).isoformat():
            raise HTTPException(409, 'This reminder delivery lease has expired; claim it again before acknowledging.')
        # A user may snooze, reschedule, or complete the canonical record after
        # a window claims it but before notification dispatch finishes. Do not
        # persist delivery for an occurrence that is no longer due.
        current = c.execute('SELECT module,payload FROM records WHERE id=?', (row['reminder_id'],)).fetchone()
        if not current:
            c.execute("UPDATE reminder_delivery_claims SET claimed_by='',lease_until='' WHERE event_id=?", (request.event_id,))
            stale_schedule = True
        else:
            current_due = ''
            try:
                record = sp.Record.model_validate_json(current['payload'])
                due = datetime.fromisoformat(record.due.replace('Z', '+00:00'))
                now = datetime.now(timezone.utc)
                valid_kind = (current['module'] == 'automation' and record.kind in {'reminder', 'alarm', 'timer'}) or (current['module'] == 'communication' and record.kind == 'calendar_event')
                if due.tzinfo is None or due.utcoffset() is None:
                    valid_kind = False
                if valid_kind and record.status == 'active' and due <= now:
                    if record.repeat_days and (record.kind == 'reminder' or current['module'] == 'communication'):
                        interval = timedelta(days=record.repeat_days)
                        due += ((now - due) // interval) * interval
                    current_due = due.astimezone(timezone.utc).isoformat()
            except (ValueError, TypeError, AttributeError):
                valid_kind = False
            if not valid_kind or not current_due or current_due != row['due']:
                c.execute("UPDATE reminder_delivery_claims SET claimed_by='',lease_until='' WHERE event_id=?", (request.event_id,))
                stale_schedule = True
            else:
                c.execute('UPDATE reminder_delivery_claims SET delivered_at=?,lease_until=\'\' WHERE event_id=?', (sp.now(), request.event_id))
    if stale_schedule:
        raise HTTPException(409, 'The schedule changed after this claim; claim again for current schedules.')
    return {'event_id': request.event_id, 'delivered': True, 'replayed': False}


@router.post('/release')
def release(request: DeliveryRequest, http_request: Request):
    """Release an event when OS notification permission or delivery is unavailable."""
    voice.guard(http_request)
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT claimed_by,lease_until,delivered_at FROM reminder_delivery_claims WHERE event_id=?', (request.event_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'Reminder delivery claim has expired or was not found.')
        if row['delivered_at']:
            return {'event_id': request.event_id, 'released': False, 'delivered': True}
        if row['claimed_by'] != request.owner_id:
            raise HTTPException(409, 'This reminder delivery is leased to another window.')
        if not row['lease_until'] or row['lease_until'] <= datetime.now(timezone.utc).isoformat():
            raise HTTPException(409, 'This reminder delivery lease has expired; claim it again before releasing.')
        c.execute('UPDATE reminder_delivery_claims SET claimed_by=\'\',lease_until=\'\' WHERE event_id=?', (request.event_id,))
    return {'event_id': request.event_id, 'released': True, 'delivered': False}
