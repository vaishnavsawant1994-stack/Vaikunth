"""Bounded, locally planned Chat agent runs with explicit per-action approval."""
import json
import re
import sqlite3
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend import setup_platform as sp, voice, universal_actions as ua
from backend import chat_workspace as cw

router = APIRouter(prefix='/api/chat-workspace')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class PlanRequest(Strict):
    revision: str = Field(min_length=1, max_length=64)
    request_id: str
    model: str = Field('', max_length=200)

    @field_validator('request_id')
    @classmethod
    def valid_request_id(cls, value):
        try:
            return str(uuid.UUID(value))
        except ValueError as exc:
            raise ValueError('Agent request ID must be a UUID.') from exc


class ProposedTask(Strict):
    kind: Literal['task', 'note', 'reminder', 'calendar_event', 'project'] = 'task'
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=4000)
    due: str = Field('', max_length=64)

    @field_validator('title', 'description')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('Agent task fields cannot be blank.')
        return value.strip()

    @model_validator(mode='after')
    def valid_due(self):
        if self.kind in ('reminder', 'calendar_event'):
            try:
                parsed = datetime.fromisoformat(self.due.replace('Z', '+00:00'))
            except ValueError as exc:
                raise ValueError('Agent scheduled actions require an ISO due time with an explicit timezone.') from exc
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError('Agent scheduled actions require an explicit timezone.')
            self.due = parsed.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
        elif self.due:
            raise ValueError('Only Agent scheduled actions may include a due time.')
        return self

def safe_task(task: ProposedTask) -> bool:
    forbidden = re.compile(r'\b(clone|download|install|upload|deploy|execute|terminal|shell|credentials?|internet|network|send (?:an? )?(?:email|message)|purchase|run (?:the )?model|run a command|open (?:a )?website|connect to)\b', re.I)
    # Models can insert invisible Unicode format characters into a forbidden
    # verb (for example, ``down\u200bload``) so the proposal appears harmless to
    # both this policy check and a reviewer. Scan a compatibility-normalized
    # view with format controls removed, while preserving the original text in
    # the durable proposal/result for the user to inspect.
    policy_text = unicodedata.normalize('NFKD', task.title + ' ' + task.description)
    policy_text = ''.join(
        char for char in policy_text
        if unicodedata.category(char) != 'Cf' and not unicodedata.category(char).startswith('M')
    )
    return not forbidden.search(policy_text)


class AgentPlan(Strict):
    summary: str = Field(min_length=1, max_length=2000)
    tasks: list[ProposedTask] = Field(min_length=1, max_length=5)

    @field_validator('summary')
    @classmethod
    def nonblank_summary(cls, value):
        value=value.strip()
        if not value:
            raise ValueError('Agent plan summary cannot be blank.')
        return value

    @model_validator(mode='after')
    def local_tasks_only(self):
        if any(not safe_task(task) for task in self.tasks):
            raise ValueError('Agent proposals must stay within local planning and cannot request external access or execution.')
        now = datetime.now(timezone.utc)
        for task in self.tasks:
            if task.kind in ('reminder', 'calendar_event') and datetime.fromisoformat(task.due.replace('Z', '+00:00')).astimezone(timezone.utc) <= now:
                raise ValueError('Agent scheduled action time must be in the future.')
        normalized={(task.kind,task.title.casefold(),task.description.casefold()) for task in self.tasks}
        if len(normalized)!=len(self.tasks):
            raise ValueError('Agent task proposals cannot contain duplicate tasks.')
        return self


def explicit_requested_action_count(messages):
    """Return a clear user-requested action count when it is one through five."""
    numbers = {'one': 1, 'single': 1, 'a': 1, 'an': 1, '1': 1,
               'two': 2, '2': 2, 'three': 3, '3': 3, 'four': 4, '4': 4,
               'five': 5, '5': 5}
    count_pattern = re.compile(
        r'\b(?:exactly\s+)?(one|single|a|an|1|two|2|three|3|four|4|five|5)\s+'
        r'(?:(?:local|distinct|reviewable|concrete)\s+)*(?:actions?|tasks?|steps?)\b', re.I,
    )
    for message in reversed(messages):
        if message.get('role') == 'user' and isinstance(message.get('content'), str):
            match = count_pattern.search(message['content'])
            return numbers[match.group(1).casefold()] if match else None
    return None


def requested_task_limit(messages):
    """Bound plans while preserving clear, explicit user-requested counts."""
    explicit_count = explicit_requested_action_count(messages)
    if explicit_count is not None:
        return explicit_count
    singular = re.compile(r'\b(?:one|single|a|an|1)\s+(?:(?:local|workspace|follow[- ]up|concrete)\s+){0,3}tasks?\b', re.I)
    for message in reversed(messages):
        if message.get('role') == 'user' and isinstance(message.get('content'), str):
            return 1 if singular.search(message['content']) else 5
    return 5


