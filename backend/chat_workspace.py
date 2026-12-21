"""Local chat organization. Legacy conversation records remain the canonical message store."""
import json
import base64
import binascii
import bisect
import hashlib
import html
import hmac
import io
import math
import os
import re
import time
import uuid
from datetime import date
from contextlib import contextmanager
from typing import Annotated, Literal
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from backend import setup_platform as sp, voice, chat_private

router = APIRouter(prefix='/api/chat-workspace')
PRIVATE_ATTACHMENT_SCOPE='Dedicated private-folder Files use AES-256-GCM with the folder key. Legacy linked files remain in the application attachment store; new links to those files are blocked for protected chats.'

_COMPLETED_RESPONSE_CACHE:dict[str,tuple[float,str,dict]]={}
_REVOKED_INFERENCE_RECOVERY:set[str]=set()
COMPLETED_RESPONSE_CACHE_TTL=600.0
COMPLETED_RESPONSE_CACHE_LIMIT=64
COMPLETED_RESPONSE_MAX_BYTES=65_536

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Folder(Strict):
    name: str = Field(min_length=1,max_length=100)
    parent: str = Field('',max_length=64)
    preferred_model: str = Field('',max_length=200)
    color: Literal['amber','blue','green','violet','gray']='amber'
    pinned: bool=False
    icon: Literal['folder','project','task','personal','research']='folder'
    instructions: str = Field('',max_length=4000)
    @field_validator('name')
    @classmethod
    def clean(cls,v):
        if not v.strip(): raise ValueError('Blank folder')
        return v.strip()

class Message(Strict):
    id: str = Field('',max_length=64)
    created: str = Field('',max_length=40)
    role: Literal['user','assistant']
    content: str = Field(min_length=1,max_length=12000)
    parent_id: str = Field('',max_length=64)
    provider: str = Field('',max_length=64)
    model: str = Field('',max_length=200)
    @field_validator('content')
    @classmethod
    def clean(cls,v):
        if not v.strip(): raise ValueError('Blank message')
        return v

class Provenance(Strict):
    provider: str=Field(min_length=1,max_length=64)
    model: str=Field(min_length=1,max_length=200)

class Meta(Strict):
    folder: str=Field('',max_length=64)
    project: str=Field('',max_length=64)
    task: str=Field('',max_length=64)
    pinned: bool=False
    favorite: bool=False
    archived: bool=False
    deleted: bool=False
    local_only: bool=True
    mode: Literal['general','personal','project','task','research','coding','learning','planning','creative','live','agent']='general'
    notes: str=Field('',max_length=8000)
    summary: str=Field('',max_length=8000)
    bookmarks: list[int]=Field(default_factory=list,max_length=10000)
    bookmark_ids: list[str]=Field(default_factory=list,max_length=10000)
    provenance: dict[int,Provenance]=Field(default_factory=dict,max_length=10000)
    linked_files: list[str]=Field(default_factory=list,max_length=20)
    linked_memories: list[str]=Field(default_factory=list,max_length=20)
    preferred_model: str=Field('',max_length=200)
    provider_preference: Literal['default','local','air']='default'
    auto_model: bool=False
    auto_save: Literal['inherit','always','manual']='inherit'

class Save(Strict):
    title: str=Field(min_length=1,max_length=160)
    messages: list[Message]=Field(min_length=1,max_length=10000)
    revision: str=Field('',max_length=64)
    tags: str=Field('',max_length=200)
    meta: Meta=Field(default_factory=Meta)
    idempotency_key: str=Field('',max_length=64,pattern='^[A-Za-z0-9_-]*$')
    @field_validator('title')
    @classmethod
    def clean(cls,v):
        if not v.strip(): raise ValueError('Blank title')
        return v.strip()

class AppendMessages(Strict):
    revision: str=Field(min_length=1,max_length=64)
    expected_count: int=Field(ge=0,le=10000)
    messages: list[Message]=Field(min_length=1,max_length=100)
    idempotency_key: str=Field(min_length=16,max_length=64,pattern='^[A-Za-z0-9_-]+$')
    meta: Meta=Field(default_factory=Meta)

class Rename(Strict):
    title: str=Field(min_length=1,max_length=160)
    revision: str=Field(max_length=64)
    tags: str=Field('',max_length=200)
    meta: Meta

class Fork(Strict):
    title: str=Field(min_length=1,max_length=160)
    through: int=Field(ge=1,le=10000)

class VersionContent(Strict):
    messages: list[Message]=Field(min_length=1,max_length=10000)
    bookmarks: list[int]=Field(default_factory=list,max_length=10000)
    bookmark_ids: list[str]=Field(default_factory=list,max_length=10000)
    provenance: dict[int,Provenance]=Field(default_factory=dict,max_length=10000)

class VersionRestore(Strict):
    revision: str=Field(max_length=64)

class MessageEdit(Strict):
    revision: str=Field(min_length=1,max_length=64)
    content: str=Field(min_length=1,max_length=12000)
    idempotency_key: str=Field(min_length=16,max_length=64,pattern='^[A-Za-z0-9_-]+$')
    @field_validator('content')
    @classmethod
    def clean(cls,v):
        if not v.strip():raise ValueError('Blank message')
        return v

class ImportChat(Strict):
    version: Literal[1]=1
    title: str=Field(min_length=1,max_length=160)
    tags: str=Field('',max_length=200)
    messages: list[Message]=Field(min_length=1,max_length=10000)
    meta: Meta=Field(default_factory=Meta)
    @field_validator('messages')
    @classmethod
    def bounded_import(cls,v):
        if sum(len(m.content.encode('utf-8')) for m in v)>6_000_000:raise ValueError('Import exceeds the 6 MB message-content limit.')
        return v

class ChatArchiveAttachment(Strict):
    id: str=Field(min_length=1,max_length=64)
    record_id: str=Field(min_length=1,max_length=64)
    record: sp.Record
    filename: str=Field(min_length=1,max_length=240)
    media_type: str=Field(min_length=1,max_length=128)
    size: int=Field(gt=0,le=sp.MAX_ATTACHMENT)
    sha256: str=Field(pattern='^[a-f0-9]{64}$')
    content: str=Field(min_length=4,max_length=34_000_000)

class BatchImport(Strict):
    version: Literal[2]=2
    chats: list[ImportChat]=Field(min_length=1,max_length=50)
    attachments: list[ChatArchiveAttachment]=Field(default_factory=list,max_length=25)
    @field_validator('chats')
    @classmethod
    def bounded_batch(cls,v):
        if sum(sum(len(m.content.encode('utf-8')) for m in chat.messages) for chat in v)>6_000_000:raise ValueError('Batch import exceeds the 6 MB message-content limit.')
        return v

    @field_validator('attachments')
    @classmethod
    def bounded_attachments(cls,v):
        if sum(item.size for item in v)>30_000_000:raise ValueError('Encrypted Chat archive attachment data exceeds the 30 MB limit.')
        return v

class FolderBundleItem(Strict):
    id: str=Field(min_length=1,max_length=64)
    folder: Folder

class FolderTreeImport(Strict):
    version: Literal[3]=3
    folders: list[FolderBundleItem]=Field(min_length=1,max_length=1000)
    chats: list[ImportChat]=Field(default_factory=list,max_length=50)
    attachments: list[ChatArchiveAttachment]=Field(default_factory=list,max_length=25)
    @field_validator('chats')
    @classmethod
    def bounded_folder_bundle(cls,v):
        if sum(sum(len(m.content.encode('utf-8')) for m in chat.messages) for chat in v)>6_000_000:raise ValueError('Folder export exceeds the 6 MB message-content limit.')
        return v

    @field_validator('attachments')
    @classmethod
    def bounded_attachments(cls,v):
        if sum(item.size for item in v)>30_000_000:raise ValueError('Encrypted Chat archive attachment data exceeds the 30 MB limit.')
        return v

class PrivateChatArchiveAttachment(Strict):
    id:str=Field(min_length=1,max_length=64)
    source_chat_id:str=Field(min_length=1,max_length=64)
    source_folder_id:str=Field(min_length=1,max_length=64)
    filename:str=Field(min_length=1,max_length=240)
    media_type:str=Field(min_length=1,max_length=128)
    size:int=Field(gt=0,le=25_000_000)
    sha256:str=Field(pattern='^[a-f0-9]{64}$')
    content:str=Field(min_length=4,max_length=34_000_000)

class EncryptedArchiveV4Chat(ImportChat):
    source_chat_id:str=Field(min_length=1,max_length=64)

class EncryptedArchiveV4(Strict):
    version:Literal[4]=4
    folders:list[FolderBundleItem]=Field(default_factory=list,max_length=1000)
    protected_folders:list[str]=Field(default_factory=list,max_length=1000)
    chats:list[EncryptedArchiveV4Chat]=Field(default_factory=list,max_length=50)
    attachments:list[ChatArchiveAttachment]=Field(default_factory=list,max_length=25)
    private_attachments:list[PrivateChatArchiveAttachment]=Field(default_factory=list,max_length=25)
    @field_validator('attachments')
    @classmethod
    def bounded_attachments(cls,v):
        if sum(item.size for item in v)>30_000_000:raise ValueError('Encrypted Chat archive attachment data exceeds the 30 MB limit.')
        return v
    @field_validator('private_attachments')
    @classmethod
    def bounded_private_attachments(cls,v):
        if sum(item.size for item in v)>30_000_000:raise ValueError('Encrypted Chat archive protected attachment data exceeds the 30 MB limit.')
        return v

class BatchExport(Strict):
    chat_ids: list[str]=Field(min_length=1,max_length=50)
    format: Literal['json','md','txt','pdf']='json'
    @field_validator('chat_ids')
    @classmethod
    def unique_ids(cls,v):
        if len(set(v))!=len(v):raise ValueError('Duplicate conversation ID')
        return v

class ScopeExport(Strict):
    scope: Literal['folder','project','task']
    scope_id: str = Field(min_length=1,max_length=64)
    format: Literal['json','md','txt','pdf']='json'

class EncryptedScopeExport(Strict):
    scope: Literal['folder','project','task']
    scope_id: str=Field(min_length=1,max_length=64)
    password: str=Field(min_length=12,max_length=256)

class EncryptedBatchExport(Strict):
    chat_ids: list[str]=Field(min_length=1,max_length=50)
    password: str=Field(min_length=12,max_length=256)
    @field_validator('chat_ids')
    @classmethod
    def unique_ids(cls,v):
        if len(set(v))!=len(v):raise ValueError('Duplicate conversation ID')
        return v

class EncryptedChatImport(Strict):
    envelope: str=Field(min_length=20,max_length=66_000_000)
    password: str=Field(min_length=12,max_length=256)
    folder_passphrase: str|None=Field(None,min_length=12,max_length=256)
    confirm: bool=False

class MessageExport(Strict):
    format: Literal['json','md','txt','pdf']='txt'

class Merge(Strict):
    other: str=Field(max_length=64)
    title: str=Field(min_length=1,max_length=160)

class Collection(Strict):
    name:str=Field(min_length=1,max_length=100)
    query:str=Field('',max_length=500)
    tag:str=Field('',max_length=64)
    mode:str=Field('',max_length=64)
    @field_validator('name')
    @classmethod
    def clean(cls,v):
        if not v.strip():raise ValueError('Blank collection')
        return v.strip()

class Template(Strict):
    name:str=Field(min_length=1,max_length=100)
    parent:str=Field('',max_length=64)

class BulkItem(Strict):
    id:str=Field(max_length=64)
    revision:str=Field(max_length=64)

class Bulk(Strict):
    items:list[BulkItem]=Field(min_length=1,max_length=100)
    action:Literal['archive','favorite','move']
    folder:str=Field('',max_length=64)

class ChatPreferences(Strict):
    auto_save: bool=False
    draft_recovery: bool=False
    restore_tabs: bool=False

SuggestionText=Annotated[str,Field(max_length=500)]
SuggestionTag=Annotated[str,Field(max_length=64)]

class ChatAnalysis(Strict):
    title: str=Field(min_length=1,max_length=160)
    summary: str=Field(max_length=8000)
    tags: list[SuggestionTag]=Field(default_factory=list,max_length=12)
    folder_suggestion: str=Field('',max_length=100)
    decisions: list[SuggestionText]=Field(default_factory=list,max_length=12)
    task_suggestions: list[SuggestionText]=Field(default_factory=list,max_length=12)
    memory_suggestions: list[SuggestionText]=Field(default_factory=list,max_length=12)
    knowledge_suggestions: list[SuggestionText]=Field(default_factory=list,max_length=12)
    open_questions: list[SuggestionText]=Field(default_factory=list,max_length=12)
    next_steps: list[SuggestionText]=Field(default_factory=list,max_length=12)

    @field_validator('title')
    @classmethod
    def normalize_title(cls,value:str)->str:
        normalized=' '.join(value.split())
        if not normalized:raise ValueError('Suggested title cannot be blank.')
        return normalized

def sanitize_chat_analysis(analysis:ChatAnalysis,available_folders:list[str],source_messages:list[dict])->ChatAnalysis:
    """Keep model suggestions concise and restrict organization to real folders."""
    payload=analysis.model_dump(mode='json')
    for field in ('tags','decisions','task_suggestions','memory_suggestions','knowledge_suggestions','open_questions','next_steps'):
        seen=set();clean=[]
        for value in payload[field]:
            text=' '.join(value.split())
            key=text.casefold()
            if text and key not in seen:
                clean.append(text);seen.add(key)
        payload[field]=clean
    folder_names={name.strip().casefold():name.strip() for name in available_folders if name.strip()}
    suggested=payload['folder_suggestion'].strip()
    payload['folder_suggestion']=folder_names.get(suggested.casefold(),'')
    user_text=' '.join(str(message.get('content','')) for message in source_messages if message.get('role')=='user')
    explicit_preference=re.search(r'\b(?:i|we)\s+(?:prefer|like|want|always|usually|need)\b|\bmy preference\b|\bremember that\b',user_text,re.IGNORECASE)
    if not explicit_preference:
        payload['memory_suggestions']=[]
    else:
        source_words={word.casefold() for word in re.findall(r"[\w']+",user_text) if len(word)>2}
        payload['memory_suggestions']=[value for value in payload['memory_suggestions'] if len(source_words & {word.casefold() for word in re.findall(r"[\w']+",value) if len(word)>2})>=4]
    return ChatAnalysis.model_validate(payload)

class AnalysisDecision(Strict):
    action: Literal['accept','dismiss']
    revision: str=Field(min_length=1,max_length=64)
    apply_title: bool=False
    apply_summary: bool=False
    apply_tags: bool=False
    apply_folder: bool=False

class ApplyRecordSuggestion(Strict):
    revision: str=Field(min_length=1,max_length=64)

class ApplyTaskSuggestion(Strict):
    revision: str=Field(min_length=1,max_length=64)

class AnalyzeRequest(Strict):
    revision: str=Field(min_length=1,max_length=64)
    model: str=Field('',max_length=200)

class AutoTitleRequest(Strict):
    revision: str=Field(min_length=1,max_length=64)
    expected_title: str=Field(min_length=1,max_length=160)
    model: str=Field('',max_length=200)

class SummaryRestoreRequest(Strict):
    revision: str=Field(min_length=1,max_length=64)

class DraftRecovery(Strict):
    content: str=Field('',max_length=12000)
    revision: str=Field('',max_length=64)
    chat_id: str|None=None
    folder_id: str=Field('',max_length=64)
    independent: bool=False

class FolderProtection(Strict):
    method: Literal['dpapi','passphrase','both']
    passphrase: str|None=Field(None,max_length=1024)

def validate_draft_id(draft_id:str):
    if draft_id!='new':
        try:uuid.UUID(draft_id)
        except (ValueError,AttributeError):raise HTTPException(422,'Draft ID must be the reserved new slot or a conversation UUID.')

def migrate_legacy_records(c,identifiers=None):
    if identifiers is None:
        rows=c.execute("SELECT id,payload FROM records WHERE module='memory'").fetchall()
    else:
        ids=list(dict.fromkeys(identifiers))
        rows=[] if not ids else c.execute("SELECT id,payload FROM records WHERE module='memory' AND id IN ("+','.join('?' for _ in ids)+")",ids).fetchall()
    for row in rows:
        if c.execute('SELECT 1 FROM chat_messages WHERE chat_id=? LIMIT 1',(row['id'],)).fetchone():continue
        raw=json.loads(row['payload'])
        if raw.get('kind')!='conversation':continue
        try:messages=json.loads(raw['content'])
        except (ValueError,TypeError,KeyError):continue
        if not isinstance(messages,list) or not messages:continue
        for ordinal,message in enumerate(messages):
            if not isinstance(message,dict) or message.get('role') not in ('user','assistant') or not isinstance(message.get('content'),str):continue
            c.execute('INSERT OR IGNORE INTO chat_messages(chat_id,message_id,ordinal,role,content,created) VALUES (?,?,?,?,?,?)',(row['id'],str(uuid.uuid4()),ordinal,message['role'],message['content'],sp.now()))
        raw['content']='[]'
        c.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(raw,ensure_ascii=False),row['id']))

def ensure_tables(c):
    c.execute('CREATE TABLE IF NOT EXISTS chat_folders(id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_folder_keys(folder_id TEXT PRIMARY KEY REFERENCES chat_folders(id) ON DELETE CASCADE, envelope TEXT NOT NULL, created TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_meta(id TEXT PRIMARY KEY REFERENCES records(id) ON DELETE CASCADE, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_collections(id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_preferences(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_drafts(draft_id TEXT PRIMARY KEY, chat_id TEXT REFERENCES records(id) ON DELETE CASCADE, content TEXT NOT NULL, revision TEXT NOT NULL DEFAULT \'\', updated TEXT NOT NULL, folder_id TEXT NOT NULL DEFAULT \'\')')
    if 'folder_id' not in {r[1] for r in c.execute('PRAGMA table_info(chat_drafts)')}:c.execute("ALTER TABLE chat_drafts ADD COLUMN folder_id TEXT NOT NULL DEFAULT ''")
    c.execute('CREATE TABLE IF NOT EXISTS chat_inference_requests(request_id TEXT PRIMARY KEY, chat_id TEXT REFERENCES records(id) ON DELETE CASCADE, status TEXT NOT NULL CHECK(status IN (\'running\',\'completed\',\'interrupted\',\'failed\',\'cancelled\')), runtime_id TEXT NOT NULL, model TEXT NOT NULL DEFAULT \'\', provider TEXT NOT NULL DEFAULT \'\', result TEXT NOT NULL DEFAULT \'{}\', error TEXT NOT NULL DEFAULT \'\', created TEXT NOT NULL, updated TEXT NOT NULL)')
    request_columns={r[1] for r in c.execute('PRAGMA table_info(chat_inference_requests)')}
    for name,declaration in (('user_message_id',"TEXT NOT NULL DEFAULT ''"),('request_input',"TEXT NOT NULL DEFAULT ''"),('base_revision',"TEXT NOT NULL DEFAULT ''")):
        if name not in request_columns:c.execute(f'ALTER TABLE chat_inference_requests ADD COLUMN {name} {declaration}')
    c.execute('CREATE INDEX IF NOT EXISTS chat_inference_chat_idx ON chat_inference_requests(chat_id,created)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_ai_suggestions(id TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, revision TEXT NOT NULL, model TEXT NOT NULL, source_first INTEGER NOT NULL, source_last INTEGER NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN (\'pending\',\'accepted\',\'dismissed\')), created TEXT NOT NULL, summary_applied INTEGER NOT NULL DEFAULT 0 CHECK(summary_applied IN (0,1)))')
    suggestion_columns={r[1] for r in c.execute('PRAGMA table_info(chat_ai_suggestions)')}
    if 'summary_applied' not in suggestion_columns:c.execute('ALTER TABLE chat_ai_suggestions ADD COLUMN summary_applied INTEGER NOT NULL DEFAULT 0 CHECK(summary_applied IN (0,1))')
    c.execute('CREATE INDEX IF NOT EXISTS chat_ai_suggestions_chat_idx ON chat_ai_suggestions(chat_id,created)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_summary_versions(id TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, revision TEXT NOT NULL, model TEXT NOT NULL, source_first INTEGER NOT NULL, source_last INTEGER NOT NULL, source_message_ids TEXT NOT NULL, summary TEXT NOT NULL, created TEXT NOT NULL, source_fingerprint TEXT NOT NULL DEFAULT \'\')')
    summary_columns={r[1] for r in c.execute('PRAGMA table_info(chat_summary_versions)')}
    if 'source_fingerprint' not in summary_columns:c.execute("ALTER TABLE chat_summary_versions ADD COLUMN source_fingerprint TEXT NOT NULL DEFAULT ''")
    c.execute('CREATE INDEX IF NOT EXISTS chat_summary_versions_chat_idx ON chat_summary_versions(chat_id,created)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_ai_task_actions(suggestion_id TEXT NOT NULL REFERENCES chat_ai_suggestions(id) ON DELETE CASCADE, task_index INTEGER NOT NULL, record_id TEXT NOT NULL UNIQUE REFERENCES records(id) ON DELETE CASCADE, created TEXT NOT NULL, PRIMARY KEY(suggestion_id,task_index))')
    c.execute("CREATE TABLE IF NOT EXISTS chat_ai_record_actions(suggestion_id TEXT NOT NULL REFERENCES chat_ai_suggestions(id) ON DELETE CASCADE, action_kind TEXT NOT NULL CHECK(action_kind IN ('memory','knowledge')), item_index INTEGER NOT NULL CHECK(item_index BETWEEN 0 AND 11), record_id TEXT NOT NULL UNIQUE REFERENCES records(id) ON DELETE CASCADE, created TEXT NOT NULL, PRIMARY KEY(suggestion_id,action_kind,item_index))")
    c.execute('CREATE TABLE IF NOT EXISTS chat_versions(id TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, created TEXT NOT NULL, payload TEXT NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS chat_version_idx ON chat_versions(chat_id,created)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_schema(id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_idempotency(key TEXT PRIMARY KEY, chat_id TEXT NOT NULL UNIQUE REFERENCES records(id) ON DELETE CASCADE, request_hash TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_append_idempotency(key TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, request_hash TEXT NOT NULL, revision TEXT NOT NULL, result TEXT NOT NULL DEFAULT \'{}\')')
    c.execute('CREATE TABLE IF NOT EXISTS chat_edit_idempotency(key TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, request_hash TEXT NOT NULL, result TEXT NOT NULL)')
    if 'result' not in {r[1] for r in c.execute('PRAGMA table_info(chat_append_idempotency)')}:
        c.execute("ALTER TABLE chat_append_idempotency ADD COLUMN result TEXT NOT NULL DEFAULT '{}'")
    c.execute('CREATE TABLE IF NOT EXISTS chat_messages(chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, message_id TEXT NOT NULL, ordinal INTEGER NOT NULL, role TEXT NOT NULL CHECK(role IN (\'user\',\'assistant\')), content TEXT NOT NULL, created TEXT NOT NULL, parent_id TEXT NOT NULL DEFAULT \'\', provider TEXT NOT NULL DEFAULT \'\', model TEXT NOT NULL DEFAULT \'\', PRIMARY KEY(chat_id,message_id), UNIQUE(chat_id,ordinal))')
    c.execute('CREATE INDEX IF NOT EXISTS chat_message_order_idx ON chat_messages(chat_id,ordinal)')
    c.execute('CREATE INDEX IF NOT EXISTS chat_message_parent_idx ON chat_messages(chat_id,parent_id)')
    c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chat_messages_fts USING fts5(content,content='chat_messages',content_rowid='rowid',tokenize='unicode61')")
    c.execute('CREATE VIRTUAL TABLE IF NOT EXISTS chat_info_fts USING fts5(chat_id UNINDEXED,title,tags,notes,summary,tokenize=\'unicode61\')')
    c.execute('CREATE VIRTUAL TABLE IF NOT EXISTS chat_folder_fts USING fts5(folder_id UNINDEXED,name,tokenize=\'unicode61\')')
    c.execute('CREATE VIRTUAL TABLE IF NOT EXISTS chat_attachment_fts USING fts5(attachment_id UNINDEXED,record_id UNINDEXED,filename,title,tags,media_type,tokenize=\'unicode61\')')
    c.execute('''CREATE TRIGGER IF NOT EXISTS chat_folder_fts_insert AFTER INSERT ON chat_folders BEGIN
        INSERT INTO chat_folder_fts(folder_id,name) VALUES(new.id,json_extract(new.payload,'$.name'));
    END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS chat_folder_fts_update AFTER UPDATE OF payload ON chat_folders BEGIN
        DELETE FROM chat_folder_fts WHERE folder_id=old.id;
        INSERT INTO chat_folder_fts(folder_id,name) VALUES(new.id,json_extract(new.payload,'$.name'));
    END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS chat_folder_fts_delete AFTER DELETE ON chat_folders BEGIN
        DELETE FROM chat_folder_fts WHERE folder_id=old.id;
    END''')
    if c.execute('SELECT COUNT(*) FROM chat_folder_fts').fetchone()[0] != c.execute('SELECT COUNT(*) FROM chat_folders f WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys k WHERE k.folder_id=f.id)').fetchone()[0]:
        c.execute('DELETE FROM chat_folder_fts')
        c.execute("INSERT INTO chat_folder_fts(folder_id,name) SELECT f.id,json_extract(f.payload,'$.name') FROM chat_folders f WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys k WHERE k.folder_id=f.id)")
    triggers=(
        "CREATE TRIGGER IF NOT EXISTS chat_messages_fts_insert AFTER INSERT ON chat_messages BEGIN INSERT INTO chat_messages_fts(rowid,content) VALUES(new.rowid,new.content); END",
        "CREATE TRIGGER IF NOT EXISTS chat_messages_fts_delete AFTER DELETE ON chat_messages BEGIN INSERT INTO chat_messages_fts(chat_messages_fts,rowid,content) VALUES('delete',old.rowid,old.content); END",
        "CREATE TRIGGER IF NOT EXISTS chat_messages_fts_update AFTER UPDATE OF content ON chat_messages BEGIN INSERT INTO chat_messages_fts(chat_messages_fts,rowid,content) VALUES('delete',old.rowid,old.content); INSERT INTO chat_messages_fts(rowid,content) VALUES(new.rowid,new.content); END",
        "CREATE TRIGGER IF NOT EXISTS chat_records_fts_insert AFTER INSERT ON records WHEN new.module='memory' AND json_extract(new.payload,'$.kind')='conversation' BEGIN INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) VALUES(new.id,json_extract(new.payload,'$.title'),json_extract(new.payload,'$.tags'),COALESCE((SELECT json_extract(payload,'$.notes') FROM chat_meta WHERE id=new.id),''),COALESCE((SELECT json_extract(payload,'$.summary') FROM chat_meta WHERE id=new.id),'')); END",
        "CREATE TRIGGER IF NOT EXISTS chat_records_fts_update AFTER UPDATE OF payload ON records WHEN old.module='memory' OR new.module='memory' BEGIN DELETE FROM chat_info_fts WHERE chat_id=old.id; INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) SELECT new.id,json_extract(new.payload,'$.title'),json_extract(new.payload,'$.tags'),COALESCE(json_extract(cm.payload,'$.notes'),''),COALESCE(json_extract(cm.payload,'$.summary'),'') FROM records r LEFT JOIN chat_meta cm ON cm.id=r.id WHERE r.id=new.id AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation'; END",
        "CREATE TRIGGER IF NOT EXISTS chat_records_fts_delete AFTER DELETE ON records WHEN old.module='memory' AND json_extract(old.payload,'$.kind')='conversation' BEGIN DELETE FROM chat_info_fts WHERE chat_id=old.id; END",
        "CREATE TRIGGER IF NOT EXISTS chat_meta_fts_insert AFTER INSERT ON chat_meta BEGIN DELETE FROM chat_info_fts WHERE chat_id=new.id; INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),json_extract(new.payload,'$.notes'),json_extract(new.payload,'$.summary') FROM records r WHERE r.id=new.id AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation'; END",
        "CREATE TRIGGER IF NOT EXISTS chat_meta_fts_update AFTER UPDATE OF payload ON chat_meta BEGIN DELETE FROM chat_info_fts WHERE chat_id=new.id; INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),json_extract(new.payload,'$.notes'),json_extract(new.payload,'$.summary') FROM records r WHERE r.id=new.id AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation'; END",
        "CREATE TRIGGER IF NOT EXISTS chat_attachment_fts_insert AFTER INSERT ON attachments BEGIN INSERT INTO chat_attachment_fts(attachment_id,record_id,filename,title,tags,media_type) SELECT new.id,new.record_id,new.filename,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),new.media_type FROM records r WHERE r.id=new.record_id; END",
        "CREATE TRIGGER IF NOT EXISTS chat_attachment_fts_delete AFTER DELETE ON attachments BEGIN DELETE FROM chat_attachment_fts WHERE attachment_id=old.id; END",
        "CREATE TRIGGER IF NOT EXISTS chat_attachment_fts_update AFTER UPDATE OF record_id,filename,media_type ON attachments BEGIN DELETE FROM chat_attachment_fts WHERE attachment_id=old.id; INSERT INTO chat_attachment_fts(attachment_id,record_id,filename,title,tags,media_type) SELECT new.id,new.record_id,new.filename,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),new.media_type FROM records r WHERE r.id=new.record_id; END",
        "CREATE TRIGGER IF NOT EXISTS chat_attachment_record_fts_update AFTER UPDATE OF payload ON records WHEN EXISTS(SELECT 1 FROM attachments WHERE record_id=new.id) BEGIN DELETE FROM chat_attachment_fts WHERE record_id=new.id; INSERT INTO chat_attachment_fts(attachment_id,record_id,filename,title,tags,media_type) SELECT a.id,a.record_id,a.filename,json_extract(new.payload,'$.title'),json_extract(new.payload,'$.tags'),a.media_type FROM attachments a WHERE a.record_id=new.id; END",
    )
    for trigger in triggers:c.execute(trigger)
    # A key wrapper can be installed while restoring or upgrading an existing
    # workspace. Remove any plaintext search rows for that folder in the same
    # transaction as the key insert; query-time filtering alone does not erase
    # sensitive text from SQLite's FTS shadow tables.
    c.execute('''CREATE TRIGGER IF NOT EXISTS chat_private_key_fts_purge
        AFTER INSERT ON chat_folder_keys BEGIN
        INSERT INTO chat_messages_fts(chat_messages_fts) VALUES('delete-all');
        INSERT INTO chat_messages_fts(rowid,content)
            SELECT m.rowid,m.content FROM chat_messages m
            WHERE NOT EXISTS(
                SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk
                    ON fk.folder_id=json_extract(cm.payload,'$.folder')
                WHERE cm.id=m.chat_id
            );
        DELETE FROM chat_info_fts;
        INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary)
            SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),
                COALESCE(json_extract(cm.payload,'$.notes'),''),COALESCE(json_extract(cm.payload,'$.summary'),'')
            FROM records r LEFT JOIN chat_meta cm ON cm.id=r.id
            WHERE r.module='memory' AND json_extract(r.payload,'$.kind')='conversation'
                AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk
                    WHERE fk.folder_id=json_extract(cm.payload,'$.folder'));
        DELETE FROM chat_folder_fts;
        INSERT INTO chat_folder_fts(folder_id,name)
            SELECT f.id,json_extract(f.payload,'$.name') FROM chat_folders f
            WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=f.id);
    END''')
    # Migration v1 copies legacy JSON arrays exactly once and preserves each conversation ID.
    c.execute('INSERT OR IGNORE INTO chat_schema VALUES (1,0)')
    version=c.execute('SELECT version FROM chat_schema WHERE id=1').fetchone()[0]
    if version<1:
        migrate_legacy_records(c)
        c.execute('UPDATE chat_schema SET version=1 WHERE id=1')
        version=1
    if version<2:
        c.execute("INSERT INTO chat_messages_fts(chat_messages_fts) VALUES('rebuild')")
        c.execute('DELETE FROM chat_info_fts')
        for r in c.execute("SELECT id,payload FROM records WHERE module='memory' AND json_extract(payload,'$.kind')='conversation'"):
            raw=json.loads(r['payload']);meta=c.execute('SELECT payload FROM chat_meta WHERE id=?',(r['id'],)).fetchone()
            m=json.loads(meta[0]) if meta else {}
            c.execute('INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) VALUES (?,?,?,?,?)',(r['id'],raw.get('title',''),raw.get('tags',''),m.get('notes',''),m.get('summary','')))
        c.execute('UPDATE chat_schema SET version=2 WHERE id=1')
        version=2
    if version<3:
        # v3 persists reviewable AI analysis suggestions and includes them in encrypted backup snapshots.
        c.execute('UPDATE chat_schema SET version=3 WHERE id=1')
        version=3
    if version<4:
        # v4 records whether the reviewed generated summary was actually applied.
        c.execute('UPDATE chat_schema SET version=4 WHERE id=1')
        version=4
    if version<5:
        # v5 fingerprints the stable message sources used by generated summaries.
        c.execute('UPDATE chat_schema SET version=5 WHERE id=1')
        version=5
    if version<6:
        # v6 indexes supported attachment metadata for conversation-scoped FTS search.
        c.execute('DELETE FROM chat_attachment_fts')
        c.execute('''INSERT INTO chat_attachment_fts(attachment_id,record_id,filename,title,tags,media_type)
            SELECT a.id,a.record_id,a.filename,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),a.media_type
            FROM attachments a JOIN records r ON r.id=a.record_id''')
        c.execute('UPDATE chat_schema SET version=6 WHERE id=1')
        version=6
    if version<7:
        # v7 excludes protected message bodies and metadata from plaintext FTS indexes.
        c.execute('DROP TRIGGER IF EXISTS chat_messages_fts_insert')
        c.execute('DROP TRIGGER IF EXISTS chat_messages_fts_delete')
        c.execute('DROP TRIGGER IF EXISTS chat_messages_fts_update')
        for trigger in ('chat_folder_fts_insert','chat_folder_fts_update','chat_records_fts_insert','chat_records_fts_update','chat_meta_fts_insert','chat_meta_fts_update'):
            c.execute(f'DROP TRIGGER IF EXISTS {trigger}')
        c.execute("CREATE TRIGGER chat_messages_fts_insert AFTER INSERT ON chat_messages BEGIN INSERT INTO chat_messages_fts(rowid,content) SELECT new.rowid,new.content WHERE NOT EXISTS(SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk ON fk.folder_id=json_extract(cm.payload,'$.folder') WHERE cm.id=new.chat_id); END")
        c.execute("CREATE TRIGGER chat_messages_fts_delete AFTER DELETE ON chat_messages BEGIN INSERT INTO chat_messages_fts(chat_messages_fts,rowid,content) SELECT 'delete',old.rowid,old.content WHERE NOT EXISTS(SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk ON fk.folder_id=json_extract(cm.payload,'$.folder') WHERE cm.id=old.chat_id); END")
        c.execute("CREATE TRIGGER chat_messages_fts_update AFTER UPDATE OF content ON chat_messages BEGIN INSERT INTO chat_messages_fts(chat_messages_fts,rowid,content) SELECT 'delete',old.rowid,old.content WHERE NOT EXISTS(SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk ON fk.folder_id=json_extract(cm.payload,'$.folder') WHERE cm.id=old.chat_id); INSERT INTO chat_messages_fts(rowid,content) SELECT new.rowid,new.content WHERE NOT EXISTS(SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk ON fk.folder_id=json_extract(cm.payload,'$.folder') WHERE cm.id=new.chat_id); END")
        c.execute("CREATE TRIGGER chat_folder_fts_insert AFTER INSERT ON chat_folders BEGIN INSERT INTO chat_folder_fts(folder_id,name) SELECT new.id,json_extract(new.payload,'$.name') WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys WHERE folder_id=new.id); END")
        c.execute("CREATE TRIGGER chat_folder_fts_update AFTER UPDATE OF payload ON chat_folders BEGIN DELETE FROM chat_folder_fts WHERE folder_id=old.id; INSERT INTO chat_folder_fts(folder_id,name) SELECT new.id,json_extract(new.payload,'$.name') WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys WHERE folder_id=new.id); END")
        c.execute("CREATE TRIGGER chat_records_fts_insert AFTER INSERT ON records WHEN new.module='memory' AND json_extract(new.payload,'$.kind')='conversation' BEGIN INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) VALUES(new.id,json_extract(new.payload,'$.title'),json_extract(new.payload,'$.tags'),'',''); END")
        c.execute("CREATE TRIGGER chat_records_fts_update AFTER UPDATE OF payload ON records WHEN old.module='memory' OR new.module='memory' BEGIN DELETE FROM chat_info_fts WHERE chat_id=old.id; INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),COALESCE(json_extract(cm.payload,'$.notes'),''),COALESCE(json_extract(cm.payload,'$.summary'),'') FROM records r LEFT JOIN chat_meta cm ON cm.id=r.id WHERE r.id=new.id AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=json_extract(cm.payload,'$.folder')); END")
        c.execute("CREATE TRIGGER chat_meta_fts_insert AFTER INSERT ON chat_meta BEGIN DELETE FROM chat_info_fts WHERE chat_id=new.id; INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),json_extract(new.payload,'$.notes'),json_extract(new.payload,'$.summary') FROM records r WHERE r.id=new.id AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=json_extract(new.payload,'$.folder')); END")
        c.execute("CREATE TRIGGER chat_meta_fts_update AFTER UPDATE OF payload ON chat_meta BEGIN DELETE FROM chat_info_fts WHERE chat_id=new.id; INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),json_extract(new.payload,'$.notes'),json_extract(new.payload,'$.summary') FROM records r WHERE r.id=new.id AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=json_extract(new.payload,'$.folder')); END")
        c.execute("INSERT INTO chat_messages_fts(chat_messages_fts) VALUES('delete-all')")
        c.execute("INSERT INTO chat_messages_fts(rowid,content) SELECT m.rowid,m.content FROM chat_messages m WHERE NOT EXISTS(SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk ON fk.folder_id=json_extract(cm.payload,'$.folder') WHERE cm.id=m.chat_id)")
        c.execute('DELETE FROM chat_info_fts')
        c.execute("INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary) SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),COALESCE(json_extract(cm.payload,'$.notes'),''),COALESCE(json_extract(cm.payload,'$.summary'),'') FROM records r LEFT JOIN chat_meta cm ON cm.id=r.id WHERE r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=json_extract(cm.payload,'$.folder'))")
        c.execute('DELETE FROM chat_folder_fts')
        c.execute("INSERT INTO chat_folder_fts(folder_id,name) SELECT f.id,json_extract(f.payload,'$.name') FROM chat_folders f WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys k WHERE k.folder_id=f.id)")
        c.execute('UPDATE chat_schema SET version=7 WHERE id=1')

