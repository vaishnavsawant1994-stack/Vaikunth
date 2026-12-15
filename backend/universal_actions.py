"""Bounded, local Universal Action Engine for canonical Vaikunth records."""
import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend import setup_platform as sp, voice

router = APIRouter(prefix='/api/actions', tags=['local actions'])

class ActionPreviewRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    instruction:str=Field(min_length=3,max_length=1000)

class ActionPreview(BaseModel):
    action:Literal['task.create','note.create','document.create','preference.remember','reminder.create','project.create','timer.create','calendar_event.create']
    title:str=Field(min_length=1,max_length=160)
    content:str=Field(min_length=1,max_length=50000)
    due:str=''
    parent_id:str=Field('',max_length=36)
    parent_title:str=Field('',max_length=170)
    project_id:str=Field('',max_length=36)
    project_title:str=Field('',max_length=160)
    confirmation_required:Literal[True]=True

class ExecuteActionRequest(ActionPreview):
    idempotency_key:str=Field(min_length=36,max_length=36)
    approved:bool=False

    @field_validator('idempotency_key')
    @classmethod
    def uuid_key(cls,value):
        try:return str(uuid.UUID(value))
        except ValueError as exc:raise ValueError('Action idempotency key must be a UUID.') from exc

REGISTRY={
    'task.create':{'module':'workspace','kind':'task','due_required':False},
    'note.create':{'module':'knowledge','kind':'note','due_required':False},
    'document.create':{'module':'knowledge','kind':'document','due_required':False},
    'preference.remember':{'module':'memory','kind':'preference','due_required':False},
    'reminder.create':{'module':'automation','kind':'reminder','due_required':True},
    'project.create':{'module':'workspace','kind':'project','due_required':False},
    'timer.create':{'module':'automation','kind':'timer','due_required':True},
    'calendar_event.create':{'module':'communication','kind':'calendar_event','due_required':True},
}