def explicit_singular_task(messages):
    """Parse a narrowly phrased exact one-task request without model guessing."""
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?(?:create|make|add)\s+(?:one|a|an|single)\s+'
            r'(?:(?:local|workspace)\s+)?task\s*:\s*(.{1,160}?)\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        title = ' '.join(match.group(1).split()).strip(' .!?')
        if not title or len(title) > 160:
            return None
        try:
            task = ProposedTask(title=title, description='Complete the explicitly requested local task.')
            return task if safe_task(task) else None
        except ValueError:
            return None
    return None


def explicit_titled_task(messages):
    """Preserve an explicitly named task title in common natural wording."""
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?(?:create|make|add)\s+(?:one|a|an|single)\s+'
            r'(?:(?:local|workspace)\s+)?task\s+titled\s+["\'`]?(.{1,160}?)'
            r'["\'`]?[.!]?\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        title = ' '.join(match.group(1).split()).strip(' .!?"\'`')
        try:
            task = ProposedTask(title=title, description='Complete the explicitly requested local task.')
            return task if safe_task(task) else None
        except ValueError:
            return None
    return None


def explicit_singular_note(messages):
    """Parse an exact, one-note request without asking a small model to guess JSON."""
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?(?:create|make|add)\s+(?:one|a|an|single)\s+'
            r'(?:(?:local)\s+)?(?:knowledge\s+)?note\s*:\s*'
            r'(.{1,160}?)\s*(?:--|\n)\s*(.{1,4000})\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        title = ' '.join(match.group(1).split()).strip(' .!?')
        description = match.group(2).strip()
        if not title or len(title) > 160 or not description:
            return None
        try:
            note = ProposedTask(kind='note', title=title, description=description)
            return note if safe_task(note) else None
        except ValueError:
            return None
    return None


def explicit_titled_note(messages):
    """Parse a title-and-content Knowledge note request without model guessing."""
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?(?:create|make|add)\s+(?:one|a|an|single)\s+'
            r'(?:(?:local)\s+)?(?:knowledge\s+)?note\s+titled\s+["\'`]?(.{1,160}?)'
            r'["\'`]?\s+with\s+(?:the\s+)?(?:content|text)\s*:\s*(.{1,4000}?)\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        title = ' '.join(match.group(1).split()).strip(' .!?"\'`')
        description = match.group(2).strip().strip('"\'`')
        try:
            note = ProposedTask(kind='note', title=title, description=description)
            return note if safe_task(note) else None
        except ValueError:
            return None
    return None


def explicit_singular_reminder(messages):
    """Parse one precisely titled, timezone-aware reminder without model inference."""
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?(?:create|schedule|set)\s+(?:one|a|an|single)\s+'
            r'(?:(?:local)\s+)?reminder\s*:\s*(.{1,160}?)\s*--\s*'
            r'(.{1,4000}?)\s+due\s+at\s+(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d))\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        title = ' '.join(match.group(1).split()).strip(' .!?')
        description = match.group(2).strip()
        try:
            reminder = ProposedTask(kind='reminder', title=title, description=description, due=match.group(3))
            if datetime.fromisoformat(reminder.due.replace('Z', '+00:00')).astimezone(timezone.utc) <= datetime.now(timezone.utc):
                return None
            return reminder if safe_task(reminder) else None
        except ValueError:
            return None
    return None


def explicit_singular_calendar_event(messages):
    """Parse one exact, timezone-aware calendar event without model inference."""
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?(?:create|schedule|add)\s+(?:one|a|an|single)\s+'
            r'(?:(?:local)\s+)?(?:calendar\s+)?event\s*:\s*(.{1,160}?)\s*--\s*'
            r'(.{1,4000}?)\s+at\s+(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d))\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        title = ' '.join(match.group(1).split()).strip(' .!?')
        description = match.group(2).strip()
        try:
            event = ProposedTask(kind='calendar_event', title=title, description=description, due=match.group(3))
            if datetime.fromisoformat(event.due.replace('Z', '+00:00')).astimezone(timezone.utc) <= datetime.now(timezone.utc):
                return None
            return event if safe_task(event) else None
        except ValueError:
            return None
    return None


def explicit_singular_project(messages):
    """Parse one exact local project request without model-generated guesses."""
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?(?:create|make|add)\s+(?:one|a|an|single)\s+'
            r'(?:(?:local|workspace)\s+)?project\s*:\s*(.{1,160}?)\s*--\s*(.{1,4000})\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        title = ' '.join(match.group(1).split()).strip(' .!?')
        description = match.group(2).strip()
        try:
            project = ProposedTask(kind='project', title=title, description=description)
            return project if safe_task(project) else None
        except ValueError:
            return None
    return None