@contextmanager
def store(write=False):
    with sp.db() as c:
        ensure_tables(c)
        if write:
            # Commit any lazy schema migration before taking the operation lock.
            c.commit()
            c.execute('BEGIN IMMEDIATE')
        yield c
        # Private conversation titles/tags live in the encrypted payload copy.
        # This also upgrades legacy plaintext metadata once its folder key is
        # available, without attempting a destructive or unauthenticated rewrite.
        for row in c.execute("SELECT r.id,r.payload,cm.payload AS metadata FROM records r JOIN chat_meta cm ON cm.id=r.id WHERE r.module='memory'").fetchall():
            try:
                private_meta=json.loads(row['metadata']);folder_id=private_meta.get('folder','')
                if not folder_id or not folder_is_key_protected(c,folder_id) or chat_private.cached_unlocked_key(protected_folder_ancestor(c,folder_id)) is None:continue
                payload=json.loads(row['payload'])
                if 'private_metadata' in payload:continue
                secret=json.dumps({'title':payload.get('title',''),'tags':payload.get('tags','')},ensure_ascii=False)
                payload['private_metadata']=protect_private_json(c,folder_id,f'record-metadata:{row["id"]}',secret)
                payload['title']='Private conversation';payload['tags']=''
                c.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(payload,ensure_ascii=False),row['id']))
            except (ValueError,TypeError,HTTPException):
                # A locked folder stays inaccessible; malformed rows are not
                # rewritten here and remain subject to normal recovery checks.
                continue
        # Keep only routing flags in plaintext; all other per-chat metadata is
        # encrypted under the same folder key as its canonical messages.
        for row in c.execute('SELECT id,payload FROM chat_meta').fetchall():
            try:
                payload=json.loads(row['payload']);folder_id=payload.get('folder','')
                if 'private_payload' in payload or not folder_id or not folder_is_key_protected(c,folder_id) or chat_private.cached_unlocked_key(protected_folder_ancestor(c,folder_id)) is None:continue
                public={key:payload.get(key,default) for key,default in (('folder',''),('archived',False),('deleted',False))}
                secret={key:value for key,value in payload.items() if key not in public}
                public['private_payload']=protect_private_json(c,folder_id,f'chat-meta:{row["id"]}',json.dumps(secret,ensure_ascii=False))
                c.execute('UPDATE chat_meta SET payload=? WHERE id=?',(json.dumps(public,ensure_ascii=False),row['id']))
            except (ValueError,TypeError,HTTPException):
                continue
        # Folder labels and instructions follow the same at-rest boundary; the
        # parent link stays visible so SQLite can maintain the folder tree.
        for row in c.execute('SELECT id,payload FROM chat_folders').fetchall():
            try:
                payload=json.loads(row['payload'])
                protected_id=protected_folder_ancestor(c,row['id'])
                if not protected_id:continue
                # Purge any legacy folder label from FTS as soon as its
                # ancestry is protected, even while that key is locked.
                c.execute('DELETE FROM chat_folder_fts WHERE folder_id=?',(row['id'],))
                if 'private_payload' in payload or chat_private.cached_unlocked_key(protected_id) is None:continue
                secret={key:value for key,value in payload.items() if key!='parent'}
                public={'parent':payload.get('parent',''),'private_payload':protect_private_json(c,row['id'],f'folder-meta:{row["id"]}',json.dumps(secret,ensure_ascii=False))}
                c.execute('UPDATE chat_folders SET payload=? WHERE id=?',(json.dumps(public,ensure_ascii=False),row['id']))
            except (ValueError,TypeError,HTTPException):
                continue

def reveal_private_record_metadata(c,ident,payload):
    if 'private_metadata' not in payload:return payload
    folder_id=meta(c,ident).folder
    if not folder_id:raise HTTPException(409,'Private conversation metadata has no folder association.')
    encoded=reveal_private_json(c,folder_id,f'record-metadata:{ident}',payload['private_metadata'])
    try:secret=json.loads(encoded)
    except (ValueError,TypeError) as exc:raise HTTPException(409,'Private conversation metadata failed validation.') from exc
    if not isinstance(secret,dict) or set(secret)!={'title','tags'} or not all(isinstance(secret[k],str) for k in secret):raise HTTPException(409,'Private conversation metadata failed validation.')
    return {**{key:value for key,value in payload.items() if key!='private_metadata'},**secret}

def read_preferences(c):
    r=c.execute('SELECT payload FROM chat_preferences WHERE id=1').fetchone()
    return ChatPreferences.model_validate_json(r[0]) if r else ChatPreferences()

def inference_context(ident,latest_user):
    """Assemble bounded model history from canonical storage for a saved chat."""
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        rows=c.execute('SELECT message_id,role,content FROM chat_messages WHERE chat_id=? ORDER BY ordinal DESC LIMIT 40',(ident,)).fetchall()[::-1]
        context=[{'role':r['role'],'content':reveal_chat_content(c,item['meta']['folder'],r['message_id'],r['content'])} for r in rows]
        if context and context[-1]=={'role':'user','content':latest_user}:return context
        return context[-39:]+[{'role':'user','content':latest_user}]

def save_ai_suggestion(chat_id,revision,model,source_first,source_last,analysis):
    with store(True) as c:
        item=conversation(c,chat_id,include_messages=False)
        if item['meta']['archived'] or item['meta']['deleted']:raise HTTPException(409,'Restore this conversation before analyzing it.')
        if item['revision']!=revision:raise HTTPException(409,'Conversation changed; reload before accepting AI analysis.')
        ident=str(uuid.uuid4());created=sp.now();payload=analysis.model_dump(mode='json')
        stored_payload=protect_analysis_payload(c,chat_id,ident,payload)
        c.execute('INSERT INTO chat_ai_suggestions(id,chat_id,revision,model,source_first,source_last,payload,status,created,summary_applied) VALUES (?,?,?,?,?,?,?,?,?,0)',(ident,chat_id,revision,model,source_first,source_last,stored_payload,'pending',created))
        return {'id':ident,'chat_id':chat_id,'revision':revision,'model':model,'source_first':source_first,'source_last':source_last,'analysis':payload,'status':'pending','created':created,'summary_applied':False,'summary_outdated':False}

def summary_source_fingerprint(c,chat_id,message_ids):
    if not message_ids:return ''
    chat_meta=meta(c,chat_id)
    values=[]
    for message_id in message_ids:
        row=c.execute('SELECT role,content FROM chat_messages WHERE chat_id=? AND message_id=?',(chat_id,message_id)).fetchone()
        if not row:return ''
        values.append({'id':message_id,'role':row['role'],'content':reveal_chat_content(c,chat_meta.folder,message_id,row['content'])})
    return hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def summary_version_is_outdated(c,chat_id,row,current_revision=None):
    """Compare a saved summary with its source messages, independent of chat metadata revisions."""
    source_ids=read_summary_version_payload(c,row)['source_message_ids']
    fingerprint=summary_source_fingerprint(c,chat_id,source_ids)
    latest_ordinal=c.execute('SELECT MAX(ordinal) FROM chat_messages WHERE chat_id=?',(chat_id,)).fetchone()[0]
    if not fingerprint:return True
    source_fingerprint=read_summary_version_payload(c,row)['source_fingerprint']
    if not source_fingerprint:
        # Legacy summaries lack enough data to distinguish a metadata edit from a
        # source-message edit, so retain the conservative revision-based status.
        return current_revision is not None and row['revision']!=current_revision
    return fingerprint!=source_fingerprint or (latest_ordinal is not None and row['source_last']<latest_ordinal)

@router.get('/chats/{ident}/analysis')
def list_ai_suggestions(ident:str,request:Request):
    voice.guard(request)
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        suggestions=[]
        for r in c.execute('SELECT * FROM chat_ai_suggestions WHERE chat_id=? ORDER BY created DESC LIMIT 20',(ident,)):
            analysis=reveal_analysis_payload(c,r)
            summary_outdated=False
            if r['summary_applied']:
                candidates=c.execute('SELECT * FROM chat_summary_versions WHERE chat_id=? AND revision=? AND model=? AND source_first=? AND source_last=? ORDER BY created DESC',(ident,r['revision'],r['model'],r['source_first'],r['source_last'])).fetchall()
                version=next((candidate for candidate in candidates if read_summary_version_payload(c,candidate)['summary']==analysis.get('summary','')),None)
                summary_outdated=summary_version_is_outdated(c,ident,version,item['revision']) if version else r['revision']!=item['revision']
            actions=[]
            for action in c.execute('SELECT a.task_index,a.record_id FROM chat_ai_task_actions a WHERE a.suggestion_id=? ORDER BY a.task_index',(r['id'],)):
                task_record=sp.unpack(c.execute('SELECT * FROM records WHERE id=?',(action['record_id'],)).fetchone())
                actions.append({'index':action['task_index'],'record_id':action['record_id'],'title':task_record['title']})
            record_actions=[]
            for action in c.execute('SELECT action_kind,item_index,record_id FROM chat_ai_record_actions WHERE suggestion_id=? ORDER BY action_kind,item_index',(r['id'],)):
                record_record=sp.unpack(c.execute('SELECT * FROM records WHERE id=?',(action['record_id'],)).fetchone())
                record_actions.append({'kind':action['action_kind'],'index':action['item_index'],'record_id':record_record['id'],'title':record_record['title']})
            suggestions.append({'id':r['id'],'revision':r['revision'],'model':r['model'],'source_first':r['source_first'],'source_last':r['source_last'],'analysis':analysis,'status':r['status'],'created':r['created'],'summary_applied':bool(r['summary_applied']),'summary_outdated':summary_outdated,'task_actions':actions,'record_actions':record_actions})
        return {'revision':item['revision'],'suggestions':suggestions}

@router.get('/chats/{ident}/summaries')
def list_summary_versions(ident:str,request:Request):
    voice.guard(request)
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        versions=[]
        for r in c.execute('SELECT * FROM chat_summary_versions WHERE chat_id=? ORDER BY created DESC LIMIT 50',(ident,)):
            outdated=summary_version_is_outdated(c,ident,r,item['revision'])
            payload=read_summary_version_payload(c,r)
            versions.append({'id':r['id'],'revision':r['revision'],'model':r['model'],'source_first':r['source_first'],'source_last':r['source_last'],'summary':payload['summary'],'created':r['created'],'outdated':outdated})
        return {'revision':item['revision'],'current_summary':item['meta']['summary'],'versions':versions}

@router.post('/chats/{ident}/summaries/{version_id}/restore')
def restore_summary_version(ident:str,version_id:str,p:SummaryRestoreRequest,request:Request):
    voice.guard(request)
    try:version_id=str(uuid.UUID(version_id))
    except ValueError:raise HTTPException(422,'Summary version ID must be a UUID.')
    with store(True) as c:
        item=conversation(c,ident,include_messages=False)
        if item['meta']['archived'] or item['meta']['deleted']:raise HTTPException(409,'Restore this conversation before restoring a summary version.')
        if item['revision']!=p.revision:raise HTTPException(409,'Conversation changed; reload before restoring a summary.')
        row=c.execute('SELECT * FROM chat_summary_versions WHERE id=? AND chat_id=?',(version_id,ident)).fetchone()
        if not row:raise HTTPException(404,'Summary version not found in this conversation.')
        payload=read_summary_version_payload(c,row)
        meta=Meta.model_validate(item['meta']);meta.summary=payload['summary'];validate_links(c,meta,existing_linked_files=meta.linked_files)
        set_meta(c,ident,meta)
        record=sp.Record(module='memory',kind='conversation',title=item['title'],content='[]',tags=item['tags'],status='archived' if meta.archived or meta.deleted else 'active')
        revision=sp.now();c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(record.model_dump_json(),revision,ident));sp.audit(c,'chat_summary_version_restored','memory',ident)
        return {'revision':revision,'summary':meta.summary,'restored_version_id':version_id}

@router.post('/analysis/{suggestion_id}/tasks/{task_index}',status_code=201)
def apply_task_suggestion(suggestion_id:str,task_index:int,p:ApplyTaskSuggestion,request:Request):
    """Create one explicitly approved, idempotent local task from a reviewed suggestion."""
    voice.guard(request)
    if task_index<0 or task_index>=12:raise HTTPException(422,'Task suggestion index is out of range.')
    try:suggestion_id=str(uuid.UUID(suggestion_id))
    except ValueError:raise HTTPException(422,'Suggestion ID must be a UUID.')
    with store(True) as c:
        row=c.execute('SELECT * FROM chat_ai_suggestions WHERE id=?',(suggestion_id,)).fetchone()
        if not row:raise HTTPException(404,'AI suggestion not found.')
        item=conversation(c,row['chat_id'],include_messages=False)
        if item['meta']['folder'] and folder_is_key_protected(c,item['meta']['folder']):
            raise HTTPException(409,'AI suggestions from protected chats cannot create ordinary Task records yet; protected cross-module record storage is not available.')
        previous=c.execute('SELECT record_id FROM chat_ai_task_actions WHERE suggestion_id=? AND task_index=?',(suggestion_id,task_index)).fetchone()
        if previous:
            return {'created':False,'task':sp.get_record(c,previous['record_id'])}
        if row['status']!='pending':raise HTTPException(409,'Review this suggestion before creating a task.')
        if item['meta']['archived'] or item['meta']['deleted']:raise HTTPException(409,'Restore this conversation before applying suggestions.')
        if item['revision']!=p.revision or row['revision']!=p.revision:raise HTTPException(409,'Conversation changed after this analysis. Generate a fresh suggestion before applying it.')
        analysis=ChatAnalysis.model_validate(reveal_analysis_payload(c,row))
        if task_index>=len(analysis.task_suggestions):raise HTTPException(404,'Task suggestion not found.')
        content=analysis.task_suggestions[task_index].strip()
        if not content:raise HTTPException(422,'Task suggestion is empty.')
        if len(content)>50000:raise HTTPException(422,'Task suggestion exceeds the 50,000 character limit.')
        record=sp.Record(module='workspace',kind='task',title=content[:160],content=content,tags='AI suggestion; reviewable',status='active')
        sp.validate_record(record)
        if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=sp.MAX_RECORDS:raise HTTPException(409,'Record limit reached.')
        record_id=str(uuid.uuid4());created=sp.now()
        c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(record_id,'workspace',record.model_dump_json(),created,created))
        c.execute('INSERT INTO chat_ai_task_actions VALUES (?,?,?,?)',(suggestion_id,task_index,record_id,created))
        sp.audit(c,'chat_ai_task_suggestion_applied','workspace',record_id)
        return {'created':True,'task':sp.get_record(c,record_id)}

@router.post('/analysis/{suggestion_id}/records/{action_kind}/{item_index}',status_code=201)
def apply_memory_or_knowledge_suggestion(suggestion_id:str,action_kind:Literal['memory','knowledge'],item_index:int,p:ApplyRecordSuggestion,request:Request):
    """Create one explicitly reviewed local Memory or Knowledge record, idempotently."""
    voice.guard(request)
    if item_index<0 or item_index>=12:raise HTTPException(422,'Suggestion index is out of range.')
    try:suggestion_id=str(uuid.UUID(suggestion_id))
    except ValueError:raise HTTPException(422,'Suggestion ID must be a UUID.')
    with store(True) as c:
        row=c.execute('SELECT * FROM chat_ai_suggestions WHERE id=?',(suggestion_id,)).fetchone()
        if not row:raise HTTPException(404,'AI suggestion not found.')
        item=conversation(c,row['chat_id'],include_messages=False)
        if item['meta']['folder'] and folder_is_key_protected(c,item['meta']['folder']):
            raise HTTPException(409,'AI suggestions from protected chats cannot create ordinary Memory or Knowledge records yet; protected cross-module record storage is not available.')
        previous=c.execute('SELECT record_id FROM chat_ai_record_actions WHERE suggestion_id=? AND action_kind=? AND item_index=?',(suggestion_id,action_kind,item_index)).fetchone()
        if previous:
            return {'created':False,'record':sp.get_record(c,previous['record_id'])}
        if row['status']!='pending':raise HTTPException(409,'Review this suggestion before creating a record.')
        if item['meta']['archived'] or item['meta']['deleted']:raise HTTPException(409,'Restore this conversation before applying suggestions.')
        if item['revision']!=p.revision or row['revision']!=p.revision:raise HTTPException(409,'Conversation changed after this analysis. Generate a fresh suggestion before applying it.')
        analysis=ChatAnalysis.model_validate(reveal_analysis_payload(c,row))
        suggestions=analysis.memory_suggestions if action_kind=='memory' else analysis.knowledge_suggestions
        if item_index>=len(suggestions):raise HTTPException(404,'Suggestion not found.')
        content=suggestions[item_index].strip()
        if not content:raise HTTPException(422,'Suggestion is empty.')
        if len(content)>50000:raise HTTPException(422,'Suggestion exceeds the 50,000 character limit.')
        module='memory' if action_kind=='memory' else 'knowledge';kind='fact' if action_kind=='memory' else 'note'
        record=sp.Record(module=module,kind=kind,title=content[:160],content=content,tags='AI suggestion; reviewed',status='active')
        sp.validate_record(record)
        if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=sp.MAX_RECORDS:raise HTTPException(409,'Record limit reached.')
        record_id=str(uuid.uuid4());created=sp.now()
        c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(record_id,module,record.model_dump_json(),created,created))
        c.execute('INSERT INTO chat_ai_record_actions VALUES (?,?,?,?,?)',(suggestion_id,action_kind,item_index,record_id,created))
        sp.audit(c,'chat_ai_record_suggestion_applied',module,record_id)
        return {'created':True,'record':sp.get_record(c,record_id)}