def interpret_instruction(instruction:str)->ActionPreview:
    """Parse a small explicit grammar. Unsupported commands never execute."""
    text=instruction.strip()
    match=re.fullmatch(r'(?:create|start)\s+(?:a\s+)?project\s*[:\-]\s*(.{3,160})',text,re.I)
    if match:
        title=match.group(1).strip()
        return ActionPreview(action='project.create',title=title,content=title)
    match=re.fullmatch(r'(?:schedule|add)\s+(?:a\s+)?(?:calendar\s+)?event\s*[:\-]\s*(.{3,160}?)\s+at\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2}))',text,re.I)
    if match:
        title=match.group(1).strip()
        try:due=datetime.fromisoformat(match.group(2).replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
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
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?subtask\s*[:\-]\s*(.{3,160}?)\s+(?:under|to)\s+task\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip(),parent_title='task:'+match.group(2).strip())
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?task\s*[:\-]\s*(.{3,160}?)\s+in\s+(?:to-?do\s+)?list\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip(),parent_title='list:'+match.group(2).strip())
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?task\s*[:\-]\s*(.{3,160}?)\s+in\s+project\s*[:\-]\s*(.{1,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip(),project_title=match.group(2).strip())
    match=re.fullmatch(r'(?:create|add)\s+(?:a\s+)?task\s*[:\-]\s*(.{3,160})',text,re.I)
    if match:return ActionPreview(action='task.create',title=match.group(1).strip(),content=match.group(1).strip())
    match=re.fullmatch(r'(?:create|save)\s+(?:a\s+)?note\s*[:\-]\s*(.{3,50000})',text,re.I|re.S)
    if match:
        content=match.group(1).strip()
        return ActionPreview(action='note.create',title=content.splitlines()[0][:160],content=content)
    match=re.fullmatch(r'remind\s+me\s+to\s+(.{3,500})\s+in\s+(\d{1,4})\s+(minutes?|hours?)',text,re.I)
    if match:
        amount=int(match.group(2));unit=match.group(3).lower()
        if amount<1 or amount>(60 if unit.startswith('minute') else 720):raise HTTPException(422,'Reminder interval must be within 1–60 minutes or 1–720 hours.')
        due=(datetime.now(timezone.utc)+timedelta(minutes=amount) if unit.startswith('minute') else datetime.now(timezone.utc)+timedelta(hours=amount)).isoformat()
        title=match.group(1).strip()
        return ActionPreview(action='reminder.create',title=title,content=title,due=due)
    match=re.fullmatch(r'remind\s+me\s+to\s+(.{3,500})\s+at\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2}))',text,re.I)
    if match:
        title=match.group(1).strip()
        try:due=datetime.fromisoformat(match.group(2).replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
        except ValueError as exc:raise HTTPException(422,'Use a valid timezone-aware ISO date and time.') from exc
        if datetime.fromisoformat(due)<datetime.now(timezone.utc):raise HTTPException(422,'Reminder time must be in the future.')
        return ActionPreview(action='reminder.create',title=title,content=title,due=due)
    raise HTTPException(422,'Unsupported instruction. Use create task: ..., create project: ..., create note: ..., create document: title with content: text, remember preference: ..., schedule event: ..., remind me to ... in 10 minutes, or set timer for 5 minutes to ... .')

@router.post('/preview')
def preview(request:ActionPreviewRequest,http_request:Request):
    voice.guard(http_request)
    plan=interpret_instruction(request.instruction)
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
            project_record=sp.Record(module='workspace',kind='task',title=plan.title,content=plan.content,project_id=plan.project_id)
            sp.validate_task_parent(c,project_record)
    return plan.model_dump()

@router.post('/execute',status_code=201)
def execute(request:ExecuteActionRequest,http_request:Request):
    voice.guard(http_request)
    if request.approved is not True:raise HTTPException(403,'Review the action and approve it before execution.')
    spec=REGISTRY.get(request.action)
    if not spec:raise HTTPException(422,'Action is not in the executable registry.')
    if spec['due_required'] and not request.due:raise HTTPException(422,'A scheduled reminder, timer, or calendar event needs a due time.')
    if request.action not in ('reminder.create','timer.create','calendar_event.create') and request.due:raise HTTPException(422,'Only reminders, timers, and calendar events accept a due time.')
    if request.action!='task.create' and request.parent_id:raise HTTPException(422,'Only Workspace tasks accept a parent list or task.')
    if request.action!='task.create' and (request.project_id or request.project_title):raise HTTPException(422,'Only Workspace tasks accept a project association.')
    record=sp.validate_record(sp.Record(module=spec['module'],kind=spec['kind'],title=request.title,content=request.content,due=request.due,parent_id=request.parent_id,project_id=request.project_id))
    payload_hash=hashlib.sha256(json.dumps({'action':request.action,'record':record.model_dump()},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    with sp.db() as c:
        c.execute('BEGIN IMMEDIATE')
        prior=c.execute('SELECT id,action,payload_hash,result_json,status FROM action_receipts WHERE idempotency_key=?',(request.idempotency_key,)).fetchone()
        if prior:
            if prior['payload_hash']!=payload_hash:raise HTTPException(409,'This action idempotency key was already used for different content.')
            result=json.loads(prior['result_json'])
            if prior['status']=='undone':return {'receipt_id':prior['id'],'action':prior['action'],'status':'undone','record_id':result['record_id'],'replayed':True}
            try:record_result=sp.get_record(c,result['record_id'])
            except HTTPException as exc:
                if exc.status_code==404:raise HTTPException(409,'This action already ran, but its record was later removed. Use a new action request.') from exc
                raise
            return {'receipt_id':prior['id'],'action':prior['action'],'status':'completed','record':record_result,'replayed':True}
        sp.validate_task_parent(c,record)
        if request.parent_id:
            if not request.parent_title:raise HTTPException(422,'Review the task parent in Action Desk before execution.')
            parent=sp.get_record(c,request.parent_id)
            if parent['title']!=request.parent_title:raise HTTPException(409,'The selected parent changed after preview. Preview the task again.')
        if request.project_id:
            project=sp.get_record(c,request.project_id)
            if project['module']!='workspace' or project['kind']!='project' or project['status']!='active' or project['title']!=request.project_title:
                raise HTTPException(409,'The selected project changed after preview. Preview the task again.')
        if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=sp.MAX_RECORDS:raise HTTPException(409,'Record limit reached.')
        record_id=str(uuid.uuid4());receipt_id=str(uuid.uuid4());at=sp.now()
        c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(record_id,record.module,record.model_dump_json(),at,at))
        sp.audit(c,'action_executed',record.module,record_id)
        result={'receipt_id':receipt_id,'action':request.action,'status':'completed','record':sp.get_record(c,record_id),'replayed':False}
        c.execute('INSERT INTO action_receipts(id,idempotency_key,action,payload_hash,result_json,status,created,updated) VALUES (?,?,?,?,?,?,?,?)',(receipt_id,request.idempotency_key,request.action,payload_hash,json.dumps({'record_id':record_id},separators=(',',':')),'completed',at,at))
        return result

@router.get('/receipts')
def receipts(request:Request,limit:int=50):
    voice.guard(request)
    if limit<1 or limit>100:raise HTTPException(422,'Limit must be between 1 and 100.')
    with sp.db() as c:
        rows=c.execute('SELECT id,action,status,created,updated,result_json FROM action_receipts ORDER BY created DESC LIMIT ?',(limit,)).fetchall()
    return {'receipts':[{'id':r['id'],'action':r['action'],'status':r['status'],'created':r['created'],'updated':r['updated'],'record_id':json.loads(r['result_json']).get('record_id','')} for r in rows]}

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
        result=json.loads(row['result_json']);record_id=result.get('record_id','')
        record=c.execute('SELECT module FROM records WHERE id=?',(record_id,)).fetchone()
        if record:
            payload=sp.get_record(c,record_id)
            if payload['kind']=='project' and c.execute("SELECT 1 FROM records WHERE module='workspace' AND json_extract(payload,'$.project_id')=? LIMIT 1",(record_id,)).fetchone():
                raise HTTPException(409,'Move or remove the linked tasks before undoing this project creation.')
            c.execute('DELETE FROM records WHERE id=?',(record_id,))
            sp.audit(c,'action_undone',record['module'],record_id)
        at=sp.now();c.execute('UPDATE action_receipts SET status=?,updated=? WHERE id=?',('undone',at,receipt_id))
        return {'receipt_id':receipt_id,'status':'undone','replayed':False}