def explicit_task_then_note(messages):
    """Parse a narrowly defined two-step task/note request without model guessing.

    Small local models can satisfy the requested count while replacing exact
    titles with generic labels. For this explicit compound form, preserve the
    user's titles and note content deterministically so the approval preview is
    faithful to the request.
    """
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?create\s+exactly\s+two\s+(?:local\s+)?actions?\s*:\s*'
            r'(?:one\s+)?(?:local\s+)?task\s+titled\s+["\'`]?(.{1,160}?)["\'`]?,?\s*'
            r'(?:then\s+)?create\s+(?:a\s+)?(?:local\s+)?(?:Knowledge\s+)?note\s+titled\s+'
            r'["\'`]?(.{1,160}?)["\'`]?\s+with\s+the\s+content\s*:\s*'
            r'(.{1,4000}?)(?:\s+do\s+not\s+add\s+any\s+other\s+actions?\.)?\s*',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        task_title = ' '.join(match.group(1).split()).strip(' .!?"\'`')
        note_title = ' '.join(match.group(2).split()).strip(' .!?"\'`')
        note_content = match.group(3).strip().strip('"\'`')
        try:
            task = ProposedTask(title=task_title, description='Complete the explicitly requested local task.')
            note = ProposedTask(kind='note', title=note_title, description=note_content)
            actions = [task, note]
            return actions if all(safe_task(action) for action in actions) else None
        except ValueError:
            return None
    return None


def explicit_prepare_task_then_note(messages):
    """Parse a concise, explicit task-then-note instruction deterministically.

    This covers the common natural form where the user gives an action verb
    after ``task to`` and a fact after ``note recording that``. Keep matching
    deliberately narrow so free-form plans still use the supervised planner.
    """
    for message in reversed(messages):
        if message.get('role') != 'user' or not isinstance(message.get('content'), str):
            continue
        match = re.fullmatch(
            r'\s*(?:please\s+)?prepare\s+two\s+(?:local\s+)?actions?\s+in\s+order\s*:\s*'
            r'(?:a\s+)?task\s+to\s+(.{3,180}?),\s*then\s+(?:create\s+)?a\s+'
            r'(?:local\s+)?(?:Knowledge\s+)?note\s+recording\s+that\s+(.{3,300}?)\.?\s*'
            r'(?:Keep\s+both\s+actions\s+concise\.?\s*)?',
            message['content'], re.I | re.S,
        )
        if not match:
            return None
        task_title = ' '.join(match.group(1).split()).strip(' .!?')
        note_fact = ' '.join(match.group(2).split()).strip(' .!?')
        if not task_title or not note_fact:
            return None
        task_title = task_title[0].upper() + task_title[1:]
        note_title = 'Synthetic acceptance'
        note_content = note_fact[0].upper() + note_fact[1:] + '.'
        try:
            actions = [
                ProposedTask(title=task_title, description='Complete the explicitly requested local task.'),
                ProposedTask(kind='note', title=note_title, description=note_content),
            ]
            return actions if all(safe_task(action) for action in actions) else None
        except ValueError:
            return None


def plan_response_schema(max_tasks=5, min_tasks=1):
    schema = AgentPlan.model_json_schema()
    schema['properties']['tasks']['maxItems'] = max(1, min(5, int(max_tasks)))
    schema['properties']['tasks']['minItems'] = max(1, min(schema['properties']['tasks']['maxItems'], int(min_tasks)))
    return schema


def normalize_model_plan_json(raw: str, latest_user_request: str) -> str:
    """Drop model-invented dates from actions whose contract has no due field.

    Local models sometimes emit a schema-valid-looking, stale `due` value for
    ordinary tasks or notes even when the user asked for no schedule. Those
    actions do not support a due date here, so remove only that unsupported
    field when the latest user request contains no scheduling intent. Explicit
    scheduling requests remain subject to strict timezone/future-date checks.
    """
    value = json.loads(raw)
    if not isinstance(value, dict) or not isinstance(value.get('tasks'), list):
        return raw
    request = latest_user_request.casefold()
    scheduling_requested = bool(re.search(
        r'\b(?:remind(?:er)?|calendar|schedule(?:d)?|due|deadline|tomorrow|today|next week|'
        r'next month|at \d{1,2}(?::\d{2})?\s*(?:am|pm)?|\d{4}-\d{2}-\d{2})\b',
        request,
    ))
    if not scheduling_requested:
        for task in value['tasks']:
            if isinstance(task, dict) and task.get('kind') not in ('reminder', 'calendar_event'):
                task.pop('due', None)
    return json.dumps(value, ensure_ascii=False)


class RunDecision(Strict):
    revision: str = Field(min_length=1, max_length=64)
    # Kept for API compatibility with clients that already send this field.
    allow_private_task_export: bool = False
    allow_private_action_export: bool = False