@router.post('/analysis/{suggestion_id}/decision')
def decide_ai_suggestion(suggestion_id:str,p:AnalysisDecision,request:Request):
    voice.guard(request)
    with store(True) as c:
        row=c.execute('SELECT * FROM chat_ai_suggestions WHERE id=?',(suggestion_id,)).fetchone()
        if not row:raise HTTPException(404,'AI suggestion not found.')
        item=conversation(c,row['chat_id'],include_messages=False)
        if row['status']!='pending':
            if row['status']==('accepted' if p.action=='accept' else 'dismissed'):return {'status':row['status'],'revision':item['revision'],'summary_applied':bool(row['summary_applied'])}
            raise HTTPException(409,'This suggestion already has a different decision.')
        if item['revision']!=p.revision or row['revision']!=p.revision:raise HTTPException(409,'Conversation changed after this analysis. Generate a fresh suggestion before applying it.')
        now=sp.now()
        if p.action=='dismiss':
            c.execute("UPDATE chat_ai_suggestions SET status='dismissed' WHERE id=?",(suggestion_id,))
            return {'status':'dismissed','revision':item['revision'],'summary_applied':False}
        analysis=ChatAnalysis.model_validate(reveal_analysis_payload(c,row));title=analysis.title if p.apply_title else item['title'];tags=', '.join(analysis.tags)[:200] if p.apply_tags else item['tags'];m=Meta.model_validate(item['meta'])
        if p.apply_folder:
            if not analysis.folder_suggestion.strip():raise HTTPException(422,'This suggestion has no folder to apply.')
            candidates=[r['id'] for r in c.execute('SELECT id,payload FROM chat_folders') if folder(c,r['id']).name.casefold()==analysis.folder_suggestion.strip().casefold()]
            if len(candidates)!=1:raise HTTPException(409,'The suggested folder must match exactly one existing folder. Create or rename the folder, then generate a fresh suggestion.')
            m.folder=candidates[0]
        summary_version_id=''
        if p.apply_summary:
            m.summary=analysis.summary;summary_version_id=str(uuid.uuid4())
        validate_links(c,m,existing_linked_files=unchanged_private_linked_files(c,item['meta']['folder'],m.folder,item['meta']['linked_files']))
        record=sp.Record(module='memory',kind='conversation',title=title,content='[]',tags=tags,status='archived' if m.archived else 'active')
        c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(record.model_dump_json(),now,row['chat_id']))
        set_meta(c,row['chat_id'],m)
        if summary_version_id:
            source_ids=[r['message_id'] for r in c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal',(row['chat_id'],row['source_first'],row['source_last']))]
            fingerprint=summary_source_fingerprint(c,row['chat_id'],source_ids)
            stored_ids,stored_summary,stored_fingerprint=store_summary_version_payload(c,row['chat_id'],summary_version_id,m.summary,source_ids,fingerprint)
            c.execute('INSERT INTO chat_summary_versions(id,chat_id,revision,model,source_first,source_last,source_message_ids,summary,created,source_fingerprint) VALUES (?,?,?,?,?,?,?,?,?,?)',(summary_version_id,row['chat_id'],now,row['model'],row['source_first'],row['source_last'],stored_ids,stored_summary,now,stored_fingerprint))
        c.execute("UPDATE chat_ai_suggestions SET status='accepted',summary_applied=?,revision=? WHERE id=?",(int(p.apply_summary),now,suggestion_id));sp.audit(c,'chat_ai_suggestion_accepted','memory',row['chat_id'])
        return {'status':'accepted','revision':now,'title':title,'tags':tags,'meta':m.model_dump(mode='json'),'summary_applied':bool(p.apply_summary),'summary_version_id':summary_version_id}

def remember_completed_response(request_id:str,chat_id:str,result:dict)->None:
    """Keep same-process idempotency in bounded memory, never in SQLite."""
    if request_id in _REVOKED_INFERENCE_RECOVERY:
        _REVOKED_INFERENCE_RECOVERY.discard(request_id)
        return
    if not request_id or not chat_id or not isinstance(result,dict) or not isinstance(result.get('reply'),str):return
    encoded=json.dumps(result,ensure_ascii=False)
    if len(encoded.encode('utf-8'))>COMPLETED_RESPONSE_MAX_BYTES:return
    now=time.monotonic()
    for ident,(expires,_,_) in tuple(_COMPLETED_RESPONSE_CACHE.items()):
        if expires<=now:_COMPLETED_RESPONSE_CACHE.pop(ident,None)
    _COMPLETED_RESPONSE_CACHE.pop(request_id,None)
    while len(_COMPLETED_RESPONSE_CACHE)>=COMPLETED_RESPONSE_CACHE_LIMIT:
        _COMPLETED_RESPONSE_CACHE.pop(next(iter(_COMPLETED_RESPONSE_CACHE)))
    _COMPLETED_RESPONSE_CACHE[request_id]=(now+COMPLETED_RESPONSE_CACHE_TTL,chat_id,dict(result))


def completed_response_in_memory(request_id:str,chat_id:str)->dict|None:
    cached=_COMPLETED_RESPONSE_CACHE.get(request_id)
    if not cached:return None
    expires,owner,result=cached
    if expires<=time.monotonic():
        _COMPLETED_RESPONSE_CACHE.pop(request_id,None)
        return None
    if owner!=chat_id:return None
    return dict(result)


def clear_completed_response_cache(chat_id:str|None=None)->None:
    """Discard volatile reply copies after an autosave preference is revoked."""
    if chat_id is None:
        _COMPLETED_RESPONSE_CACHE.clear()
        return
    for request_id,(_,owner,_) in tuple(_COMPLETED_RESPONSE_CACHE.items()):
        if owner==chat_id:_COMPLETED_RESPONSE_CACHE.pop(request_id,None)


def begin_inference_request(request_id,chat_id,runtime_id,model,provider,user_message_id='',request_input='',explicit_retry=False):
    with store(True) as c:
        item=conversation(c,chat_id,include_messages=False)
        row=c.execute('SELECT * FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        if row and row['chat_id']!=chat_id:raise HTTPException(409,'Request ID is already associated with another conversation.')
        if row and row['status']=='completed':
            encoded=reveal_inference_result(c,item['meta']['folder'],request_id,row['result'])
            completed_result=json.loads(encoded)
            return {'status':'completed','result':completed_result}
        if row and row['status']=='running':
            if row['runtime_id']==runtime_id:raise HTTPException(409,'This inference request is already running.')
            raise HTTPException(409,'This inference request is still running in another Vaikunth runtime.')
        if row and row['status'] in ('interrupted','failed','cancelled') and not explicit_retry:
            raise HTTPException(409,'This request stopped before completion. Use the explicit retry action to run it again.')
        auto_save=auto_save_enabled(c,Meta.model_validate(item['meta']))
        retain_input=bool(auto_save and user_message_id and request_input)
        if user_message_id:
            try:uuid.UUID(user_message_id)
            except ValueError:raise HTTPException(422,'User message ID must be a UUID.')
        now=sp.now()
        _REVOKED_INFERENCE_RECOVERY.discard(request_id)
        stored_input=protect_inference_recovery_input(c,item['meta']['folder'],request_id,request_input) if retain_input else ''
        stored_result=protect_inference_result(c,item['meta']['folder'],request_id,'{}')
        c.execute('INSERT INTO chat_inference_requests(request_id,chat_id,status,runtime_id,model,provider,result,error,created,updated,user_message_id,request_input,base_revision) VALUES (?,?,?,?,?,?,?,\'\',?,?,?,?,?) ON CONFLICT(request_id) DO UPDATE SET status=excluded.status,runtime_id=excluded.runtime_id,model=excluded.model,provider=excluded.provider,result=excluded.result,error=\'\',updated=excluded.updated,user_message_id=excluded.user_message_id,request_input=excluded.request_input,base_revision=excluded.base_revision',(request_id,chat_id,'running',runtime_id,model,provider,stored_result,now,now,user_message_id if retain_input else '',stored_input,item['revision']))
        return {'status':'running'}

def cancel_inference_before_start(request_id,chat_id,runtime_id):
    """Persist cancellation when a saved request is stopped during preflight."""
    with store(True) as c:
        item=conversation(c,chat_id,include_messages=False)
        row=c.execute('SELECT chat_id,status,runtime_id FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        if row:
            if row['chat_id']!=chat_id:raise HTTPException(409,'Request ID is already associated with another conversation.')
            if row['status']!='running' or row['runtime_id']!=runtime_id:return {'status':row['status'],'created':False}
            return {'status':'running','created':False}
        now=sp.now()
        protected=protect_inference_result(c,item['meta']['folder'],request_id,'{}')
        error=protect_inference_error(c,item['meta']['folder'],request_id,'Request cancelled before inference began.')
        c.execute("INSERT INTO chat_inference_requests(request_id,chat_id,status,runtime_id,model,provider,result,error,created,updated,user_message_id,request_input,base_revision) VALUES (?,?, 'cancelled',?,'','',?,?,?,?, '', '',?)",
            (request_id,chat_id,runtime_id,protected,error,now,now,item['revision']))
        return {'status':'cancelled','created':True}

def finish_inference_request(request_id,runtime_id,status,result=None,error=''):
    with store(True) as c:
        row=c.execute('SELECT status,runtime_id,request_input,chat_id FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        if not row or row['runtime_id']!=runtime_id or row['status']!='running':return False
        if status!='completed':_REVOKED_INFERENCE_RECOVERY.discard(request_id)
        safe_result=result or {}
        if status=='completed' and not row['request_input'] and isinstance(safe_result,dict):
            # Manual-save requests keep their lifecycle but never retain reply text.
            safe_result={k:v for k,v in safe_result.items() if k in {'request_id','model','provider','duration_ms','usage'}}
            safe_result['content_retained']=False
        serialized=json.dumps(safe_result,ensure_ascii=False)
        chat_meta=meta(c,row['chat_id'])
        serialized=protect_inference_result(c,chat_meta.folder,request_id,serialized)
        stored_error=protect_inference_error(c,chat_meta.folder,request_id,error[:1000])
        c.execute('UPDATE chat_inference_requests SET status=?,result=?,error=?,updated=? WHERE request_id=?',(status,serialized,stored_error,sp.now(),request_id))
        return True

def append_matches_completed_inference(c,chat_id,folder_id,request_id,appended_rows):
    """Only discard recovery input when an idempotent append saved that exact exchange."""
    request=c.execute('SELECT status,user_message_id,request_input,provider,model,result FROM chat_inference_requests WHERE request_id=? AND chat_id=?',(request_id,chat_id)).fetchone()
    if not request or request['status']!='completed' or not request['user_message_id'] or not request['request_input']:
        return False
    try:
        prompt=reveal_inference_recovery_input(c,folder_id,request_id,request['request_input'])
        result=json.loads(reveal_inference_result(c,folder_id,request_id,request['result']))
    except (HTTPException,ValueError,TypeError,UnicodeError):
        return False
    reply=result.get('reply') if isinstance(result,dict) else None
    if not isinstance(reply,str) or not reply.strip():return False
    user_id=request['user_message_id']
    added_user=next((row for row in appended_rows if row[1]==user_id),None)
    assistant=next((row for row in appended_rows if row[3]=='assistant' and row[6]==user_id),None)
    if not assistant or assistant[4]!=reply:return False
    if request['provider'] and assistant[7]!=request['provider']:return False
    if request['model'] and assistant[8]!=request['model']:return False
    if added_user:
        return len(appended_rows)==2 and added_user[3]=='user' and added_user[4]==prompt
    if len(appended_rows)!=1:return False
    saved_user=c.execute('SELECT role,content FROM chat_messages WHERE chat_id=? AND message_id=?',(chat_id,user_id)).fetchone()
    return bool(saved_user and saved_user['role']=='user' and reveal_chat_content(c,folder_id,user_id,saved_user['content'])==prompt)

def interrupt_orphaned_inference_requests(runtime_id):
    with store(True) as c:
        cursor=c.execute("UPDATE chat_inference_requests SET status='interrupted',error='Application restarted while the request was running.',updated=? WHERE status='running' AND runtime_id<>?",(sp.now(),runtime_id))
        return cursor.rowcount

def get_inference_request(request_id,runtime_id):
    with store(True) as c:
        c.execute("UPDATE chat_inference_requests SET status='interrupted',error='Application restarted while the request was running.',updated=? WHERE status='running' AND runtime_id<>?",(sp.now(),runtime_id))
        row=c.execute('SELECT request_id,chat_id,status,model,provider,result,error,created,updated FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        if not row:return None
        chat_meta=meta(c,row['chat_id'])
        encoded=reveal_inference_result(c,chat_meta.folder,request_id,row['result'])
        return {**dict(row),'error':reveal_inference_error(c,chat_meta.folder,request_id,row['error']),'result':json.loads(encoded)}

@router.get('/chats/{ident}/requests')
def list_inference_requests(ident:str,request:Request,metadata_only:bool=False):
    voice.guard(request)
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        rows=c.execute('SELECT request_id,status,model,provider,result,error,created,updated,user_message_id,request_input FROM chat_inference_requests WHERE chat_id=? ORDER BY created DESC LIMIT 25',(ident,)).fetchall()
        requests=[]
        for row in rows:
            record={k:row[k] for k in ('request_id','status','model','provider','created','updated')}
            record['recoverable']=bool(row['request_input'] and row['user_message_id'] and row['status']=='completed')
            record['retryable']=bool(row['request_input'] and row['user_message_id'] and row['provider'] and row['status'] in ('interrupted','failed','cancelled'))
            if not metadata_only:
                record.update(error=reveal_inference_error(c,item['meta']['folder'],row['request_id'],row['error']),result=json.loads(reveal_inference_result(c,item['meta']['folder'],row['request_id'],row['result'])))
            requests.append(record)
        return {'requests':requests}

def prepare_inference_retry(request_id):
    with store(True) as c:
        row=c.execute('SELECT * FROM chat_inference_requests WHERE request_id=?',(request_id,)).fetchone()
        if not row:raise HTTPException(404,'Saved inference request was not found.')
        if not row['provider'] or row['status'] not in ('interrupted','failed','cancelled'):raise HTTPException(409,'Only interrupted, failed, or cancelled requests can be retried.')
        if not row['request_input'] or not row['user_message_id']:raise HTTPException(409,'This request has no retained input; autosave was not enabled when it started.')
        item=conversation(c,row['chat_id'],include_messages=False)
        request_input=reveal_inference_recovery_input(c,item['meta']['folder'],request_id,row['request_input'])
        if item['revision']!=row['base_revision']:raise HTTPException(409,'Conversation changed after this request. Reload and resolve the revision before retrying.')
        user=c.execute('SELECT role,content FROM chat_messages WHERE chat_id=? AND message_id=?',(row['chat_id'],row['user_message_id'])).fetchone()
        if user and (user['role']!='user' or reveal_chat_content(c,item['meta']['folder'],row['user_message_id'],user['content'])!=request_input):raise HTTPException(409,'The stable user message ID points to different content.')
        if user:
            tail=c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? ORDER BY ordinal DESC LIMIT 1',(row['chat_id'],)).fetchone()
            response_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'vaikunth-inference-response:'+request_id))
            if tail and tail['message_id'] not in (row['user_message_id'],response_id):raise HTTPException(409,'Newer messages exist; resolve them before retrying this request.')
        return {'chat_id':row['chat_id'],'model':row['model'],'provider':row['provider'],'user_message_id':row['user_message_id'],'request_input':request_input,'local_only':bool(item['meta']['local_only'] or item['meta']['folder'] or item['meta']['project'] or item['meta']['task'] or item['meta']['linked_files'] or item['meta']['linked_memories'])}

def prepare_local_inference_retry(request_id):
    """Compatibility guard for callers that explicitly require a local retry."""
    saved=prepare_inference_retry(request_id)
    if saved['provider']!='local':raise HTTPException(409,'This request was not sent to a local model.')
    return saved

@router.post('/chats/{ident}/requests/{request_id}/recover')
def recover_inference_request(ident:str,request_id:str,request:Request):
    voice.guard(request)
    try:request_id=str(uuid.UUID(request_id))
    except ValueError:raise HTTPException(422,'Request ID must be a UUID.')
    response_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'vaikunth-inference-response:'+request_id))
    with store(True) as c:
        item=conversation(c,ident,include_messages=False)
        row=c.execute('SELECT * FROM chat_inference_requests WHERE request_id=? AND chat_id=?',(request_id,ident)).fetchone()
        if not row:raise HTTPException(404,'Saved inference request was not found.')
        if row['status']!='completed':raise HTTPException(409,'Only a completed response can be recovered.')
        encoded_result=reveal_inference_result(c,item['meta']['folder'],request_id,row['result'])
        result=json.loads(encoded_result);reply=result.get('reply')
        if not isinstance(reply,str) or not reply.strip():raise HTTPException(409,'The completed request has no recoverable response.')
        assistant=c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,response_id)).fetchone()
        if assistant:return {'recovered':True,'already_saved':True,'conversation':conversation(c,ident,include_messages=False)}
        if not row['request_input'] or not row['user_message_id']:raise HTTPException(409,'This request did not retain recovery input because autosave was not enabled when it started.')
        request_input=reveal_inference_recovery_input(c,item['meta']['folder'],request_id,row['request_input'])
        user=c.execute('SELECT ordinal,role,content FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,row['user_message_id'])).fetchone()
        if user and (user['role']!='user' or reveal_chat_content(c,item['meta']['folder'],row['user_message_id'],user['content'])!=request_input):raise HTTPException(409,'The stable user message ID points to different content.')
        if not user and item['revision']!=row['base_revision']:raise HTTPException(409,'Conversation changed after the request. Reload and resolve the revision before recovery.')
        if user:
            tail=c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? ORDER BY ordinal DESC LIMIT 1',(ident,)).fetchone()
            if tail and tail['message_id'] not in (row['user_message_id'],response_id) and not assistant:raise HTTPException(409,'Newer messages exist; the interrupted reply cannot be inserted safely.')
        count=item['message_count'];now=sp.now()
        if count+(0 if user else 1)+(0 if assistant else 1)>10000:raise HTTPException(409,'Conversation message limit reached; export or branch before recovering.')
        if not user:
            user_content=protect_chat_content(c,item['meta']['folder'],row['user_message_id'],request_input)
            c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created) VALUES (?,?,?,?,?,?)',(ident,row['user_message_id'],count,'user',user_content,now));count+=1
        if not assistant:
            assistant_content=protect_chat_content(c,item['meta']['folder'],response_id,reply)
            c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created,parent_id,provider,model) VALUES (?,?,?,?,?,?,?,?,?)',(ident,response_id,count,'assistant',assistant_content,now,row['user_message_id'],row['provider'],row['model']));m=Meta.model_validate(item['meta']);m.provenance[count]=Provenance(provider=row['provider'] or 'unknown',model=row['model'] or 'unknown');set_meta(c,ident,m)
        raw=sp.get_record(c,ident);record=sp.Record(module='memory',kind='conversation',title=raw['title'],content='[]',tags=raw['tags'],status='active');revision=sp.now();c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(record.model_dump_json(),revision,ident));c.execute("UPDATE chat_inference_requests SET request_input='',updated=? WHERE request_id=?",(revision,request_id));sp.audit(c,'chat_inference_recovered','memory',ident)
        return {'recovered':True,'already_saved':False,'conversation':conversation(c,ident,include_messages=False)}

@router.get('/preferences')
def get_preferences(request:Request):
    voice.guard(request)
    with store() as c:return read_preferences(c)

@router.put('/preferences')
def put_preferences(p:ChatPreferences,request:Request):
    voice.guard(request)
    with store(True) as c:
        c.execute('INSERT INTO chat_preferences VALUES (1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(p.model_dump_json(),))
        if not p.draft_recovery:c.execute('DELETE FROM chat_drafts')
        if not p.auto_save:
            chats=c.execute('SELECT DISTINCT chat_id FROM chat_inference_requests').fetchall()
            for row in chats:
                chat_settings=meta(c,row['chat_id'])
                if not auto_save_enabled(c,chat_settings):clear_request_recovery_content(c,row['chat_id'])
    return p

@router.get('/drafts/{draft_id}')
def get_recovery_draft(draft_id:str,request:Request):
    voice.guard(request)
    validate_draft_id(draft_id)
    with store(True) as c:
        if not read_preferences(c).draft_recovery:return {'content':'','revision':'','current_revision':'','conflict':False}
        row=c.execute('SELECT chat_id,content,revision,folder_id FROM chat_drafts WHERE draft_id=?',(draft_id,)).fetchone()
        if not row:return {'content':'','revision':'','current_revision':'','conflict':False}
        current_revision='';folder_id=row['folder_id'] or ''
        if row['chat_id']:
            item=conversation(c,row['chat_id'],include_messages=False);current_revision=item['revision'];folder_id=item['meta']['folder']
        try:
            if folder_is_key_protected(c,folder_id):
                if row['content'].startswith('private1.'):
                    content=reveal_private_json(c,folder_id,'draft:'+draft_id,row['content'])
                else:
                    content=chat_private.unprotect_recovery_draft(draft_id,row['content'])
                    c.execute('UPDATE chat_drafts SET content=?,folder_id=? WHERE draft_id=?',(protect_private_json(c,folder_id,'draft:'+draft_id,content),folder_id,draft_id))
            else:content=chat_private.unprotect_recovery_draft(draft_id,row['content'])
        except HTTPException:raise
        except (ValueError,RuntimeError,UnicodeError):raise HTTPException(503,'This recovery draft could not be unlocked for the current folder key or Windows account.')
        return {'content':content,'revision':row['revision'],'current_revision':current_revision,'conflict':bool(row['revision'] and current_revision and row['revision']!=current_revision)}

@router.put('/drafts/{draft_id}')
def put_recovery_draft(draft_id:str,p:DraftRecovery,request:Request):
    voice.guard(request)
    validate_draft_id(draft_id)
    with store(True) as c:
        if not read_preferences(c).draft_recovery:raise HTTPException(409,'Enable draft recovery before saving a recovery draft.')
        chat_id=None;current_revision='';folder_id=p.folder_id
        linked_chat=None if p.independent or draft_id=='new' else (p.chat_id if p.chat_id is not None else draft_id)
        if linked_chat:
            item=conversation(c,linked_chat,include_messages=False)
            if item['meta']['deleted'] or item['meta']['archived']:raise HTTPException(409,'Restore this conversation before saving its draft.')
            chat_id=linked_chat;current_revision=item['revision'];folder_id=item['meta']['folder']
            if p.revision and p.revision!=current_revision:raise HTTPException(409,'Conversation revision changed; review the recovered draft before retrying.')
        if folder_id:folder(c,folder_id)
        if not p.content:
            c.execute('DELETE FROM chat_drafts WHERE draft_id=?',(draft_id,))
        else:
            try:stored_content=protect_private_json(c,folder_id,'draft:'+draft_id,p.content) if folder_is_key_protected(c,folder_id) else chat_private.protect_recovery_draft(draft_id,p.content)
            except HTTPException:raise
            except (ValueError,RuntimeError,UnicodeError):raise HTTPException(503,'The current folder key or Windows account could not protect this recovery draft.')
            c.execute('INSERT INTO chat_drafts(draft_id,chat_id,content,revision,updated,folder_id) VALUES (?,?,?,?,?,?) ON CONFLICT(draft_id) DO UPDATE SET chat_id=excluded.chat_id,content=excluded.content,revision=excluded.revision,updated=excluded.updated,folder_id=excluded.folder_id',(draft_id,chat_id,stored_content,current_revision,sp.now(),folder_id))
        return {'saved':bool(p.content),'revision':current_revision}

@router.delete('/drafts/{draft_id}')
def delete_recovery_draft(draft_id:str,request:Request):
    voice.guard(request)
    validate_draft_id(draft_id)
    with store(True) as c:c.execute('DELETE FROM chat_drafts WHERE draft_id=?',(draft_id,))
    return {'deleted':True}

def folder(c,i):
    r=c.execute('SELECT payload FROM chat_folders WHERE id=?',(i,)).fetchone()
    if not r: raise HTTPException(404,'Folder not found.')
    payload=json.loads(r[0]);envelope=payload.pop('private_payload',None)
    protected_id=protected_folder_ancestor(c,i)
    if protected_id and chat_private.cached_unlocked_key(protected_id) is None:
        return Folder(name='Private folder (locked)',parent=payload.get('parent',''),color='gray')
    if envelope:
        encoded=reveal_private_json(c,i,f'folder-meta:{i}',envelope)
        try:secret=json.loads(encoded)
        except (ValueError,TypeError) as exc:raise HTTPException(409,'Protected folder metadata failed validation.') from exc
        if not isinstance(secret,dict) or 'parent' in secret:raise HTTPException(409,'Protected folder metadata failed validation.')
        payload.update(secret)
    return Folder.model_validate(payload)

def set_folder(c,i,value):
    payload=value.model_dump(mode='json')
    if folder_is_key_protected(c,i):
        secret={key:item for key,item in payload.items() if key!='parent'}
        payload={'parent':value.parent,'private_payload':protect_private_json(c,i,f'folder-meta:{i}',json.dumps(secret,ensure_ascii=False))}
    c.execute('UPDATE chat_folders SET payload=? WHERE id=?',(json.dumps(payload,ensure_ascii=False),i))

def meta(c,i):
    r=c.execute('SELECT payload FROM chat_meta WHERE id=?',(i,)).fetchone()
    if not r:return Meta(archived=sp.get_record(c,i)['status']=='archived')
    payload=json.loads(r[0]);envelope=payload.pop('private_payload',None)
    if envelope:
        folder_id=payload.get('folder','')
        encoded=reveal_private_json(c,folder_id,f'chat-meta:{i}',envelope)
        try:secret=json.loads(encoded)
        except (ValueError,TypeError) as exc:raise HTTPException(409,'Protected conversation metadata failed validation.') from exc
        if not isinstance(secret,dict) or any(key in secret for key in ('folder','archived','deleted')):raise HTTPException(409,'Protected conversation metadata failed validation.')
        payload.update(secret)
    return Meta.model_validate_json(json.dumps(payload,ensure_ascii=False))

def protected_folder_ancestor(c,folder_id):
    current=folder_id;seen=set()
    while current:
        if current in seen or len(seen)>=32:raise HTTPException(409,'Invalid folder ancestry.')
        seen.add(current)
        if c.execute('SELECT 1 FROM chat_folder_keys WHERE folder_id=?',(current,)).fetchone():return current
        row=c.execute('SELECT payload FROM chat_folders WHERE id=?',(current,)).fetchone()
        if not row:raise HTTPException(404,'Folder not found.')
        current=json.loads(row['payload']).get('parent','')
    return ''

def private_folder_key(c,folder_id):
    """Return an unlocked key only for folders with a persisted key envelope."""
    protected_id=protected_folder_ancestor(c,folder_id)
    if not protected_id:return None
    key=chat_private.cached_unlocked_key(protected_id)
    if key is None:raise HTTPException(423,'Unlock this folder before accessing its protected conversation content.')
    return key

def folder_is_key_protected(c,folder_id):
    return bool(folder_id and protected_folder_ancestor(c,folder_id))

def protect_chat_content(c,folder_id,record_id,content):
    key=private_folder_key(c,folder_id) if folder_id else None
    if key is None:return content
    protected_id=protected_folder_ancestor(c,folder_id)
    return chat_private.seal(protected_id,record_id,content.encode('utf-8'),key)

def reveal_chat_content(c,folder_id,record_id,content):
    key=private_folder_key(c,folder_id) if folder_id else None
    if key is None:return content
    protected_id=protected_folder_ancestor(c,folder_id)
    try:return chat_private.unseal(protected_id,record_id,content,key).decode('utf-8')
    except (ValueError,UnicodeError) as exc:raise HTTPException(409,'Protected conversation content failed authentication; restore a verified backup.') from exc

def protect_private_json(c,folder_id,record_id,value):
    key=private_folder_key(c,folder_id) if folder_id else None
    if key is None:return value
    protected_id=protected_folder_ancestor(c,folder_id)
    return 'private1.'+chat_private.seal(protected_id,record_id,value.encode('utf-8'),key)

def reveal_private_json(c,folder_id,record_id,value):
    key=private_folder_key(c,folder_id) if folder_id else None
    if key is None:return value
    if not value.startswith('private1.'):raise HTTPException(409,'Protected recovery data is not encrypted; restore a verified backup or migrate it while the folder is unlocked.')
    protected_id=protected_folder_ancestor(c,folder_id)
    try:return chat_private.unseal(protected_id,record_id,value[9:],key).decode('utf-8')
    except (ValueError,UnicodeError) as exc:raise HTTPException(409,'Protected recovery data failed authentication.') from exc

def chat_meta_folder_id(c,chat_id):
    row=c.execute('SELECT payload FROM chat_meta WHERE id=?',(chat_id,)).fetchone()
    return json.loads(row['payload']).get('folder','') if row else ''

def protect_analysis_payload(c,chat_id,suggestion_id,payload):
    folder_id=chat_meta_folder_id(c,chat_id)
    encoded=json.dumps(payload,ensure_ascii=False,separators=(',',':'))
    return protect_private_json(c,folder_id,f'chat-analysis:{suggestion_id}',encoded)

def reveal_analysis_payload(c,row):
    folder_id=chat_meta_folder_id(c,row['chat_id'])
    value=row['payload']
    record_id=f"chat-analysis:{row['id']}"
    if folder_id and folder_is_key_protected(c,folder_id) and not value.startswith('private1.'):
        # Migrate suggestions written by earlier versions while the folder is unlocked.
        try:json.loads(value)
        except (TypeError,ValueError) as exc:raise HTTPException(409,'Legacy protected analysis data is invalid; restore a verified backup.') from exc
        value=protect_private_json(c,folder_id,record_id,value)
        c.execute('UPDATE chat_ai_suggestions SET payload=? WHERE id=?',(value,row['id']))
        return json.loads(reveal_private_json(c,folder_id,record_id,value))
    try:return json.loads(reveal_private_json(c,folder_id,record_id,value))
    except (TypeError,ValueError) as exc:raise HTTPException(409,'Saved Chat analysis data is invalid; restore a verified backup.') from exc

def store_summary_version_payload(c,chat_id,version_id,summary,source_message_ids,source_fingerprint):
    folder_id=chat_meta_folder_id(c,chat_id)
    if folder_id and folder_is_key_protected(c,folder_id):
        payload=json.dumps({'summary':summary,'source_message_ids':source_message_ids,'source_fingerprint':source_fingerprint},ensure_ascii=False,separators=(',',':'))
        return '[]',protect_private_json(c,folder_id,f'chat-summary:{version_id}',payload),''
    return json.dumps(source_message_ids),summary,source_fingerprint

def read_summary_version_payload(c,row):
    folder_id=chat_meta_folder_id(c,row['chat_id'])
    if folder_id and folder_is_key_protected(c,folder_id):
        record_id=f"chat-summary:{row['id']}"
        if row['summary'].startswith('private1.'):
            try:payload=json.loads(reveal_private_json(c,folder_id,record_id,row['summary']))
            except (TypeError,ValueError) as exc:raise HTTPException(409,'Protected summary history failed validation.') from exc
            if not isinstance(payload,dict) or set(payload)!={'summary','source_message_ids','source_fingerprint'}:raise HTTPException(409,'Protected summary history failed validation.')
            return payload
        # One-time migration of legacy plaintext summary history into the folder envelope.
        try:payload={'summary':row['summary'],'source_message_ids':json.loads(row['source_message_ids']),'source_fingerprint':row['source_fingerprint']}
        except (TypeError,ValueError) as exc:raise HTTPException(409,'Legacy protected summary history is invalid; restore a verified backup.') from exc
        sealed=protect_private_json(c,folder_id,record_id,json.dumps(payload,ensure_ascii=False,separators=(',',':')))
        c.execute("UPDATE chat_summary_versions SET source_message_ids='[]',summary=?,source_fingerprint='' WHERE id=?",(sealed,row['id']))
        return payload
    try:return {'summary':row['summary'],'source_message_ids':json.loads(row['source_message_ids']),'source_fingerprint':row['source_fingerprint']}
    except (TypeError,ValueError) as exc:raise HTTPException(409,'Summary history failed validation.') from exc

def protect_inference_recovery_input(c,folder_id,request_id,value):
    """Seal opted-in retry input with the same folder key as protected messages."""
    if not value:return ''
    if folder_id and folder_is_key_protected(c,folder_id):
        return protect_private_json(c,folder_id,f"inference-input:{request_id}",value)
    return chat_private.protect_inference_recovery_input(request_id,value)

def reveal_inference_recovery_input(c,folder_id,request_id,stored):
    """Read legacy device-protected inputs and upgrade protected rows in place."""
    if not stored:return ''
    if folder_id and folder_is_key_protected(c,folder_id):
        if stored.startswith('private1.'):
            return reveal_private_json(c,folder_id,f"inference-input:{request_id}",stored)
        try:value=chat_private.unprotect_inference_recovery_input(request_id,stored)
        except (ValueError,UnicodeError) as exc:raise HTTPException(409,'Retained inference recovery input cannot be decrypted or validated.') from exc
        sealed=protect_private_json(c,folder_id,f"inference-input:{request_id}",value)
        c.execute('UPDATE chat_inference_requests SET request_input=? WHERE request_id=? AND request_input=?',(sealed,request_id,stored))
        return value
    if stored.startswith('private1.'):
        raise HTTPException(409,'Protected inference recovery input has no matching protected conversation scope; restore a verified backup.')
    try:return chat_private.unprotect_inference_recovery_input(request_id,stored)
    except (ValueError,UnicodeError) as exc:raise HTTPException(409,'Retained inference recovery input cannot be decrypted or validated.') from exc

def protect_inference_result(c,folder_id,request_id,value):
    if folder_id and folder_is_key_protected(c,folder_id):
        return protect_private_json(c,folder_id,f"inference:{request_id}",value)
    protected=chat_private.protect_inference_recovery_result(request_id,value)
    return protect_private_json(c,folder_id,f"inference:{request_id}",protected)

def reveal_inference_result(c,folder_id,request_id,value):
    encoded=reveal_private_json(c,folder_id,f"inference:{request_id}",value)
    if folder_id and folder_is_key_protected(c,folder_id):return encoded
    try:return chat_private.unprotect_inference_recovery_result(request_id,encoded)
    except (ValueError,UnicodeError) as exc:raise HTTPException(409,'Retained inference response cannot be decrypted or validated.') from exc

def protect_inference_error(c,folder_id,request_id,value):
    return protect_private_json(c,folder_id,f"inference-error:{request_id}",value or '')

def reveal_inference_error(c,folder_id,request_id,value):
    if not folder_id or not folder_is_key_protected(c,folder_id):return value or ''
    if not value:return ''
    record_id=f"inference-error:{request_id}"
    if value.startswith('private1.'):
        return reveal_private_json(c,folder_id,record_id,value)
    # Older releases retained provider errors as plaintext. Seal on the first
    # authorized read and return the existing diagnostic to the caller.
    sealed=protect_inference_error(c,folder_id,request_id,value)
    c.execute('UPDATE chat_inference_requests SET error=? WHERE request_id=?',(sealed,request_id))
    return value

def conversation(c,i,include_messages=True):
    r=sp.get_record(c,i)
    if r['module']!='memory' or r['kind']!='conversation': raise HTTPException(404,'Conversation not found.')
    chat_meta=meta(c,i)
    # Locking protects the whole private record, including titles and metadata.
    # Do not let metadata-only callers bypass the folder key requirement.
    if chat_meta.folder and folder_is_key_protected(c,chat_meta.folder):
        private_folder_key(c,chat_meta.folder)
    count=c.execute('SELECT COUNT(*) FROM chat_messages WHERE chat_id=?',(i,)).fetchone()[0]
    messages=[]
    if include_messages:
        messages=[dict(id=m['message_id'],created=m['created'],role=m['role'],content=reveal_chat_content(c,chat_meta.folder,m['message_id'],m['content']),parent_id=m['parent_id'],provider=m['provider'],model=m['model']) for m in c.execute('SELECT * FROM chat_messages WHERE chat_id=? ORDER BY ordinal',(i,))]
    if chat_meta.bookmarks:
        legacy_ids=[x[0] for x in c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? AND ordinal IN ('+','.join('?' for _ in chat_meta.bookmarks)+')',(i,*chat_meta.bookmarks)).fetchall()]
        chat_meta.bookmark_ids=list(dict.fromkeys([*chat_meta.bookmark_ids,*legacy_ids]))
    return {**r,'content':json.dumps([{'role':m['role'],'content':m['content']} for m in messages],ensure_ascii=False) if include_messages else '[]','messages':messages,'message_count':count,'meta':chat_meta.model_dump(mode='json'),'revision':r['updated']}

def validate_links(c,m,*,existing_linked_files=()):
    if m.auto_model and not m.local_only:
        raise HTTPException(422,'Automatic model selection requires the conversation to be local-only.')
    if m.preferred_model:
        from backend.ai_setup import valid_model
        valid_model(m.preferred_model)
    if m.folder: folder(c,m.folder)
    # Managed file bytes and extracted record text are protected by the
    # application attachment key, not by a private folder key. Do not let a
    # private chat create a plaintext cross-reference to those records until
    # folder-key attachment encryption and migration are available.
    if set(m.linked_files)-set(existing_linked_files) and m.folder and folder_is_key_protected(c,m.folder):
        raise HTTPException(409,'Managed attachments are not yet encrypted with the private-folder key. Remove linked files or use an unprotected folder.')
    for key,kind in [('project','project'),('task','task')]:
        i=getattr(m,key)
        if i:
            r=sp.get_record(c,i)
            if r['module']!='workspace' or r['kind']!=kind or r['status']=='archived': raise HTTPException(422,'Invalid workspace link.')
    for key,module,kinds in [('linked_files','knowledge',('document','note','source')),('linked_memories','memory',('fact','experience','preference','procedure'))]:
        ids=getattr(m,key)
        if len(set(ids))!=len(ids):raise HTTPException(422,'Duplicate reference.')
        for i in ids:
            r=sp.get_record(c,i)
            if r['module']!=module or r['kind'] not in kinds or r['status']=='archived':raise HTTPException(422,'Invalid chat reference.')
    if m.archived and m.deleted: raise HTTPException(422,'Restore or archive, not both.')

def unchanged_private_linked_files(c,old_folder,new_folder,linked_files):
    """Allow legacy file references only when a chat stays in the same key scope."""
    old_scope=protected_folder_ancestor(c,old_folder) if old_folder else ''
    new_scope=protected_folder_ancestor(c,new_folder) if new_folder else ''
    return linked_files if old_scope and old_scope==new_scope else ()

def validate_marks(m,messages):
    if len(set(m.bookmarks))!=len(m.bookmarks) or any(i<0 or i>=len(messages) for i in m.bookmarks):raise HTTPException(422,'Invalid message bookmark.')
    by_id={(x.id if isinstance(x,Message) else x.get('id','')):(x.role if isinstance(x,Message) else x.get('role')) for x in messages}
    if len(set(m.bookmark_ids))!=len(m.bookmark_ids) or any(ident not in by_id for ident in m.bookmark_ids):raise HTTPException(422,'Invalid stable message bookmark.')
    if any(i<0 or i>=len(messages) or (messages[i].role if isinstance(messages[i],Message) else messages[i]['role'])!='assistant' for i in m.provenance):raise HTTPException(422,'Invalid response provenance.')

def validate_stored_marks(c,ident,m,message_count):
    if len(set(m.bookmarks))!=len(m.bookmarks) or any(i<0 or i>=message_count for i in m.bookmarks):raise HTTPException(422,'Invalid message bookmark.')
    if len(set(m.bookmark_ids))!=len(m.bookmark_ids):raise HTTPException(422,'Invalid stable message bookmark.')
    if m.bookmarks:
        legacy=[]
        for start in range(0,len(m.bookmarks),500):
            page=m.bookmarks[start:start+500]
            rows=c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? AND ordinal IN ('+','.join('?' for _ in page)+')',(ident,*page)).fetchall()
            legacy.extend(r[0] for r in rows)
        m.bookmark_ids=list(dict.fromkeys([*m.bookmark_ids,*legacy]));m.bookmarks=[]
    for start in range(0,len(m.bookmark_ids),500):
        page=m.bookmark_ids[start:start+500]
        rows=c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? AND message_id IN ('+','.join('?' for _ in page)+')',(ident,*page)).fetchall()
        if {r[0] for r in rows}!=set(page):raise HTTPException(422,'Invalid stable message bookmark.')
    if len(m.provenance)>message_count or any(i<0 or i>=message_count for i in m.provenance):raise HTTPException(422,'Invalid response provenance.')
    for start in range(0,len(m.provenance),500):
        page=list(m.provenance)[start:start+500]
        rows=c.execute('SELECT ordinal,role FROM chat_messages WHERE chat_id=? AND ordinal IN ('+','.join('?' for _ in page)+')',(ident,*page)).fetchall()
        if any(r['role']!='assistant' for r in rows) or {r['ordinal'] for r in rows}!=set(page):raise HTTPException(422,'Invalid response provenance.')

def remember_version(c,old):
    m=Meta.model_validate(old['meta'])
    p=VersionContent(messages=old['messages'],bookmarks=m.bookmarks,bookmark_ids=m.bookmark_ids,provenance=m.provenance)
    version_id=str(uuid.uuid4());payload=p.model_dump_json()
    payload=protect_private_json(c,m.folder,version_id,payload)
    c.execute('INSERT INTO chat_versions VALUES (?,?,?,?)',(version_id,old['id'],sp.now(),payload))
    # Bound historical content. A full export is available before editing.
    c.execute('DELETE FROM chat_versions WHERE chat_id=? AND id NOT IN (SELECT id FROM chat_versions WHERE chat_id=? ORDER BY created DESC,id DESC LIMIT 20)',(old['id'],old['id']))


def auto_save_enabled(c,m):
    if m.auto_save=='always':return True
    if m.auto_save=='manual':return False
    return read_preferences(c).auto_save


def clear_request_recovery_content(c,chat_id):
    """Erase opt-in recovery bytes and volatile reply copies after opt-out."""
    chat_meta=meta(c,chat_id)
    rows=c.execute('SELECT request_id,status,request_input,result FROM chat_inference_requests WHERE chat_id=?',(chat_id,)).fetchall()
    changed=False
    for row in rows:
        if row['status']=='running' and row['request_input']:_REVOKED_INFERENCE_RECOVERY.add(row['request_id'])
        try:result=json.loads(reveal_inference_result(c,chat_meta.folder,row['request_id'],row['result']))
        except (HTTPException,TypeError,ValueError):result={}
        if not isinstance(result,dict):result={}
        if row['status']=='completed':
            result={k:v for k,v in result.items() if k in {'request_id','model','provider','duration_ms','usage'}}
            result['content_retained']=False
        encoded=json.dumps(result,ensure_ascii=False)
        encoded=protect_inference_result(c,chat_meta.folder,row['request_id'],encoded)
        if row['request_input'] or encoded!=row['result']:
            c.execute('UPDATE chat_inference_requests SET request_input=\'\',result=?,updated=? WHERE request_id=?',(encoded,sp.now(),row['request_id']))
            changed=True
    if changed:clear_completed_response_cache(chat_id)


def migrate_chat_protection_scope(c,i,previous,next_meta):
    """Atomically re-encrypt one conversation and its private recovery data."""
    old_folder=previous.folder;new_folder=next_meta.folder
    old_scope=protected_folder_ancestor(c,old_folder) if old_folder else ''
    new_scope=protected_folder_ancestor(c,new_folder) if new_folder else ''
    if old_scope==new_scope:return
    if old_scope:private_folder_key(c,old_folder)
    if new_scope:private_folder_key(c,new_folder)
    if previous.linked_files or next_meta.linked_files:
        raise HTTPException(409,'Remove linked attachments before changing a protected conversation scope; attachment-key migration is not available.')
    has_private_attachments=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_attachments'").fetchone()
    if has_private_attachments and c.execute('SELECT 1 FROM private_attachments WHERE chat_id=? LIMIT 1',(i,)).fetchone():
        if not old_scope or not new_scope:
            raise HTTPException(409,'Protected attachments can move only between unlocked protected folders. Remove protected attachments before moving this chat into or out of protected storage.')
        sp.migrate_private_chat_attachments(c,i,old_scope,new_scope,private_folder_key(c,old_folder),private_folder_key(c,new_folder))
    if c.execute("SELECT 1 FROM chat_inference_requests WHERE chat_id=? AND status='running' LIMIT 1",(i,)).fetchone():
        raise HTTPException(409,'Wait for or cancel active inference before changing a protected conversation scope.')
    has_agent_runs=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_agent_runs'").fetchone()
    if has_agent_runs and c.execute('SELECT 1 FROM chat_agent_runs WHERE chat_id=? LIMIT 1',(i,)).fetchone():
        from backend import chat_agents
        chat_agents.migrate_chat_scope(c,i,old_folder,new_folder)
    has_master_steps=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='master_workflow_steps'").fetchone()
    if has_master_steps and c.execute('SELECT 1 FROM master_workflow_steps WHERE chat_id=? LIMIT 1',(i,)).fetchone():
        raise HTTPException(409,'Resolve or remove Master Chat workflow references before changing a protected conversation scope.')
    for table in ('chat_ai_task_actions','chat_ai_record_actions'):
        if c.execute('SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name=?',(table,)).fetchone() and c.execute(f'SELECT 1 FROM {table} a JOIN chat_ai_suggestions s ON s.id=a.suggestion_id WHERE s.chat_id=? LIMIT 1',(i,)).fetchone():
            raise HTTPException(409,'Undo or retain approved derived records before changing a protected conversation scope.')

    for row in c.execute('SELECT rowid,message_id,content FROM chat_messages WHERE chat_id=?',(i,)).fetchall():
        content=reveal_chat_content(c,old_folder,row['message_id'],row['content'])
        stored=protect_chat_content(c,new_folder,row['message_id'],content)
        c.execute('UPDATE chat_messages SET content=? WHERE chat_id=? AND message_id=?',(stored,i,row['message_id']))

    for row in c.execute('SELECT id,payload FROM chat_versions WHERE chat_id=?',(i,)).fetchall():
        payload=reveal_private_json(c,old_folder,row['id'],row['payload'])
        c.execute('UPDATE chat_versions SET payload=? WHERE id=?',(protect_private_json(c,new_folder,row['id'],payload),row['id']))

    for row in c.execute('SELECT * FROM chat_ai_suggestions WHERE chat_id=?',(i,)).fetchall():
        value=reveal_analysis_payload(c,row)
        encoded=json.dumps(value,ensure_ascii=False,separators=(',',':'))
        c.execute('UPDATE chat_ai_suggestions SET payload=? WHERE id=?',(protect_private_json(c,new_folder,f"chat-analysis:{row['id']}",encoded),row['id']))

    for row in c.execute('SELECT * FROM chat_summary_versions WHERE chat_id=?',(i,)).fetchall():
        value=read_summary_version_payload(c,row)
        encoded=json.dumps(value,ensure_ascii=False,separators=(',',':'))
        target=protect_private_json(c,new_folder,f"chat-summary:{row['id']}",encoded) if new_scope else encoded
        if new_scope:c.execute("UPDATE chat_summary_versions SET source_message_ids='[]',summary=?,source_fingerprint='' WHERE id=?",(target,row['id']))
        else:c.execute('UPDATE chat_summary_versions SET source_message_ids=?,summary=?,source_fingerprint=? WHERE id=?',(json.dumps(value['source_message_ids']),value['summary'],value['source_fingerprint'],row['id']))

    for row in c.execute('SELECT request_id,result,error,request_input FROM chat_inference_requests WHERE chat_id=?',(i,)).fetchall():
        value=reveal_inference_result(c,old_folder,row['request_id'],row['result'])
        error=reveal_inference_error(c,old_folder,row['request_id'],row['error'])
        request_input=reveal_inference_recovery_input(c,old_folder,row['request_id'],row['request_input']) if row['request_input'] else ''
        stored_input=protect_inference_recovery_input(c,new_folder,row['request_id'],request_input) if request_input else ''
        c.execute('UPDATE chat_inference_requests SET result=?,error=?,request_input=? WHERE request_id=?',(protect_inference_result(c,new_folder,row['request_id'],value),protect_inference_error(c,new_folder,row['request_id'],error),stored_input,row['request_id']))

    for table in ('chat_append_idempotency','chat_edit_idempotency'):
        for row in c.execute(f'SELECT key,result FROM {table} WHERE chat_id=?',(i,)).fetchall():
            value=reveal_private_json(c,old_folder,f"idempotency:{row['key']}",row['result'])
            c.execute(f'UPDATE {table} SET result=? WHERE key=?',(protect_private_json(c,new_folder,f"idempotency:{row['key']}",value),row['key']))

    for row in c.execute('SELECT draft_id,content,folder_id FROM chat_drafts WHERE chat_id=?',(i,)).fetchall():
        if row['folder_id']!=old_folder:raise HTTPException(409,'A linked recovery draft has a different folder scope; resolve it before migration.')
        content=reveal_private_json(c,old_folder,f"draft:{row['draft_id']}",row['content']) if old_scope else chat_private.unprotect_recovery_draft(row['draft_id'],row['content'])
        stored=protect_private_json(c,new_folder,f"draft:{row['draft_id']}",content) if new_scope else chat_private.protect_recovery_draft(row['draft_id'],content)
        c.execute('UPDATE chat_drafts SET content=?,folder_id=? WHERE draft_id=?',(stored,new_folder,row['draft_id']))

    record=sp.get_record(c,i)
    stored=json.loads(c.execute('SELECT payload FROM records WHERE id=?',(i,)).fetchone()['payload'])
    stored.pop('private_metadata',None)
    stored.update({'title':record['title'],'tags':record['tags'],'status':'archived' if next_meta.archived or next_meta.deleted else 'active'})
    if new_scope:
        secret=json.dumps({'title':record['title'],'tags':record['tags']},ensure_ascii=False)
        stored['title']='Private conversation';stored['tags']=''
        stored['private_metadata']=protect_private_json(c,new_folder,f'record-metadata:{i}',secret)
    c.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(stored,ensure_ascii=False),i))
    clear_completed_response_cache(i)

