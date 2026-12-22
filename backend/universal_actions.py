"""Bounded, local Universal Action Engine for canonical Vaikunth records."""
import hashlib
import json
import re
import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend import setup_platform as sp, voice

router = APIRouter(prefix='/api/actions', tags=['local actions'])
BUILTIN_APPLICATIONS={
    'notepad':('Notepad','Open Windows Notepad. Depending on its settings, it may restore existing tabs or files. Vaikunth passes no file path or file contents.'),
    'calculator':('Calculator','Open Windows Calculator. Vaikunth passes no file path, expression, or other input.'),
}

def application_for_preview(title:str,content:str)->str|None:
    return next((app_id for app_id,(name,preview) in BUILTIN_APPLICATIONS.items() if (title,content)==(name,preview)),None)

class ActionPreviewRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    instruction:str=Field(min_length=3,max_length=1000)
    timezone:str=Field(default='UTC',min_length=1,max_length=64)

    @field_validator('timezone')
    @classmethod
    def valid_timezone(cls,value):
        try:ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:raise ValueError('Use a valid IANA timezone.') from exc
        return value

class ActionPreview(BaseModel):
    action:Literal['task.create','task.complete','task.reschedule','task.rename','list.create','list.rename','note.create','note.append','document.create','preference.remember','reminder.create','reminder.cancel','reminder.reschedule','alarm.create','project.create','project.rename','milestone.create','timer.create','calendar_event.create','application.open']
    title:str=Field(min_length=1,max_length=160)
    content:str=Field(min_length=1,max_length=50000)
    tags:str=Field('',max_length=200)
    due:str=''
    repeat_days:int=Field(default=0,ge=0,le=365)
    parent_id:str=Field('',max_length=36)
    parent_title:str=Field('',max_length=170)
    project_id:str=Field('',max_length=36)
    project_title:str=Field('',max_length=160)
    target_id:str=Field('',max_length=36)
    target_title:str=Field('',max_length=160)
    expected_updated:str=Field('',max_length=40)
    depends_on_index:int|None=Field(default=None,ge=0,le=4)
    confirmation_required:Literal[True]=True

class ExecuteActionRequest(ActionPreview):
    idempotency_key:str=Field(min_length=36,max_length=36)
    approved:bool=False

    @field_validator('idempotency_key')
    @classmethod
    def uuid_key(cls,value):
        try:return str(uuid.UUID(value))
        except ValueError as exc:raise ValueError('Action idempotency key must be a UUID.') from exc

class CompoundPreviewRequest(ActionPreviewRequest):
    pass

class CompoundExecuteRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    actions:list[ActionPreview]=Field(min_length=2,max_length=5)
    idempotency_key:str=Field(min_length=36,max_length=36)
    approved:bool=False

    @field_validator('idempotency_key')
    @classmethod
    def compound_uuid_key(cls,value):
        try:return str(uuid.UUID(value))
        except ValueError as exc:raise ValueError('Action idempotency key must be a UUID.') from exc

REGISTRY={
    'task.create':{'module':'workspace','kind':'task','due_required':False},
    'task.complete':{'module':'workspace','kind':'task','due_required':False,'update':True},
    'task.reschedule':{'module':'workspace','kind':'task','due_required':True,'update':True},
    'task.rename':{'module':'workspace','kind':'task','due_required':False,'update':True},
    'list.create':{'module':'workspace','kind':'list','due_required':False},
    'list.rename':{'module':'workspace','kind':'list','due_required':False,'update':True},
    'note.create':{'module':'knowledge','kind':'note','due_required':False},
    'note.append':{'module':'knowledge','kind':'note','due_required':False,'update':True},
    'document.create':{'module':'knowledge','kind':'document','due_required':False},
    'preference.remember':{'module':'memory','kind':'preference','due_required':False},
    'reminder.create':{'module':'automation','kind':'reminder','due_required':True},
    'reminder.cancel':{'module':'automation','kind':'reminder','due_required':False,'update':True},
    'reminder.reschedule':{'module':'automation','kind':'reminder','due_required':True,'update':True},
    'alarm.create':{'module':'automation','kind':'alarm','due_required':True},
    'project.create':{'module':'workspace','kind':'project','due_required':False},
    'project.rename':{'module':'workspace','kind':'project','due_required':False,'update':True},
    'milestone.create':{'module':'workspace','kind':'milestone','due_required':False},
    'timer.create':{'module':'automation','kind':'timer','due_required':True},
    'calendar_event.create':{'module':'communication','kind':'calendar_event','due_required':True},
    'application.open':{'module':'system','kind':'application','due_required':False},
}

def local_tomorrow_due(hour:int,minute:int,meridiem:str,timezone_name:str,kind:str)->str:
    if minute>59 or (meridiem and not 1<=hour<=12) or (not meridiem and hour>23):raise HTTPException(422,'Use a valid local time such as 9 AM or 21:00.')
    if meridiem:hour=(hour%12)+(12 if meridiem.lower()=='pm' else 0)
    zone=ZoneInfo(timezone_name);local_now=datetime.now(zone)
    naive_due=(local_now+timedelta(days=1)).replace(hour=hour,minute=minute,second=0,microsecond=0,tzinfo=None)
    candidates=[]
    for fold in (0,1):
        candidate=naive_due.replace(tzinfo=zone,fold=fold);utc_candidate=candidate.astimezone(timezone.utc)
        if utc_candidate.astimezone(zone).replace(tzinfo=None)==naive_due and all(existing.utcoffset()!=candidate.utcoffset() for existing in candidates):candidates.append(candidate)
    if not candidates:raise HTTPException(422,f'That local {kind} time does not exist because of a daylight-saving transition.')
    if len(candidates)>1:raise HTTPException(422,f'That local {kind} time occurs twice because of a daylight-saving transition; use an explicit ISO timestamp with timezone offset.')
    return candidates[0].astimezone(timezone.utc).isoformat()