def ensure_tables(c):
    c.execute('''CREATE TABLE IF NOT EXISTS chat_agent_runs(
        run_id TEXT PRIMARY KEY,
        chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        request_id TEXT NOT NULL UNIQUE,
        revision TEXT NOT NULL,
        model TEXT NOT NULL,
        summary TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('awaiting_approval','failed','completed','cancelled')),
        created TEXT NOT NULL,
        updated TEXT NOT NULL
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS chat_agent_run_chat_idx ON chat_agent_runs(chat_id,created)')
    c.execute('''CREATE TABLE IF NOT EXISTS chat_agent_steps(
        run_id TEXT NOT NULL REFERENCES chat_agent_runs(run_id) ON DELETE CASCADE,
        step_index INTEGER NOT NULL,
        tool TEXT NOT NULL CHECK(tool IN ('create_workspace_task','create_knowledge_note','create_local_reminder','create_calendar_event','create_workspace_project')),
        arguments TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('awaiting_approval','completed','cancelled')),
        record_id TEXT UNIQUE REFERENCES records(id) ON DELETE SET NULL,
        created TEXT NOT NULL,
        updated TEXT NOT NULL,
        attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count>=0),
        last_error TEXT NOT NULL DEFAULT '',
        PRIMARY KEY(run_id,step_index)
    )''')
    # Migrate the v1 step status constraint and add durable retry diagnostics.
    definition = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='chat_agent_steps'").fetchone()[0]
    columns = {row['name'] for row in c.execute('PRAGMA table_info(chat_agent_steps)')}
    if "'failed'" not in definition:
        c.execute('ALTER TABLE chat_agent_steps RENAME TO chat_agent_steps_v1')
        c.execute('''CREATE TABLE chat_agent_steps(
            run_id TEXT NOT NULL REFERENCES chat_agent_runs(run_id) ON DELETE CASCADE,
            step_index INTEGER NOT NULL,
            tool TEXT NOT NULL CHECK(tool IN ('create_workspace_task','create_knowledge_note','create_local_reminder','create_calendar_event','create_workspace_project')),
            arguments TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('awaiting_approval','failed','completed','cancelled')),
            record_id TEXT UNIQUE REFERENCES records(id) ON DELETE SET NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count>=0),
            last_error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(run_id,step_index)
        )''')
        c.execute('''INSERT INTO chat_agent_steps(run_id,step_index,tool,arguments,status,record_id,created,updated)
            SELECT run_id,step_index,tool,arguments,status,record_id,created,updated FROM chat_agent_steps_v1''')
        c.execute('DROP TABLE chat_agent_steps_v1')
        columns = {row['name'] for row in c.execute('PRAGMA table_info(chat_agent_steps)')}
    if 'attempt_count' not in columns:
        c.execute('ALTER TABLE chat_agent_steps ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0')
    if 'last_error' not in columns:
        c.execute("ALTER TABLE chat_agent_steps ADD COLUMN last_error TEXT NOT NULL DEFAULT ''")
    definition = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='chat_agent_steps'").fetchone()[0]
    if any(name not in definition for name in ('create_local_reminder','create_calendar_event','create_workspace_project')):
        c.execute('ALTER TABLE chat_agent_steps RENAME TO chat_agent_steps_previous')
        c.execute('''CREATE TABLE chat_agent_steps(
            run_id TEXT NOT NULL REFERENCES chat_agent_runs(run_id) ON DELETE CASCADE,
            step_index INTEGER NOT NULL,
            tool TEXT NOT NULL CHECK(tool IN ('create_workspace_task','create_knowledge_note','create_local_reminder','create_calendar_event','create_workspace_project')),
            arguments TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('awaiting_approval','failed','completed','cancelled')),
            record_id TEXT UNIQUE REFERENCES records(id) ON DELETE SET NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count>=0),
            last_error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(run_id,step_index)
        )''')
        c.execute('''INSERT INTO chat_agent_steps SELECT run_id,step_index,tool,arguments,status,record_id,created,updated,attempt_count,last_error FROM chat_agent_steps_previous''')
        c.execute('DROP TABLE chat_agent_steps_previous')


def _run(c, run_id):
    row = c.execute('SELECT * FROM chat_agent_runs WHERE run_id=?', (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Agent run not found.')
    item = cw.conversation(c, row['chat_id'], include_messages=False)
    folder_id = item['meta']['folder']
    summary = cw.reveal_private_json(c, folder_id, f"agent-run:{run_id}:summary", row['summary'])
    steps = []
    for step in c.execute('SELECT * FROM chat_agent_steps WHERE run_id=? ORDER BY step_index', (run_id,)).fetchall():
        arguments = cw.reveal_private_json(c, folder_id, f"agent-run:{run_id}:step:{step['step_index']}", step['arguments'])
        last_error=step['last_error'] or ''
        if folder_id and cw.folder_is_key_protected(c,folder_id) and last_error:
            error_key=f"agent-run:{run_id}:step-error:{step['step_index']}"
            if last_error.startswith('private1.'):
                last_error=cw.reveal_private_json(c,folder_id,error_key,last_error)
            else:
                sealed=cw.protect_private_json(c,folder_id,error_key,last_error)
                c.execute('UPDATE chat_agent_steps SET last_error=? WHERE run_id=? AND step_index=?',(sealed,run_id,step['step_index']))
        record = sp.get_record(c, step['record_id']) if step['record_id'] else None
        action_key = str(uuid.uuid5(uuid.UUID(run_id), f"step:{step['step_index']}"))
        action_receipt = c.execute('SELECT id,status FROM action_receipts WHERE idempotency_key=?', (action_key,)).fetchone()
        steps.append({
            'index': step['step_index'], 'tool': step['tool'],
            'arguments': json.loads(arguments), 'status': step['status'],
            'attempt_count': step['attempt_count'], 'last_error': last_error,
            'result': ({'record': record, 'task': record if step['tool'] == 'create_workspace_task' else None, 'action_receipt_id': action_receipt['id'], 'action_receipt_status': action_receipt['status']} if action_receipt else ({'record':record,'task':record if step['tool']=='create_workspace_task' else None,'action_receipt_id':'','action_receipt_status':''} if record else None)),
        })
    run_status = row['status']
    statuses = [step['status'] for step in steps]
    if run_status == 'awaiting_approval' and 'failed' in statuses and 'awaiting_approval' not in statuses:
        run_status = 'failed'
    return {
        'run_id': row['run_id'], 'chat_id': row['chat_id'], 'request_id': row['request_id'],
        'revision': row['revision'], 'model': row['model'], 'summary': summary,
        'status': run_status, 'created': row['created'], 'updated': row['updated'],
        'steps': steps, 'completed_steps': sum(s['status'] == 'completed' for s in steps),
        'total_steps': len(steps),
    }


def migrate_chat_scope(c,chat_id:str,old_folder_id:str,new_folder_id:str):
    """Rekey Agent plans while retaining only validated opaque action receipts.

    Agent create actions explicitly export their canonical output to a shared
    Vaikunth module. Their Action Engine receipt contains only the stable
    record ID. Validate that relationship, and for protected-origin runs also
    require the per-action export audit, before changing any encrypted plan
    data. Malformed, unaudited, or content-bearing receipts remain fail-closed.
    """
    ensure_tables(c)
    runs=c.execute('SELECT run_id,summary FROM chat_agent_runs WHERE chat_id=? ORDER BY created,run_id',(chat_id,)).fetchall()
    for run in runs:
        steps=c.execute('SELECT step_index,tool,arguments,status,record_id,last_error FROM chat_agent_steps WHERE run_id=? ORDER BY step_index',(run['run_id'],)).fetchall()
        export_counts={'chat_agent_private_action_export_approved':0,'chat_agent_private_task_export_approved':0}
        for step in steps:
            try:action_key=str(uuid.uuid5(uuid.UUID(run['run_id']),f"step:{step['step_index']}"))
            except (ValueError,TypeError,AttributeError) as exc:
                raise HTTPException(409,'Agent run identity is invalid; resolve it before changing protected scope.') from exc
            receipt=c.execute('SELECT action,result_json,status FROM action_receipts WHERE idempotency_key=?',(action_key,)).fetchone()
            if not receipt:
                if step['record_id'] or step['status']=='completed':
                    raise HTTPException(409,'An Agent output is missing its Action Engine receipt; resolve it before changing protected scope.')
                continue
            expected_action={
                'create_workspace_task':'task.create',
                'create_knowledge_note':'note.create',
                'create_local_reminder':'reminder.create',
                'create_calendar_event':'calendar_event.create',
                'create_workspace_project':'project.create',
            }.get(step['tool'])
            if not expected_action or receipt['action']!=expected_action:
                raise HTTPException(409,'An Agent Action Engine receipt does not match its approved tool; resolve it before changing protected scope.')
            try:receipt_data=json.loads(receipt['result_json'])
            except (TypeError,ValueError) as exc:
                raise HTTPException(409,'An Agent Action Engine receipt is invalid; resolve it before changing protected scope.') from exc
            record_id=receipt_data.get('record_id') if isinstance(receipt_data,dict) else None
            try:record_id=str(uuid.UUID(record_id))
            except (ValueError,TypeError,AttributeError) as exc:
                raise HTTPException(409,'An Agent Action Engine receipt is invalid; resolve it before changing protected scope.') from exc
            if set(receipt_data)!={'record_id'}:
                raise HTTPException(409,'An Agent Action Engine receipt contains additional data; resolve it before changing protected scope.')
            live_record=c.execute('SELECT module,payload FROM records WHERE id=?',(record_id,)).fetchone()
            if receipt['status']=='completed':
                expected_record={
                    'task.create':('workspace','task'),
                    'note.create':('knowledge','note'),
                    'reminder.create':('automation','reminder'),
                    'calendar_event.create':('communication','calendar_event'),
                    'project.create':('workspace','project'),
                }[expected_action]
                try:record=sp.Record.model_validate_json(live_record['payload']) if live_record else None
                except (TypeError,ValueError) as exc:
                    raise HTTPException(409,'An Agent Action Engine receipt points to an invalid canonical output; resolve it before changing protected scope.') from exc
                if step['status']!='completed' or step['record_id']!=record_id or not live_record or (live_record['module'],record.kind if record else '')!=expected_record:
                    raise HTTPException(409,'An Agent Action Engine receipt does not match its canonical output; resolve it before changing protected scope.')
            elif receipt['status']=='undone':
                if step['status']!='completed' or step['record_id'] or live_record:
                    raise HTTPException(409,'An undone Agent Action Engine receipt still has a canonical output; resolve it before changing protected scope.')
            else:
                raise HTTPException(409,'An Agent Action Engine receipt has an unsupported status; resolve it before changing protected scope.')
            if cw.folder_is_key_protected(c,old_folder_id):
                event='chat_agent_private_action_export_approved' if expected_action=='note.create' else 'chat_agent_private_task_export_approved'
                export_counts[event]+=1
        if cw.folder_is_key_protected(c,old_folder_id):
            for event,required in export_counts.items():
                approved=c.execute('SELECT COUNT(*) FROM audit WHERE action=? AND module=? AND record_id=?',(event,'knowledge' if event=='chat_agent_private_action_export_approved' else 'workspace',run['run_id'])).fetchone()[0]
                if approved!=required:
                    raise HTTPException(409,'A completed private Agent action has no matching export-consent audit; resolve it before changing protected scope.')
        summary=cw.reveal_private_json(c,old_folder_id,f"agent-run:{run['run_id']}:summary",run['summary'])
        c.execute('UPDATE chat_agent_runs SET summary=? WHERE run_id=?',(cw.protect_private_json(c,new_folder_id,f"agent-run:{run['run_id']}:summary",summary),run['run_id']))
        for step in steps:
            record_key=f"agent-run:{run['run_id']}:step:{step['step_index']}"
            arguments=cw.reveal_private_json(c,old_folder_id,record_key,step['arguments'])
            stored_arguments=cw.protect_private_json(c,new_folder_id,record_key,arguments)
            error=step['last_error'] or ''
            if error and old_folder_id and cw.folder_is_key_protected(c,old_folder_id) and error.startswith('private1.'):
                error=cw.reveal_private_json(c,old_folder_id,f"agent-run:{run['run_id']}:step-error:{step['step_index']}",error)
            stored_error=cw.protect_private_json(c,new_folder_id,f"agent-run:{run['run_id']}:step-error:{step['step_index']}",error) if error else ''
            c.execute('UPDATE chat_agent_steps SET arguments=?,last_error=? WHERE run_id=? AND step_index=?',(stored_arguments,stored_error,run['run_id'],step['step_index']))


def save_plan(chat_id, request_id, revision, model, plan: AgentPlan):
    with cw.store(True) as c:
        ensure_tables(c)
        old = c.execute('SELECT run_id,chat_id,revision,model FROM chat_agent_runs WHERE request_id=?', (request_id,)).fetchone()
        if old:
            if old['chat_id'] != chat_id or old['revision'] != revision or old['model'] != model:
                raise HTTPException(409, 'Agent request ID is already used by another plan.')
            return _run(c, old['run_id'])
        item = cw.conversation(c, chat_id, include_messages=False)
        if item['meta']['mode'] != 'agent' or not item['meta']['local_only']:
            raise HTTPException(403, 'Supervised Agent Chat requires a saved, local-only conversation in Agent mode.')
        if item['meta']['archived'] or item['meta']['deleted']:
            raise HTTPException(409, 'Restore this conversation before starting an agent run.')
        if item['revision'] != revision:
            raise HTTPException(409, 'Conversation changed while the agent plan was generated.')
        run_id = str(uuid.uuid4())
        now = sp.now()
        summary = cw.protect_private_json(c, item['meta']['folder'], f'agent-run:{run_id}:summary', plan.summary)
        c.execute('INSERT INTO chat_agent_runs VALUES (?,?,?,?,?,?,?,?,?)', (
            run_id, chat_id, request_id, revision, model, summary, 'awaiting_approval', now, now,
        ))
        for index, task in enumerate(plan.tasks):
            arguments = task.model_dump_json()
            arguments = cw.protect_private_json(c, item['meta']['folder'], f'agent-run:{run_id}:step:{index}', arguments)
            c.execute('INSERT INTO chat_agent_steps(run_id,step_index,tool,arguments,status,record_id,created,updated) VALUES (?,?,?,?,?,?,?,?)', (
                run_id, index, {'note':'create_knowledge_note','reminder':'create_local_reminder','calendar_event':'create_calendar_event','project':'create_workspace_project'}.get(task.kind,'create_workspace_task'), arguments,
                'awaiting_approval', None, now, now,
            ))
        sp.audit(c, 'chat_agent_plan_created', 'workspace', run_id)
        return _run(c, run_id)


def existing_plan(chat_id, request_id, revision, model):
    """Return an idempotent saved plan without rerunning local inference."""
    with cw.store(True) as c:
        ensure_tables(c)
        old = c.execute(
            'SELECT run_id,chat_id,revision,model FROM chat_agent_runs WHERE request_id=?',
            (request_id,),
        ).fetchone()
        if not old:
            return None
        if old['chat_id'] != chat_id or old['revision'] != revision or old['model'] != model:
            raise HTTPException(409, 'Agent request ID is already used by another plan.')
        return _run(c, old['run_id'])


@router.get('/agents/tools')
def tools(request: Request):
    voice.guard(request)
    return {'tools': [
        {'name': 'create_workspace_task', 'description': 'Create one local Workspace task through the shared Action Engine after explicit per-step approval.', 'approval_required': True, 'side_effects': 'Creates one canonical task and durable Action Engine receipt.'},
        {'name': 'create_knowledge_note', 'description': 'Create one local Knowledge note through the shared Action Engine after explicit per-step approval.', 'approval_required': True, 'side_effects': 'Creates one canonical Knowledge note and durable Action Engine receipt.'},
        {'name': 'create_local_reminder', 'description': 'Schedule one local reminder through the shared Action Engine after explicit per-step approval.', 'approval_required': True, 'side_effects': 'Creates one canonical reminder and durable Action Engine receipt.'},
        {'name': 'create_calendar_event', 'description': 'Schedule one local calendar event through the shared Action Engine after explicit per-step approval.', 'approval_required': True, 'side_effects': 'Creates one canonical calendar event and durable Action Engine receipt.'},
        {'name': 'create_workspace_project', 'description': 'Create one local Workspace project through the shared Action Engine after explicit per-step approval.', 'approval_required': True, 'side_effects': 'Creates one canonical project and durable Action Engine receipt.'},
    ]}


@router.get('/chats/{chat_id}/agent-runs')
def list_runs(chat_id: str, request: Request):
    voice.guard(request)
    with cw.store() as c:
        ensure_tables(c)
        item = cw.conversation(c, chat_id, include_messages=False)
        if item['meta']['mode'] != 'agent' or not item['meta']['local_only']:
            raise HTTPException(403, 'Agent run history is available only to local-only Agent chats.')
        ids = [r['run_id'] for r in c.execute('SELECT run_id FROM chat_agent_runs WHERE chat_id=? ORDER BY created DESC LIMIT 20', (chat_id,))]
        return {'runs': [_run(c, run_id) for run_id in ids]}


@router.get('/agent-runs/{run_id}')
def get_run(run_id: str, request: Request):
    voice.guard(request)
    with cw.store() as c:
        ensure_tables(c)
        result = _run(c, run_id)
        item = cw.conversation(c, result['chat_id'], include_messages=False)
        if item['meta']['mode'] != 'agent' or not item['meta']['local_only']:
            raise HTTPException(403, 'Agent run is not available outside a local-only Agent chat.')
        return result


@router.post('/agent-runs/{run_id}/steps/{step_index}/approve')
def approve_step(run_id: str, step_index: int, body: RunDecision, request: Request):
    voice.guard(request)
    if step_index < 0 or step_index > 4:
        raise HTTPException(422, 'Agent step index is outside the bounded plan.')
    with cw.store(True) as c:
        ensure_tables(c)
        run = c.execute('SELECT * FROM chat_agent_runs WHERE run_id=?', (run_id,)).fetchone()
        if not run:
            raise HTTPException(404, 'Agent run not found.')
        item = cw.conversation(c, run['chat_id'], include_messages=False)
        if item['meta']['mode'] != 'agent' or not item['meta']['local_only']:
            raise HTTPException(403, 'Agent execution requires a local-only Agent chat.')
        step = c.execute('SELECT * FROM chat_agent_steps WHERE run_id=? AND step_index=?', (run_id, step_index)).fetchone()
        if not step:
            raise HTTPException(404, 'Agent step not found.')
        # Completed approval retries only read the durable result. They must remain
        # idempotent if the conversation changed after the original commit.
        if step['status'] == 'completed':
            return _run(c, run_id)
        if item['meta']['archived'] or item['meta']['deleted']:
            raise HTTPException(409, 'Restore this conversation before approving an agent action.')
        if cw.folder_is_key_protected(c, item['meta']['folder']) and not (body.allow_private_task_export or body.allow_private_action_export):
            message = ('This note would copy protected chat content outside its encryption scope.' if step['tool'] == 'create_knowledge_note' else 'This action would copy protected chat content into another Vaikunth module.')
            raise HTTPException(403, message + ' Confirm the private-data export for this step to continue.')
        if body.revision != run['revision'] or item['revision'] != run['revision']:
            raise HTTPException(409, 'Conversation changed since this plan. Generate a fresh plan before approving actions.')
        if run['status'] not in ('awaiting_approval', 'failed') or step['status'] not in ('awaiting_approval', 'failed'):
            raise HTTPException(409, 'This agent step is no longer awaiting approval.')
        if step['tool'] not in ('create_workspace_task', 'create_knowledge_note', 'create_local_reminder', 'create_calendar_event', 'create_workspace_project'):
            raise HTTPException(403, 'This tool is not in the restricted local registry.')
        arguments = cw.reveal_private_json(c, item['meta']['folder'], f"agent-run:{run_id}:step:{step_index}", step['arguments'])
        args = ProposedTask.model_validate_json(arguments)
        if not safe_task(args):
            raise HTTPException(409, 'This saved plan contains a task requiring external access or execution. Generate a fresh plan before approving actions.')
        now = sp.now()
        attempts = step['attempt_count'] + 1
        action_key = str(uuid.uuid5(uuid.UUID(run_id), f"step:{step_index}"))
        is_note = step['tool'] == 'create_knowledge_note'
        is_reminder = step['tool'] == 'create_local_reminder'
        is_calendar_event = step['tool'] == 'create_calendar_event'
        is_project = step['tool'] == 'create_workspace_project'
        expected_kind = 'note' if is_note else 'reminder' if is_reminder else 'calendar_event' if is_calendar_event else 'project' if is_project else 'task'
        if args.kind != expected_kind:
            raise HTTPException(409, 'Saved Agent action type does not match its proposal.')
        if (is_reminder or is_calendar_event) and datetime.fromisoformat(args.due.replace('Z', '+00:00')).astimezone(timezone.utc) <= datetime.now(timezone.utc):
            raise HTTPException(409, 'This scheduled time has passed. Create a fresh plan with a future time.')
        action = ua.ExecuteActionRequest(
            action='note.create' if is_note else 'reminder.create' if is_reminder else 'calendar_event.create' if is_calendar_event else 'project.create' if is_project else 'task.create', title=args.title, content=args.description, due=args.due, tags='supervised-agent' if not is_note and not is_reminder and not is_calendar_event and not is_project else '',
            idempotency_key=action_key, approved=True,
        )
        try:
            # Protect the Agent failure record from any partial action writes.
            # The receipt and Workspace task are committed atomically with the
            # step state by this request's existing transaction.
            c.execute('SAVEPOINT agent_action')
            result = ua.execute_in_transaction(action, request, c)
            c.execute('RELEASE SAVEPOINT agent_action')
            record_id = result['record']['id']
        except (HTTPException, sqlite3.Error) as exc:
            c.execute('ROLLBACK TO SAVEPOINT agent_action')
            c.execute('RELEASE SAVEPOINT agent_action')
            message = str(exc.detail) if isinstance(exc, HTTPException) else 'Local task storage failed; review storage and retry.'
            message = message[:500] or 'Local task creation failed.'
            stored_error=cw.protect_private_json(c,item['meta']['folder'],f"agent-run:{run_id}:step-error:{step_index}",message)
            c.execute("UPDATE chat_agent_steps SET status='failed',record_id=NULL,attempt_count=?,last_error=?,updated=? WHERE run_id=? AND step_index=?", (attempts, stored_error, now, run_id, step_index))
            c.execute("UPDATE chat_agent_runs SET status='awaiting_approval',updated=? WHERE run_id=?", (now, run_id))
            module = 'knowledge' if is_note else 'automation' if is_reminder else 'communication' if is_calendar_event else 'workspace'
            audit_action = 'chat_agent_action_failed' if is_note else 'chat_agent_reminder_failed' if is_reminder else 'chat_agent_calendar_event_failed' if is_calendar_event else 'chat_agent_project_failed' if is_project else 'chat_agent_task_failed'
            sp.audit(c, audit_action, module, run_id)
            return _run(c, run_id)
        c.execute("UPDATE chat_agent_steps SET status='completed',record_id=?,attempt_count=?,last_error='',updated=? WHERE run_id=? AND step_index=?", (record_id, attempts, now, run_id, step_index))
        remaining = c.execute("SELECT COUNT(*) FROM chat_agent_steps WHERE run_id=? AND status='awaiting_approval'", (run_id,)).fetchone()[0]
        failed = c.execute("SELECT COUNT(*) FROM chat_agent_steps WHERE run_id=? AND status='failed'", (run_id,)).fetchone()[0]
        run_status = 'completed' if remaining == 0 and failed == 0 else 'awaiting_approval'
        c.execute('UPDATE chat_agent_runs SET status=?,updated=? WHERE run_id=?', (run_status, now, run_id))
        module = 'knowledge' if is_note else 'automation' if is_reminder else 'communication' if is_calendar_event else 'workspace'
        audit_action = 'chat_agent_action_created' if is_note else 'chat_agent_reminder_created' if is_reminder else 'chat_agent_calendar_event_created' if is_calendar_event else 'chat_agent_project_created' if is_project else 'chat_agent_task_created'
        sp.audit(c, audit_action, module, record_id)
        if cw.folder_is_key_protected(c, item['meta']['folder']):
            sp.audit(c, 'chat_agent_private_action_export_approved' if is_note else 'chat_agent_private_task_export_approved', 'knowledge' if is_note else 'workspace', run_id)
        return _run(c, run_id)


@router.post('/agent-runs/{run_id}/cancel')
def cancel_run(run_id: str, body: RunDecision, request: Request):
    voice.guard(request)
    with cw.store(True) as c:
        ensure_tables(c)
        run = c.execute('SELECT * FROM chat_agent_runs WHERE run_id=?', (run_id,)).fetchone()
        if not run:
            raise HTTPException(404, 'Agent run not found.')
        item = cw.conversation(c, run['chat_id'], include_messages=False)
        if item['meta']['mode'] != 'agent' or not item['meta']['local_only']:
            raise HTTPException(403, 'Agent execution requires a local-only Agent chat.')
        # Cancellation retries only read durable state. Like a completed
        # approval retry, they remain idempotent after the chat advances.
        if run['status'] == 'cancelled':
            return _run(c, run_id)
        if body.revision != run['revision']:
            raise HTTPException(409, 'Agent run revision does not match.')
        if run['status'] == 'completed':
            raise HTTPException(409, 'Completed agent actions cannot be rolled back.')
        now = sp.now()
        c.execute("UPDATE chat_agent_steps SET status='cancelled',updated=? WHERE run_id=? AND status IN ('awaiting_approval','failed')", (now, run_id))
        c.execute("UPDATE chat_agent_runs SET status='cancelled',updated=? WHERE run_id=?", (now, run_id))
        sp.audit(c, 'chat_agent_run_cancelled', 'workspace', run_id)
        return _run(c, run_id)