def set_meta(c,i,m):
    previous=meta(c,i)
    exists=bool(c.execute('SELECT 1 FROM chat_meta WHERE id=?',(i,)).fetchone())
    old_scope=protected_folder_ancestor(c,previous.folder) if previous.folder else ''
    next_scope=protected_folder_ancestor(c,m.folder) if m.folder else ''
    if exists and old_scope!=next_scope and (old_scope or next_scope):migrate_chat_protection_scope(c,i,previous,m)
    preserve_existing_files=unchanged_private_linked_files(c,previous.folder,m.folder,previous.linked_files)
    validate_links(c,m,existing_linked_files=preserve_existing_files)
    payload=m.model_dump(mode='json')
    if m.folder and folder_is_key_protected(c,m.folder):
        public={key:payload[key] for key in ('folder','archived','deleted')}
        secret={key:value for key,value in payload.items() if key not in public}
        public['private_payload']=protect_private_json(c,m.folder,f'chat-meta:{i}',json.dumps(secret,ensure_ascii=False))
        payload=public
    c.execute('INSERT INTO chat_meta VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(i,json.dumps(payload,ensure_ascii=False)))
    if old_scope!=next_scope:c.execute("INSERT INTO chat_messages_fts(chat_messages_fts) VALUES('rebuild')")
    if not auto_save_enabled(c,m):clear_request_recovery_content(c,i)

def save(c,p,i=None):
    if p.meta.bookmarks and p.meta.bookmark_ids:
        live_ids={m.id for m in p.messages if m.id}
        p.meta.bookmark_ids=[ident for ident in p.meta.bookmark_ids if ident in live_ids]
    validate_marks(p.meta,p.messages)
    if len({m.id for m in p.messages if m.id})!=sum(bool(m.id) for m in p.messages):raise HTTPException(422,'Duplicate message ID.')
    r=sp.validate_record(sp.Record(module='memory',kind='conversation',title=p.title,content='[]',tags=p.tags,status='archived' if p.meta.archived or p.meta.deleted else 'active'))
    at=sp.now()
    old=None
    if i:
        old=conversation(c,i)
        if old['revision']!=p.revision: raise HTTPException(409,'Conversation changed elsewhere; reopen before editing.')
        if old['meta']['deleted'] or old['meta']['archived']: raise HTTPException(409,'Restore this conversation before editing.')
    validate_links(c,p.meta,existing_linked_files=unchanged_private_linked_files(c,old['meta']['folder'],p.meta.folder,old['meta']['linked_files']) if old else ())
    if i:
        c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(r.model_dump_json(),at,i))
    else:
        if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=sp.MAX_RECORDS: raise HTTPException(409,'Record limit reached.')
        i=str(uuid.uuid4()); c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(i,'memory',r.model_dump_json(),at,at))
    old_messages=old['messages'] if old else []
    old_by_id={m['id']:m for m in old_messages}
    old_by_order=old_messages
    normalized=[];seen=set()
    for ordinal,m in enumerate(p.messages):
        ident=m.id or (old_by_order[ordinal]['id'] if ordinal<len(old_by_order) and old_by_order[ordinal]['role']==m.role else str(uuid.uuid4()))
        if ident in seen:raise HTTPException(422,'Duplicate message ID.')
        seen.add(ident);prior=old_by_id.get(ident)
        created=m.created or (prior['created'] if prior and prior['content']==m.content else at)
        normalized.append((i,ident,ordinal,m.role,m.content,created,m.parent_id,m.provider,m.model))
    ids={row[1] for row in normalized}
    positions={row[1]:row[2] for row in normalized}
    if any(row[6] and (row[6] not in ids or positions[row[6]]>=row[2]) for row in normalized):raise HTTPException(422,'Message parent must refer to an earlier message in this conversation.')
    if old:
        normalized_by_id={row[1]:row for row in normalized}
        if any(m['id'] not in normalized_by_id or normalized_by_id[m['id']][2]!=ordinal or normalized_by_id[m['id']][3]!=m['role'] or normalized_by_id[m['id']][4]!=m['content'] for ordinal,m in enumerate(old_messages)):
            remember_version(c,old)
        append_only=len(normalized)>=len(old_messages) and all(row[1]==m['id'] and row[2]==n and row[3]==m['role'] and row[4]==m['content'] and row[5]==m['created'] and row[6]==m['parent_id'] and row[7]==m['provider'] and row[8]==m['model'] for n,(row,m) in enumerate(zip(normalized,old_messages)))
    else:append_only=False
    stored_normalized=[(*row[:4],protect_chat_content(c,p.meta.folder,row[1],row[4]),*row[5:]) for row in normalized]
    # Install the scope before message triggers run so private rows never enter FTS,
    # including the first page of a newly created protected conversation.
    set_meta(c,i,p.meta)
    if append_only:
        for row in stored_normalized[len(old_messages):]:
            c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created,parent_id,provider,model) VALUES (?,?,?,?,?,?,?,?,?)',row)
    else:
        c.execute('UPDATE chat_messages SET ordinal=-ordinal-1 WHERE chat_id=?',(i,))
        for row in stored_normalized:
            c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created,parent_id,provider,model) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(chat_id,message_id) DO UPDATE SET ordinal=excluded.ordinal,role=excluded.role,content=excluded.content,created=excluded.created,parent_id=excluded.parent_id,provider=excluded.provider,model=excluded.model',row)
        for prior in old_messages:
            if prior['id'] not in ids:c.execute('DELETE FROM chat_messages WHERE chat_id=? AND message_id=?',(i,prior['id']))
    sp.audit(c,'chat_saved','memory',i)
    return conversation(c,i)

@router.get('/library')
def library(request:Request,query:str='',view:Literal['all','recent','pinned','favorites','unorganized','archived','deleted','projects','tasks','bookmarked']='all',folder_id:str='',project_id:str='',task_id:str='',tag:str='',mode:str=''):
    voice.guard(request)
    if len(query)>500 or any(len(x)>64 for x in (folder_id,project_id,task_id,tag,mode)): raise HTTPException(422,'Invalid filter.')
    with store() as c:
        chats=[]
        for r in c.execute("SELECT id FROM records WHERE module='memory' ORDER BY updated DESC").fetchall():
            try:
                raw=sp.get_record(c,r[0])
                if raw['kind']!='conversation':continue
                item=conversation(c,r[0],include_messages=False)
            except HTTPException as exc:
                if exc.status_code==423:continue
                raise
            m=item['meta']
            if view=='deleted': ok=m['deleted']
            elif view=='archived': ok=m['archived'] and not m['deleted']
            else: ok=not m['archived'] and not m['deleted'] and (view!='pinned' or m['pinned']) and (view!='favorites' or m['favorite']) and (view!='unorganized' or not (m['folder'] or m['project'] or m['task']))
            if not ok or (folder_id and m['folder']!=folder_id) or (view=='projects' and not m['project']) or (view=='tasks' and not m['task']) or (view=='bookmarked' and not (m['bookmarks'] or m['bookmark_ids'])):continue
            if project_id and m['project']!=project_id or task_id and m['task']!=task_id or tag and tag.casefold() not in {x.strip().casefold() for x in item['tags'].split(',')} or mode and m['mode']!=mode:continue
            if query:
                text=(item['title']+' '+item['tags']+' '+m['notes']+' '+m['summary']).casefold()
                if query.casefold() not in text and not c.execute('SELECT 1 FROM chat_messages WHERE chat_id=? AND instr(lower(content),lower(?))>0 LIMIT 1',(r[0],query)).fetchone():continue
            chats.append({k:v for k,v in item.items() if k not in ('content','messages')})
            if view=='bookmarked' and m['bookmark_ids']:
                ids=m['bookmark_ids'];marks=c.execute('SELECT message_id,ordinal,role,content AS excerpt FROM chat_messages WHERE chat_id=? AND message_id IN ('+','.join('?' for _ in ids)+') ORDER BY ordinal',(r[0],*ids)).fetchall()
                chats[-1]['bookmarked_messages']=[dict(id=x['message_id'],ordinal=x['ordinal'],role=x['role'],excerpt=reveal_chat_content(c,m['folder'],x['message_id'],x['excerpt'])[:240]) for x in marks]
        if view=='recent':chats=chats[:20]
        folders=[]
        for r in c.execute('SELECT * FROM chat_folders'):
            value=folder(c,r['id'])
            folders.append({'id':r['id'],**value.model_dump()})
        links=[{k:r[k] for k in ('id','title','kind','module')} for r in sp.search_records(c,['workspace','memory','knowledge'],limit=sp.MAX_RECORDS) if r['status']!='archived' and ((r['module']=='workspace' and r['kind'] in ('project','task')) or r['module']=='knowledge' or r['module']=='memory' and r['kind']!='conversation')]
        collections=[{'id':r['id'],**Collection.model_validate_json(r['payload']).model_dump()} for r in c.execute('SELECT * FROM chat_collections')]
        return {'chats':chats,'folders':folders,'links':links,'collections':collections}

@router.post('/search/rebuild')
def rebuild_search_indexes(request:Request):
    """Rebuild local FTS indexes from canonical saved records."""
    voice.guard(request)
    with store(True) as c:
        c.execute("INSERT INTO chat_messages_fts(chat_messages_fts) VALUES('delete-all')")
        c.execute("INSERT INTO chat_messages_fts(rowid,content) SELECT m.rowid,m.content FROM chat_messages m WHERE NOT EXISTS(SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk ON fk.folder_id=json_extract(cm.payload,'$.folder') WHERE cm.id=m.chat_id)")
        c.execute('DELETE FROM chat_info_fts')
        c.execute("""INSERT INTO chat_info_fts(chat_id,title,tags,notes,summary)
            SELECT r.id,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),
            COALESCE(json_extract(cm.payload,'$.notes'),''),COALESCE(json_extract(cm.payload,'$.summary'),'')
            FROM records r LEFT JOIN chat_meta cm ON cm.id=r.id
            WHERE r.module='memory' AND json_extract(r.payload,'$.kind')='conversation'
            AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=json_extract(cm.payload,'$.folder'))""")
        c.execute('DELETE FROM chat_folder_fts')
        c.execute("INSERT INTO chat_folder_fts(folder_id,name) SELECT f.id,json_extract(f.payload,'$.name') FROM chat_folders f WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys k WHERE k.folder_id=f.id)")
        c.execute('DELETE FROM chat_attachment_fts')
        c.execute('''INSERT INTO chat_attachment_fts(attachment_id,record_id,filename,title,tags,media_type)
            SELECT a.id,a.record_id,a.filename,json_extract(r.payload,'$.title'),json_extract(r.payload,'$.tags'),a.media_type
            FROM attachments a JOIN records r ON r.id=a.record_id''')
        return {'message_indexed':c.execute("SELECT COUNT(*) FROM chat_messages m WHERE NOT EXISTS(SELECT 1 FROM chat_meta cm JOIN chat_folder_keys fk ON fk.folder_id=json_extract(cm.payload,'$.folder') WHERE cm.id=m.chat_id)").fetchone()[0],
                'conversation_indexed':c.execute("SELECT COUNT(*) FROM records r LEFT JOIN chat_meta cm ON cm.id=r.id WHERE r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=json_extract(cm.payload,'$.folder'))").fetchone()[0],
                'folder_indexed':c.execute('SELECT COUNT(*) FROM chat_folders f WHERE NOT EXISTS(SELECT 1 FROM chat_folder_keys k WHERE k.folder_id=f.id)').fetchone()[0],
                'attachment_indexed':c.execute('SELECT COUNT(*) FROM chat_attachment_fts').fetchone()[0]}

@router.get('/search')
def search(request:Request,query:str,offset:int=0,limit:int=30,folder_id:str='',project_id:str='',task_id:str='',tag:str='',mode:str='',model:str='',provider:str='',date_from:str='',date_to:str='',view:Literal['all','pinned','favorites','bookmarked','archived']='all'):
    voice.guard(request)
    if not query.strip() or len(query)>500 or offset<0 or offset>100000 or limit<1 or limit>100 or any(len(x)>64 for x in (folder_id,project_id,task_id,tag,mode,model,provider,date_from,date_to)):
        raise HTTPException(422,'Invalid search query or filter.')
    try:
        if date_from and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date_from) or date.fromisoformat(date_from).isoformat()!=date_from):raise ValueError()
        if date_to and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date_to) or date.fromisoformat(date_to).isoformat()!=date_to):raise ValueError()
        if date_from and date_to and date_from>date_to:raise ValueError()
    except ValueError as exc:
        raise HTTPException(422,'Date filters must be valid YYYY-MM-DD dates, with the start on or before the end.') from exc
    terms=re.findall(r"[\w'-]+",query,flags=re.UNICODE)
    if not terms:raise HTTPException(422,'Search query must contain a word or number.')
    match=' AND '.join('"'+term.replace('"','""')+'"*' for term in terms)
    def allowed(meta,raw,created='',message_model='',message_provider='',is_message=False,message_id='',ordinal=-1):
        if raw.get('kind')!='conversation':return False
        if meta.folder and folder_is_key_protected(c,meta.folder):
            if chat_private.cached_unlocked_key(protected_folder_ancestor(c,meta.folder)) is None:return False
        if view=='archived':
            if not meta.archived or meta.deleted:return False
        elif meta.archived or meta.deleted:return False
        if view=='pinned' and not meta.pinned or view=='favorites' and not meta.favorite or view=='bookmarked' and not (meta.bookmarks or meta.bookmark_ids):return False
        if view=='bookmarked' and is_message and message_id not in meta.bookmark_ids and ordinal not in meta.bookmarks:return False
        if folder_id and meta.folder!=folder_id or project_id and meta.project!=project_id or task_id and meta.task!=task_id or mode and meta.mode!=mode:return False
        if tag and tag.casefold() not in {v.strip().casefold() for v in raw.get('tags','').split(',')}:return False
        selected_model=message_model if is_message else meta.preferred_model
        if model and model.casefold() not in (selected_model or '').casefold() or provider and provider.casefold() not in message_provider.casefold():return False
        if date_from and (not created or created[:10]<date_from) or date_to and (not created or created[:10]>date_to):return False
        return True
    with store() as c:
        # Count every authorized match but retain only the requested prefix.
        # Common terms can match every message in a long conversation.
        page_end=offset+limit;ordered=[];total=0;serial=0;matched_message_chats=set();record_meta_cache={}
        def record_and_meta(row):
            chat_id=row['chat_id']
            cached=record_meta_cache.get(chat_id)
            if cached is None:
                raw=json.loads(row['record'])
                chat_metadata=meta(c,chat_id) if row['metadata'] else Meta()
                cached=(raw,chat_metadata)
                record_meta_cache[chat_id]=cached
            return cached
        def add_result(item):
            nonlocal total,serial
            total+=1
            updated=item.get('updated','') or ''
            key=(item['rank'],tuple(-ord(ch) for ch in updated),serial,item)
            serial+=1
            bisect.insort(ordered,key)
            if len(ordered)>page_end:ordered.pop()
        unfiltered_search=not any((folder_id,project_id,task_id,tag,mode,model,provider,date_from,date_to)) and view=='all'
        message_filter="r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' AND COALESCE(json_extract(cm.payload,'$.archived'),0)=0 AND COALESCE(json_extract(cm.payload,'$.deleted'),0)=0 AND NOT EXISTS(SELECT 1 FROM chat_folder_keys fk WHERE fk.folder_id=json_extract(cm.payload,'$.folder'))"
        message_select='''SELECT m.chat_id,m.message_id,m.ordinal,m.created,m.role,m.model,m.provider,
            snippet(chat_messages_fts,0,'[',']','...',22) AS excerpt,bm25(chat_messages_fts) AS rank,
            r.payload AS record,cm.payload AS metadata
            FROM chat_messages_fts JOIN chat_messages m ON m.rowid=chat_messages_fts.rowid
            JOIN records r ON r.id=m.chat_id LEFT JOIN chat_meta cm ON cm.id=m.chat_id
            WHERE chat_messages_fts MATCH ?'''
        message_total=None
        if unfiltered_search:
            message_total=c.execute(f'''SELECT COUNT(*) FROM chat_messages_fts JOIN chat_messages m ON m.rowid=chat_messages_fts.rowid
                JOIN records r ON r.id=m.chat_id LEFT JOIN chat_meta cm ON cm.id=m.chat_id
                WHERE chat_messages_fts MATCH ? AND {message_filter}''',(match,)).fetchone()[0]
            matched_message_chats={row['chat_id'] for row in c.execute(f'''SELECT DISTINCT m.chat_id FROM chat_messages_fts
                JOIN chat_messages m ON m.rowid=chat_messages_fts.rowid JOIN records r ON r.id=m.chat_id
                LEFT JOIN chat_meta cm ON cm.id=m.chat_id WHERE chat_messages_fts MATCH ? AND {message_filter}''',(match,))}
            # Keep SQL's bounded prefetch order identical to add_result's final
            # tie-breaks. Otherwise an equal-ranked hit from a recently updated
            # conversation can be omitted before Python merges title results.
            rows=c.execute(message_select+f''' AND {message_filter} ORDER BY rank,r.updated DESC,m.created DESC LIMIT ?''',(match,page_end))
        else:
            rows=c.execute(message_select+' ORDER BY rank,m.created DESC',(match,))
        for row in rows:
            raw,chat_meta=record_and_meta(row)
            if not allowed(chat_meta,raw,row['created'],row['model'],row['provider'],is_message=True,message_id=row['message_id'],ordinal=row['ordinal']):continue
            matched_message_chats.add(row['chat_id'])
            add_result({'chat_id':row['chat_id'],'title':raw.get('title','Conversation'),'tags':raw.get('tags',''),'updated':raw.get('updated',''),'meta':chat_meta.model_dump(),'message_id':row['message_id'],'ordinal':row['ordinal'],'role':row['role'],'created':row['created'],'model':row['model'],'provider':row['provider'],'excerpt':row['excerpt'],'kind':'message','rank':row['rank']})
        if message_total is not None:total=message_total
        info_rows=c.execute('''SELECT f.chat_id,
            snippet(chat_info_fts,1,'[',']','…',18) AS title_excerpt,
            snippet(chat_info_fts,2,'[',']','…',18) AS tag_excerpt,
            snippet(chat_info_fts,3,'[',']','…',18) AS notes_excerpt,
            snippet(chat_info_fts,4,'[',']','…',18) AS summary_excerpt,
            bm25(chat_info_fts) AS rank,r.payload AS record,r.updated AS updated,cm.payload AS metadata
            FROM chat_info_fts f JOIN records r ON r.id=f.chat_id LEFT JOIN chat_meta cm ON cm.id=f.chat_id
            WHERE chat_info_fts MATCH ? ORDER BY rank''',(match,))
        for row in info_rows:
            if row['chat_id'] in matched_message_chats:continue
            raw,chat_meta=record_and_meta(row)
            if not allowed(chat_meta,raw,row['updated']):continue
            excerpt=next((row[k] for k in ('title_excerpt','tag_excerpt','notes_excerpt','summary_excerpt') if '[' in (row[k] or '')),(row['title_excerpt'] or raw.get('title','')))
            add_result({'chat_id':row['chat_id'],'title':raw.get('title','Conversation'),'tags':raw.get('tags',''),'updated':row['updated'],'meta':chat_meta.model_dump(),'message_id':'','ordinal':-1,'role':'title','created':row['updated'],'model':chat_meta.preferred_model,'provider':'','excerpt':excerpt,'kind':'conversation','rank':row['rank']})
        # Managed files are searchable only from conversations that explicitly link
        # their knowledge record. Do not expose unrelated attachment metadata.
        has_attachments=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='attachments'").fetchone()
        if has_attachments:
            sql='''SELECT DISTINCT cm.id AS chat_id,r.payload AS record,cm.payload AS metadata,
                    a.filename,json_extract(ar.payload,'$.title') AS file_title,a.media_type,a.created,
                    snippet(chat_attachment_fts,2,'[',']','…',22) AS excerpt,
                    bm25(chat_attachment_fts) AS rank
                    FROM chat_attachment_fts JOIN attachments a ON a.id=chat_attachment_fts.attachment_id
                    JOIN records ar ON ar.id=a.record_id
                    JOIN chat_meta cm ON EXISTS(SELECT 1 FROM json_each(cm.payload,'$.linked_files') lf WHERE lf.value=a.record_id)
                    JOIN records r ON r.id=cm.id
                    WHERE chat_attachment_fts MATCH ? ORDER BY rank'''
            for row in c.execute(sql,(match,)):
                raw,chat_meta=record_and_meta(row)
                if not allowed(chat_meta,raw,row['created']):continue
                add_result({'chat_id':row['chat_id'],'title':raw.get('title','Conversation'),'tags':raw.get('tags',''),'updated':raw.get('updated',''),'meta':chat_meta.model_dump(),'message_id':'','ordinal':-1,'role':'attachment','created':row['created'],'model':chat_meta.preferred_model,'provider':'','excerpt':row['excerpt'] or row['filename']+' · '+(row['file_title'] or '')+' · '+row['media_type'],'kind':'attachment','rank':row['rank']})
        if not any((folder_id,project_id,task_id,tag,mode,model,provider,date_from,date_to)) and view=='all':
            for row in c.execute("SELECT folder_id,snippet(chat_folder_fts,1,'[',']','…',18) AS excerpt,bm25(chat_folder_fts) AS rank FROM chat_folder_fts WHERE chat_folder_fts MATCH ? ORDER BY rank LIMIT 500",(match,)):
                folder_record=c.execute('SELECT payload FROM chat_folders WHERE id=?',(row['folder_id'],)).fetchone()
                if not folder_record:continue
                if folder_is_key_protected(c,row['folder_id']) and chat_private.cached_unlocked_key(protected_folder_ancestor(c,row['folder_id'])) is None:continue
                folder_data=folder(c,row['folder_id'])
                add_result({'chat_id':'','folder_id':row['folder_id'],'title':folder_data.name,'tags':'','updated':'','meta':Meta().model_dump(),'message_id':'','ordinal':-1,'role':'folder','created':'','model':'','provider':'','excerpt':row['excerpt'] or folder_data.name,'kind':'folder','rank':row['rank']-0.5})
        page=[entry[3] for entry in ordered[offset:page_end]]
        return {'query':query,'offset':offset,'limit':limit,'total':total,'results':[{k:v for k,v in item.items() if k!='rank'} for item in page]}