def interpret_instruction(instruction:str,timezone_name:str='UTC')->ActionPreview:
    """Interpret common local productivity phrasing into a validated action preview.

    The grammar is deterministic: it never calls a model, accesses conversation
    context, or executes an action. Every recognized command still requires the
    caller to review and explicitly approve its typed preview.
    """
    text=instruction.strip()
    # Accept ordinary polite request framing without weakening the action
    # grammar or accepting trailing instructions as executable payload.
    text=re.sub(r'^(?:(?:please|can you|could you|would you|i need you to|i would like you to|i\'d like you to)\s+)+','',text,flags=re.I).strip()
    # A literal content payload belongs to the record and its punctuation must
    # be preserved in the preview and eventual write.
    if not re.search(r'\bwith\s+content\s*:',text,re.I|re.S):text=re.sub(r'[.!?]+\s*$','',text).strip()
    natural_task=re.fullmatch(r'(?:create|add|make)\s+(?:a\s+)?task\s+(?:called|named)\s+(.{3,160}?)\s+due\s+tomorrow\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?',text,re.I)
    if natural_task:
        title=natural_task.group(1).strip();due=local_tomorrow_due(int(natural_task.group(2)),int(natural_task.group(3) or 0),natural_task.group(4) or '',timezone_name,'task')
        return ActionPreview(action='task.create',title=title,content=title,due=due)
    natural_task=re.fullmatch(r'(?:create|add|make)\s+(?:a\s+)?task\s+(?:called|named)\s+(.{3,160}?)\s+due\s+in\s+(\d{1,4})\s+days?',text,re.I)
    if natural_task:
        amount=int(natural_task.group(2))
        if amount<1 or amount>365:raise HTTPException(422,'Task due interval must be between 1 and 365 days.')
        title=natural_task.group(1).strip();due=(datetime.now(timezone.utc)+timedelta(days=amount)).isoformat()
        return ActionPreview(action='task.create',title=title,content=title,due=due)
    # Natural title phrasing is normalized to the existing typed commands.
    aliases=(
        (r'(?:create|add|make)\s+(?:a\s+)?(?:to\-?do\s+)?list\s+(?:called|named)\s+(.{3,160})',r'create list: \1'),
        (r'(?:create|start|make)\s+(?:a\s+)?project\s+(?:called|named)\s+(.{3,160})',r'create project: \1'),
        (r'(?:create|add|make)\s+(?:a\s+)?task\s+(?:called|named)\s+(.{3,160})',r'create task: \1'),
        (r'(?:create|add|make)\s+(?:a\s+)?(?:to\-?do\s+)?list\s*[:\-]\s*(.{3,160})',r'create list: \1'),
        (r'(?:take|write|jot\s+down|make)\s+(?:a\s+)?note\s+(?:about|that|saying)\s+(.{3,50000})',r'create note: \1'),
    )
    for pattern,replacement in aliases:
        match=re.fullmatch(pattern,text,re.I|re.S)
        if match:
            text=re.sub(pattern,replacement,text,flags=re.I|re.S)
            break
    natural_task=re.fullmatch(r'(?:i\s+need\s+to|i\s+should)\s+(.{3,160})',text,re.I)
    if natural_task:
        return ActionPreview(action='task.create',title=natural_task.group(1).strip(),content=natural_task.group(1).strip())
    match=re.fullmatch(r'(?:rename|retitle|update\s+title\s+of)\s+(?:the\s+)?task\s*[:\-]\s*(.{1,160})\s+(?:to|as)\s*[:\-]?\s*(.{1,160})',text,re.I)
    if match:
        old_title=match.group(1).strip();new_title=match.group(2).strip()
        if not old_title or not new_title:raise HTTPException(422,'Provide both the exact current task title and the new title.')
        return ActionPreview(action='task.rename',title=old_title,content=new_title,target_title=old_title)
    match=re.fullmatch(r'(?:rename|retitle|update\s+title\s+of)\s+(?:the\s+)?(?:to\-?do\s+)?list\s*[:\-]\s*(.{1,160})\s+(?:to|as)\s*[:\-]?\s*(.{1,160})',text,re.I)
    if match:
        old_title=match.group(1).strip();new_title=match.group(2).strip()
        if not old_title or not new_title:raise HTTPException(422,'Provide both the exact current list title and the new title.')
        return ActionPreview(action='list.rename',title=old_title,content=new_title,target_title=old_title)
    match=re.fullmatch(r'(?:rename|retitle|update\s+title\s+of)\s+(?:the\s+)?project\s*[:\-]\s*(.{1,160})\s+(?:to|as)\s*[:\-]?\s*(.{1,160})',text,re.I)
    if match:
        old_title=match.group(1).strip();new_title=match.group(2).strip()
        if not old_title or not new_title:raise HTTPException(422,'Provide both the exact current project title and the new title.')
        return ActionPreview(action='project.rename',title=old_title,content=new_title,target_title=old_title)
    match=re.fullmatch(r'(?:append|add)\s+(?:to\s+)?(?:the\s+)?note\s*[:\-]\s*(.{1,160}?)\s+with\s+content\s*:\s*(.{1,900})',text,re.I|re.S)
    if match:
        title=match.group(1).strip();content=match.group(2).strip()
        if not title or not content:raise HTTPException(422,'Provide the exact note title and non-empty content to append.')
        return ActionPreview(action='note.append',title=title,content=content,target_title=title)
    app_match=re.fullmatch(r'(?:open|launch)\s+(?:the\s+)?(notepad|calculator)',text,re.I)
    if app_match:
        app_id=app_match.group(1).lower();title,content=BUILTIN_APPLICATIONS[app_id]
        return ActionPreview(action='application.open',title=title,content=content)
    match=re.fullmatch(r'(?:reschedule|move|postpone)\s+(?:the\s+)?task\s*[:\-]\s*(.{1,160}?)\s+(?:to|due\s+at)\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2}))',text,re.I)
    if match:
        title=match.group(1).strip()
        try:local_due=datetime.fromisoformat(match.group(2).replace('Z','+00:00'))
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if local_due.tzinfo is None or local_due.utcoffset() is None:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.')
        due=local_due.astimezone(timezone.utc).isoformat()
        if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Task due time must be in the future.')
        return ActionPreview(action='task.reschedule',title=title,content='Change the due time for this task.',due=due,target_title=title)
    match=re.fullmatch(r'(?:complete|finish|mark\s+(?:as\s+)?done)\s+(?:the\s+)?task\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:
        title=match.group(1).strip()
        return ActionPreview(action='task.complete',title=title,content='Mark this task complete.',target_title=title)
    match=re.fullmatch(r'(?:cancel|stop)\s+(?:the\s+)?reminder\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:
        title=match.group(1).strip()
        return ActionPreview(action='reminder.cancel',title=title,content='Archive this scheduled reminder so it will no longer be delivered.',target_title=title)
    match=re.fullmatch(r'(?:reschedule|move|postpone)\s+(?:the\s+)?reminder\s*[:\-]\s*(.{1,160}?)\s+(?:to|due\s+at)\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2}))',text,re.I)
    if match:
        title=match.group(1).strip()
        try:local_due=datetime.fromisoformat(match.group(2).replace('Z','+00:00'))
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if local_due.tzinfo is None or local_due.utcoffset() is None:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.')
        due=local_due.astimezone(timezone.utc).isoformat()
        if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Reminder due time must be in the future.')
        return ActionPreview(action='reminder.reschedule',title=title,content='Change the scheduled time for this reminder.',due=due,target_title=title)
    match=re.fullmatch(r'(?:create|start)\s+(?:a\s+)?project\s*[:\-]\s*(.{3,160})',text,re.I)
    if match:
        title=match.group(1).strip()
        return ActionPreview(action='project.create',title=title,content=title)
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?(?:to\-?do\s+)?list\s*[:\-]\s*(.{3,160})',text,re.I)
    if match:
        title=match.group(1).strip()
        return ActionPreview(action='list.create',title=title,content=title)
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?milestone\s*[:\-]\s*(.{3,160}?)\s+for\s+project\s*[:\-]\s*(.{3,160}?)(?:\s+due\s+at\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2})))?',text,re.I)
    if match:
        title=match.group(1).strip();project_title=match.group(2).strip();due=''
        if match.group(3):
            try:local_due=datetime.fromisoformat(match.group(3).replace('Z','+00:00'))
            except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
            if local_due.tzinfo is None or local_due.utcoffset() is None:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.')
            due=local_due.astimezone(timezone.utc).isoformat()
            if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Milestone due time must be in the future.')
        return ActionPreview(action='milestone.create',title=title,content=title,due=due,project_title=project_title)
    match=re.fullmatch(r'(?:schedule|add)\s+(?:a\s+)?(?:calendar\s+)?event\s*[:\-]\s*(.{3,160}?)\s+at\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2}))',text,re.I)
    if match:
        title=match.group(1).strip()
        try:due=datetime.fromisoformat(match.group(2).replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Calendar event time must be in the future.')
        return ActionPreview(action='calendar_event.create',title=title,content=title,due=due)
    match=re.fullmatch(r'(?:schedule|add)\s+(?:a\s+)?(?:calendar\s+)?event\s*[:\-]\s*(.{3,160}?)\s+tomorrow\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?[.!]?',text,re.I)
    if match:
        title=match.group(1).strip();due=local_tomorrow_due(int(match.group(2)),int(match.group(3) or 0),match.group(4) or '',timezone_name,'event')
        if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Calendar event time must be in the future.')
        return ActionPreview(action='calendar_event.create',title=title,content=title,due=due)
    match=re.fullmatch(r'create\s+(?:a\s+)?document\s*[:\-]\s*(.{3,160}?)\s+with\s+content\s*:\s*(.{1,50000})',text,re.I|re.S)
    if match:
        title=match.group(1).strip();content=match.group(2).strip()
        if not content:raise HTTPException(422,'Document content cannot be blank.')
        return ActionPreview(action='document.create',title=title,content=content)
    match=re.fullmatch(r'(?:remember|save)\s+(?:my\s+)?preference\s*[:\-]\s*(.{3,500})',text,re.I|re.S)
    if match:
        content=match.group(1).strip()
        return ActionPreview(action='preference.remember',title=content.splitlines()[0][:160],content=content)
    match=re.fullmatch(r'(?:set|start)\s+(?:a\s+)?timer\s+for\s+(\d{1,4})\s+(minutes?|hours?)(?:\s+to\s+(.{3,160}))?',text,re.I)
    if match:
        amount=int(match.group(1));unit=match.group(2).lower();label=(match.group(3) or '').strip()
        maximum=1440 if unit.startswith('minute') else 24
        if amount<1 or amount>maximum:raise HTTPException(422,'Timer duration must be between 1 and 1,440 minutes or 1 and 24 hours.')
        delta=timedelta(minutes=amount) if unit.startswith('minute') else timedelta(hours=amount)
        title=label[:160] if label else f'Timer {amount} {unit}'
        return ActionPreview(action='timer.create',title=title,content=f'Countdown timer for {amount} {unit}'+(f': {label}' if label else ''),due=(datetime.now(timezone.utc)+delta).isoformat())
    match=re.fullmatch(r'(?:set|create)\s+(?:an?\s+)?alarm\s+(?:for|at)\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2}))(?:\s+(?:called|for)\s+(.{3,160}))?',text,re.I)
    if match:
        try:local_due=datetime.fromisoformat(match.group(1).replace('Z','+00:00'))
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if local_due.tzinfo is None or local_due.utcoffset() is None:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.')
        due=local_due.astimezone(timezone.utc).isoformat()
        if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Alarm time must be in the future.')
        title=(match.group(2) or 'Alarm').strip()
        return ActionPreview(action='alarm.create',title=title,content='Local alarm',due=due)
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?subtask\s*[:\-]\s*(.{3,160}?)\s+(?:under|to)\s+task\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip(),parent_title='task:'+match.group(2).strip())
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?task\s*[:\-]\s*(.{3,160}?)\s+in\s+(?:to-?do\s+)?list\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip(),parent_title='list:'+match.group(2).strip())
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?task\s*[:\-]\s*(.{3,160}?)\s+in\s+project\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip(),project_title=match.group(2).strip())
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?task\s*[:\-]\s*(.{3,160}?)\s+due\s+at\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2})?)',text,re.I)
    if match:
        title=match.group(1).strip()
        try:local_due=datetime.fromisoformat(match.group(2).replace('Z','+00:00'))
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if local_due.tzinfo is None or local_due.utcoffset() is None:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.')
        due=local_due.astimezone(timezone.utc).isoformat()
        if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Task due time must be in the future.')
        return ActionPreview(action='task.create',title=title,content=title,due=due)
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?task\s*[:\-]\s*(.{3,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip())
    match=re.fullmatch(r'(?:create|save)\s+(?:a\s+)?note\s*[:\-]\s*(.{3,50000})',text,re.I|re.S)
    if match:
        content=match.group(1).strip()
        return ActionPreview(action='note.create',title=content.splitlines()[0][:160],content=content)
    match=re.fullmatch(r'remind\s+me\s+to\s+(.{3,500})\s+in\s+(\d{1,4})\s+(minutes?|hours?|days?)',text,re.I)
    if match:
        amount=int(match.group(2));unit=match.group(3).lower()
        maximum=60 if unit.startswith('minute') else 720 if unit.startswith('hour') else 365
        if amount<1 or amount>maximum:raise HTTPException(422,'Reminder interval must be within 1–60 minutes, 1–720 hours, or 1–365 days.')
        delta=timedelta(minutes=amount) if unit.startswith('minute') else timedelta(hours=amount) if unit.startswith('hour') else timedelta(days=amount)
        due=(datetime.now(timezone.utc)+delta).isoformat()
        title=match.group(1).strip()
        return ActionPreview(action='reminder.create',title=title,content=title,due=due)
    match=re.fullmatch(r'remind\s+me\s+to\s+(.{3,500}?)\s+tomorrow\s+at\s+(\d{1,2})(?::(\d{2}))?\s*((?:a|p)\.?m\.?)?[.!]?',text,re.I)
    if match:
        title=match.group(1).strip();meridiem=re.sub(r'\.', '', match.group(4) or '')
        due=local_tomorrow_due(int(match.group(2)),int(match.group(3) or 0),meridiem,timezone_name,'reminder')
        return ActionPreview(action='reminder.create',title=title,content=title,due=due)
    match=re.fullmatch(r'remind\s+me\s+to\s+(.{3,500})\s+every\s+(\d{1,3})\s+days?\s+starting\s+at\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2}))',text,re.I)
    if match:
        amount=int(match.group(2));title=match.group(1).strip()
        if amount<1 or amount>365:raise HTTPException(422,'A recurring reminder interval must be between 1 and 365 days.')
        try:local_due=datetime.fromisoformat(match.group(3).replace('Z','+00:00'))
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if local_due.tzinfo is None or local_due.utcoffset() is None:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.')
        due=local_due.astimezone(timezone.utc).isoformat()
        if datetime.fromisoformat(due)<=datetime.now(timezone.utc):raise HTTPException(422,'Reminder time must be in the future.')
        return ActionPreview(action='reminder.create',title=title,content=title,due=due,repeat_days=amount)
    match=re.fullmatch(r'remind\s+me\s+to\s+(.{3,500})\s+at\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2}))',text,re.I)
    if match:
        title=match.group(1).strip()
        try:due=datetime.fromisoformat(match.group(2).replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if datetime.fromisoformat(due)<datetime.now(timezone.utc):raise HTTPException(422,'Reminder time must be in the future.')
        return ActionPreview(action='reminder.create',title=title,content=title,due=due)
    raise HTTPException(422,'Unsupported instruction. Use open Notepad or open Calculator, create task: ..., create list: ..., create project: ..., create milestone: ... for project: ... due at 2026-12-20T09:00+05:30, create note: ..., create document: title with content: text, remember preference: ..., schedule event: ..., set alarm for 2026-12-20T09:00+05:30 called Wake up, remind me to ... in 10 minutes, remind me to ... every 7 days starting at 2026-12-20T09:00+05:30, or set timer for 5 minutes to ... .')

def split_compound_instruction(instruction:str)->list[str]:
    """Split only explicit sequencing words; each part is parsed independently."""
    parts=re.split(r'\s+(?:and\s+then|then)\s+',instruction.strip(),flags=re.I)
    if len(parts)<2:raise HTTPException(422,'Use “then” between two or more supported actions.')
    if len(parts)>5:raise HTTPException(422,'A compound request can contain at most five actions.')
    if any(not part.strip() for part in parts):raise HTTPException(422,'Each part of a compound request must contain one complete action.')
    return [part.strip() for part in parts]


def compound_dependency_matches(prior:dict,dependent:dict)->bool:
    """Allow only typed parent/child links whose exact titles were previewed."""
    if prior['action']=='project.create' and dependent['action'] in ('task.create','milestone.create'):
        return (not dependent.get('project_id') and dependent.get('project_title','').casefold()==prior['title'].casefold()
                and not dependent.get('parent_id') and not dependent.get('parent_title'))
    if prior['action']=='list.create' and dependent['action']=='task.create':
        return (not dependent.get('parent_id') and dependent.get('parent_title','').casefold()==f"list:{prior['title']}".casefold()
                and not dependent.get('project_id') and not dependent.get('project_title'))
    if prior['action']=='task.create' and dependent['action']=='task.create':
        return (not dependent.get('parent_id') and dependent.get('parent_title','').casefold()==f"task:{prior['title']}".casefold()
                and not dependent.get('project_id') and not dependent.get('project_title'))
    return False

@router.post('/preview')
def preview(request:ActionPreviewRequest,http_request:Request):
    voice.guard(http_request)
    plan=interpret_instruction(request.instruction,request.timezone)
    if plan.action in ('task.complete','task.reschedule','task.rename','list.rename','project.rename','note.append','reminder.cancel','reminder.reschedule'):
        with sp.db() as c:
            candidates=[]
            module='knowledge' if plan.action=='note.append' else 'automation' if plan.action in ('reminder.cancel','reminder.reschedule') else 'workspace'
            for row in c.execute('SELECT id,payload,updated FROM records WHERE module=?',(module,)):
                record=sp.Record.model_validate_json(row['payload'])
                kind='project' if plan.action=='project.rename' else 'list' if plan.action=='list.rename' else 'note' if plan.action=='note.append' else 'reminder' if plan.action in ('reminder.cancel','reminder.reschedule') else 'task'
                statuses=('active',) if kind in ('project','list','note','reminder') else ('active','review')
                if record.kind==kind and record.status in statuses and record.title.casefold()==plan.target_title.casefold():candidates.append((row['id'],record,row['updated']))
            noun='project' if plan.action=='project.rename' else 'list' if plan.action=='list.rename' else 'note' if plan.action=='note.append' else 'reminder' if plan.action in ('reminder.cancel','reminder.reschedule') else 'task'
            if not candidates:raise HTTPException(422,f'No active {noun} has that exact title. Review the saved record and try again.')
            if len(candidates)>1:raise HTTPException(409,f'More than one active {noun} has that title. Rename one so the Action target is unambiguous.')
            ident,record,updated=candidates[0]
            plan.title=record.title;plan.target_id=ident;plan.target_title=record.title;plan.expected_updated=updated
    if plan.parent_title:
        kind,title=plan.parent_title.split(':',1)
        candidates=[]
        with sp.db() as c:
            for row in c.execute("SELECT id,payload FROM records WHERE module='workspace'"):
                record=sp.Record.model_validate_json(row['payload'])
                if record.kind==kind and record.status=='active' and record.title.casefold()==title.casefold():
                    if kind=='task' and record.parent_id:continue
                    candidates.append((row['id'],record))
            if not candidates:raise HTTPException(422,'No active '+kind+' has that exact title. Review the Workspace title and try again.')
            if len(candidates)>1:raise HTTPException(409,'More than one active '+kind+' has that title. Rename one so the action target is unambiguous.')
            plan.parent_id=candidates[0][0];plan.parent_title=candidates[0][1].title
            parent_record=sp.Record(module='workspace',kind='task',title=plan.title,content=plan.content,parent_id=plan.parent_id)
            sp.validate_task_parent(c,parent_record)
    if plan.project_title:
        with sp.db() as c:
            candidates=[]
            for row in c.execute("SELECT id,payload FROM records WHERE module='workspace'"):
                record=sp.Record.model_validate_json(row['payload'])
                if record.kind=='project' and record.status=='active' and record.title.casefold()==plan.project_title.casefold():candidates.append((row['id'],record))
            if not candidates:raise HTTPException(422,'No active project has that exact title. Review the Workspace title and try again.')
            if len(candidates)>1:raise HTTPException(409,'More than one active project has that title. Rename one so the Action target is unambiguous.')
            plan.project_id=candidates[0][0];plan.project_title=candidates[0][1].title
            project_record=sp.Record(module='workspace',kind='milestone' if plan.action=='milestone.create' else 'task',title=plan.title,content=plan.content,due=plan.due,project_id=plan.project_id)
            sp.validate_task_parent(c,project_record)
    return plan.model_dump()

@router.post('/compound/preview')
def compound_preview(request:CompoundPreviewRequest,http_request:Request):
    voice.guard(http_request)
    actions=[]
    update_targets=set()
    for index,instruction in enumerate(split_compound_instruction(request.instruction)):
        try:
            item=preview(ActionPreviewRequest(instruction=instruction,timezone=request.timezone),http_request)
        except HTTPException as exc:
            parsed=interpret_instruction(instruction,request.timezone)
            dependency=next((prior_index for prior_index,prior in enumerate(actions) if compound_dependency_matches(prior,parsed.model_dump())),None)
            if exc.status_code!=422 or dependency is None or not str(exc.detail).startswith('No active '):
                raise
            item=parsed.model_dump()
            item['depends_on_index']=dependency
        if item['action']=='application.open':
            raise HTTPException(422,'Opening an application must be approved as a separate action.')
        if item.get('depends_on_index') is not None:
            dependency=item['depends_on_index']
            if dependency>=index or not compound_dependency_matches(actions[dependency],item):
                raise HTTPException(422,'This compound plan contains an invalid or mismatched parent dependency.')
        target_id=item.get('target_id')
        if target_id and target_id in update_targets:
            raise HTTPException(422,'A compound plan cannot update the same existing record more than once; preview each change separately.')
        if target_id:update_targets.add(target_id)
        actions.append(item)
    return {'actions':actions,'confirmation_required':True,'execution_mode':'ordered-resumable'}

@router.post('/compound/execute')
def compound_execute(request:CompoundExecuteRequest,http_request:Request):
    voice.guard(http_request)
    if request.approved is not True:raise HTTPException(403,'Review the complete compound plan and approve it before execution.')
    update_targets=set()
    for index,action in enumerate(request.actions):
        if action.target_id and action.target_id in update_targets:
            raise HTTPException(422,'A compound plan cannot update the same existing record more than once; preview each change separately.')
        if action.target_id:update_targets.add(action.target_id)
        if action.depends_on_index is not None:
            dependency=action.depends_on_index
            if dependency>=index or not compound_dependency_matches(request.actions[dependency].model_dump(),action.model_dump()):
                raise HTTPException(422,'This compound plan contains an invalid or mismatched parent dependency.')
    root=uuid.UUID(request.idempotency_key)
    results=[]
    for index,action in enumerate(request.actions):
        action_key=str(uuid.uuid5(root,str(index)))
        try:
            action_data=action.model_dump()
            if action.depends_on_index is not None:
                dependency_result=results[action.depends_on_index]
                parent_id=dependency_result.get('record',{}).get('id')
                if not parent_id:
                    raise HTTPException(409,'The prerequisite action did not return a canonical record ID; this step was not executed.')
                if action_data['action'] in ('milestone.create',) or action_data.get('project_title'):
                    action_data['project_id']=parent_id
                    action_data['project_title']=dependency_result.get('record',{}).get('title',action_data['project_title'])
                else:
                    action_data['parent_id']=parent_id
                    action_data['parent_title']=dependency_result.get('record',{}).get('title',action_data.get('parent_title','').split(':',1)[-1])
            action_data['depends_on_index']=None
            result=execute(ExecuteActionRequest(**action_data,idempotency_key=action_key,approved=True),http_request)
        except HTTPException as exc:
            if not results:raise
            return {'status':'partial','completed':results,'failed_index':index,'error':exc.detail,'retryable':exc.status_code in (408,409,429,500,502,503,504)}
        results.append(result)
    return {'status':'completed','completed':results,'failed_index':None,'error':'','retryable':False}

@router.post('/execute',status_code=201)
def execute(request:ExecuteActionRequest,http_request:Request):
    return _execute_action(request, http_request, None)


def execute_in_transaction(request:ExecuteActionRequest,http_request:Request,connection):
    """Execute an approved action inside a caller-owned SQLite transaction."""
    return _execute_action(request, http_request, connection)


def _execute_action(request:ExecuteActionRequest,http_request:Request,connection):
    voice.guard(http_request)
    if request.approved is not True:raise HTTPException(403,'Review the action and approve it before execution.')
    if request.depends_on_index is not None:raise HTTPException(422,'Plan dependencies must execute through the approved compound action endpoint.')
    spec=REGISTRY.get(request.action)
    if not spec:raise HTTPException(422,'Action is not in the executable registry.')
    if spec['due_required'] and not request.due:raise HTTPException(422,'A scheduled reminder, timer, or calendar event needs a due time.')
    if request.action!='task.create' and request.tags:raise HTTPException(422,'Only task creation accepts tags.')
    if request.action!='reminder.create' and request.repeat_days:raise HTTPException(422,'Only reminders accept a repeat interval.')
    if request.action not in ('task.create','task.reschedule','milestone.create','reminder.create','reminder.reschedule','alarm.create','timer.create','calendar_event.create') and request.due:raise HTTPException(422,'This action does not accept a due time.')
    if request.action!='task.create' and request.parent_id:raise HTTPException(422,'Only Workspace tasks accept a parent list or task.')
    if request.action not in ('task.create','milestone.create') and (request.project_id or request.project_title):raise HTTPException(422,'Only Workspace tasks and milestones accept a project association.')
    if request.action=='milestone.create' and (not request.project_id or not request.project_title):raise HTTPException(422,'Preview and select an active project before creating a milestone.')
    if request.action in ('task.complete','task.reschedule','task.rename','list.rename','project.rename','note.append','reminder.cancel','reminder.reschedule'):
        noun='project' if request.action=='project.rename' else 'list' if request.action=='list.rename' else 'note' if request.action=='note.append' else 'reminder' if request.action in ('reminder.cancel','reminder.reschedule') else 'task'
        if not request.target_id or not request.target_title or not request.expected_updated:raise HTTPException(422,f'Preview the exact {noun} before approving its update.')
        if request.title!=request.target_title or request.parent_id or request.project_id or request.project_title or (request.action in ('task.complete','task.rename','list.rename','project.rename','note.append','reminder.cancel') and request.due) or (request.action in ('task.reschedule','reminder.reschedule') and not request.due) or (request.action in ('task.rename','list.rename','project.rename') and (request.repeat_days or not request.content.strip() or len(request.content.strip())>160 or request.content.strip()==request.target_title.strip())) or (request.action=='note.append' and (request.repeat_days or not request.content.strip() or len(request.content.strip())>900)) or (request.action=='reminder.cancel' and (request.repeat_days or request.content!='Archive this scheduled reminder so it will no longer be delivered.')) or (request.action=='reminder.reschedule' and (request.repeat_days or request.content!='Change the scheduled time for this reminder.')):raise HTTPException(422,f'{noun.title()} update accepts only the previewed record and its supported change.')
        record=None
    else:
        if request.target_id or request.target_title or request.expected_updated:raise HTTPException(422,'Only task completion accepts a task target.')
        if request.action=='application.open':
            app_id=application_for_preview(request.title,request.content)
            if app_id is None or (request.due,request.repeat_days,request.parent_id,request.parent_title,request.project_id,request.project_title,request.target_id,request.target_title,request.expected_updated)!=('',0,'','','','','','',''):
                raise HTTPException(422,'The fixed built-in application action does not accept custom names, paths, arguments, or extra data.')
            record=None
        else:
            record=sp.validate_record(sp.Record(module=spec['module'],kind=spec['kind'],title=request.title,content=request.content,due=request.due,repeat_days=request.repeat_days,parent_id=request.parent_id,project_id=request.project_id,tags=request.tags))
    payload_data={'action':request.action,'record':record.model_dump() if record else None,'target_id':request.target_id,'target_title':request.target_title,'expected_updated':request.expected_updated,'due':request.due if request.action in ('task.reschedule','reminder.reschedule') else '', 'new_title':request.content if request.action in ('task.rename','list.rename','project.rename') else '', 'appended_content':request.content if request.action=='note.append' else ''}
    # Preserve the original Notepad request digest so receipts created by
    # earlier builds remain safely replayable; Calculator needs a distinct
    # digest to prevent reusing a Notepad key for a different app.
    if request.action=='application.open' and request.title!='Notepad':payload_data['application']={'title':request.title,'content':request.content}
    payload_hash=hashlib.sha256(json.dumps(payload_data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    # Supervised Agent steps call this with their already-locked SQLite
    # connection so the canonical record, Action Engine receipt, and Agent
    # step completion commit or roll back together. HTTP calls keep their own
    # transaction and authentication path.
    with (sp.db() if connection is None else nullcontext(connection)) as c:
        if connection is None:
            c.execute('BEGIN IMMEDIATE')
        prior=c.execute('SELECT id,action,payload_hash,result_json,status FROM action_receipts WHERE idempotency_key=?',(request.idempotency_key,)).fetchone()
        if prior:
            if prior['payload_hash']!=payload_hash:raise HTTPException(409,'This action idempotency key was already used for different content.')
            result=json.loads(prior['result_json'])
            if prior['status']=='undone':return {'receipt_id':prior['id'],'action':prior['action'],'status':'undone','record_id':result['record_id'],'replayed':True}
            if prior['action']=='application.open':
                app_id=result['native_launch']['app_id'];app_title=BUILTIN_APPLICATIONS[app_id][0]
                return {'receipt_id':prior['id'],'action':prior['action'],'status':'completed','record':{'id':'','module':'system','kind':'application','title':app_title},'native_launch':result['native_launch'],'replayed':True}
            try:record_result=sp.get_record(c,result['record_id'])
            except HTTPException as exc:
                if exc.status_code==404:raise HTTPException(409,'This action already ran, but its record was later removed. Use a new action request.') from exc
                raise
            return {'receipt_id':prior['id'],'action':prior['action'],'status':'completed','record':record_result,'replayed':True}
        if request.action in ('task.reschedule','reminder.reschedule'):
            try:new_due=datetime.fromisoformat(request.due.replace('Z','+00:00'))
            except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
            if new_due.tzinfo is None or new_due.utcoffset() is None:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.')
            if new_due.astimezone(timezone.utc)<=datetime.now(timezone.utc):raise HTTPException(422,'Due time must be in the future.')
        if request.action in ('task.complete','task.reschedule','task.rename','list.rename','project.rename','note.append','reminder.cancel','reminder.reschedule'):
            target=sp.get_record(c,request.target_id)
            expected_module='knowledge' if request.action=='note.append' else 'automation' if request.action in ('reminder.cancel','reminder.reschedule') else 'workspace'
            expected_kind='project' if request.action=='project.rename' else 'note' if request.action=='note.append' else 'list' if request.action=='list.rename' else 'reminder' if request.action in ('reminder.cancel','reminder.reschedule') else 'task'
            valid_status=('active',) if expected_kind in ('project','list','note','reminder') else ('active','review')
            if target['module']!=expected_module or target['kind']!=expected_kind or target['status'] not in valid_status or target['title']!=request.target_title or target['updated']!=request.expected_updated:
                raise HTTPException(409,f'The selected {expected_kind} changed after preview. Preview it again.')
        elif request.action=='application.open':
            record_id=''
            app_id=application_for_preview(request.title,request.content)
            if app_id is None:raise HTTPException(422,'The approved application is not recognized.')
            receipt_data={'record_id':'','native_launch':{'app_id':app_id,'status':'pending'}}
            sp.audit(c,'action_application_open_approved','system',app_id)
        else:
            sp.validate_task_parent(c,record)
        if request.parent_id:
            if not request.parent_title:raise HTTPException(422,'Review the task parent in Action Desk before execution.')
            parent=sp.get_record(c,request.parent_id)
            if parent['title']!=request.parent_title:raise HTTPException(409,'The selected parent changed after preview. Preview the task again.')
        if request.project_id:
            project=sp.get_record(c,request.project_id)
            if project['module']!='workspace' or project['kind']!='project' or project['status']!='active' or project['title']!=request.project_title:
                raise HTTPException(409,'The selected project changed after preview. Preview the task again.')
        receipt_id=str(uuid.uuid4());at=sp.now()
        if request.action=='reminder.cancel':
            before=sp.Record.model_validate_json(c.execute('SELECT payload FROM records WHERE id=?',(request.target_id,)).fetchone()['payload'])
            updated=sp.validate_record(before.model_copy(update={'status':'archived'}))
            c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(updated.model_dump_json(),at,request.target_id))
            sp.audit(c,'action_cancelled_reminder','automation',request.target_id)
            record_id=request.target_id;receipt_data={'record_id':record_id,'previous_status':before.status,'applied_hash':hashlib.sha256(updated.model_dump_json().encode()).hexdigest()}
        elif request.action=='task.complete':
            before=sp.Record.model_validate_json(c.execute('SELECT payload FROM records WHERE id=?',(request.target_id,)).fetchone()['payload'])
            updated=before.model_copy(update={'status':'done'})
            c.execute('UPDATE records SET payload=?, updated=? WHERE id=?',(updated.model_dump_json(),at,request.target_id))
            sp.audit(c,'action_completed_task','workspace',request.target_id)
            record_id=request.target_id;receipt_data={'record_id':record_id,'previous_status':before.status,'applied_hash':hashlib.sha256(updated.model_dump_json().encode()).hexdigest()}
        elif request.action in ('task.reschedule','reminder.reschedule'):
            before=sp.Record.model_validate_json(c.execute('SELECT payload FROM records WHERE id=?',(request.target_id,)).fetchone()['payload'])
            updated=before.model_copy(update={'due':request.due})
            updated=sp.validate_record(updated)
            c.execute('UPDATE records SET payload=?, updated=? WHERE id=?',(updated.model_dump_json(),at,request.target_id))
            module='automation' if request.action=='reminder.reschedule' else 'workspace';noun='reminder' if request.action=='reminder.reschedule' else 'task'
            sp.audit(c,f'action_rescheduled_{noun}',module,request.target_id)
            record_id=request.target_id;receipt_data={'record_id':record_id,'previous_due':before.due,'applied_due':updated.due,'applied_hash':hashlib.sha256(updated.model_dump_json().encode()).hexdigest()}
        elif request.action in ('task.rename','list.rename','project.rename'):
            before=sp.Record.model_validate_json(c.execute('SELECT payload FROM records WHERE id=?',(request.target_id,)).fetchone()['payload'])
            updated=sp.validate_record(before.model_copy(update={'title':request.content.strip()}))
            c.execute('UPDATE records SET payload=?, updated=? WHERE id=?',(updated.model_dump_json(),at,request.target_id))
            noun='project' if request.action=='project.rename' else 'list' if request.action=='list.rename' else 'task'
            sp.audit(c,f'action_renamed_{noun}','workspace',request.target_id)
            record_id=request.target_id;receipt_data={'record_id':record_id,'previous_title':before.title,'applied_title':updated.title,'applied_hash':hashlib.sha256(updated.model_dump_json().encode()).hexdigest()}
        elif request.action=='note.append':
            before=sp.Record.model_validate_json(c.execute('SELECT payload FROM records WHERE id=?',(request.target_id,)).fetchone()['payload'])
            separator='\n' if before.content and not before.content.endswith('\n') else ''
            content=before.content+separator+request.content.strip()
            if len(content)>50000:raise HTTPException(422,'The note has reached the 50,000-character limit.')
            updated=sp.validate_record(before.model_copy(update={'content':content}))
            c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(updated.model_dump_json(),at,request.target_id))
            sp.audit(c,'action_appended_note','knowledge',request.target_id)
            record_id=request.target_id;receipt_data={'record_id':record_id,'previous_length':len(before.content),'applied_hash':hashlib.sha256(updated.model_dump_json().encode()).hexdigest()}
        elif request.action=='application.open':
            record_id=''
        else:
            if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=sp.MAX_RECORDS:raise HTTPException(409,'Record limit reached.')
            record_id=str(uuid.uuid4())
            c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(record_id,record.module,record.model_dump_json(),at,at))
            sp.audit(c,'action_executed',record.module,record_id)
            receipt_data={'record_id':record_id}
        result={'receipt_id':receipt_id,'action':request.action,'status':'completed','record':({'id':'','module':'system','kind':'application','title':request.title} if request.action=='application.open' else sp.get_record(c,record_id)),'replayed':False}
        if request.action=='application.open':result['native_launch']=receipt_data['native_launch']
        c.execute('INSERT INTO action_receipts(id,idempotency_key,action,payload_hash,result_json,status,created,updated) VALUES (?,?,?,?,?,?,?,?)',(receipt_id,request.idempotency_key,request.action,payload_hash,json.dumps(receipt_data,separators=(',',':')),'completed',at,at))
        return result

class NativeLaunchCompletion(BaseModel):
    model_config=ConfigDict(extra='forbid')
    status:Literal['launched','failed']
    process_id:int=Field(default=0,ge=0,le=2**32-1)

@router.post('/receipts/{receipt_id}/native-launch/claim')
def claim_native_launch(receipt_id:str,http_request:Request):
    voice.guard(http_request)
    try:receipt_id=str(uuid.UUID(receipt_id))
    except ValueError as exc:raise HTTPException(422,'Invalid action receipt ID.') from exc
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT action,result_json,status FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
        if not row:raise HTTPException(404,'Approved action receipt not found.')
        if row['action']!='application.open' or row['status']!='completed':raise HTTPException(409,'This receipt does not authorize a native application launch.')
        result=json.loads(row['result_json']);launch=result.get('native_launch',{})
        app_id=launch.get('app_id')
        if app_id not in BUILTIN_APPLICATIONS:raise HTTPException(409,'The approved application is not recognized.')
        if launch.get('status')=='pending':
            launch['status']='launching';result['native_launch']=launch
            c.execute('UPDATE action_receipts SET result_json=?,updated=? WHERE id=?',(json.dumps(result,separators=(',',':')),sp.now(),receipt_id))
            sp.audit(c,'action_native_application_claimed','system',receipt_id)
            return {'should_launch':True,'app_id':app_id,'status':'launching'}
        return {'should_launch':False,'app_id':app_id,'status':launch.get('status','unknown'),'process_id':launch.get('process_id',0)}

def interrupt_orphaned_native_launches():
    """Resolve launch claims left uncertain by a backend/application restart.

    A claim is deliberately never replayed after restart: an application may already
    have started even if Vaikunth stopped before persisting the process ID.
    Marking it interrupted makes that uncertainty visible without risking a
    duplicate launch. The user can approve a new action if another launch is
    desired.
    """
    interrupted=0
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        rows=c.execute("SELECT id,result_json FROM action_receipts WHERE action='application.open' AND status='completed'").fetchall()
        for row in rows:
            try:result=json.loads(row['result_json'])
            except (TypeError,ValueError):continue
            launch=result.get('native_launch')
            if not isinstance(launch,dict) or launch.get('app_id') not in BUILTIN_APPLICATIONS or launch.get('status')!='launching':continue
            launch['status']='interrupted'
            result['native_launch']=launch
            c.execute('UPDATE action_receipts SET result_json=?,updated=? WHERE id=?',(json.dumps(result,separators=(',',':')),sp.now(),row['id']))
            sp.audit(c,'action_native_application_interrupted','system',row['id'])
            interrupted+=1
    return interrupted

@router.post('/receipts/{receipt_id}/native-launch/complete')
def complete_native_launch(receipt_id:str,request:NativeLaunchCompletion,http_request:Request):
    voice.guard(http_request)
    try:receipt_id=str(uuid.UUID(receipt_id))
    except ValueError as exc:raise HTTPException(422,'Invalid action receipt ID.') from exc
    if request.status=='launched' and request.process_id<1:raise HTTPException(422,'A launched process needs a valid process ID.')
    if request.status=='failed' and request.process_id!=0:raise HTTPException(422,'A failed launch cannot report a process ID.')
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT action,result_json,status FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
        if not row:raise HTTPException(404,'Approved action receipt not found.')
        if row['action']!='application.open' or row['status']!='completed':raise HTTPException(409,'This receipt does not authorize a native application launch.')
        result=json.loads(row['result_json']);launch=result.get('native_launch',{})
        if launch.get('status')!='launching':
            if launch.get('status')==request.status and launch.get('process_id',0)==request.process_id:return {'receipt_id':receipt_id,'status':request.status,'replayed':True}
            raise HTTPException(409,'The native launch is not awaiting a result.')
        launch.update(status=request.status,process_id=request.process_id)
        result['native_launch']=launch
        c.execute('UPDATE action_receipts SET result_json=?,updated=? WHERE id=?',(json.dumps(result,separators=(',',':')),sp.now(),receipt_id))
        sp.audit(c,'action_native_application_'+request.status,'system',receipt_id)
        return {'receipt_id':receipt_id,'status':request.status,'process_id':request.process_id,'replayed':False}

@router.get('/receipts')
def receipts(request:Request,limit:int=50):
    voice.guard(request)
    if limit<1 or limit>100:raise HTTPException(422,'Limit must be between 1 and 100.')
    with sp.db() as c:
        rows=c.execute('SELECT id,action,status,created,updated,result_json FROM action_receipts ORDER BY created DESC LIMIT ?',(limit,)).fetchall()
    return {'receipts':[{'id':r['id'],'action':r['action'],'status':r['status'],'created':r['created'],'updated':r['updated'],'record_id':json.loads(r['result_json']).get('record_id',''),'native_launch_status':json.loads(r['result_json']).get('native_launch',{}).get('status',''),'native_launch_app_id':json.loads(r['result_json']).get('native_launch',{}).get('app_id','')} for r in rows]}

class UndoActionRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    approved:bool=False

@router.post('/receipts/{receipt_id}/undo')
def undo(receipt_id:str,request:UndoActionRequest,http_request:Request):
    voice.guard(http_request)
    if not request.approved:raise HTTPException(403,'Confirm undo before removing the created record.')
    try:receipt_id=str(uuid.UUID(receipt_id))
    except ValueError as exc:raise HTTPException(422,'Invalid action receipt ID.') from exc
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM action_receipts WHERE id=?',(receipt_id,)).fetchone()
        if not row:raise HTTPException(404,'Action receipt not found.')
        if row['status']=='undone':return {'receipt_id':receipt_id,'status':'undone','replayed':True}
        if row['action']=='application.open':raise HTTPException(409,'Opening an external application cannot be undone. Close it directly.')
        result=json.loads(row['result_json']);record_id=result.get('record_id','')
        if row['action'] in ('task.complete','task.reschedule','task.rename','list.rename','project.rename','note.append','reminder.cancel','reminder.reschedule'):
            task=c.execute('SELECT payload,updated FROM records WHERE id=?',(record_id,)).fetchone()
            if not task:raise HTTPException(409,'The task or list was removed after this action.')
            current=sp.Record.model_validate_json(task['payload'])
            current_hash=hashlib.sha256(current.model_dump_json().encode()).hexdigest()
            expected_kind='project' if row['action']=='project.rename' else 'note' if row['action']=='note.append' else 'list' if row['action']=='list.rename' else 'reminder' if row['action'] in ('reminder.cancel','reminder.reschedule') else 'task'
            if current.kind!=expected_kind or current_hash!=result.get('applied_hash') or (row['action']=='task.complete' and current.status!='done') or (row['action'] in ('task.reschedule','reminder.reschedule') and current.due!=result.get('applied_due')) or (row['action'] in ('task.rename','list.rename','project.rename') and current.title!=result.get('applied_title')) or (row['action']=='reminder.cancel' and current.status!='archived'):
                raise HTTPException(409,f'The {expected_kind} changed after this action. Review it before undoing.')
            audit_module='workspace'
            if row['action']=='reminder.cancel':
                if result.get('previous_status')!='active':raise HTTPException(409,'The reminder receipt has an invalid prior status.')
                restored=current.model_copy(update={'status':result['previous_status']});event='action_undo_reminder_cancellation';audit_module='automation'
            elif row['action']=='task.complete':
                restored=current.model_copy(update={'status':result.get('previous_status','active')});event='action_undo_task_completion'
            elif row['action']=='reminder.reschedule':
                restored=sp.validate_record(current.model_copy(update={'due':result.get('previous_due','')}));event='action_undo_reminder_reschedule';audit_module='automation'
            elif row['action']=='task.reschedule':
                restored=current.model_copy(update={'due':result.get('previous_due','')});event='action_undo_task_reschedule'
            elif row['action'] in ('task.rename','list.rename','project.rename'):
                restored=current.model_copy(update={'title':result.get('previous_title','')});event='action_undo_task_rename'
                if row['action']=='list.rename':event='action_undo_list_rename'
                if row['action']=='project.rename':event='action_undo_project_rename'
            elif row['action']=='note.append':
                previous_length=result.get('previous_length')
                if current.kind!='note' or not isinstance(previous_length,int) or isinstance(previous_length,bool) or not 1<=previous_length<len(current.content):
                    raise HTTPException(409,'The note no longer matches this append receipt. Review it before undoing.')
                restored=sp.validate_record(current.model_copy(update={'content':current.content[:previous_length]}));event='action_undo_note_append'
                at=sp.now();c.execute('UPDATE records SET payload=?, updated=? WHERE id=?',(restored.model_dump_json(),at,record_id));sp.audit(c,event,'knowledge',record_id)
                c.execute('UPDATE action_receipts SET status=?,updated=? WHERE id=?',('undone',at,receipt_id))
                return {'receipt_id':receipt_id,'status':'undone','replayed':False}
            at=sp.now();c.execute('UPDATE records SET payload=?, updated=? WHERE id=?',(restored.model_dump_json(),at,record_id));sp.audit(c,event,audit_module,record_id)
            c.execute('UPDATE action_receipts SET status=?,updated=? WHERE id=?',('undone',at,receipt_id))
            return {'receipt_id':receipt_id,'status':'undone','replayed':False}
        record=c.execute('SELECT module FROM records WHERE id=?',(record_id,)).fetchone()
        if record:
            payload=sp.get_record(c,record_id)
            if payload['kind']=='project' and c.execute("SELECT 1 FROM records WHERE module='workspace' AND json_extract(payload,'$.project_id')=? LIMIT 1",(record_id,)).fetchone():
                raise HTTPException(409,'Move or remove the linked tasks before undoing this project creation.')
            c.execute('DELETE FROM records WHERE id=?',(record_id,))
            sp.audit(c,'action_undone',record['module'],record_id)
        at=sp.now();c.execute('UPDATE action_receipts SET status=?,updated=? WHERE id=?',('undone',at,receipt_id))
        return {'receipt_id':receipt_id,'status':'undone','replayed':False}