@router.post('/folders',status_code=201)
def create_folder(p:Folder,request:Request):
    voice.guard(request)
    with store(True) as c:
        parent=p.parent; depth=0
        if parent and folder_is_key_protected(c,parent):private_folder_key(c,parent)
        while parent:
            depth+=1
            if depth>=32:raise HTTPException(409,'Folder depth limit reached.')
            parent=folder(c,parent).parent
        if c.execute('SELECT COUNT(*) FROM chat_folders').fetchone()[0]>=1000:raise HTTPException(409,'Folder limit reached.')
        i=str(uuid.uuid4());c.execute('INSERT INTO chat_folders VALUES (?,?)',(i,p.model_dump_json()));set_folder(c,i,p);return {'id':i,**p.model_dump()}

@router.put('/folders/{ident}')
def update_folder(ident:str,p:Folder,request:Request):
    voice.guard(request)
    with store(True) as c:
        folder(c,ident);parent=p.parent;seen={ident}
        protected_ancestor=protected_folder_ancestor(c,ident)
        own_key=bool(c.execute('SELECT 1 FROM chat_folder_keys WHERE folder_id=?',(ident,)).fetchone())
        target_protected=protected_folder_ancestor(c,p.parent) if p.parent else ''
        if target_protected and target_protected!=protected_ancestor:
            raise HTTPException(409,'Moving a folder into a different protected scope requires the protected-content migration workflow.')
        if protected_ancestor and protected_ancestor!=ident and not own_key and target_protected!=protected_ancestor:
            raise HTTPException(409,'Moving any folder outside its protected ancestor requires the protected-content migration workflow.')
        while parent:
            if parent in seen or len(seen)>=32: raise HTTPException(409,'Folder cycle or depth limit.')
            seen.add(parent);parent=folder(c,parent).parent
        rows=[(r['id'],json.loads(r['payload']).get('parent','')) for r in c.execute('SELECT * FROM chat_folders')]
        pending=[(ident,len(seen))]
        while pending:
            node,depth=pending.pop()
            if depth>32:raise HTTPException(409,'Folder move exceeds depth limit.')
            pending.extend((i,depth+1) for i,parent_id in rows if parent_id==node)
        set_folder(c,ident,p);return {'id':ident,**p.model_dump()}

@router.delete('/folders/{ident}')
def delete_folder(ident:str,request:Request):
    voice.guard(request)
    with store(True) as c:
        folder(c,ident)
        if any(json.loads(r[0]).get('parent','')==ident for r in c.execute('SELECT payload FROM chat_folders')) or any(json.loads(r[0]).get('folder','')==ident for r in c.execute('SELECT payload FROM chat_meta')):raise HTTPException(409,'Move chats and subfolders before deleting this folder.')
        if c.execute('SELECT 1 FROM chat_drafts WHERE folder_id=? LIMIT 1',(ident,)).fetchone():raise HTTPException(409,'Clear or move recoverable drafts before deleting this folder.')
        owns_key=bool(c.execute('SELECT 1 FROM chat_folder_keys WHERE folder_id=?',(ident,)).fetchone())
        c.execute('DELETE FROM chat_folders WHERE id=?',(ident,))
    if owns_key:chat_private.lock_folder(ident)
    return {'deleted':True}

@router.put('/folders/{ident}/key-protection')
def configure_folder_key_protection(ident:str,p:FolderProtection,request:Request):
    """Provision key wrappers for an empty folder and protect its metadata."""
    voice.guard(request)
    if p.method in ('passphrase','both') and (not p.passphrase or not p.passphrase.strip()):
        raise HTTPException(422,'A folder passphrase is required for the selected protection method.')
    if p.method in ('dpapi','both') and os.name!='nt':
        raise HTTPException(409,'Windows account protection is available only in the native Windows runtime.')
    with store(True) as c:
        folder(c,ident)
        if c.execute('SELECT 1 FROM chat_folder_keys WHERE folder_id=?',(ident,)).fetchone():
            raise HTTPException(409,'This folder already has key protection configured.')
        if c.execute("SELECT 1 FROM chat_meta WHERE json_extract(payload,'$.folder')=? LIMIT 1",(ident,)).fetchone():
            raise HTTPException(409,'Key protection can only be configured before chats are assigned to this folder.')
        if c.execute('SELECT 1 FROM chat_drafts WHERE folder_id=? LIMIT 1',(ident,)).fetchone():
            raise HTTPException(409,'Clear or move recoverable drafts before configuring folder protection.')
        if any(json.loads(r['payload']).get('parent','')==ident for r in c.execute('SELECT payload FROM chat_folders')):
            raise HTTPException(409,'Key protection can only be configured before subfolders are created.')
        try:
            key,envelope=chat_private.create_key_envelope(ident,passphrase=p.passphrase if p.method in ('passphrase','both') else None,dpapi=p.method in ('dpapi','both'))
            encoded=chat_private.envelope_json(envelope)
        except (ValueError,RuntimeError) as exc:
            raise HTTPException(422,str(exc)) from exc
        c.execute('INSERT INTO chat_folder_keys(folder_id,envelope,created) VALUES (?,?,?)',(ident,encoded,sp.now()))
        c.execute('DELETE FROM chat_folder_fts WHERE folder_id=?',(ident,))
        chat_private.cache_unlocked_key(ident,key)
        return {'folder_id':ident,'key_protection_configured':True,'methods':sorted(envelope['wrappers'].keys()),'message_body_encryption':'AES-256-GCM on new/updated canonical messages','metadata_encryption':'AES-256-GCM for folder labels/instructions, conversation title/tags and per-chat settings; routing links remain plaintext','attachments_encrypted':True,'attachments_encryption':PRIVATE_ATTACHMENT_SCOPE}

@router.post('/folders/{ident}/unlock')
def unlock_folder(ident:str,p:FolderProtection,request:Request):
    voice.guard(request)
    with store() as c:
        folder(c,ident)
        row=c.execute('SELECT envelope FROM chat_folder_keys WHERE folder_id=?',(ident,)).fetchone()
        if not row:raise HTTPException(404,'Folder key protection is not configured.')
        try:
            envelope=json.loads(row['envelope'])
            key=chat_private.unlock_folder_key(ident,envelope,method=p.method,passphrase=p.passphrase)
        except (ValueError,RuntimeError,TypeError) as exc:
            raise HTTPException(403,str(exc)) from exc
        chat_private.cache_unlocked_key(ident,key)
        return {'folder_id':ident,'unlocked':True,'message_body_encryption':'AES-256-GCM on new/updated canonical messages','metadata_encryption':'AES-256-GCM for folder labels/instructions, conversation title/tags and per-chat settings; routing links remain plaintext','attachments_encrypted':True,'attachments_encryption':PRIVATE_ATTACHMENT_SCOPE}

@router.post('/folders/{ident}/lock')
def lock_folder(ident:str,request:Request):
    voice.guard(request)
    with store() as c:
        folder(c,ident)
        protected_id=protected_folder_ancestor(c,ident)
        if protected_id and protected_id!=ident:
            raise HTTPException(409,'This folder inherits protection from an ancestor. Lock the protecting ancestor to close its entire key scope.')
    if protected_id:chat_private.lock_folder(protected_id)
    return {'folder_id':ident,'protection_folder_id':protected_id or '', 'locked':True}

@router.get('/folders/{ident}/key-protection')
def folder_key_protection_status(ident:str,request:Request):
    voice.guard(request)
    with store() as c:
        folder(c,ident)
        row=c.execute('SELECT envelope FROM chat_folder_keys WHERE folder_id=?',(ident,)).fetchone()
        protected_id=protected_folder_ancestor(c,ident)
        if not row and not protected_id:return {'folder_id':ident,'key_protection_configured':False,'protected':False,'protected_by_ancestor':False,'unlocked':False,'message_body_encryption':'not_enabled','metadata_encryption':'not_enabled','attachments_encrypted':False,'attachments_encryption':'No private-folder key is configured.'}
        if not row:
            return {'folder_id':ident,'key_protection_configured':False,'protected':True,'protected_by_ancestor':True,'protection_folder_id':protected_id,'methods':[],'unlocked':chat_private.cached_unlocked_key(protected_id) is not None,'message_body_encryption':'AES-256-GCM on new/updated canonical messages','metadata_encryption':'AES-256-GCM inherited from the protected ancestor; routing links remain plaintext','attachments_encrypted':True,'attachments_encryption':PRIVATE_ATTACHMENT_SCOPE}
        envelope=json.loads(row['envelope'])
        return {'folder_id':ident,'key_protection_configured':True,'protected':True,'protected_by_ancestor':False,'protection_folder_id':ident,'methods':sorted(envelope.get('wrappers',{})),'unlocked':chat_private.cached_unlocked_key(ident) is not None,'message_body_encryption':'AES-256-GCM on new/updated canonical messages','metadata_encryption':'AES-256-GCM for folder labels/instructions, conversation title/tags and per-chat settings; routing links remain plaintext','attachments_encrypted':True,'attachments_encryption':PRIVATE_ATTACHMENT_SCOPE}

@router.post('/chats',status_code=201)
def create_chat(p:Save,request:Request):
    voice.guard(request)
    with store(True) as c:
        fingerprint=hashlib.sha256(json.dumps(p.model_dump(mode='json',exclude={'idempotency_key'}),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
        if p.idempotency_key:
            previous=c.execute('SELECT chat_id,request_hash FROM chat_idempotency WHERE key=?',(p.idempotency_key,)).fetchone()
            if previous:
                existing=conversation(c,previous['chat_id'])
                if previous['request_hash']==fingerprint:return existing
                # A retry after a lost response may include newer draft content. Keep
                # the same canonical chat and apply it with the current revision.
                p=p.model_copy(update={'revision':existing['revision']})
                updated=save(c,p,existing['id'])
                c.execute('UPDATE chat_idempotency SET request_hash=? WHERE key=?',(fingerprint,p.idempotency_key))
                return updated
        result=save(c,p)
        if p.idempotency_key:c.execute('INSERT INTO chat_idempotency VALUES (?,?,?)',(p.idempotency_key,result['id'],fingerprint))
        return result

@router.get('/chats/{ident}')
def get_chat(ident:str,request:Request,include_messages:bool=True):
    voice.guard(request)
    with store() as c:return conversation(c,ident,include_messages=include_messages)

@router.get('/chats/{ident}/messages')
def get_messages(ident:str,request:Request,offset:int=0,limit:int=100):
    voice.guard(request)
    if offset<0 or offset>10_000_000 or not 1<=limit<=200:raise HTTPException(422,'Invalid message page.')
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        rows=c.execute('SELECT message_id,created,role,content,parent_id,provider,model FROM chat_messages WHERE chat_id=? ORDER BY ordinal LIMIT ? OFFSET ?',(ident,limit,offset)).fetchall()
        total=c.execute('SELECT COUNT(*) FROM chat_messages WHERE chat_id=?',(ident,)).fetchone()[0]
        return {'messages':[dict(id=r['message_id'],created=r['created'],role=r['role'],content=reveal_chat_content(c,item['meta']['folder'],r['message_id'],r['content']),parent_id=r['parent_id'],provider=r['provider'],model=r['model']) for r in rows],'offset':offset,'limit':limit,'total':total,'has_more':offset+len(rows)<total,'revision':sp.get_record(c,ident)['updated']}

@router.get('/chats/{ident}/messages/{message_id}')
def get_message(ident:str,message_id:str,request:Request):
    voice.guard(request)
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        row=c.execute('SELECT message_id,ordinal,created,role,content,parent_id,provider,model FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,message_id)).fetchone()
        if not row:raise HTTPException(404,'Message not found in this conversation.')
        total=c.execute('SELECT COUNT(*) FROM chat_messages WHERE chat_id=?',(ident,)).fetchone()[0]
        return {'message':dict(id=row['message_id'],created=row['created'],role=row['role'],content=reveal_chat_content(c,item['meta']['folder'],row['message_id'],row['content']),parent_id=row['parent_id'],provider=row['provider'],model=row['model']),'ordinal':row['ordinal'],'total':total,'revision':sp.get_record(c,ident)['updated']}

@router.patch('/chats/{ident}/messages/{message_id}')
def edit_message(ident:str,message_id:str,p:MessageEdit,request:Request):
    """Edit a user prompt as a new active branch, preserving the prior tail as a version."""
    voice.guard(request)
    fingerprint=hashlib.sha256(json.dumps({'message_id':message_id,'revision':p.revision,'content':p.content},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    with store(True) as c:
        previous=c.execute('SELECT chat_id,request_hash,result FROM chat_edit_idempotency WHERE key=?',(p.idempotency_key,)).fetchone()
        if previous:
            if previous['chat_id']!=ident or previous['request_hash']!=fingerprint:raise HTTPException(409,'Edit idempotency key was reused for a different request.')
            item=conversation(c,ident,include_messages=False)
            encoded=reveal_private_json(c,item['meta']['folder'],f"idempotency:{p.idempotency_key}",previous['result'])
            return json.loads(encoded)
        old=conversation(c,ident)
        if old['revision']!=p.revision:raise HTTPException(409,'Conversation changed elsewhere; reopen before editing.')
        if old['meta']['archived'] or old['meta']['deleted']:raise HTTPException(409,'Restore this conversation before editing.')
        target=c.execute('SELECT ordinal,role,content FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,message_id)).fetchone()
        if not target:raise HTTPException(404,'Message not found in this conversation.')
        target_content=reveal_chat_content(c,old['meta']['folder'],message_id,target['content'])
        if target['role']!='user':raise HTTPException(422,'Only user messages can be edited.')
        if target_content==p.content:
            offset=(target['ordinal']//50)*50;result={'revision':old['revision'],'message_count':old['message_count'],'offset':offset,'messages':old['messages'][offset:offset+50],'meta':old['meta']}
            serialized=protect_private_json(c,old['meta']['folder'],f"idempotency:{p.idempotency_key}",json.dumps(result,ensure_ascii=False))
            c.execute('INSERT INTO chat_edit_idempotency VALUES (?,?,?,?)',(p.idempotency_key,ident,fingerprint,serialized));return result
        remember_version(c,old)
        ordinal=target['ordinal'];m=Meta.model_validate(old['meta'])
        live=c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? AND ordinal<=?',(ident,ordinal)).fetchall();live_ids={r[0] for r in live}
        legacy=c.execute('SELECT message_id FROM chat_messages WHERE chat_id=? AND ordinal IN ('+','.join('?' for _ in m.bookmarks)+')',(ident,*m.bookmarks)).fetchall() if m.bookmarks else []
        m.bookmark_ids=list(dict.fromkeys([*m.bookmark_ids,*(r[0] for r in legacy)]));m.bookmarks=[i for i in m.bookmarks if i<=ordinal];m.bookmark_ids=[i for i in m.bookmark_ids if i in live_ids]
        m.provenance={i:v for i,v in m.provenance.items() if i<ordinal}
        stored_content=protect_chat_content(c,old['meta']['folder'],message_id,p.content)
        c.execute('UPDATE chat_messages SET content=? WHERE chat_id=? AND message_id=?',(stored_content,ident,message_id))
        c.execute('DELETE FROM chat_messages WHERE chat_id=? AND ordinal>?',(ident,ordinal))
        set_meta(c,ident,m);revision=sp.now();c.execute('UPDATE records SET updated=? WHERE id=?',(revision,ident));sp.audit(c,'chat_message_edited','memory',ident)
        count=ordinal+1;offset=(ordinal//50)*50
        rows=c.execute('SELECT message_id,created,role,content,parent_id,provider,model FROM chat_messages WHERE chat_id=? ORDER BY ordinal LIMIT 50 OFFSET ?',(ident,offset)).fetchall()
        messages=[dict(id=r['message_id'],created=r['created'],role=r['role'],content=reveal_chat_content(c,old['meta']['folder'],r['message_id'],r['content']),parent_id=r['parent_id'],provider=r['provider'],model=r['model']) for r in rows]
        result={'revision':revision,'message_count':count,'offset':offset,'messages':messages,'meta':m.model_dump(mode='json')}
        serialized=protect_private_json(c,old['meta']['folder'],f"idempotency:{p.idempotency_key}",json.dumps(result,ensure_ascii=False))
        c.execute('INSERT INTO chat_edit_idempotency VALUES (?,?,?,?)',(p.idempotency_key,ident,fingerprint,serialized))
        return result

@router.put('/chats/{ident}')
def update_chat(ident:str,p:Save,request:Request):
    voice.guard(request)
    with store(True) as c:return save(c,p,ident)

@router.post('/chats/{ident}/messages/append')
def append_messages(ident:str,p:AppendMessages,request:Request):
    voice.guard(request)
    fingerprint=hashlib.sha256(json.dumps(p.model_dump(mode='json',exclude={'idempotency_key'}),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    with store(True) as c:
        previous=c.execute('SELECT chat_id,request_hash,result FROM chat_append_idempotency WHERE key=?',(p.idempotency_key,)).fetchone()
        if previous:
            if previous['chat_id']!=ident or previous['request_hash']!=fingerprint:raise HTTPException(409,'Append idempotency key was reused for a different request.')
            item=conversation(c,ident,include_messages=False)
            encoded=reveal_private_json(c,item['meta']['folder'],f"idempotency:{p.idempotency_key}",previous['result'])
            return json.loads(encoded)
        old=conversation(c,ident,include_messages=False)
        if old['revision']!=p.revision:raise HTTPException(409,'Conversation changed elsewhere; reopen before appending.')
        if old['meta']['archived'] or old['meta']['deleted']:raise HTTPException(409,'Restore this conversation before editing.')
        if old['message_count']!=p.expected_count:raise HTTPException(409,'Conversation message count changed; reload before appending.')
        validate_links(c,p.meta,existing_linked_files=old['meta']['linked_files'])
        seen=set();rows=[];at=sp.now()
        for offset,m in enumerate(p.messages):
            message_id=m.id or str(uuid.uuid4())
            if message_id in seen or c.execute('SELECT 1 FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,message_id)).fetchone():raise HTTPException(422,'Duplicate message ID.')
            if m.parent_id and m.parent_id not in seen and not c.execute('SELECT 1 FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,m.parent_id)).fetchone():raise HTTPException(422,'Message parent must refer to an earlier message in this conversation.')
            seen.add(message_id);rows.append((ident,message_id,p.expected_count+offset,m.role,m.content,m.created or at,m.parent_id,m.provider,m.model))
        total=p.expected_count+len(rows)
        if len(set(p.meta.bookmarks))!=len(p.meta.bookmarks) or any(i<0 or i>=total for i in p.meta.bookmarks):raise HTTPException(422,'Invalid message bookmark.')
        if len(set(p.meta.bookmark_ids))!=len(p.meta.bookmark_ids):raise HTTPException(422,'Invalid stable message bookmark.')
        for bookmark_id in p.meta.bookmark_ids:
            if bookmark_id not in seen and not c.execute('SELECT 1 FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,bookmark_id)).fetchone():raise HTTPException(422,'Invalid stable message bookmark.')
        roles={row[2]:row[3] for row in rows}
        for index in p.meta.provenance:
            if index<0 or index>=total:raise HTTPException(422,'Invalid response provenance.')
            role=roles.get(index)
            if role is None:
                found=c.execute('SELECT role FROM chat_messages WHERE chat_id=? AND ordinal=?',(ident,index)).fetchone();role=found[0] if found else None
            if role!='assistant':raise HTTPException(422,'Invalid response provenance.')
        stored_rows=[(*row[:4],protect_chat_content(c,p.meta.folder,row[1],row[4]),*row[5:]) for row in rows]
        for row in stored_rows:c.execute('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created,parent_id,provider,model) VALUES (?,?,?,?,?,?,?,?,?)',row)
        set_meta(c,ident,p.meta)
        raw=sp.get_record(c,ident);record=sp.Record(module='memory',kind='conversation',title=raw['title'],content='[]',tags=raw['tags'],status='active')
        revision=sp.now();c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(record.model_dump_json(),revision,ident))
        result={'revision':revision,'message_count':p.expected_count+len(rows),'messages':[dict(id=r[1],created=r[5],role=r[3],content=r[4],parent_id=r[6],provider=r[7],model=r[8]) for r in rows],'meta':p.meta.model_dump(mode='json')}
        serialized=json.dumps(result,ensure_ascii=False)
        serialized=protect_private_json(c,p.meta.folder,f"idempotency:{p.idempotency_key}",serialized)
        c.execute('INSERT INTO chat_append_idempotency(key,chat_id,request_hash,revision,result) VALUES (?,?,?,?,?)',(p.idempotency_key,ident,fingerprint,revision,serialized));sp.audit(c,'chat_messages_appended','memory',ident)
        if append_matches_completed_inference(c,ident,p.meta.folder,p.idempotency_key,rows):
            c.execute('UPDATE chat_inference_requests SET request_input=\'\',updated=? WHERE request_id=? AND chat_id=?',(revision,p.idempotency_key,ident))
        return result

@router.put('/chats/{ident}/organize')
def organize(ident:str,p:Rename,request:Request,include_messages:bool=True):
    voice.guard(request)
    with store(True) as c:
        old=conversation(c,ident,include_messages=False)
        if old['revision']!=p.revision:raise HTTPException(409,'Conversation changed; reload first.')
        validate_stored_marks(c,ident,p.meta,old['message_count']);set_meta(c,ident,p.meta)
        r=sp.Record(module='memory',kind='conversation',title=p.title,content='[]',tags=p.tags,status='archived' if p.meta.archived or p.meta.deleted else 'active')
        c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(r.model_dump_json(),sp.now(),ident));sp.audit(c,'chat_organized','memory',ident);return conversation(c,ident,include_messages=include_messages)

@router.post('/chats/{ident}/fork',status_code=201)
def fork(ident:str,p:Fork,request:Request,include_messages:bool=True):
    voice.guard(request)
    with store(True) as c:
        old=conversation(c,ident,include_messages=False)
        if old['meta']['deleted'] or old['meta']['archived'] or p.through>old['message_count']:raise HTTPException(422,'Invalid branch point.')
        branch=[]
        for row in c.execute('SELECT message_id,created,role,content,parent_id,provider,model FROM chat_messages WHERE chat_id=? AND ordinal<? ORDER BY ordinal',(ident,p.through)):
            branch.append({'id':row['message_id'],'created':row['created'],'role':row['role'],'content':reveal_chat_content(c,old['meta']['folder'],row['message_id'],row['content']),'parent_id':row['parent_id'],'provider':row['provider'],'model':row['model']})
        live_ids={x['id'] for x in branch}
        m=Meta.model_validate(old['meta']);m.pinned=False;m.favorite=False;m.archived=False;m.notes='';m.summary='';m.bookmarks=[i for i in m.bookmarks if i<p.through];m.bookmark_ids=[i for i in m.bookmark_ids if i in live_ids];m.provenance={i:v for i,v in m.provenance.items() if i<p.through}
        created=save(c,Save(title=p.title,messages=branch,tags=old['tags'],meta=m))
        return conversation(c,created['id'],include_messages=include_messages)

@router.delete('/chats/{ident}')
def purge(ident:str,request:Request,confirm:bool=False):
    voice.guard(request)
    with store(True) as c:
        item=conversation(c,ident)
        if not confirm or not item['meta']['deleted']:raise HTTPException(409,'Move to Recently Deleted and confirm permanent deletion first.')
        private_attachment_ids=[row['id'] for row in c.execute('SELECT id FROM private_attachments WHERE chat_id=?',(ident,)).fetchall()]
        c.execute('DELETE FROM records WHERE id=?',(ident,));sp.audit(c,'chat_purged','memory',ident)
    # Deletion triggers queued private-blob cleanup. Run it after the chat delete
    # transaction commits so a failed database commit cannot leave a live row
    # pointing at a blob that was already removed. The setup DB context retries
    # queued unlinks and leaves failed items durable for the next request/startup.
    with sp.db() as c:
        sp.cleanup_private_attachment_files(c)
        pending=bool(private_attachment_ids and c.execute(
            'SELECT 1 FROM private_attachment_cleanup WHERE id IN ('+','.join('?' for _ in private_attachment_ids)+') LIMIT 1',
            tuple(private_attachment_ids)).fetchone())
    return {'deleted':True,'private_attachment_cleanup_pending':pending}

_CONTEXT_QUERY_STOPWORDS=frozenset('a an and are as at be been but by can could did do does for from had has have how i if in into is it its may me might my of on or our please should so than that the their them then there these they this those through to too was we were what when where which who will with would you your'.split())
MAX_CONTEXT_EMBEDDING_DIMENSIONS=8192
MIN_SEMANTIC_CONTEXT_SIMILARITY=0.62

def context_query_terms(query:str,limit:int=12):
    """Select a bounded, de-duplicated sample of informative terms across the query."""
    tokens=[];seen=set()
    for token in re.findall(r"[\w'-]+",query,flags=re.UNICODE):
        folded=token.casefold()
        if folded in _CONTEXT_QUERY_STOPWORDS or folded in seen:continue
        seen.add(folded);tokens.append(token)
    if limit<=0:return []
    if len(tokens)<=limit:return tokens
    if limit==1:return [tokens[-1]]
    positions=[round(index*(len(tokens)-1)/(limit-1)) for index in range(limit)]
    return [tokens[position] for position in positions]

def scoped_context(ident: str, include: bool, unsaved_folder: str='', query: str='', selected_chat_ids: list[str]|tuple[str,...]=()):
    """Return linked references and bounded related messages inside the exact authorized scope."""
    if len(query)>12000:raise HTTPException(422,'Context query is too long.')
    if len(selected_chat_ids)>3 or len(set(selected_chat_ids))!=len(selected_chat_ids):raise HTTPException(422,'Choose up to three distinct source conversations.')
    for source_id in selected_chat_ids:
        try:uuid.UUID(source_id)
        except (ValueError,TypeError,AttributeError) as exc:raise HTTPException(422,'Collaboration source IDs must be UUIDs.') from exc
    with store() as c:
        if ident and unsaved_folder:raise HTTPException(422,'Choose a saved chat or an unsaved folder.')
        if ident:
            item=conversation(c,ident);m=Meta.model_validate(item['meta'])
        else:
            if unsaved_folder:m=Meta(folder=unsaved_folder)
            elif selected_chat_ids:m=Meta()
            else:raise HTTPException(422,'No chat scope selected.')
        if m.deleted or m.archived: raise HTTPException(409,'Restore this conversation before sending.')
        scope=bool(m.folder or m.project or m.task or m.linked_files or m.linked_memories or selected_chat_ids)
        references=[]
        if m.folder:folder(c,m.folder)
        if include:
            if not sp.preferences(c).context_enabled:raise HTTPException(403,'Enable local context in Setup Memory first.')
            validate_links(c,m,existing_linked_files=m.linked_files)
            if m.folder:
                i=m.folder
                chain=[]; seen=set()
                while i:
                    if i in seen or len(chain)>=32:raise HTTPException(409,'Invalid folder ancestry.')
                    seen.add(i); f=folder(c,i);chain.append((i,f));i=f.parent
                for i,f in reversed(chain):
                    if f.instructions:references.append({'id':i,'title':f.name,'content':f.instructions[:1000],'kind':'folder_instructions'})
            for i in [m.project,m.task]+m.linked_files+m.linked_memories:
                if i:
                    r=sp.get_record(c,i);references.append({'id':i,'title':r['title'],'content':r['content'][:1800],'kind':r['kind']})
            selected_reference_start=len(references)
            if selected_chat_ids:
                if m.folder and folder_is_key_protected(c,m.folder):raise HTTPException(403,'Cross-chat references are not available inside protected folders.')
                for source_id in selected_chat_ids:
                    if source_id==ident:raise HTTPException(422,'A conversation cannot reference itself.')
                    source_record=sp.get_record(c,source_id)
                    if source_record.get('kind')!='conversation' or source_record.get('status')!='active':raise HTTPException(404,'A selected source conversation is unavailable.')
                    source_meta=meta(c,source_id)
                    if source_meta.archived or source_meta.deleted:raise HTTPException(409,'Restore a selected source conversation before referencing it.')
                    if source_meta.folder and folder_is_key_protected(c,source_meta.folder):raise HTTPException(403,'Cross-chat references from protected folders are not available.')
                    if (source_meta.folder,source_meta.project,source_meta.task)!=(m.folder,m.project,m.task):raise HTTPException(403,'Selected source conversations must have the same folder, project, and task scope.')
                    terms=context_query_terms(query)
                    rows=[]
                    if terms:
                        match=' OR '.join('"'+term.replace('"','""')+'"*' for term in terms)
                        rows=c.execute('''SELECT m.message_id,m.ordinal,m.role,m.content,bm25(chat_messages_fts) AS rank
                            FROM chat_messages_fts JOIN chat_messages m ON m.rowid=chat_messages_fts.rowid
                            WHERE chat_messages_fts MATCH ? AND m.chat_id=? ORDER BY rank,m.created DESC LIMIT 2''',(match,source_id)).fetchall()
                    if not rows:
                        rows=c.execute('SELECT message_id,ordinal,role,content,0 AS rank FROM chat_messages WHERE chat_id=? ORDER BY ordinal DESC LIMIT 2',(source_id,)).fetchall()
                    source_record_data=sp.get_record(c,source_id)
                    for row in reversed(rows):
                        references.append({'id':source_id+':'+row['message_id'],'title':f"{source_record_data['title']} · Message {row['ordinal']+1}",'content':row['content'][:900],'kind':'related_conversation'})
                selected_references=[r for r in references[selected_reference_start:] if r['kind']=='related_conversation']
                authorized_scope_references=[r for r in references[:selected_reference_start] if r['kind'] in ('folder_instructions','project','task')][:4]
                references=authorized_scope_references+selected_references[:6]
            # Cross-chat recall is deliberately limited to the most specific
            # explicit relationship available: task, then project, then folder.
            scope_key,scope_id=next(((key,value) for key,value in (('task',m.task),('project',m.project),('folder',m.folder)) if value),('', ''))
            terms=context_query_terms(query)
            if scope_key and terms and not selected_chat_ids:
                match=' OR '.join('"'+term.replace('"','""')+'"*' for term in terms)
                rows=c.execute(f'''SELECT m.chat_id,m.message_id,m.ordinal,m.role,substr(m.content,1,900) AS excerpt,
                    bm25(chat_messages_fts) AS rank,r.payload AS record
                    FROM chat_messages_fts JOIN chat_messages m ON m.rowid=chat_messages_fts.rowid
                    JOIN records r ON r.id=m.chat_id JOIN chat_meta cm ON cm.id=m.chat_id
                    WHERE chat_messages_fts MATCH ? AND m.chat_id<>? AND r.module='memory'
                    AND json_extract(r.payload,'$.kind')='conversation'
                    AND json_extract(r.payload,'$.status')='active'
                    AND COALESCE(json_extract(cm.payload,'$.archived'),0)=0
                    AND COALESCE(json_extract(cm.payload,'$.deleted'),0)=0
                    AND json_extract(cm.payload,'$.{scope_key}')=?
                    ORDER BY rank,m.created DESC LIMIT 3''',(match,ident,scope_id)).fetchall()
                for row in rows:
                    record=sp.Record.model_validate_json(row['record'])
                    references.append({'id':row['chat_id']+':'+row['message_id'],'title':f"{record.title} · Message {row['ordinal']+1}",'content':row['excerpt'],'kind':'related_conversation'})
            references=references[:10]
        return {'local_only':m.local_only or m.auto_model or scope,'scoped':scope,'references':references,'retrieval':'lexical' if any(r['kind']=='related_conversation' for r in references) else 'none'}

def related_context_candidates(ident: str, unsaved_folder: str='', query: str=''):
    """Read bounded, query-relevant candidates from exactly one explicit scope.

    FTS matches are considered before the recent-message fallback so older but
    relevant messages are not hidden by a long, newer tail.
    """
    with store() as c:
        if ident and unsaved_folder:raise HTTPException(422,'Choose a saved chat or an unsaved folder.')
        if ident:
            item=conversation(c,ident,include_messages=False)
            if item['meta']['archived'] or item['meta']['deleted']:raise HTTPException(409,'Restore this conversation before retrieving context.')
            m=Meta.model_validate(item['meta'])
        else:
            if not unsaved_folder:raise HTTPException(422,'No chat scope selected.')
            m=Meta(folder=unsaved_folder)
        scope_key,scope_id=next(((key,value) for key,value in (('task',m.task),('project',m.project),('folder',m.folder)) if value),('', ''))
        if not scope_key:return []
        if scope_key=='folder':folder(c,scope_id)
        rows=[]
        terms=context_query_terms(query)
        if terms:
            match=' OR '.join('"'+term.replace('"','""')+'"*' for term in terms)
            rows=c.execute(f'''WITH matches AS (
                SELECT m.chat_id,m.message_id,m.ordinal,m.created,m.role,
                    m.content AS content,r.payload AS record,
                    bm25(chat_messages_fts) AS rank
                FROM chat_messages_fts JOIN chat_messages m ON m.rowid=chat_messages_fts.rowid
                JOIN records r ON r.id=m.chat_id JOIN chat_meta cm ON cm.id=m.chat_id
                WHERE chat_messages_fts MATCH ? AND m.chat_id<>?
                    AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation'
                    AND json_extract(r.payload,'$.status')='active'
                    AND COALESCE(json_extract(cm.payload,'$.archived'),0)=0
                    AND COALESCE(json_extract(cm.payload,'$.deleted'),0)=0
                    AND json_extract(cm.payload,'$.{scope_key}')=?
            ), diversified AS (
                SELECT *,ROW_NUMBER() OVER (PARTITION BY chat_id ORDER BY rank,created DESC) AS chat_rank
                FROM matches
            ) SELECT chat_id,message_id,ordinal,created,role,content,record FROM diversified
                WHERE chat_rank<=5 ORDER BY rank,created DESC LIMIT 60''',
                (match,ident,scope_id)).fetchall()
        # Fill any remaining candidate slots with the most recent messages in
        # the same authorized scope; never exceed the embedding request bound.
        seen={r['chat_id']+':'+r['message_id'] for r in rows}
        per_chat={}
        for row in rows:per_chat[row['chat_id']]=per_chat.get(row['chat_id'],0)+1
        recent=c.execute(f'''WITH eligible AS (
            SELECT r.id AS chat_id,r.payload AS record FROM records r JOIN chat_meta cm ON cm.id=r.id
            WHERE r.id<>? AND r.module='memory' AND json_extract(r.payload,'$.kind')='conversation'
                AND json_extract(r.payload,'$.status')='active'
                AND COALESCE(json_extract(cm.payload,'$.archived'),0)=0
                AND COALESCE(json_extract(cm.payload,'$.deleted'),0)=0
                AND json_extract(cm.payload,'$.{scope_key}')=?
            ORDER BY r.updated DESC LIMIT 30
        ) SELECT m.chat_id,m.message_id,m.ordinal,m.created,m.role,m.content AS content,e.record
            FROM eligible e JOIN chat_messages m ON m.chat_id=e.chat_id
                AND m.ordinal>=COALESCE((SELECT MAX(last.ordinal)-1 FROM chat_messages last WHERE last.chat_id=e.chat_id),0)
            ORDER BY m.created DESC LIMIT 60''',(ident,scope_id)).fetchall()
        selected=list(rows)
        for row in recent:
            key=row['chat_id']+':'+row['message_id']
            if key not in seen and per_chat.get(row['chat_id'],0)<5:
                selected.append(row);seen.add(key);per_chat[row['chat_id']]=per_chat.get(row['chat_id'],0)+1
                if len(selected)>=60:break
        candidates=[]
        for row in selected[:60]:
            try:
                source_meta=meta(c,row['chat_id'])
                content=reveal_chat_content(c,source_meta.folder,row['message_id'],row['content'])[:900]
                record_payload=reveal_private_record_metadata(c,row['chat_id'],json.loads(row['record']))
                title=sp.Record.model_validate(record_payload).title
            except HTTPException as exc:
                # A protected candidate is never made usable without its key.
                if exc.status_code==423:continue
                raise
            candidates.append({'id':row['chat_id']+':'+row['message_id'],'chat_id':row['chat_id'],'title':title,
                'ordinal':row['ordinal'],'role':row['role'],'content':content,'created':row['created']})
        return candidates

async def semantic_context(scope,ident,unsaved_folder,query,embed_request):
    """Rank at most 60 authorized messages with local-only transient embeddings."""
    if not scope or not scope.get('scoped') or not query.strip():return scope
    candidates=related_context_candidates(ident,unsaved_folder,query)
    if not candidates:return scope
    try:
        from backend.ai_setup import valid_model
        model=valid_model(os.getenv('VAIKUNTH_EMBEDDING_MODEL','nomic-embed-text:latest'))
        response=await embed_request('POST','/api/embed',json={'model':model,'input':[query[:2000],*[f"{r['title']}: {r['content']}" for r in candidates]]},timeout=45)
        vectors=response.get('embeddings') if isinstance(response,dict) else None
        if not isinstance(vectors,list) or len(vectors)!=len(candidates)+1:raise ValueError('Invalid embedding response.')
        if not isinstance(vectors[0],list) or not vectors[0] or len(vectors[0])>MAX_CONTEXT_EMBEDDING_DIMENSIONS:raise ValueError('Embedding dimension exceeds the retrieval limit.')
        if not all(isinstance(v,list) and len(v)==len(vectors[0]) and len(v)>0 and all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(float(x)) for x in v) for v in vectors):raise ValueError('Invalid embedding vector.')
        q=vectors[0];qnorm=math.hypot(*(float(x) for x in q))
        if not math.isfinite(qnorm) or not qnorm:raise ValueError('Invalid query embedding norm.')
        ranked=[]
        for candidate,vector in zip(candidates,vectors[1:]):
            norm=math.hypot(*(float(x) for x in vector))
            if not math.isfinite(norm) or not norm:continue
            score=sum((float(a)/qnorm)*(float(b)/norm) for a,b in zip(q,vector))
            if math.isfinite(score):ranked.append((score,candidate))
        # Similar embedding scores are common for short/near-duplicate chats;
        # break ties by stable IDs so retrieval does not depend on SQLite row order.
        ranked.sort(key=lambda item:(-item[0],item[1]['chat_id'],item[1]['id']))
        selected=[];seen_chats=set()
        for score,candidate in ranked:
            if score<MIN_SEMANTIC_CONTEXT_SIMILARITY:break
            if candidate['chat_id'] in seen_chats:continue
            seen_chats.add(candidate['chat_id'])
            selected.append({'id':candidate['id'],'title':f"{candidate['title']} · Message {candidate['ordinal']+1}",
                'content':candidate['content'],'kind':'related_conversation'})
            if len(selected)==3:break
        if selected:
            references=[r for r in scope['references'] if r['kind']!='related_conversation']
            scope={**scope,'references':(references+selected)[:10],'retrieval':'semantic'}
    except Exception:
        # Keep already-authorized FTS matches when the optional local embed
        # model is unavailable or returns an invalid response. No cloud path.
        scope={**scope,'retrieval':'lexical_fallback' if any(r['kind']=='related_conversation' for r in scope['references']) else 'none'}
    return scope

@router.get('/folders/{ident}/context')
def folder_context_preview(ident:str,request:Request,query:str=''):
    voice.guard(request)
    return scoped_context('',True,ident,query)

@router.get('/chats/{ident}/context')
def context_preview(ident:str,request:Request,query:str=''):
    voice.guard(request)
    return scoped_context(ident,True,query=query)

@router.get('/collaboration/sources')
def collaboration_sources(request:Request,chat_id:str='',folder_id:str='',project_id:str='',task_id:str=''):
    """List eligible same-scope sources without returning their message contents."""
    voice.guard(request)
    if any(len(value)>64 for value in (chat_id,folder_id,project_id,task_id)):
        raise HTTPException(422,'Invalid collaboration scope.')
    with store() as c:
        if chat_id:
            if any((folder_id,project_id,task_id)):raise HTTPException(422,'Choose a saved chat or an explicit scope.')
            current=conversation(c,chat_id,include_messages=False)
            scope=Meta.model_validate(current['meta'])
        else:
            if folder_id:folder(c,folder_id)
            scope=Meta(folder=folder_id,project=project_id,task=task_id)
        if scope.folder and folder_is_key_protected(c,scope.folder):return {'sources':[]}
        sources=[]
        for row in c.execute("SELECT id FROM records WHERE module='memory' ORDER BY updated DESC").fetchall():
            ident=row['id']
            if ident==chat_id:continue
            try:
                raw=sp.get_record(c,ident)
                if raw.get('kind')!='conversation' or raw.get('status')!='active':continue
                item=conversation(c,ident,include_messages=False)
            except HTTPException as exc:
                if exc.status_code in (404,423):continue
                raise
            candidate=Meta.model_validate(item['meta'])
            if candidate.archived or candidate.deleted or (candidate.folder,candidate.project,candidate.task)!=(scope.folder,scope.project,scope.task):continue
            if candidate.folder and folder_is_key_protected(c,candidate.folder):continue
            sources.append({'id':ident,'title':item['title'],'updated':item['updated'],'message_count':item['message_count']})
            if len(sources)>=100:break
        return {'sources':sources}


def backup_snapshot(c):
    ensure_tables(c)
    from backend import chat_agents
    chat_agents.ensure_tables(c)
    messages={}
    for r in c.execute('SELECT * FROM chat_messages ORDER BY chat_id,ordinal'):
        messages.setdefault(r['chat_id'],[]).append({'id':r['message_id'],'created':r['created'],'role':r['role'],'content':r['content'],'parent_id':r['parent_id'],'provider':r['provider'],'model':r['model']})
    agent_runs={}
    for run in c.execute('SELECT * FROM chat_agent_runs'):
        agent_runs[run['run_id']]={k:run[k] for k in ('chat_id','request_id','revision','model','summary','status','created','updated')}
        agent_runs[run['run_id']]['steps']=[{k:step[k] for k in ('step_index','tool','arguments','status','record_id','created','updated','attempt_count','last_error')} for step in c.execute('SELECT * FROM chat_agent_steps WHERE run_id=? ORDER BY step_index',(run['run_id'],))]
        step_statuses=[step['status'] for step in agent_runs[run['run_id']]['steps']]
        if run['status']=='awaiting_approval' and 'failed' in step_statuses and 'awaiting_approval' not in step_statuses:
            agent_runs[run['run_id']]['status']='failed'
    record_actions={f"{r['suggestion_id']}:{r['action_kind']}:{r['item_index']}":{'suggestion_id':r['suggestion_id'],'action_kind':r['action_kind'],'item_index':r['item_index'],'record_id':r['record_id'],'created':r['created']} for r in c.execute('SELECT * FROM chat_ai_record_actions')}
    versions={}
    for row in c.execute('SELECT * FROM chat_versions'):
        if row['payload'].startswith('private1.'):
            versions[row['id']]={'chat_id':row['chat_id'],'created':row['created'],'payload':{'private_envelope':row['payload']}}
        else:
            versions[row['id']]={'chat_id':row['chat_id'],'created':row['created'],'payload':json.loads(row['payload'])}
    private_records={}
    for row in c.execute("SELECT id,payload FROM records WHERE module='memory'"):
        payload=json.loads(row['payload'])
        if 'private_metadata' in payload:private_records[row['id']]=payload['private_metadata']
    meta_data={};private_meta={};folder_data={};private_folders={}
    for row in c.execute('SELECT id,payload FROM chat_meta'):
        payload=json.loads(row['payload'])
        envelope=payload.pop('private_payload',None)
        meta_data[row['id']]=payload
        if envelope:private_meta[row['id']]=envelope
    for row in c.execute('SELECT id,payload FROM chat_folders'):
        payload=json.loads(row['payload']);envelope=payload.pop('private_payload',None);folder_data[row['id']]=payload
        if envelope:private_folders[row['id']]=envelope
    ai_suggestions={}
    for row in c.execute('SELECT * FROM chat_ai_suggestions'):
        raw=row['payload']
        if raw.startswith('private1.'):
            payload={'private_envelope':raw}
        else:
            analysis=reveal_analysis_payload(c,row)
            migrated=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(row['id'],)).fetchone()['payload']
            payload={'private_envelope':migrated} if migrated.startswith('private1.') else analysis
        ai_suggestions[row['id']]={'chat_id':row['chat_id'],'revision':row['revision'],'model':row['model'],'source_first':row['source_first'],'source_last':row['source_last'],'payload':payload,'status':row['status'],'created':row['created'],'summary_applied':bool(row['summary_applied'])}
    summary_versions={}
    for row in c.execute('SELECT * FROM chat_summary_versions'):
        if row['summary'].startswith('private1.'):
            summary={'private_envelope':row['summary']};source_ids=[];fingerprint=''
        else:
            data=read_summary_version_payload(c,row)
            migrated=c.execute('SELECT summary FROM chat_summary_versions WHERE id=?',(row['id'],)).fetchone()['summary']
            if migrated.startswith('private1.'):
                summary={'private_envelope':migrated};source_ids=[];fingerprint=''
            else:
                summary=data['summary'];source_ids=data['source_message_ids'];fingerprint=data['source_fingerprint']
        summary_versions[row['id']]={'chat_id':row['chat_id'],'revision':row['revision'],'model':row['model'],'source_first':row['source_first'],'source_last':row['source_last'],'source_message_ids':source_ids,'summary':summary,'created':row['created'],'source_fingerprint':fingerprint}
    return {'collections':{r['id']:json.loads(r['payload']) for r in c.execute('SELECT * FROM chat_collections')},'folders':folder_data,'private_folders':private_folders,'folder_keys':{r['folder_id']:{'envelope':json.loads(r['envelope']),'created':r['created']} for r in c.execute('SELECT * FROM chat_folder_keys')},'meta':meta_data,'private_meta':private_meta,'versions':versions,'messages':messages,'private_records':private_records,'ai_suggestions':ai_suggestions,'summary_versions':summary_versions,'ai_task_actions':{f"{r['suggestion_id']}:{r['task_index']}":{'suggestion_id':r['suggestion_id'],'task_index':r['task_index'],'record_id':r['record_id'],'created':r['created']} for r in c.execute('SELECT * FROM chat_ai_task_actions')},'ai_record_actions':record_actions,'agent_runs':agent_runs}

def restore_snapshot(c,snapshot,validated,confirm):
    """Validate complete folder ancestry and record links before any writes."""
    from pydantic import ValidationError
    ensure_tables(c)
    try:
        if not isinstance(snapshot,dict) or not {'folders','meta'}<=set(snapshot)<= {'folders','folder_keys','meta','private_meta','private_folders','versions','collections','messages','private_records','ai_suggestions','summary_versions','ai_task_actions','ai_record_actions','agent_runs'}:raise ValueError()
        raw_private_folders=snapshot.get('private_folders',{})
        fs={str(uuid.UUID(k)):(Folder(name='Private folder (locked)',parent=v.get('parent','')) if k in raw_private_folders else Folder.model_validate(v)) for k,v in snapshot['folders'].items()}
        private_folders={}
        for key,envelope in raw_private_folders.items():
            folder_id=str(uuid.UUID(key));raw_folder=snapshot['folders'].get(key,{})
            if folder_id not in fs or folder_id not in snapshot.get('folder_keys',{}) or not isinstance(envelope,str) or not envelope.startswith('private1.') or len(envelope)>16_000:raise ValueError()
            if any(name in raw_folder for name in ('name','preferred_model','color','pinned','icon','instructions')):raise ValueError()
            private_folders[folder_id]=envelope
        folder_keys={}
        for key,value in snapshot.get('folder_keys',{}).items():
            folder_id=str(uuid.UUID(key));created=str(value['created']);envelope=value['envelope']
            if folder_id not in fs or len(created)>64 or not isinstance(envelope,dict):raise ValueError()
            encoded=chat_private.envelope_json(envelope)
            wrappers=envelope.get('wrappers')
            if not isinstance(wrappers,dict) or not wrappers or not set(wrappers)<= {'dpapi','passphrase'}:raise ValueError()
            folder_keys[folder_id]={'envelope':json.loads(encoded),'created':created}
        ms={str(uuid.UUID(k)):Meta.model_validate(v) for k,v in snapshot['meta'].items()}
        rec=dict(validated)
        private_meta={}
        for key,envelope in snapshot.get('private_meta',{}).items():
            chat_id=str(uuid.UUID(key));chat_meta=ms.get(chat_id)
            if chat_id not in rec or rec[chat_id].module!='memory' or rec[chat_id].kind!='conversation' or not chat_meta or not chat_meta.folder or chat_meta.folder not in folder_keys or not isinstance(envelope,str) or not envelope.startswith('private1.') or len(envelope)>32_000:raise ValueError()
            raw_meta=snapshot['meta'].get(key,{})
            if any(name in raw_meta for name in ('notes','summary','model','context','linked_files','linked_memories','project','task','bookmarks','bookmark_ids','provenance')):raise ValueError()
            private_meta[chat_id]=envelope
        private_records={}
        for key,envelope in snapshot.get('private_records',{}).items():
            chat_id=str(uuid.UUID(key));chat_meta=ms.get(chat_id)
            if chat_id not in rec or rec[chat_id].module!='memory' or rec[chat_id].kind!='conversation' or not chat_meta or not chat_meta.folder or chat_meta.folder not in folder_keys or not isinstance(envelope,str) or not envelope.startswith('private1.') or len(envelope)>32_000:raise ValueError()
            private_records[chat_id]=envelope
        cs={str(uuid.UUID(k)):Collection.model_validate(v) for k,v in snapshot.get('collections',{}).items()}
        if len(fs)>1000 or len(ms)>sp.MAX_RECORDS or len(cs)>200:raise ValueError()
        versions={};message_map={}
        for chat_id,items in snapshot.get('messages',{}).items():
            chat_id=str(uuid.UUID(chat_id))
            if chat_id not in rec or rec[chat_id].kind!='conversation' or not isinstance(items,list) or len(items)>10000:raise ValueError()
            parsed=[Message.model_validate(m) for m in items]
            if len({m.id for m in parsed})!=len(parsed) or any(not m.id or not m.created for m in parsed):raise ValueError()
            known=set()
            for m in parsed:
                if m.parent_id and m.parent_id not in known:raise ValueError()
                known.add(m.id)
            message_map[chat_id]=parsed
        for k,v in snapshot.get('versions',{}).items():
            vid=str(uuid.UUID(k));chat_id=str(uuid.UUID(v['chat_id']));created=str(v['created'])
            if len(created)>64 or chat_id not in rec or rec[chat_id].kind!='conversation':raise ValueError()
            raw_payload=v['payload']
            if isinstance(raw_payload,dict) and set(raw_payload)=={'private_envelope'}:
                private_envelope=raw_payload['private_envelope']
                chat_meta=ms.get(chat_id,Meta())
                if not isinstance(private_envelope,str) or not private_envelope.startswith('private1.') or len(private_envelope)>24_000 or not chat_meta.folder or chat_meta.folder not in folder_keys:raise ValueError()
                normalized_payload={'private_envelope':private_envelope}
            else:
                payload=VersionContent.model_validate(raw_payload);validate_marks(payload,payload.messages)
                normalized_payload=payload.model_dump(mode='json')
            versions[vid]={'chat_id':chat_id,'created':created,'payload':normalized_payload}
        suggestions={}
        for k,v in snapshot.get('ai_suggestions',{}).items():
            ident=str(uuid.UUID(k));chat_id=str(uuid.UUID(v['chat_id']));status=v['status'];model=str(v['model']);revision=str(v['revision']);created=str(v['created']);first=v['source_first'];last=v['source_last']
            if chat_id not in rec or rec[chat_id].kind!='conversation' or status not in ('pending','accepted','dismissed') or len(model)>200 or len(revision)>64 or len(created)>64 or not isinstance(first,int) or not isinstance(last,int) or first<0 or last<first or last>10000:raise ValueError()
            summary_applied=v.get('summary_applied',False);raw_payload=v['payload'];chat_meta=ms.get(chat_id,Meta())
            if isinstance(raw_payload,dict) and set(raw_payload)=={'private_envelope'}:
                envelope=raw_payload['private_envelope']
                if not isinstance(envelope,str) or not envelope.startswith('private1.') or len(envelope)>64_000 or not chat_meta.folder or chat_meta.folder not in folder_keys:raise ValueError()
                normalized_payload={'private_envelope':envelope}
            else:normalized_payload=ChatAnalysis.model_validate(raw_payload).model_dump(mode='json')
            if not isinstance(summary_applied,bool) or summary_applied and (status!='accepted' or ('private_envelope' not in normalized_payload and not normalized_payload['summary'])):raise ValueError()
            suggestions[ident]={'chat_id':chat_id,'revision':revision,'model':model,'source_first':first,'source_last':last,'payload':normalized_payload,'status':status,'created':created,'summary_applied':summary_applied}
        summary_versions={}
        for k,v in snapshot.get('summary_versions',{}).items():
            ident=str(uuid.UUID(k));chat_id=str(uuid.UUID(v['chat_id']));revision=str(v['revision']);model=str(v['model']);created=str(v['created']);first=v['source_first'];last=v['source_last'];summary=v['summary'];source_ids=v['source_message_ids'];fingerprint=v.get('source_fingerprint','')
            chat_meta=ms.get(chat_id,Meta())
            if isinstance(summary,dict) and set(summary)=={'private_envelope'}:
                envelope=summary['private_envelope']
                if not isinstance(envelope,str) or not envelope.startswith('private1.') or len(envelope)>64_000 or not chat_meta.folder or chat_meta.folder not in folder_keys or source_ids!=[] or fingerprint:raise ValueError()
                normalized_summary={'private_envelope':envelope};source_ids=[];fingerprint=''
            else:
                if not isinstance(summary,str) or not summary.strip() or len(summary)>8000 or not isinstance(source_ids,list) or len(source_ids)>40 or any(not isinstance(x,str) or not x or len(x)>64 for x in source_ids) or len(set(source_ids))!=len(source_ids):raise ValueError()
                available={m.id for m in message_map.get(chat_id,[])}
                if not available:available={r['message_id'] for r in c.execute('SELECT message_id FROM chat_messages WHERE chat_id=?',(chat_id,))}
                if not set(source_ids)<=available:raise ValueError()
                normalized_summary=summary
            if chat_id not in rec or rec[chat_id].kind!='conversation' or len(revision)>64 or len(model)>200 or len(created)>64 or not isinstance(first,int) or not isinstance(last,int) or first<0 or last<first or last>10000:raise ValueError()
            if not isinstance(fingerprint,str) or (fingerprint and (len(fingerprint)!=64 or any(ch not in '0123456789abcdef' for ch in fingerprint))):raise ValueError()
            summary_versions[ident]={'chat_id':chat_id,'revision':revision,'model':model,'source_first':first,'source_last':last,'source_message_ids':source_ids,'summary':normalized_summary,'created':created,'source_fingerprint':fingerprint}
        task_actions={}
        # Action links are validated after combining snapshot and current records below.
        for key,v in snapshot.get('ai_task_actions',{}).items():
            sid=str(uuid.UUID(v['suggestion_id']));record_id=str(uuid.UUID(v['record_id']));index=v['task_index'];created=str(v['created'])
            if not isinstance(index,int) or index<0 or index>=12 or len(created)>64 or key!=f'{sid}:{index}':raise ValueError()
            task_actions[key]={'suggestion_id':sid,'task_index':index,'record_id':record_id,'created':created}
        record_actions={}
        for key,v in snapshot.get('ai_record_actions',{}).items():
            sid=str(uuid.UUID(v['suggestion_id']));record_id=str(uuid.UUID(v['record_id']));action_kind=v['action_kind'];index=v['item_index'];created=str(v['created'])
            if action_kind not in ('memory','knowledge') or type(index) is not int or not 0<=index<12 or len(created)>64 or key!=f'{sid}:{action_kind}:{index}':raise ValueError()
            record_actions[key]={'suggestion_id':sid,'action_kind':action_kind,'item_index':index,'record_id':record_id,'created':created}
        from backend import chat_agents
        chat_agents.ensure_tables(c)
        agent_runs={}
        agent_request_ids=set()
        raw_runs=snapshot.get('agent_runs',{})
        if not isinstance(raw_runs,dict) or len(raw_runs)>1000:raise ValueError()
        for key,value in raw_runs.items():
            run_id=str(uuid.UUID(key));chat_id=str(uuid.UUID(value['chat_id']));request_id=str(uuid.UUID(value['request_id']))
            revision=str(value['revision']);model=str(value['model']);summary=str(value['summary']);status=value['status'];created=str(value['created']);updated=str(value['updated']);raw_steps=value['steps']
            if request_id in agent_request_ids or chat_id not in rec or rec[chat_id].kind!='conversation' or chat_id not in ms or ms[chat_id].mode!='agent' or not ms[chat_id].local_only or len(revision)>64 or len(model)>200 or not summary.strip() or len(summary)>2000 or len(created)>64 or len(updated)>64 or status not in ('awaiting_approval','failed','completed','cancelled') or not isinstance(raw_steps,list) or not 1<=len(raw_steps)<=5:raise ValueError()
            agent_request_ids.add(request_id)
            steps=[]
            for index,step in enumerate(raw_steps):
                step_status=step['status'];attempt_count=step.get('attempt_count',0);last_error=step.get('last_error','')
                if step['step_index']!=index or step['tool'] not in ('create_workspace_task','create_knowledge_note','create_local_reminder','create_calendar_event','create_workspace_project') or step_status not in ('awaiting_approval','failed','completed','cancelled') or type(attempt_count) is not int or not 0<=attempt_count<=10000 or not isinstance(last_error,str) or len(last_error)>500:raise ValueError()
                args=chat_agents.ProposedTask.model_validate_json(step['arguments']);record_id=str(uuid.UUID(step['record_id'])) if step['record_id'] else None
                expected_kind={'create_knowledge_note':'note','create_local_reminder':'reminder','create_calendar_event':'calendar_event','create_workspace_project':'project'}.get(step['tool'],'task')
                if expected_kind!=args.kind:raise ValueError()
                if (step_status=='completed')!=(record_id is not None) or (step_status=='failed')!=(bool(last_error) and record_id is None) or len(str(step['created']))>64 or len(str(step['updated']))>64:raise ValueError()
                expected=('knowledge','note') if step['tool']=='create_knowledge_note' else ('automation','reminder') if step['tool']=='create_local_reminder' else ('communication','calendar_event') if step['tool']=='create_calendar_event' else ('workspace','project') if step['tool']=='create_workspace_project' else ('workspace','task')
                if record_id and (record_id not in rec or (rec[record_id].module,rec[record_id].kind)!=expected):raise ValueError()
                steps.append({'step_index':index,'tool':step['tool'],'arguments':args.model_dump_json(),'status':step_status,'record_id':record_id,'created':str(step['created']),'updated':str(step['updated']),'attempt_count':attempt_count,'last_error':last_error})
            statuses=[step['status'] for step in steps]
            if (status=='completed' and any(x!='completed' for x in statuses)) or (status=='cancelled' and ('awaiting_approval' in statuses or 'failed' in statuses or 'cancelled' not in statuses)) or (status=='awaiting_approval' and 'awaiting_approval' not in statuses) or (status=='failed' and ('failed' not in statuses or 'awaiting_approval' in statuses)):raise ValueError()
            agent_runs[run_id]={'chat_id':chat_id,'request_id':request_id,'revision':revision,'model':model,'summary':summary,'status':status,'created':created,'updated':updated,'steps':steps}
        from collections import Counter
        if any(n>20 for n in Counter(v['chat_id'] for v in versions.values()).values()):raise ValueError()
        for k,f in fs.items():
            seen={k};parent=f.parent
            while parent:
                if parent not in fs or parent in seen or len(seen)>=32:raise ValueError()
                seen.add(parent);parent=fs[parent].parent
        for i,m in ms.items():
            if i not in rec or rec[i].module!='memory' or rec[i].kind!='conversation':raise ValueError()
            if m.folder and m.folder not in fs:raise ValueError()
            if m.archived and m.deleted:raise ValueError()
            if (m.archived or m.deleted)!=(rec[i].status=='archived'):raise ValueError()
            msgs=message_map.get(i)
            if msgs is None:msgs=[Message.model_validate(x) for x in json.loads(rec[i].content)]
            validate_marks(m,msgs)
            for k,mod,kinds in [('linked_files','knowledge',('document','note','source')),('linked_memories','memory',('fact','experience','preference','procedure'))]:
                for x in getattr(m,k):
                    if x not in rec or rec[x].module!=mod or rec[x].kind not in kinds or rec[x].status=='archived':raise ValueError()
            for k,kind in [('project','project'),('task','task')]:
                x=getattr(m,k)
                if x and (x not in rec or rec[x].module!='workspace' or rec[x].kind!=kind or rec[x].status=='archived'):raise ValueError()
    except (ValueError,TypeError,AttributeError,KeyError,ValidationError):raise HTTPException(422,'Backup contains invalid chat folders or links.')
    existing=backup_snapshot(c)
    for key,items in [('collections',cs)]:
        if any(k in existing[key] and existing[key][k]!=v.model_dump(mode='json') for k,v in items.items()):raise HTTPException(409,'Backup conflicts with existing chat organization; no records changed.')
    for folder_id,value in fs.items():
        if folder_id in existing['folders']:
            current_public=existing['folders'][folder_id];expected_parent=value.parent
            if current_public.get('parent','')!=expected_parent:raise HTTPException(409,'Backup conflicts with existing chat organization; no records changed.')
            if folder_id not in private_folders and folder_id not in existing.get('private_folders',{}) and current_public!=value.model_dump(mode='json'):
                raise HTTPException(409,'Backup conflicts with existing chat organization; no records changed.')
    if any(k in existing.get('private_folders',{}) and existing['private_folders'][k]!=v for k,v in private_folders.items()):raise HTTPException(409,'Backup conflicts with existing protected folder metadata; no records changed.')
    for chat_id,value in ms.items():
        if chat_id in existing['meta']:
            current_public=existing['meta'][chat_id]
            expected_public={name:getattr(value,name) for name in ('folder','archived','deleted')}
            if any(current_public.get(name,default)!=expected_public[name] for name,default in (('folder',''),('archived',False),('deleted',False))):
                raise HTTPException(409,'Backup conflicts with existing chat organization; no records changed.')
            if chat_id not in private_meta and chat_id not in existing.get('private_meta',{}) and current_public!=value.model_dump(mode='json'):
                raise HTTPException(409,'Backup conflicts with existing chat organization; no records changed.')
    if any(k in existing['folder_keys'] and existing['folder_keys'][k]!=v for k,v in folder_keys.items()):raise HTTPException(409,'Backup conflicts with existing private-folder key wrappers; no records changed.')
    if any(k in existing.get('private_meta',{}) and existing['private_meta'][k]!=v for k,v in private_meta.items()):raise HTTPException(409,'Backup conflicts with existing protected conversation metadata; no records changed.')
    if len(set(existing['folders'])|set(fs))>1000 or len(set(existing['collections'])|set(cs))>200:raise HTTPException(409,'Restore exceeds organization limit.')
    if any(k in existing['versions'] and existing['versions'][k]!=v for k,v in versions.items()):raise HTTPException(409,'Backup conflicts with conversation versions.')
    if any(k in existing['ai_suggestions'] and existing['ai_suggestions'][k]!=v for k,v in suggestions.items()):raise HTTPException(409,'Backup conflicts with AI conversation suggestions.')
    if any(k in existing['summary_versions'] and existing['summary_versions'][k]!=v for k,v in summary_versions.items()):raise HTTPException(409,'Backup conflicts with conversation summary history.')
    available_suggestions=set(existing['ai_suggestions'])|set(suggestions)
    for action in record_actions.values():
        record=rec.get(action['record_id']);suggestion=suggestions.get(action['suggestion_id'])
        if suggestion is None:
            saved=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(action['suggestion_id'],)).fetchone()
            suggestion={'payload':{'private_envelope':saved['payload']}} if saved and saved['payload'].startswith('private1.') else {'payload':json.loads(saved['payload'])} if saved else None
        analysis=ChatAnalysis.model_validate(suggestion['payload']) if suggestion and 'private_envelope' not in suggestion['payload'] else None
        values=(analysis.memory_suggestions if action['action_kind']=='memory' else analysis.knowledge_suggestions) if analysis else (['']*12 if suggestion else [])
        module=action['action_kind'];kind='fact' if module=='memory' else 'note'
        record_exists=bool(record and record.module==module and record.kind==kind) or bool(not record and c.execute('SELECT 1 FROM records WHERE id=? AND module=? AND json_extract(payload,\'$.kind\')=?',(action['record_id'],module,kind)).fetchone())
        if action['suggestion_id'] not in available_suggestions or action['item_index']>=len(values) or not record_exists:raise HTTPException(422,'Backup contains invalid AI Memory/Knowledge action links.')
    if any(k in existing['ai_record_actions'] and existing['ai_record_actions'][k]!=v for k,v in record_actions.items()):raise HTTPException(409,'Backup conflicts with AI Memory/Knowledge action history.')
    for action in task_actions.values():
        task=rec.get(action['record_id'])
        suggestion=suggestions.get(action['suggestion_id'])
        if suggestion is None:
            saved=c.execute('SELECT payload FROM chat_ai_suggestions WHERE id=?',(action['suggestion_id'],)).fetchone()
            suggestion={'payload':{'private_envelope':saved['payload']}} if saved and saved['payload'].startswith('private1.') else {'payload':json.loads(saved['payload'])} if saved else None
        analysis=ChatAnalysis.model_validate(suggestion['payload']) if suggestion and 'private_envelope' not in suggestion['payload'] else None
        suggestion_tasks=analysis.task_suggestions if analysis else (['']*12 if suggestion else [])
        task_exists=bool(task and task.module=='workspace' and task.kind=='task') or bool(not task and c.execute('SELECT 1 FROM records WHERE id=? AND module=\'workspace\' AND json_extract(payload,\'$.kind\')=\'task\'',(action['record_id'],)).fetchone())
        if action['suggestion_id'] not in available_suggestions or action['task_index']>=len(suggestion_tasks) or not task_exists:raise HTTPException(422,'Backup contains invalid AI task action links.')
    if any(k in existing['ai_task_actions'] and existing['ai_task_actions'][k]!=v for k,v in task_actions.items()):raise HTTPException(409,'Backup conflicts with AI task action history.')
    for run_id,value in agent_runs.items():
        old=c.execute('SELECT run_id,request_id FROM chat_agent_runs WHERE run_id=? OR request_id=?',(run_id,value['request_id'])).fetchone()
        if old and old['run_id']!=run_id:raise HTTPException(409,'Backup conflicts with an existing supervised agent request ID.')
        if old and existing.get('agent_runs',{}).get(run_id)!=value:raise HTTPException(409,'Backup conflicts with existing supervised agent history.')
    if any(n>20 for n in Counter(v['chat_id'] for v in {**existing['versions'],**versions}.values()).values()):raise HTTPException(409,'Restore exceeds version limit.')
    for chat_id,items in message_map.items():
        current=existing['messages'].get(chat_id)
        expected=[m.model_dump(mode='json') for m in items]
        if current is not None and current!=expected:raise HTTPException(409,'Backup conflicts with existing conversation messages.')
    if confirm:
        for key,items,table in [('folders',fs,'chat_folders'),('meta',ms,'chat_meta'),('collections',cs,'chat_collections')]:
            for k,v in items.items():
                if k not in existing[key]:
                    payload=v.model_dump(mode='json')
                    if table=='chat_folders' and k in private_folders:payload={'parent':v.parent,'private_payload':private_folders[k]}
                    if table=='chat_meta' and k in private_meta:payload['private_payload']=private_meta[k]
                    c.execute(f'INSERT INTO {table} VALUES (?,?)',(k,json.dumps(payload,ensure_ascii=False)))
        for k,v in folder_keys.items():
            if k not in existing['folder_keys']:c.execute('INSERT INTO chat_folder_keys(folder_id,envelope,created) VALUES (?,?,?)',(k,chat_private.envelope_json(v['envelope']),v['created']))
        for chat_id,envelope in private_records.items():
            row=c.execute('SELECT payload FROM records WHERE id=?',(chat_id,)).fetchone()
            if row:
                record_payload=json.loads(row['payload']);record_payload['title']='Private conversation';record_payload['tags']='';record_payload['private_metadata']=envelope
                c.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(record_payload,ensure_ascii=False),chat_id))
        for k,v in versions.items():
            if k not in existing['versions']:
                stored_payload=v['payload']['private_envelope'] if set(v['payload'])=={'private_envelope'} else json.dumps(v['payload'],ensure_ascii=False)
                c.execute('INSERT INTO chat_versions VALUES (?,?,?,?)',(k,v['chat_id'],v['created'],stored_payload))
        for k,v in suggestions.items():
            if k not in existing['ai_suggestions']:
                stored=v['payload']['private_envelope'] if set(v['payload'])=={'private_envelope'} else protect_analysis_payload(c,v['chat_id'],k,v['payload'])
                c.execute('INSERT INTO chat_ai_suggestions(id,chat_id,revision,model,source_first,source_last,payload,status,created,summary_applied) VALUES (?,?,?,?,?,?,?,?,?,?)',(k,v['chat_id'],v['revision'],v['model'],v['source_first'],v['source_last'],stored,v['status'],v['created'],int(v['summary_applied'])))
        for k,v in summary_versions.items():
            if k not in existing['summary_versions']:
                if isinstance(v['summary'],dict) and set(v['summary'])=={'private_envelope'}:
                    stored_ids='[]';stored_summary=v['summary']['private_envelope'];stored_fingerprint=''
                else:stored_ids,stored_summary,stored_fingerprint=store_summary_version_payload(c,v['chat_id'],k,v['summary'],v['source_message_ids'],v['source_fingerprint'])
                c.execute('INSERT INTO chat_summary_versions(id,chat_id,revision,model,source_first,source_last,source_message_ids,summary,created,source_fingerprint) VALUES (?,?,?,?,?,?,?,?,?,?)',(k,v['chat_id'],v['revision'],v['model'],v['source_first'],v['source_last'],stored_ids,stored_summary,v['created'],stored_fingerprint))
        for k,v in task_actions.items():
            if k not in existing['ai_task_actions']:c.execute('INSERT INTO chat_ai_task_actions VALUES (?,?,?,?)',(v['suggestion_id'],v['task_index'],v['record_id'],v['created']))
        for k,v in record_actions.items():
            if k not in existing['ai_record_actions']:c.execute('INSERT INTO chat_ai_record_actions VALUES (?,?,?,?,?)',(v['suggestion_id'],v['action_kind'],v['item_index'],v['record_id'],v['created']))
        for run_id,value in agent_runs.items():
            if run_id not in existing.get('agent_runs',{}):
                db_status='awaiting_approval' if value['status']=='failed' else value['status']
                # Importing a conversation assigns a fresh local record revision; bind
                # pending approvals to that restored revision while preserving content.
                restored_revision=c.execute('SELECT updated FROM records WHERE id=?',(value['chat_id'],)).fetchone()['updated']
                c.execute('INSERT INTO chat_agent_runs VALUES (?,?,?,?,?,?,?,?,?)',(run_id,value['chat_id'],value['request_id'],restored_revision,value['model'],value['summary'],db_status,value['created'],value['updated']))
                c.executemany('INSERT INTO chat_agent_steps(run_id,step_index,tool,arguments,status,record_id,created,updated,attempt_count,last_error) VALUES (?,?,?,?,?,?,?,?,?,?)',[(run_id,step['step_index'],step['tool'],step['arguments'],step['status'],step['record_id'],step['created'],step['updated'],step['attempt_count'],step['last_error']) for step in value['steps']])
        for chat_id,items in message_map.items():
            if chat_id not in existing['messages']:
                c.executemany('INSERT INTO chat_messages(chat_id,message_id,ordinal,role,content,created,parent_id,provider,model) VALUES (?,?,?,?,?,?,?,?,?)',[(chat_id,m.id,i,m.role,m.content,m.created,m.parent_id,m.provider,m.model) for i,m in enumerate(items)])
                record=rec[chat_id]
                placeholder=sp.Record(module='memory',kind='conversation',title=record.title,content='[]',tags=record.tags,status=record.status)
                payload=placeholder.model_dump()
                if chat_id in private_records:
                    payload['title']='Private conversation';payload['tags']='';payload['private_metadata']=private_records[chat_id]
                c.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(payload,ensure_ascii=False),chat_id))
    return {'new_folders':sum(k not in existing['folders'] for k in fs),'new_folder_keys':sum(k not in existing['folder_keys'] for k in folder_keys),'new_chat_links':sum(k not in existing['meta'] for k in ms),'new_chat_versions':sum(k not in existing['versions'] for k in versions),'new_collections':sum(k not in existing['collections'] for k in cs),'new_ai_suggestions':sum(k not in existing['ai_suggestions'] for k in suggestions),'new_summary_versions':sum(k not in existing['summary_versions'] for k in summary_versions),'new_ai_task_actions':sum(k not in existing['ai_task_actions'] for k in task_actions),'new_ai_record_actions':sum(k not in existing['ai_record_actions'] for k in record_actions),'new_agent_runs':sum(k not in existing.get('agent_runs',{}) for k in agent_runs)}

def unlink_workspace_record(c,ident):
    ensure_tables(c)
    for row in c.execute('SELECT * FROM chat_meta').fetchall():
        m=meta(c,row['id']);changed=False
        for key in ('project','task'):
            if getattr(m,key)==ident:setattr(m,key,'');changed=True
        for key in ('linked_files','linked_memories'):
            if ident in getattr(m,key):setattr(m,key,[i for i in getattr(m,key) if i!=ident]);changed=True
        if changed:
            set_meta(c,row['id'],m)
            c.execute('UPDATE records SET updated=? WHERE id=?',(sp.now(),row['id']))


@router.get('/chats/{ident}/versions')
def versions(ident:str,request:Request):
    voice.guard(request)
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        return {'versions':[{'id':r['id'],'created':r['created'],'messages':len(VersionContent.model_validate_json(reveal_private_json(c,item['meta']['folder'],r['id'],r['payload'])).messages)} for r in c.execute('SELECT * FROM chat_versions WHERE chat_id=? ORDER BY created DESC',(ident,))]}

@router.post('/chats/{ident}/versions/{version}/restore')
def restore_version(ident:str,version:str,p:VersionRestore,request:Request,include_messages:bool=True):
    voice.guard(request)
    with store(True) as c:
        old=conversation(c,ident)
        r=c.execute('SELECT payload FROM chat_versions WHERE id=? AND chat_id=?',(version,ident)).fetchone()
        if not r:raise HTTPException(404,'Version not found.')
        v=VersionContent.model_validate_json(reveal_private_json(c,old['meta']['folder'],version,r[0]));m=Meta.model_validate(old['meta']);m.bookmarks=v.bookmarks;m.bookmark_ids=v.bookmark_ids;m.provenance=v.provenance
        save(c,Save(title=old['title'],tags=old['tags'],messages=v.messages,meta=m,revision=p.revision),ident)
        return conversation(c,ident,include_messages=include_messages)

@router.post('/import',status_code=201)
def import_chat(p:ImportChat,request:Request):
    voice.guard(request)
    # Imports are independent local-only copies; foreign IDs and context grants are never trusted.
    with store(True) as c:return save(c,prepare_import(p))

@router.post('/import/preview')
def preview_import(p:ImportChat,request:Request):
    voice.guard(request)
    source_ids=[x.id for x in p.messages if x.id]
    if len(set(source_ids))!=len(source_ids):raise HTTPException(422,'Duplicate source message ID.')
    warnings=[]
    if p.meta.folder or p.meta.project or p.meta.task or p.meta.linked_files or p.meta.linked_memories:
        warnings.append('Folder, project, task and linked-record relationships are not imported; the new chat will be local-only.')
    return {'valid':True,'title':p.title,'tags':p.tags,'message_count':len(p.messages),'text_characters':sum(len(m.content) for m in p.messages),'warnings':warnings,'creates_new_local_copy':True,'message_ids_will_be_remapped':True}

def prepare_import(p:ImportChat,folder_map:dict[str,str]|None=None,file_map:dict[str,str]|None=None):
    source_ids=[x.id for x in p.messages if x.id]
    if len(set(source_ids))!=len(source_ids):raise HTTPException(422,'Duplicate source message ID.')
    ids=[str(uuid.uuid4()) for _ in p.messages];mapping={x.id:ids[n] for n,x in enumerate(p.messages) if x.id}
    messages=[Message(id=ids[n],role=x.role,content=x.content,parent_id=mapping.get(x.parent_id,'') if x.parent_id else '',provider=x.provider,model=x.model) for n,x in enumerate(p.messages)]
    bookmark_ids=[mapping[x] for x in p.meta.bookmark_ids if x in mapping]
    bookmark_ids.extend(ids[n] for n in p.meta.bookmarks if 0<=n<len(ids))
    mapped_folder=(folder_map or {}).get(archive_uuid_reference(p.meta.folder),'')
    mapped_files=list(dict.fromkeys((file_map or {})[archive_uuid_reference(ident)] for ident in p.meta.linked_files if archive_uuid_reference(ident) in (file_map or {})))
    return Save(title=p.title,tags=p.tags,messages=messages,meta=Meta(local_only=True,folder=mapped_folder,mode=p.meta.mode,notes=p.meta.notes,summary=p.meta.summary,bookmark_ids=list(dict.fromkeys(bookmark_ids)),linked_files=mapped_files))

def validate_folder_tree_import(p:FolderTreeImport):
    folders={}
    for item in p.folders:
        try:ident=str(uuid.UUID(item.id))
        except ValueError:raise HTTPException(422,'Folder bundle contains an invalid folder ID.')
        if ident in folders:raise HTTPException(422,'Folder bundle contains duplicate folder IDs.')
        try:parent=str(uuid.UUID(item.folder.parent)) if item.folder.parent else ''
        except (ValueError,TypeError):raise HTTPException(422,'Folder bundle contains an invalid parent folder ID.')
        folders[ident]=item.folder.model_copy(update={'parent':parent})
    for ident,item in folders.items():
        if item.parent and item.parent not in folders:raise HTTPException(422,'Folder bundle has a parent reference outside its folder tree.')
    depths={}
    for ident in folders:
        seen=set();current=ident;depth=0
        while current:
            if current in seen:raise HTTPException(422,'Folder bundle contains a cycle.')
            seen.add(current);depth+=1
            if depth>32:raise HTTPException(422,'Folder bundle exceeds the maximum nesting depth.')
            current=folders[current].parent
        depths[ident]=depth
    warnings=[]
    for number,item in enumerate(p.chats,1):
        source_ids=[message.id for message in item.messages if message.id]
        if len(set(source_ids))!=len(source_ids):raise HTTPException(422,f'Chat {number} contains duplicate message IDs.')
        if item.meta.folder:
            try:folder_id=str(uuid.UUID(item.meta.folder))
            except (ValueError,TypeError):raise HTTPException(422,f'Chat {number} contains an invalid folder ID.')
            if folder_id not in folders:raise HTTPException(422,f'Chat {number} references a folder outside the exported tree.')
        if item.meta.project or item.meta.task or item.meta.linked_files or item.meta.linked_memories:
            warnings.append(f'{item.title}: project, task and linked-record relationships are omitted; imported chats remain local-only.')
    return folders,depths,warnings

def archive_uuid_reference(value):
    """Normalize UUID-shaped references so valid archives are portable across case variants."""
    try:return str(uuid.UUID(value))
    except (ValueError,TypeError,AttributeError):return value

@router.post('/import/folder-tree/preview')
def preview_folder_tree_import(p:FolderTreeImport,request:Request,allow_attachments=False):
    voice.guard(request)
    if p.attachments and not allow_attachments:raise HTTPException(403,'Managed attachment bytes can only be restored from a password-encrypted Chat archive.')
    folders,_,warnings=validate_folder_tree_import(p)
    if p.attachments:
        attached={archive_uuid_reference(item.record_id) for item in p.attachments}
        warnings=[warning for warning in warnings if 'linked-record relationships' not in warning]
        for chat in p.chats:
            if chat.meta.project or chat.meta.task or chat.meta.linked_memories or any(archive_uuid_reference(ident) not in attached for ident in chat.meta.linked_files):warnings.append(f'{chat.title}: project, task, memory, and non-attachment linked records are omitted; included managed attachments will be restored locally.')
    return {'valid':True,'folder_count':len(folders),'chat_count':len(p.chats),'message_count':sum(len(chat.messages) for chat in p.chats),'titles':[chat.title for chat in p.chats],'folder_names':[folders[archive_uuid_reference(item.id)].name for item in p.folders],'warnings':warnings,'creates_new_folder_tree_and_local_copies':True,'message_ids_will_be_remapped':True}

@router.post('/import/folder-tree',status_code=201)
def import_folder_tree(p:FolderTreeImport,request:Request):
    preview_folder_tree_import(p,request)
    folders,depths,_=validate_folder_tree_import(p)
    results=[];mapping={ident:str(uuid.uuid4()) for ident in folders}
    with store(True) as c:
        for source_id in sorted(folders,key=lambda ident:(depths[ident],ident)):
            item=folders[source_id]
            imported=item.model_copy(update={'parent':mapping[item.parent] if item.parent else ''})
            c.execute('INSERT INTO chat_folders VALUES (?,?)',(mapping[source_id],imported.model_dump_json()))
        for item in p.chats:
            saved=save(c,prepare_import(item,mapping))
            results.append({'id':saved['id'],'title':saved['title'],'message_count':len(saved['messages']),'folder':saved['meta']['folder']})
    return {'imported':len(results),'folders_imported':len(mapping),'chats':results}

@router.post('/import/batch/preview')
def preview_batch_import(p:BatchImport,request:Request,allow_attachments=False):
    voice.guard(request);warnings=[]
    if p.attachments and not allow_attachments:raise HTTPException(403,'Managed attachment bytes can only be restored from a password-encrypted Chat archive.')
    for n,item in enumerate(p.chats,1):
        source_ids=[x.id for x in item.messages if x.id]
        if len(set(source_ids))!=len(source_ids):raise HTTPException(422,f'Chat {n} contains duplicate message IDs.')
        attached={attachment.record_id for attachment in p.attachments}
        if item.meta.folder or item.meta.project or item.meta.task or item.meta.linked_memories or any(ident not in attached for ident in item.meta.linked_files):
            warnings.append(f'{item.title}: folder, project, task and linked-record relationships will not transfer; the imported chat will be local-only.')
    return {'valid':True,'chat_count':len(p.chats),'message_count':sum(len(x.messages) for x in p.chats),'titles':[x.title for x in p.chats],'warnings':warnings,'creates_new_local_copies':True,'message_ids_will_be_remapped':True}

@router.post('/import/batch',status_code=201)
def import_batch(p:BatchImport,request:Request):
    preview_batch_import(p,request)
    results=[]
    with store(True) as c:
        for item in p.chats:
            saved=save(c,prepare_import(item))
            results.append({'id':saved['id'],'title':saved['title'],'message_count':len(saved['messages'])})
    return {'imported':len(results),'chats':results}

@router.post('/export')
def export_chats(p:BatchExport,request:Request):
    return export_chats_data(p,request)

def export_chats_data(p:BatchExport,request:Request,*,allow_private=False):
    voice.guard(request)
    try:
        ids=[str(uuid.UUID(x)) for x in p.chat_ids]
    except ValueError:raise HTTPException(422,'Invalid conversation ID.')
    with store() as c:
        chats=[]
        for ident in ids:
            chat=conversation(c,ident)
            if folder_is_key_protected(c,chat['meta']['folder']) and not allow_private:
                raise HTTPException(403,'Private-folder conversations must be exported in a password-encrypted Chat archive.')
            chats.append(chat)
    if p.format=='pdf':
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle,getSampleStyleSheet
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph,SimpleDocTemplate,Spacer
        if sum(len(x['title'])+sum(len(m['content']) for m in x['messages']) for x in chats)>6_000_000:
            raise HTTPException(413,'PDF export exceeds the 6 MB text limit.')
        font='Helvetica'
        windows=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
        candidates=[(windows/'Nirmala.ttc',0),(windows/'arial.ttf',None),(Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),None),(Path('/System/Library/Fonts/Supplemental/Arial.ttf'),None)]
        for index,(path,subfont) in enumerate(candidates):
            if path.is_file():
                try:
                    font=f'VaikunthExport{index}';pdfmetrics.registerFont(TTFont(font,str(path),subfontIndex=subfont))
                    break
                except Exception:font='Helvetica'
        styles=getSampleStyleSheet()
        title_style=ParagraphStyle('VaikunthTitle',parent=styles['Title'],fontName=font,textColor=colors.HexColor('#163b5c'),spaceAfter=12)
        heading=ParagraphStyle('VaikunthMessage',parent=styles['Heading4'],fontName=font,textColor=colors.HexColor('#087f9c'),spaceBefore=8,spaceAfter=3)
        body=ParagraphStyle('VaikunthBody',parent=styles['BodyText'],fontName=font,fontSize=9,leading=13,alignment=TA_LEFT,spaceAfter=8,splitLongWords=True)
        def paragraph_text(value):
            clean=''.join(ch for ch in str(value) if ord(ch)>=32 or ch in '\n\r\t')
            return html.escape(clean,quote=False).replace('\r\n','\n').replace('\n','<br/>')
        story=[Paragraph('Vaikunth conversation export',title_style)]
        for index,chat in enumerate(chats):
            if index:story.append(Spacer(1,14))
            story.append(Paragraph(paragraph_text(chat['title']),styles['Heading2']))
            for message in chat['messages']:
                speaker='You' if message['role']=='user' else 'Vaikunth'
                story.append(Paragraph(speaker,heading))
                story.append(Paragraph(paragraph_text(message['content']),body))
        output=io.BytesIO()
        try:SimpleDocTemplate(output,pagesize=letter,title='Vaikunth conversation export',author='Vaikunth',pageCompression=1).build(story)
        except (UnicodeEncodeError,ValueError):
            output.seek(0);output.truncate(0)
            def fallback_text(value):return paragraph_text(value.encode('cp1252','replace').decode('cp1252'))
            story=[]
            for chat in chats:
                story.append(Paragraph(fallback_text(chat['title']),styles['Heading2']))
                for message in chat['messages']:
                    story.append(Paragraph('You' if message['role']=='user' else 'Vaikunth',styles['Heading4']))
                    story.append(Paragraph(fallback_text(message['content']),styles['BodyText']))
            SimpleDocTemplate(output,pagesize=letter,title='Vaikunth conversation export',author='Vaikunth',pageCompression=1).build(story)
        raw=output.getvalue();media='application/pdf';ext='pdf'
    elif p.format=='json':
        value=json.dumps({'version':2,'chats':[{'title':x['title'],'tags':x['tags'],'messages':x['messages'],'meta':x['meta']} for x in chats]},ensure_ascii=False,indent=2)
        media='application/json';ext='json'
    else:
        blocks=[]
        for chat in chats:
            body='\n\n'.join((('## ' if p.format=='md' else '')+('You' if m['role']=='user' else 'Vaikunth')+'\n'+m['content']) for m in chat['messages'])
            blocks.append(('# ' if p.format=='md' else '')+chat['title']+'\n\n'+body)
        value='\n\n---\n\n'.join(blocks);media='text/markdown' if p.format=='md' else 'text/plain;charset=utf-8';ext=p.format
    if p.format!='pdf':raw=value.encode('utf-8')
    if len(raw)>8_000_000:raise HTTPException(413,'Selected export exceeds the 8 MB limit.')
    return Response(raw,media_type=media,headers={'Content-Disposition':f'attachment; filename="vaikunth-chats.{ext}"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.post('/export/scope')
def export_chat_scope(p:ScopeExport,request:Request):
    return export_chat_scope_data(p,request)

def export_chat_scope_data(p:ScopeExport,request:Request,*,allow_private=False):
    """Export a bounded folder tree or the chats linked to a project/task."""
    voice.guard(request)
    folder_bundle=None
    if p.scope=='folder':
        try: root=str(uuid.UUID(p.scope_id))
        except ValueError: raise HTTPException(422,'Invalid folder ID.')
        with store() as c:
            folder_rows=c.execute('SELECT id,payload FROM chat_folders').fetchall()
            raw_folders={row['id']:json.loads(row['payload']) for row in folder_rows}
            if root not in raw_folders:raise HTTPException(404,'Folder not found.')
            parent_by_id={ident:payload.get('parent','') for ident,payload in raw_folders.items()}
            children_by_parent={}
            for ident,parent in parent_by_id.items():children_by_parent.setdefault(parent,[]).append(ident)
            included={root};pending=[root]
            while pending:
                parent=pending.pop()
                children=[ident for ident in children_by_parent.get(parent,[]) if ident not in included]
                included.update(children);pending.extend(children)
            for ident in included:
                protected_id=protected_folder_ancestor(c,ident)
                if protected_id and chat_private.cached_unlocked_key(protected_id) is None:
                    raise HTTPException(423,'Unlock every private folder inside this export scope before exporting it.')
            if not allow_private and any(folder_is_key_protected(c,ident) for ident in included):
                raise HTTPException(403,'Private folder trees must be exported in a password-encrypted Chat archive.')
            folders={ident:folder(c,ident) for ident in included}
            depths={}
            for ident in included:
                depth=0;current=ident;seen=set()
                while current and current in included and current not in seen:
                    seen.add(current);depth+=1;current=parent_by_id[current]
                depths[ident]=depth
            folder_bundle=[{'id':ident,'folder':folders[ident].model_copy(update={'parent':''}) .model_dump(mode='json') if ident==root else folders[ident].model_dump(mode='json')} for ident in sorted(included,key=lambda value:(depths[value],value))]
            rows=c.execute("SELECT r.id,r.updated,cm.payload FROM records r JOIN chat_meta cm ON cm.id=r.id WHERE r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' ORDER BY r.updated DESC,r.id").fetchall()
            ids=[]
            for row in rows:
                public_meta=json.loads(row['payload']);folder_id=public_meta.get('folder','')
                protected_id=protected_folder_ancestor(c,folder_id) if folder_id else ''
                if protected_id and chat_private.cached_unlocked_key(protected_id) is None:continue
                if meta(c,row['id']).folder in included:ids.append(row['id'])
    else:
        try: scope_id=str(uuid.UUID(p.scope_id))
        except ValueError: raise HTTPException(422,'Invalid workspace record ID.')
        expected='project' if p.scope=='project' else 'task'
        with store() as c:
            linked=sp.get_record(c,scope_id)
            if linked['module']!='workspace' or linked['kind']!=expected:
                raise HTTPException(404,f'{expected.title()} not found.')
            rows=c.execute("SELECT r.id,cm.payload FROM records r JOIN chat_meta cm ON cm.id=r.id WHERE r.module='memory' AND json_extract(r.payload,'$.kind')='conversation' ORDER BY r.updated DESC,r.id").fetchall()
            ids=[]
            for row in rows:
                public_meta=json.loads(row['payload']);folder_id=public_meta.get('folder','')
                protected_id=protected_folder_ancestor(c,folder_id) if folder_id else ''
                if protected_id and chat_private.cached_unlocked_key(protected_id) is None:continue
                if getattr(meta(c,row['id']),p.scope)==scope_id:ids.append(row['id'])
    if not ids and folder_bundle is not None and allow_private and p.format=='json':
        raw=json.dumps({'version':3,'folders':folder_bundle,'chats':[],'_source_chat_ids':[]},ensure_ascii=False,indent=2).encode('utf-8')
        return Response(raw,media_type='application/json',headers={'Content-Disposition':'attachment; filename="vaikunth-chats.json"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    if not ids and folder_bundle is not None:
        if p.format=='json':
            raw=json.dumps({'version':3,'folders':folder_bundle,'chats':[]},ensure_ascii=False,indent=2).encode('utf-8')
            return Response(raw,media_type='application/json',headers={'Content-Disposition':'attachment; filename="vaikunth-chats.json"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
        names={item['id']:item['folder']['name'] for item in folder_bundle}
        parents={item['id']:item['folder'].get('parent','') for item in folder_bundle}
        root_name=names[root]
        paths=[]
        for ident in sorted(names,key=lambda value:(depths[value],names[value].casefold(),value)):
            parts=[];current=ident;seen=set()
            while current in names and current not in seen:
                seen.add(current);parts.append(names[current]);current=parents[current]
            paths.append(' / '.join(reversed(parts)))
        if p.format=='pdf':
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            from reportlab.platypus import Paragraph,SimpleDocTemplate,Spacer
            font='Helvetica';windows=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
            candidates=[(windows/'Nirmala.ttc',0),(windows/'arial.ttf',None),(Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),None),(Path('/System/Library/Fonts/Supplemental/Arial.ttf'),None)]
            for index,(path,subfont) in enumerate(candidates):
                if path.is_file():
                    try:font=f'VaikunthFolderExport{index}';pdfmetrics.registerFont(TTFont(font,str(path),subfontIndex=subfont));break
                    except Exception:font='Helvetica'
            styles=getSampleStyleSheet()
            story=[Paragraph(html.escape(root_name),styles['Title']),Spacer(1,12),Paragraph('Empty Vaikunth folder tree export',styles['Heading2'])]
            story.extend(Paragraph(html.escape(path),styles['BodyText']) for path in paths)
            output=io.BytesIO()
            def fallback(value):
                escaped=[]
                for char in value:
                    try:char.encode('cp1252');escaped.append(char)
                    except UnicodeEncodeError:
                        codepoint=ord(char);escaped.append(f'\\u{codepoint:04X}' if codepoint<=0xFFFF else f'\\U{codepoint:08X}')
                return html.escape(''.join(escaped))
            def fallback_story():
                return [Paragraph(fallback(root_name),styles['Title']),Spacer(1,12),Paragraph('Empty Vaikunth folder tree export',styles['Heading2']),*(Paragraph(fallback(path),styles['BodyText']) for path in paths)]
            unsupported=any(not char.encode('cp1252','ignore') for value in [root_name,*paths] for char in value)
            if font=='Helvetica' and unsupported:
                story=fallback_story()
                SimpleDocTemplate(output,pagesize=letter,title='Vaikunth folder tree export',author='Vaikunth').build(story)
            else:
                try:SimpleDocTemplate(output,pagesize=letter,title='Vaikunth folder tree export',author='Vaikunth').build(story)
                except (UnicodeEncodeError,ValueError):
                    output.seek(0);output.truncate(0)
                    story=fallback_story()
                    SimpleDocTemplate(output,pagesize=letter,title='Vaikunth folder tree export',author='Vaikunth').build(story)
            raw=output.getvalue();media='application/pdf';ext='pdf'
        else:
            value=('# ' if p.format=='md' else '')+root_name+'\n\n'+('## Folder tree\n\n' if p.format=='md' else 'Folder tree:\n')+'\n'.join(('- ' if p.format=='md' else '  ') + path for path in paths)
            raw=value.encode('utf-8');media='text/markdown' if p.format=='md' else 'text/plain;charset=utf-8';ext=p.format
        if len(raw)>8_000_000:raise HTTPException(413,'Folder export exceeds the 8 MB limit.')
        return Response(raw,media_type=media,headers={'Content-Disposition':f'attachment; filename="vaikunth-folder.{ext}"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    if not ids:
        raise HTTPException(404,'No conversations match this export scope.')
    if len(ids)>50:
        raise HTTPException(413,'Scoped export is limited to 50 conversations; select a smaller folder or scope.')
    response=export_chats_data(BatchExport(chat_ids=ids,format=p.format),request,allow_private=allow_private)
    if p.format=='json' and (folder_bundle is not None or allow_private):
        payload=json.loads(response.body)
        if folder_bundle is not None:payload['version']=3;payload['folders']=folder_bundle
        if allow_private:payload['_source_chat_ids']=ids
        raw=json.dumps(payload,ensure_ascii=False,indent=2).encode('utf-8')
        if len(raw)>8_000_000:raise HTTPException(413,'Folder export exceeds the 8 MB limit.')
        return Response(raw,media_type='application/json',headers={'Content-Disposition':'attachment; filename="vaikunth-chats.json"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    return response

@router.post('/export/scope/encrypted')
def export_encrypted_chat_scope(p:EncryptedScopeExport,request:Request):
    """Create a password-encrypted JSON archive for one bounded local scope."""
    voice.guard(request)
    from backend import setup_platform as sp
    exported=export_chat_scope_data(ScopeExport(scope=p.scope,scope_id=p.scope_id,format='json'),request,allow_private=True)
    if not isinstance(exported,Response) or len(exported.body)>sp.MAX_BACKUP:
        raise HTTPException(413,'Encrypted Chat archive exceeds the 8 MB plaintext limit.')
    try:
        payload=json.loads(exported.body)
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(500,'The scoped Chat archive could not be validated.')
    source_ids=payload.pop('_source_chat_ids',[])
    return encrypted_chat_archive_response(payload,p.password,source_ids=source_ids)

@router.post('/export/encrypted')
def export_encrypted_chat_batch(p:EncryptedBatchExport,request:Request):
    """Create a password-encrypted archive for selected saved conversations."""
    voice.guard(request)
    from backend import setup_platform as sp
    exported=export_chats_data(BatchExport(chat_ids=p.chat_ids,format='json'),request,allow_private=True)
    if not isinstance(exported,Response) or len(exported.body)>sp.MAX_BACKUP:
        raise HTTPException(413,'Encrypted Chat archive exceeds the 8 MB plaintext limit.')
    try:
        payload=json.loads(exported.body)
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(500,'The selected Chat archive could not be validated.')
    return encrypted_chat_archive_response(payload,p.password,source_ids=p.chat_ids)

def encrypted_chat_archive_response(payload:dict,password:str,*,source_ids:list[str]|None=None):
    from backend import setup_platform as sp
    count=len(payload.get('chats',[]))
    if count>50 or (count<1 and not payload.get('folders')):raise HTTPException(413,'Encrypted Chat archive must contain 1 to 50 conversations, or a folder tree with no conversations.')
    linked_ids=list(dict.fromkeys(ident for chat in payload.get('chats',[]) for ident in chat.get('meta',{}).get('linked_files',[])))
    attachments=[]
    if linked_ids:
        with store() as c:
            rows=[]
            for offset in range(0,len(linked_ids),500):
                chunk=linked_ids[offset:offset+500];marks=','.join('?' for _ in chunk)
                rows.extend(c.execute(f'''SELECT a.*,r.payload AS record_payload FROM attachments a
                    JOIN records r ON r.id=a.record_id WHERE a.record_id IN ({marks}) ORDER BY a.id''',chunk).fetchall())
            rows.sort(key=lambda row:row['id'])
            total_bytes=0
            for row in rows:
                try:path=sp.attachment_path(row['storage_name'])
                except ValueError:raise HTTPException(409,'A linked attachment has an invalid storage reference; repair or unlink it before exporting.')
                try:
                    stored=path.read_bytes()
                    from backend import attachment_crypto
                    blob=attachment_crypto.decrypt(row['id'],stored) if row['encrypted'] else stored
                except OSError:raise HTTPException(409,'A linked attachment is missing; repair or unlink it before exporting.')
                except ValueError:raise HTTPException(409,'A linked attachment failed decryption; repair or unlink it before exporting.')
                if len(blob)!=row['size'] or hashlib.sha256(blob).hexdigest()!=row['sha256']:
                    raise HTTPException(409,'A linked attachment failed integrity validation; repair or unlink it before exporting.')
                total_bytes+=len(blob)
                if total_bytes>30_000_000 or len(attachments)>=25:
                    raise HTTPException(413,'Encrypted Chat export is limited to 25 attachments and 30 MB of attachment data.')
                record=sp.validate_record(sp.Record.model_validate_json(row['record_payload']))
                attachments.append({'id':row['id'],'record_id':row['record_id'],'record':record.model_dump(mode='json'),
                    'filename':row['filename'],'media_type':row['media_type'],'size':row['size'],'sha256':row['sha256'],
                    'content':base64.b64encode(blob).decode('ascii')})
    if attachments:payload['attachments']=attachments
    source_ids=list(source_ids or [])
    private_attachments=[];protected_folder_ids=set()
    if len(source_ids)!=len(payload.get('chats',[])):
        raise HTTPException(409,'The encrypted archive could not bind each selected chat to its canonical identity.')
    try:source_ids=[str(uuid.UUID(value)) for value in source_ids]
    except (TypeError,ValueError):raise HTTPException(409,'The encrypted archive contains an invalid canonical chat identity.')
    with store() as c:
        folder_models={}
        # A folder-tree export may already carry additional empty folders.
        for item in payload.get('folders',[]):
            ident=str(uuid.UUID(item['id']))
            folder_models[ident]=Folder.model_validate(item['folder'])
            if folder_is_key_protected(c,ident):protected_folder_ids.add(ident)
        for source_id,chat_export in zip(source_ids,payload.get('chats',[])):
            current=conversation(c,source_id)
            if (current['title']!=chat_export.get('title')
                    or Meta.model_validate(current['meta']).model_dump(mode='json')!=Meta.model_validate(chat_export.get('meta',{})).model_dump(mode='json')
                    or current.get('messages')!=chat_export.get('messages')):
                raise HTTPException(409,'A selected conversation changed during encrypted export; refresh and retry.')
            folder_id=Meta.model_validate(current['meta']).folder
            if folder_id:
                current_folder=folder_id;seen=set()
                while current_folder:
                    if current_folder in seen or len(seen)>=32:raise HTTPException(409,'Invalid folder ancestry during encrypted export.')
                    seen.add(current_folder)
                    if current_folder not in folder_models:
                        folder_models[current_folder]=folder(c,current_folder)
                    if folder_is_key_protected(c,current_folder):protected_folder_ids.add(current_folder)
                    row=c.execute('SELECT payload FROM chat_folders WHERE id=?',(current_folder,)).fetchone()
                    if not row:raise HTTPException(409,'A selected conversation folder disappeared during encrypted export.')
                    current_folder=json.loads(row['payload']).get('parent','')
            rows=c.execute('SELECT * FROM private_attachments WHERE chat_id=? ORDER BY created,id',(source_id,)).fetchall()
            for row in rows:
                key_folder_id=protected_folder_ancestor(c,folder_id) if folder_id else ''
                key=private_folder_key(c,folder_id) if folder_id else None
                if not key_folder_id or not key or key_folder_id!=row['folder_id']:
                    raise HTTPException(423,'Unlock the protected folder before exporting its private attachments.')
                try:
                    metadata=sp.private_attachment_metadata(row,key)
                    blob=sp.attachment_path(row['storage_name']).read_bytes()
                    from backend import chat_private
                    clear=chat_private.unseal_attachment(row['folder_id'],row['id'],blob,key)
                    filename=metadata['filename'];extension=Path(filename).suffix.casefold()
                    if ('/' in filename or '\\' in filename or Path(filename).name!=filename
                            or extension not in sp.ATTACHMENT_TYPES
                            or metadata['media_type'] not in sp.ATTACHMENT_TYPES[extension]
                            or not sp.valid_attachment_content(extension,clear)):
                        raise ValueError('Private attachment metadata or content is invalid.')
                except (OSError,ValueError,HTTPException) as exc:
                    raise HTTPException(409,'A private attachment failed validation; repair or remove it before export.') from exc
                if len(clear)!=row['size'] or not hmac.compare_digest(hashlib.sha256(clear).hexdigest(),metadata['sha256']):
                    raise HTTPException(409,'A private attachment failed integrity validation; repair or remove it before export.')
                private_attachments.append({'id':row['id'],'source_chat_id':source_id,'source_folder_id':row['folder_id'],
                    'filename':metadata['filename'],'media_type':metadata['media_type'],'size':len(clear),
                    'sha256':metadata['sha256'],'content':base64.b64encode(clear).decode('ascii')})
        if len(private_attachments)>25 or sum(item['size'] for item in private_attachments)>30_000_000:
            raise HTTPException(413,'Encrypted Chat export is limited to 25 private attachments and 30 MB of attachment data.')
    if protected_folder_ids:
        # V4 moves protected folder contents only inside the archive-password
        # envelope. The destination receives a fresh key; source folder keys
        # and DPAPI wrappers are never serialized.
        payload['version']=4
        for source_id,chat_export in zip(source_ids,payload.get('chats',[])):
            chat_export['source_chat_id']=source_id
        for ident in protected_folder_ids:
            if ident not in folder_models:
                raise HTTPException(409,'A protected folder disappeared during encrypted export.')
        normalized_folders=[]
        for ident,item in folder_models.items():
            parent=item.parent if item.parent in folder_models else ''
            normalized_folders.append({'id':ident,'folder':item.model_copy(update={'parent':parent}).model_dump(mode='json')})
        payload['folders']=sorted(normalized_folders,key=lambda item:(item['folder']['parent'],item['folder']['name'].casefold(),item['id']))
        payload['protected_folders']=sorted(protected_folder_ids)
        payload['private_attachments']=private_attachments
    raw=json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    if len(raw)>sp.MAX_CHAT_ARCHIVE:raise HTTPException(413,'Encrypted Chat archive exceeds the 48 MB plaintext limit.')
    envelope=sp.encrypt_chat_archive(raw,password)
    return Response(json.dumps({'version':1,'envelope':envelope,'chat_count':count},separators=(',',':')),media_type='application/json',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

def parse_encrypted_chat_archive(p:EncryptedChatImport):
    from backend import setup_platform as sp
    payload=sp.decrypt_chat_archive(p.envelope,p.password)
    if not isinstance(payload,dict):raise HTTPException(422,'Encrypted Chat archive has an unsupported format.')
    try:
        if payload.get('version')==4:
            return 'v4',EncryptedArchiveV4.model_validate(payload)
        if payload.get('version')==3:
            if not isinstance(payload.get('folders'),list):raise ValueError('Missing folder tree.')
            return 'folder-tree',FolderTreeImport.model_validate(payload)
        if payload.get('version')==2:
            return 'batch',BatchImport.model_validate(payload)
        if payload.get('version')==1:
            return 'single',ImportChat.model_validate(payload)
    except (ValueError,TypeError) as exc:
        raise HTTPException(422,'Encrypted Chat archive failed schema validation.') from exc
    raise HTTPException(422,'Encrypted Chat archive has an unsupported format.')

def validate_v4_private_attachments(archive:EncryptedArchiveV4):
    if not archive.chats and not archive.folders:raise HTTPException(422,'Encrypted Chat archive must contain a conversation or folder tree.')
    folders,_,_=validate_folder_tree_import(FolderTreeImport(version=3,folders=archive.folders,chats=[ImportChat(title=chat.title,tags=chat.tags,messages=chat.messages,meta=chat.meta) for chat in archive.chats],attachments=archive.attachments))
    try:protected={str(uuid.UUID(value)) for value in archive.protected_folders}
    except (ValueError,TypeError):raise HTTPException(422,'Encrypted Chat archive contains invalid protected-folder references.')
    if len(protected)!=len(archive.protected_folders) or not protected<=set(folders):raise HTTPException(422,'Encrypted Chat archive contains invalid protected-folder references.')
    chats={}
    for chat in archive.chats:
        try:source_id=str(uuid.UUID(chat.source_chat_id))
        except (ValueError,TypeError):raise HTTPException(422,'Encrypted Chat archive contains an invalid source conversation ID.')
        if source_id in chats:raise HTTPException(422,'Encrypted Chat archive contains duplicate source conversation IDs.')
        chats[source_id]=chat
    seen=set();decoded=[];total=0
    try:
        from backend import setup_platform as sp
        for item in archive.private_attachments:
            ident=str(uuid.UUID(item.id));chat_id=str(uuid.UUID(item.source_chat_id));folder_id=str(uuid.UUID(item.source_folder_id))
            if ident in seen or chat_id not in chats or folder_id not in protected:raise ValueError()
            seen.add(ident)
            chat=chats[chat_id]
            current=str(uuid.UUID(chat.meta.folder)) if chat.meta.folder else '';seen_folders=set();key_folder=''
            while current:
                if current in seen_folders or current not in folders or len(seen_folders)>=32:raise ValueError()
                seen_folders.add(current)
                if current in protected:key_folder=current;break
                current=folders[current].parent
            if not key_folder or key_folder!=folder_id:raise ValueError()
            if '/' in item.filename or '\\' in item.filename or Path(item.filename).name!=item.filename:raise ValueError()
            ext=Path(item.filename).suffix.casefold()
            if ext not in sp.ATTACHMENT_TYPES or item.media_type not in sp.ATTACHMENT_TYPES[ext]:raise ValueError()
            blob=base64.b64decode(item.content,validate=True);total+=len(blob)
            if not blob or len(blob)!=item.size or len(blob)>chat_private.MAX_PRIVATE_ATTACHMENT_BYTES or hashlib.sha256(blob).hexdigest()!=item.sha256 or not sp.valid_attachment_content(ext,blob):raise ValueError()
            decoded.append({'id':ident,'source_chat_id':chat_id,'source_folder_id':folder_id,'filename':item.filename,'media_type':item.media_type,'size':len(blob),'sha256':item.sha256,'blob':blob})
        if set(chats) - {str(uuid.UUID(chat.source_chat_id)) for chat in archive.chats}:raise ValueError()
    except (ValueError,TypeError,binascii.Error) as exc:
        raise HTTPException(422,'Encrypted Chat archive contains invalid protected attachment data.') from exc
    if total>30_000_000 or len(decoded)>25:raise HTTPException(413,'Encrypted Chat archive exceeds its protected attachment limits.')
    if {item['id'] for item in decoded}&{item.id for item in archive.attachments}:raise HTTPException(422,'Encrypted Chat archive contains duplicate attachment IDs.')
    return decoded

def validate_archive_attachments(archive):
    attachments=getattr(archive,'attachments',[])
    linked=set()
    for chat in getattr(archive,'chats',[archive]):
        for ident in chat.meta.linked_files:
            try:linked.add(str(uuid.UUID(ident)))
            except (ValueError,TypeError):linked.add(ident)
    decoded=[];total=0;seen_ids=set();seen_record_ids=set()
    for item in attachments:
        try:
            ident=str(uuid.UUID(item.id));record_id=str(uuid.UUID(item.record_id))
        except (ValueError,TypeError) as exc:
            raise HTTPException(422,'Encrypted Chat archive contains invalid attachment data.') from exc
        if ident in seen_ids or record_id in seen_record_ids:
            raise HTTPException(422,'Encrypted Chat archive contains duplicate attachment IDs.')
        seen_ids.add(ident);seen_record_ids.add(record_id)
        try:
            record=sp.validate_record(item.record)
            ext=Path(item.filename).suffix.casefold()
            if '/' in item.filename or '\\' in item.filename or Path(item.filename).name!=item.filename or record.module!='knowledge' or record.kind!='document' or ext not in sp.ATTACHMENT_TYPES or item.media_type not in sp.ATTACHMENT_TYPES[ext]:raise ValueError()
            blob=base64.b64decode(item.content,validate=True)
            total+=len(blob)
            if len(blob)!=item.size or len(blob)>sp.MAX_ATTACHMENT or hashlib.sha256(blob).hexdigest()!=item.sha256 or not sp.valid_attachment_content(ext,blob):raise ValueError()
            decoded.append({'id':ident,'record_id':record_id,'record':record,'filename':item.filename,'media_type':item.media_type,'size':len(blob),'sha256':item.sha256,'blob':blob})
        except (ValueError,TypeError,binascii.Error,HTTPException) as exc:
            raise HTTPException(422,'Encrypted Chat archive contains invalid attachment data.') from exc
    if total>30_000_000 or total+sum(len(m.content.encode('utf-8')) for chat in getattr(archive,'chats',[archive]) for m in chat.messages)>sp.MAX_CHAT_ARCHIVE:
        raise HTTPException(413,'Encrypted Chat archive content exceeds its size limit.')
    if any(item['record_id'] not in linked for item in decoded):
        raise HTTPException(422,'Encrypted Chat archive contains an attachment that is not linked to an included conversation.')
    return decoded

@router.post('/import/encrypted/preview')
def preview_encrypted_chat_import(p:EncryptedChatImport,request:Request):
    voice.guard(request)
    kind,archive=parse_encrypted_chat_archive(p)
    files=validate_archive_attachments(archive)
    if kind=='v4':
        validate_v4_private_attachments(archive)
        tree=FolderTreeImport(version=3,folders=archive.folders,chats=[ImportChat(title=chat.title,tags=chat.tags,messages=chat.messages,meta=chat.meta) for chat in archive.chats],attachments=archive.attachments)
        preview=preview_folder_tree_import(tree,request,allow_attachments=True)
    elif kind=='folder-tree':preview=preview_folder_tree_import(archive,request,allow_attachments=True)
    elif kind=='batch':preview=preview_batch_import(archive,request,allow_attachments=True)
    else:preview=preview_import(archive,request)
    private_files=validate_v4_private_attachments(archive) if kind=='v4' else []
    return {**preview,'attachment_count':len(files),'attachment_bytes':sum(len(item['blob']) for item in files),'private_attachment_count':len(private_files),'private_attachment_bytes':sum(item['size'] for item in private_files),'protected_folders_will_be_rekeyed':kind=='v4' and bool(archive.protected_folders),'requires_destination_folder_passphrase':kind=='v4' and bool(archive.protected_folders),'adds_current_account_dpapi_wrapper':kind=='v4' and bool(archive.protected_folders) and os.name=='nt','encrypted':True,'requires_confirmation':True}

@router.post('/import/encrypted',status_code=201)
def import_encrypted_chat_archive(p:EncryptedChatImport,request:Request):
    voice.guard(request)
    if not p.confirm:raise HTTPException(409,'Preview the encrypted archive and explicitly confirm the import.')
    kind,archive=parse_encrypted_chat_archive(p)
    if kind=='v4' and archive.protected_folders and not p.folder_passphrase:raise HTTPException(422,'Choose a separate destination folder passphrase to protect imported private folders.')
    return restore_encrypted_archive(kind,archive,request,password=p.password,folder_passphrase=p.folder_passphrase or '')

def restore_encrypted_archive(kind,archive,request,*,password='',folder_passphrase=''):
    attachments=validate_archive_attachments(archive)
    private_attachments=validate_v4_private_attachments(archive) if kind=='v4' else []
    if kind=='v4':
        tree=FolderTreeImport(version=3,folders=archive.folders,chats=[ImportChat(title=chat.title,tags=chat.tags,messages=chat.messages,meta=chat.meta) for chat in archive.chats],attachments=archive.attachments)
        preview_folder_tree_import(tree,request,allow_attachments=True)
        folders,depths,_=validate_folder_tree_import(tree)
    elif kind=='folder-tree':
        preview_folder_tree_import(archive,request,allow_attachments=True)
        folders,depths,_=validate_folder_tree_import(archive)
    elif kind=='batch':
        preview_batch_import(archive,request,allow_attachments=True)
        folders={};depths={}
    else:
        preview_import(archive,request)
        folders={};depths={}
    source_folder_map={ident:str(uuid.uuid4()) for ident in folders}
    source_file_map={item['record_id']:str(uuid.uuid4()) for item in attachments}
    new_attachment_ids={item['id']:str(uuid.uuid4()) for item in attachments}
    new_private_ids={item['id']:str(uuid.uuid4()) for item in private_attachments}
    written=[];results=[];source_chat_map={};destination_keys=[]
    try:
        with store(True) as c:
            chats=[ImportChat(title=chat.title,tags=chat.tags,messages=chat.messages,meta=chat.meta) for chat in archive.chats] if kind=='v4' else archive.chats if kind in ('folder-tree','batch') else [archive]
            if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]+len(attachments)+len(chats)>sp.MAX_RECORDS:
                raise HTTPException(409,'Encrypted archive restore exceeds the local record limit.')
            current=c.execute('SELECT COALESCE((SELECT SUM(size) FROM attachments),0)+COALESCE((SELECT SUM(size) FROM private_attachments),0)').fetchone()[0]
            if current+sum(item['size'] for item in attachments)+sum(item['size'] for item in private_attachments)>sp.MAX_ATTACHMENT_STORAGE:
                raise HTTPException(409,'Encrypted archive restore exceeds the managed attachment storage quota.')
            for source_id in sorted(folders,key=lambda ident:(depths[ident],ident)):
                item=folders[source_id]
                imported=item.model_copy(update={'parent':source_folder_map[item.parent] if item.parent else ''})
                c.execute('INSERT INTO chat_folders VALUES (?,?)',(source_folder_map[source_id],imported.model_dump_json()))
            if kind=='v4':
                for source_id in archive.protected_folders:
                    destination_id=source_folder_map[source_id]
                    key,envelope=chat_private.create_key_envelope(destination_id,passphrase=folder_passphrase,dpapi=os.name=='nt')
                    c.execute('INSERT INTO chat_folder_keys(folder_id,envelope,created) VALUES (?,?,?)',(destination_id,chat_private.envelope_json(envelope),sp.now()))
                    chat_private.cache_unlocked_key(destination_id,key);destination_keys.append(destination_id)
                    set_folder(c,destination_id,folders[source_id])
                    c.execute('DELETE FROM chat_folder_fts WHERE folder_id=?',(destination_id,))
            for item in attachments:
                record_id=source_file_map[item['record_id']]
                record=item['record'];created=sp.now()
                c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(record_id,record.module,record.model_dump_json(),created,created))
                suffix=Path(item['filename']).suffix.casefold();storage_name=str(uuid.uuid4())+suffix
                directory=sp.ROOT/'attachments';directory.mkdir(mode=0o700,parents=True,exist_ok=True)
                target=directory/storage_name
                from backend import attachment_crypto
                stored=attachment_crypto.encrypt(new_attachment_ids[item['id']],item['blob'])
                fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                written.append(target)
                with os.fdopen(fd,'wb') as output:output.write(stored)
                c.execute('INSERT INTO attachments(id,record_id,filename,media_type,size,sha256,storage_name,created,encrypted) VALUES (?,?,?,?,?,?,?,?,1)',(new_attachment_ids[item['id']],record_id,item['filename'],item['media_type'],item['size'],item['sha256'],storage_name,created))
            for item in chats:
                saved=save(c,prepare_import(item,source_folder_map,source_file_map))
                results.append({'id':saved['id'],'title':saved['title'],'message_count':saved['message_count'],'folder':saved['meta']['folder']})
                if kind=='v4':source_chat_map[str(uuid.UUID(archive.chats[len(results)-1].source_chat_id))]=saved['id']
            if private_attachments:
                for item in private_attachments:
                    chat_id=source_chat_map.get(item['source_chat_id'])
                    folder_id=source_folder_map.get(item['source_folder_id'])
                    if not chat_id or not folder_id:raise HTTPException(422,'Protected attachment destination references are missing.')
                    key=private_folder_key(c,folder_id)
                    ident=new_private_ids[item['id']]
                    metadata=json.dumps({'filename':item['filename'],'media_type':item['media_type'],'sha256':item['sha256']},separators=(',',':'),ensure_ascii=False).encode('utf-8')
                    sealed_metadata=chat_private.seal(folder_id,f'attachment-meta:{ident}',metadata,key)
                    sealed_bytes=chat_private.seal_attachment(folder_id,ident,item['blob'],key)
                    storage_name=str(uuid.uuid4())+'.vpa';target=sp.attachment_path(storage_name)
                    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);written.append(target)
                    with os.fdopen(fd,'wb') as output:output.write(sealed_bytes)
                    c.execute('INSERT INTO private_attachments(id,chat_id,folder_id,storage_name,size,metadata,created) VALUES (?,?,?,?,?,?,?)',(ident,chat_id,folder_id,storage_name,item['size'],sealed_metadata,sp.now()))
        return {'imported':len(results),'folders_imported':len(source_folder_map),'attachments_imported':len(attachments),'attachment_bytes':sum(item['size'] for item in attachments),'private_attachments_imported':len(private_attachments),'private_attachment_bytes':sum(item['size'] for item in private_attachments),'protected_folders_imported':len(destination_keys),'chats':results}
    except BaseException:
        for target in written:
            try:target.unlink(missing_ok=True)
            except OSError:pass
        for folder_id in destination_keys:chat_private.lock_folder(folder_id)
        raise

def render_message_pdf(title,message):
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle,getSampleStyleSheet
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph,SimpleDocTemplate
    font='Helvetica';windows=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    for index,path in enumerate((windows/'Nirmala.ttc',windows/'arial.ttf',Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))):
        if path.is_file():
            try:font=f'VaikunthMessage{index}';pdfmetrics.registerFont(TTFont(font,str(path),subfontIndex=0 if path.suffix=='.ttc' else None));break
            except Exception:font='Helvetica'
    styles=getSampleStyleSheet();heading=ParagraphStyle('VaikunthMessageTitle',parent=styles['Title'],fontName=font);body=ParagraphStyle('VaikunthMessageBody',parent=styles['BodyText'],fontName=font,leading=14)
    def para(value):
        clean=''.join(ch for ch in str(value) if ord(ch)>=32 or ch in '\n\r\t')
        return html.escape(clean,quote=False).replace('\r\n','\n').replace('\n','<br/>')
    output=io.BytesIO();story=[Paragraph(para(title),heading),Paragraph('You' if message['role']=='user' else 'Vaikunth',styles['Heading3']),Paragraph(para(message['content']),body)]
    try:SimpleDocTemplate(output,pagesize=letter,title='Vaikunth message export',author='Vaikunth').build(story)
    except (UnicodeEncodeError,ValueError):
        output.seek(0);output.truncate(0)
        story=[Paragraph(para(title.encode('cp1252','replace').decode('cp1252')),styles['Title']),Paragraph('You' if message['role']=='user' else 'Vaikunth',styles['Heading3']),Paragraph(para(message['content'].encode('cp1252','replace').decode('cp1252')),styles['BodyText'])]
        SimpleDocTemplate(output,pagesize=letter,title='Vaikunth message export',author='Vaikunth').build(story)
    return output.getvalue()

@router.post('/chats/{ident}/messages/{message_id}/export')
def export_message(ident:str,message_id:str,p:MessageExport,request:Request):
    voice.guard(request)
    with store() as c:
        item=conversation(c,ident,include_messages=False)
        record=sp.get_record(c,ident)
        if record['module']!='memory' or record['kind']!='conversation':raise HTTPException(404,'Conversation not found.')
        if folder_is_key_protected(c,item['meta']['folder']):
            raise HTTPException(403,'Messages from private folders can only be exported through a password-encrypted Chat archive.')
        row=c.execute('SELECT message_id,created,role,content,parent_id,provider,model FROM chat_messages WHERE chat_id=? AND message_id=?',(ident,message_id)).fetchone()
        title=record['title']
        if row:row=dict(row);row['content']=reveal_chat_content(c,item['meta']['folder'],message_id,row['content'])
    if not row:raise HTTPException(404,'Message not found.')
    message=dict(row);message['id']=message.pop('message_id')
    if p.format=='json':
        raw=json.dumps({'version':1,'conversation_title':title,'message':message},ensure_ascii=False,indent=2).encode('utf-8');media='application/json'
    elif p.format=='pdf':raw=render_message_pdf(title,message);media='application/pdf'
    else:
        label='You' if message['role']=='user' else 'Vaikunth'
        value=f'{title}\n\n{label}\n{message["content"]}'
        if p.format=='md':value=f'# {title}\n\n## {label}\n\n{message["content"]}';media='text/markdown;charset=utf-8'
        else:media='text/plain;charset=utf-8'
        raw=value.encode('utf-8')
    if len(raw)>2_000_000:raise HTTPException(413,'Single-message export exceeds the 2 MB limit.')
    return Response(raw,media_type=media,headers={'Content-Disposition':f'attachment; filename="vaikunth-message.{p.format}"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.get('/knowledge/{ident}/export/pdf')
def export_knowledge_pdf(ident:str,request:Request):
    voice.guard(request)
    with store() as c:
        record=sp.get_record(c,ident)
        if not record or record['module']!='knowledge' or record['kind'] not in ('note','document','source'):
            raise HTTPException(404,'Knowledge record not found.')
        title=record['title'];content=record['content']
    if len(content.encode('utf-8'))>6_000_000:raise HTTPException(413,'Knowledge PDF export exceeds the 6 MB text limit.')
    raw=render_message_pdf(title,{'role':'assistant','content':content})
    if len(raw)>2_000_000:raise HTTPException(413,'Knowledge PDF export exceeds the 2 MB file limit.')
    safe=re.sub(r'[^A-Za-z0-9_-]+','-',title.encode('ascii','ignore').decode('ascii')).strip('-')[:64] or 'record'
    return Response(raw,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="vaikunth-knowledge-{safe}.pdf"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.post('/chats/{ident}/merge',status_code=201)
def merge_chat(ident:str,p:Merge,request:Request):
    voice.guard(request)
    if ident==p.other:raise HTTPException(422,'Choose a different conversation.')
    with store(True) as c:
        a=conversation(c,ident);b=conversation(c,p.other)
        if any(x['meta']['deleted'] or x['meta']['archived'] for x in (a,b)):raise HTTPException(409,'Restore chats before merging.')
        # Do not silently combine protected project scopes.
        keys=('folder','project','task','linked_files','linked_memories')
        if any(a['meta'][k]!=b['meta'][k] for k in keys):raise HTTPException(409,'Conversations must have identical context links to merge.')
        def clone(source):
            mapping={x['id']:str(uuid.uuid4()) for x in source}
            return ([{**x,'id':mapping[x['id']],'parent_id':mapping.get(x['parent_id'],'') if x['parent_id'] else ''} for x in source],mapping)
        left,left_ids=clone(a['messages']);right,right_ids=clone(b['messages']);offset=len(left);messages=left+right
        am=Meta.model_validate(a['meta']);bm=Meta.model_validate(b['meta'])
        m=am;m.pinned=False;m.favorite=False;m.local_only=True;m.notes='';m.summary='';m.bookmarks=[]
        m.bookmark_ids=list(dict.fromkeys([left_ids[x] for x in am.bookmark_ids if x in left_ids]+[right_ids[x] for x in bm.bookmark_ids if x in right_ids]))
        m.provenance={**am.provenance,**{offset+i:v for i,v in bm.provenance.items()}}
        return save(c,Save(title=p.title,messages=messages,meta=m))


@router.post('/collections',status_code=201)
def create_collection(p:Collection,request:Request):
    voice.guard(request)
    with store(True) as c:
        if c.execute('SELECT COUNT(*) FROM chat_collections').fetchone()[0]>=200:raise HTTPException(409,'Collection limit reached.')
        i=str(uuid.uuid4());c.execute('INSERT INTO chat_collections VALUES (?,?)',(i,p.model_dump_json()));return {'id':i,**p.model_dump()}

@router.delete('/collections/{ident}')
def delete_collection(ident:str,request:Request):
    voice.guard(request)
    with store(True) as c:
        if c.execute('DELETE FROM chat_collections WHERE id=?',(ident,)).rowcount!=1:raise HTTPException(404,'Collection not found.')
        return {'deleted':True}

@router.post('/folders/template',status_code=201)
def create_template(p:Template,request:Request):
    voice.guard(request)
    with store(True) as c:
        parent=p.parent;depth=0
        while parent:
            depth+=1
            if depth>=31:raise HTTPException(409,'Folder depth limit reached.')
            parent=folder(c,parent).parent
        if c.execute('SELECT COUNT(*) FROM chat_folders').fetchone()[0]+7>1000:raise HTTPException(409,'Folder limit reached.')
        root=str(uuid.uuid4());c.execute('INSERT INTO chat_folders VALUES (?,?)',(root,Folder(name=p.name,parent=p.parent,icon='project').model_dump_json()))
        for name in ('Planning','Architecture','Design','Development','Testing','Deployment'):
            c.execute('INSERT INTO chat_folders VALUES (?,?)',(str(uuid.uuid4()),Folder(name=name,parent=root).model_dump_json()))
        return {'id':root,'folders_created':7}

@router.post('/bulk')
def bulk_organize(p:Bulk,request:Request):
    voice.guard(request)
    with store(True) as c:
        if len({x.id for x in p.items})!=len(p.items):raise HTTPException(422,'Duplicate conversation.')
        if p.action=='move' and p.folder:folder(c,p.folder)
        pending=[]
        for i in p.items:
            old=conversation(c,i.id);m=Meta.model_validate(old['meta'])
            if old['revision']!=i.revision or m.archived or m.deleted:raise HTTPException(409,'Selection changed; refresh before bulk editing.')
            if p.action=='move':m.folder=p.folder
            elif p.action=='archive':m.archived=True
            else:m.favorite=True
            validate_links(c,m,existing_linked_files=unchanged_private_linked_files(c,old['meta']['folder'],m.folder,old['meta']['linked_files']));pending.append((old,m))
        for old,m in pending:
            set_meta(c,old['id'],m);r=sp.Record(module='memory',kind='conversation',title=old['title'],content='[]',tags=old['tags'],status='archived' if m.archived else 'active')
            c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(r.model_dump_json(),sp.now(),old['id']));sp.audit(c,'chat_bulk_'+p.action,'memory',old['id'])
        return {'changed':len(pending)}
