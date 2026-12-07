"""Local chat organization. Legacy conversation records remain the canonical message store."""
import json
import uuid
from contextlib import contextmanager
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from backend import setup_platform as sp, voice

router = APIRouter(prefix='/api/chat-workspace')

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Folder(Strict):
    name: str = Field(min_length=1,max_length=100)
    parent: str = Field('',max_length=64)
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
    role: Literal['user','assistant']
    content: str = Field(min_length=1,max_length=12000)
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
    bookmarks: list[int]=Field(default_factory=list,max_length=40)
    provenance: dict[int,Provenance]=Field(default_factory=dict,max_length=40)
    linked_files: list[str]=Field(default_factory=list,max_length=20)
    linked_memories: list[str]=Field(default_factory=list,max_length=20)
    preferred_model: str=Field('',max_length=200)

class Save(Strict):
    title: str=Field(min_length=1,max_length=160)
    messages: list[Message]=Field(min_length=1,max_length=40)
    revision: str=Field('',max_length=64)
    tags: str=Field('',max_length=200)
    meta: Meta=Field(default_factory=Meta)
    @field_validator('title')
    @classmethod
    def clean(cls,v):
        if not v.strip(): raise ValueError('Blank title')
        return v.strip()

class Rename(Strict):
    title: str=Field(min_length=1,max_length=160)
    revision: str=Field(max_length=64)
    tags: str=Field('',max_length=200)
    meta: Meta

class Fork(Strict):
    title: str=Field(min_length=1,max_length=160)
    through: int=Field(ge=1,le=40)

class VersionContent(Strict):
    messages: list[Message]=Field(min_length=1,max_length=40)
    bookmarks: list[int]=Field(default_factory=list,max_length=40)
    provenance: dict[int,Provenance]=Field(default_factory=dict,max_length=40)

class VersionRestore(Strict):
    revision: str=Field(max_length=64)

class ImportChat(Strict):
    version: Literal[1]=1
    title: str=Field(min_length=1,max_length=160)
    tags: str=Field('',max_length=200)
    messages: list[Message]=Field(min_length=1,max_length=40)
    meta: Meta=Field(default_factory=Meta)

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

def ensure_tables(c):
    c.execute('CREATE TABLE IF NOT EXISTS chat_folders(id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_meta(id TEXT PRIMARY KEY REFERENCES records(id) ON DELETE CASCADE, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_collections(id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_preferences(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS chat_versions(id TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, created TEXT NOT NULL, payload TEXT NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS chat_version_idx ON chat_versions(chat_id,created)')

@contextmanager
def store(write=False):
    with sp.db() as c:
        ensure_tables(c)
        if write: c.execute('BEGIN IMMEDIATE')
        yield c

def read_preferences(c):
    r=c.execute('SELECT payload FROM chat_preferences WHERE id=1').fetchone()
    return ChatPreferences.model_validate_json(r[0]) if r else ChatPreferences()

@router.get('/preferences')
def get_preferences(request:Request):
    voice.guard(request)
    with store() as c:return read_preferences(c)

@router.put('/preferences')
def put_preferences(p:ChatPreferences,request:Request):
    voice.guard(request)
    with store(True) as c:c.execute('INSERT INTO chat_preferences VALUES (1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(p.model_dump_json(),))
    return p

def folder(c,i):
    r=c.execute('SELECT payload FROM chat_folders WHERE id=?',(i,)).fetchone()
    if not r: raise HTTPException(404,'Folder not found.')
    return Folder.model_validate_json(r[0])

def meta(c,i):
    r=c.execute('SELECT payload FROM chat_meta WHERE id=?',(i,)).fetchone()
    return Meta.model_validate_json(r[0]) if r else Meta(archived=sp.get_record(c,i)['status']=='archived')

def conversation(c,i):
    r=sp.get_record(c,i)
    if r['module']!='memory' or r['kind']!='conversation': raise HTTPException(404,'Conversation not found.')
    return {**r,'messages':json.loads(r['content']),'meta':meta(c,i).model_dump(mode='json'),'revision':r['updated']}

def validate_links(c,m):
    if m.preferred_model:
        from backend.ai_setup import valid_model
        valid_model(m.preferred_model)
    if m.folder: folder(c,m.folder)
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

def validate_marks(m,messages):
    if len(set(m.bookmarks))!=len(m.bookmarks) or any(i<0 or i>=len(messages) for i in m.bookmarks):raise HTTPException(422,'Invalid message bookmark.')
    if any(i<0 or i>=len(messages) or (messages[i].role if isinstance(messages[i],Message) else messages[i]['role'])!='assistant' for i in m.provenance):raise HTTPException(422,'Invalid response provenance.')

def remember_version(c,old):
    m=Meta.model_validate(old['meta'])
    p=VersionContent(messages=old['messages'],bookmarks=m.bookmarks,provenance=m.provenance)
    c.execute('INSERT INTO chat_versions VALUES (?,?,?,?)',(str(uuid.uuid4()),old['id'],sp.now(),p.model_dump_json()))
    # Bound historical content. A full export is available before editing.
    c.execute('DELETE FROM chat_versions WHERE chat_id=? AND id NOT IN (SELECT id FROM chat_versions WHERE chat_id=? ORDER BY created DESC,id DESC LIMIT 20)',(old['id'],old['id']))


def set_meta(c,i,m):
    validate_links(c,m)
    c.execute('INSERT INTO chat_meta VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(i,m.model_dump_json()))

def save(c,p,i=None):
    validate_links(c,p.meta);validate_marks(p.meta,p.messages)
    data=json.dumps([m.model_dump() for m in p.messages],ensure_ascii=False)
    if len(data)>50000: raise HTTPException(413,'Conversation exceeds the current 50,000-character storage limit; export or branch first.')
    r=sp.validate_record(sp.Record(module='memory',kind='conversation',title=p.title,content=data,tags=p.tags,status='archived' if p.meta.archived or p.meta.deleted else 'active'))
    at=sp.now()
    if i:
        old=conversation(c,i)
        if old['revision']!=p.revision: raise HTTPException(409,'Conversation changed elsewhere; reopen before editing.')
        if old['meta']['deleted'] or old['meta']['archived']: raise HTTPException(409,'Restore this conversation before editing.')
        next_messages=[m.model_dump() for m in p.messages]
        if next_messages[:len(old['messages'])]!=old['messages']:remember_version(c,old)
        c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(r.model_dump_json(),at,i))
    else:
        if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=sp.MAX_RECORDS: raise HTTPException(409,'Record limit reached.')
        i=str(uuid.uuid4()); c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(i,'memory',r.model_dump_json(),at,at))
    set_meta(c,i,p.meta);sp.audit(c,'chat_saved','memory',i)
    return conversation(c,i)

@router.get('/library')
def library(request:Request,query:str='',view:Literal['all','recent','pinned','favorites','unorganized','archived','deleted','projects','tasks','bookmarked']='all',folder_id:str='',project_id:str='',task_id:str='',tag:str='',mode:str=''):
    voice.guard(request)
    if len(query)>500 or any(len(x)>64 for x in (folder_id,project_id,task_id,tag,mode)): raise HTTPException(422,'Invalid filter.')
    with store() as c:
        if folder_id: folder(c,folder_id)
        chats=[]
        for r in c.execute("SELECT id FROM records WHERE module='memory' ORDER BY updated DESC").fetchall():
            raw=sp.get_record(c,r[0])
            if raw['kind']!='conversation': continue
            item=conversation(c,r[0]);m=item['meta']
            if view=='deleted': ok=m['deleted']
            elif view=='archived': ok=m['archived'] and not m['deleted']
            else: ok=not m['archived'] and not m['deleted'] and (view!='pinned' or m['pinned']) and (view!='favorites' or m['favorite']) and (view!='unorganized' or not (m['folder'] or m['project'] or m['task']))
            if not ok or (folder_id and m['folder']!=folder_id) or (view=='projects' and not m['project']) or (view=='tasks' and not m['task']) or (view=='bookmarked' and not m['bookmarks']):continue
            if project_id and m['project']!=project_id or task_id and m['task']!=task_id or tag and tag.casefold() not in {x.strip().casefold() for x in item['tags'].split(',')} or mode and m['mode']!=mode:continue
            if query and query.casefold() not in (item['title']+' '+item['tags']+' '+item['content']+' '+m['notes']+' '+m['summary']).casefold():continue
            chats.append({k:v for k,v in item.items() if k not in ('content','messages')})
        if view=='recent':chats=chats[:20]
        folders=[{'id':r['id'],**Folder.model_validate_json(r['payload']).model_dump()} for r in c.execute('SELECT * FROM chat_folders')]
        links=[{k:r[k] for k in ('id','title','kind','module')} for r in sp.search_records(c,['workspace','memory','knowledge'],limit=sp.MAX_RECORDS) if r['status']!='archived' and ((r['module']=='workspace' and r['kind'] in ('project','task')) or r['module']=='knowledge' or r['module']=='memory' and r['kind']!='conversation')]
        collections=[{'id':r['id'],**Collection.model_validate_json(r['payload']).model_dump()} for r in c.execute('SELECT * FROM chat_collections')]
        return {'chats':chats,'folders':folders,'links':links,'collections':collections}

@router.post('/folders',status_code=201)
def create_folder(p:Folder,request:Request):
    voice.guard(request)
    with store(True) as c:
        parent=p.parent; depth=0
        while parent:
            depth+=1
            if depth>=32:raise HTTPException(409,'Folder depth limit reached.')
            parent=folder(c,parent).parent
        if c.execute('SELECT COUNT(*) FROM chat_folders').fetchone()[0]>=1000:raise HTTPException(409,'Folder limit reached.')
        i=str(uuid.uuid4());c.execute('INSERT INTO chat_folders VALUES (?,?)',(i,p.model_dump_json()));return {'id':i,**p.model_dump()}

@router.put('/folders/{ident}')
def update_folder(ident:str,p:Folder,request:Request):
    voice.guard(request)
    with store(True) as c:
        folder(c,ident);parent=p.parent;seen={ident}
        while parent:
            if parent in seen or len(seen)>=32: raise HTTPException(409,'Folder cycle or depth limit.')
            seen.add(parent);parent=folder(c,parent).parent
        rows=[(r['id'],Folder.model_validate_json(r['payload']).parent) for r in c.execute('SELECT * FROM chat_folders')]
        pending=[(ident,len(seen))]
        while pending:
            node,depth=pending.pop()
            if depth>32:raise HTTPException(409,'Folder move exceeds depth limit.')
            pending.extend((i,depth+1) for i,parent_id in rows if parent_id==node)
        c.execute('UPDATE chat_folders SET payload=? WHERE id=?',(p.model_dump_json(),ident));return {'id':ident,**p.model_dump()}

@router.delete('/folders/{ident}')
def delete_folder(ident:str,request:Request):
    voice.guard(request)
    with store(True) as c:
        folder(c,ident)
        if any(Folder.model_validate_json(r[0]).parent==ident for r in c.execute('SELECT payload FROM chat_folders')) or any(Meta.model_validate_json(r[0]).folder==ident for r in c.execute('SELECT payload FROM chat_meta')):raise HTTPException(409,'Move chats and subfolders before deleting this folder.')
        c.execute('DELETE FROM chat_folders WHERE id=?',(ident,));return {'deleted':True}

@router.post('/chats',status_code=201)
def create_chat(p:Save,request:Request):
    voice.guard(request)
    with store(True) as c:return save(c,p)

@router.get('/chats/{ident}')
def get_chat(ident:str,request:Request):
    voice.guard(request)
    with store() as c:return conversation(c,ident)

@router.put('/chats/{ident}')
def update_chat(ident:str,p:Save,request:Request):
    voice.guard(request)
    with store(True) as c:return save(c,p,ident)

@router.put('/chats/{ident}/organize')
def organize(ident:str,p:Rename,request:Request):
    voice.guard(request)
    with store(True) as c:
        old=conversation(c,ident)
        if old['revision']!=p.revision:raise HTTPException(409,'Conversation changed; reload first.')
        validate_marks(p.meta,old['messages']);set_meta(c,ident,p.meta)
        r=sp.Record(module='memory',kind='conversation',title=p.title,content=old['content'],tags=p.tags,status='archived' if p.meta.archived or p.meta.deleted else 'active')
        c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(r.model_dump_json(),sp.now(),ident));sp.audit(c,'chat_organized','memory',ident);return conversation(c,ident)

@router.post('/chats/{ident}/fork',status_code=201)
def fork(ident:str,p:Fork,request:Request):
    voice.guard(request)
    with store(True) as c:
        old=conversation(c,ident)
        if old['meta']['deleted'] or old['meta']['archived'] or p.through>len(old['messages']):raise HTTPException(422,'Invalid branch point.')
        m=Meta.model_validate(old['meta']);m.pinned=False;m.favorite=False;m.archived=False;m.notes='';m.summary='';m.bookmarks=[i for i in m.bookmarks if i<p.through];m.provenance={i:v for i,v in m.provenance.items() if i<p.through}
        return save(c,Save(title=p.title,messages=old['messages'][:p.through],tags=old['tags'],meta=m))

@router.delete('/chats/{ident}')
def purge(ident:str,request:Request,confirm:bool=False):
    voice.guard(request)
    with store(True) as c:
        item=conversation(c,ident)
        if not confirm or not item['meta']['deleted']:raise HTTPException(409,'Move to Recently Deleted and confirm permanent deletion first.')
        c.execute('DELETE FROM records WHERE id=?',(ident,));sp.audit(c,'chat_purged','memory',ident);return {'deleted':True}

def scoped_context(ident: str, include: bool, unsaved_folder: str=''):
    """Return only explicitly linked references; no cross-project retrieval."""
    with store() as c:
        if ident and unsaved_folder:raise HTTPException(422,'Choose a saved chat or an unsaved folder.')
        if ident:
            item=conversation(c,ident);m=Meta.model_validate(item['meta'])
        else:
            if not unsaved_folder:raise HTTPException(422,'No chat scope selected.')
            m=Meta(folder=unsaved_folder)
        if m.deleted or m.archived: raise HTTPException(409,'Restore this conversation before sending.')
        scope=bool(m.folder or m.project or m.task or m.linked_files or m.linked_memories)
        references=[]
        if m.folder:folder(c,m.folder)
        if include:
            if not sp.preferences(c).context_enabled:raise HTTPException(403,'Enable local context in Setup Memory first.')
            validate_links(c,m)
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
            references=references[:10]
        return {'local_only':m.local_only or scope,'scoped':scope,'references':references}

@router.get('/folders/{ident}/context')
def folder_context_preview(ident:str,request:Request):
    voice.guard(request)
    return scoped_context('',True,ident)

@router.get('/chats/{ident}/context')
def context_preview(ident:str,request:Request):
    voice.guard(request)
    return scoped_context(ident,True)


def backup_snapshot(c):
    ensure_tables(c)
    return {'collections':{r['id']:json.loads(r['payload']) for r in c.execute('SELECT * FROM chat_collections')},'folders':{r['id']:json.loads(r['payload']) for r in c.execute('SELECT * FROM chat_folders')},'meta':{r['id']:json.loads(r['payload']) for r in c.execute('SELECT * FROM chat_meta')},'versions':{r['id']:{'chat_id':r['chat_id'],'created':r['created'],'payload':json.loads(r['payload'])} for r in c.execute('SELECT * FROM chat_versions')}}

def restore_snapshot(c,snapshot,validated,confirm):
    """Validate complete folder ancestry and record links before any writes."""
    from pydantic import ValidationError
    ensure_tables(c)
    try:
        if not isinstance(snapshot,dict) or not {'folders','meta'}<=set(snapshot)<= {'folders','meta','versions','collections'}:raise ValueError()
        fs={str(uuid.UUID(k)):Folder.model_validate(v) for k,v in snapshot['folders'].items()}
        ms={str(uuid.UUID(k)):Meta.model_validate(v) for k,v in snapshot['meta'].items()}
        cs={str(uuid.UUID(k)):Collection.model_validate(v) for k,v in snapshot.get('collections',{}).items()}
        if len(fs)>1000 or len(ms)>sp.MAX_RECORDS or len(cs)>200:raise ValueError()
        rec=dict(validated);versions={}
        for k,v in snapshot.get('versions',{}).items():
            vid=str(uuid.UUID(k));chat_id=str(uuid.UUID(v['chat_id']));created=str(v['created'])
            if len(created)>64 or chat_id not in rec or rec[chat_id].kind!='conversation':raise ValueError()
            payload=VersionContent.model_validate(v['payload']);validate_marks(payload,payload.messages)
            versions[vid]={'chat_id':chat_id,'created':created,'payload':payload.model_dump(mode='json')}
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
            validate_marks(m,json.loads(rec[i].content))
            for k,mod,kinds in [('linked_files','knowledge',('document','note','source')),('linked_memories','memory',('fact','experience','preference','procedure'))]:
                for x in getattr(m,k):
                    if x not in rec or rec[x].module!=mod or rec[x].kind not in kinds or rec[x].status=='archived':raise ValueError()
            for k,kind in [('project','project'),('task','task')]:
                x=getattr(m,k)
                if x and (x not in rec or rec[x].module!='workspace' or rec[x].kind!=kind or rec[x].status=='archived'):raise ValueError()
    except (ValueError,TypeError,AttributeError,KeyError,ValidationError):raise HTTPException(422,'Backup contains invalid chat folders or links.')
    existing=backup_snapshot(c)
    for key,items in [('folders',fs),('meta',ms),('collections',cs)]:
        if any(k in existing[key] and existing[key][k]!=v.model_dump(mode='json') for k,v in items.items()):raise HTTPException(409,'Backup conflicts with existing chat organization; no records changed.')
    if len(set(existing['folders'])|set(fs))>1000 or len(set(existing['collections'])|set(cs))>200:raise HTTPException(409,'Restore exceeds organization limit.')
    if any(k in existing['versions'] and existing['versions'][k]!=v for k,v in versions.items()):raise HTTPException(409,'Backup conflicts with conversation versions.')
    if any(n>20 for n in Counter(v['chat_id'] for v in {**existing['versions'],**versions}.values()).values()):raise HTTPException(409,'Restore exceeds version limit.')
    if confirm:
        for key,items,table in [('folders',fs,'chat_folders'),('meta',ms,'chat_meta'),('collections',cs,'chat_collections')]:
            for k,v in items.items():
                if k not in existing[key]:c.execute(f'INSERT INTO {table} VALUES (?,?)',(k,v.model_dump_json()))
        for k,v in versions.items():
            if k not in existing['versions']:c.execute('INSERT INTO chat_versions VALUES (?,?,?,?)',(k,v['chat_id'],v['created'],json.dumps(v['payload'],ensure_ascii=False)))
    return {'new_folders':sum(k not in existing['folders'] for k in fs),'new_chat_links':sum(k not in existing['meta'] for k in ms),'new_chat_versions':sum(k not in existing['versions'] for k in versions),'new_collections':sum(k not in existing['collections'] for k in cs)}

def unlink_workspace_record(c,ident):
    ensure_tables(c)
    for row in c.execute('SELECT * FROM chat_meta').fetchall():
        m=Meta.model_validate_json(row['payload']);changed=False
        for key in ('project','task'):
            if getattr(m,key)==ident:setattr(m,key,'');changed=True
        for key in ('linked_files','linked_memories'):
            if ident in getattr(m,key):setattr(m,key,[i for i in getattr(m,key) if i!=ident]);changed=True
        if changed:
            c.execute('UPDATE chat_meta SET payload=? WHERE id=?',(m.model_dump_json(),row['id']))
            c.execute('UPDATE records SET updated=? WHERE id=?',(sp.now(),row['id']))


@router.get('/chats/{ident}/versions')
def versions(ident:str,request:Request):
    voice.guard(request)
    with store() as c:
        conversation(c,ident)
        return {'versions':[{'id':r['id'],'created':r['created'],'messages':len(VersionContent.model_validate_json(r['payload']).messages)} for r in c.execute('SELECT * FROM chat_versions WHERE chat_id=? ORDER BY created DESC',(ident,))]}

@router.post('/chats/{ident}/versions/{version}/restore')
def restore_version(ident:str,version:str,p:VersionRestore,request:Request):
    voice.guard(request)
    with store(True) as c:
        old=conversation(c,ident)
        r=c.execute('SELECT payload FROM chat_versions WHERE id=? AND chat_id=?',(version,ident)).fetchone()
        if not r:raise HTTPException(404,'Version not found.')
        v=VersionContent.model_validate_json(r[0]);m=Meta.model_validate(old['meta']);m.bookmarks=v.bookmarks;m.provenance=v.provenance
        return save(c,Save(title=old['title'],tags=old['tags'],messages=v.messages,meta=m,revision=p.revision),ident)

@router.post('/import',status_code=201)
def import_chat(p:ImportChat,request:Request):
    voice.guard(request)
    # Explicit import creates an independent local-only copy. Never import implicit context grants or foreign IDs.
    m=Meta(local_only=True,mode=p.meta.mode,notes=p.meta.notes,summary=p.meta.summary,bookmarks=p.meta.bookmarks)
    with store(True) as c:return save(c,Save(title=p.title,tags=p.tags,messages=p.messages,meta=m))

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
        messages=a['messages']+b['messages']
        if len(messages)>40:raise HTTPException(413,'Merged chat exceeds the 40-message limit.')
        m=Meta.model_validate(a['meta']);m.pinned=False;m.favorite=False;m.local_only=True;m.notes='';m.summary='';m.bookmarks=[];m.provenance={}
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
            validate_links(c,m);pending.append((old,m))
        for old,m in pending:
            set_meta(c,old['id'],m);r=sp.Record(module='memory',kind='conversation',title=old['title'],content=old['content'],tags=old['tags'],status='archived' if m.archived else 'active')
            c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(r.model_dump_json(),sp.now(),old['id']));sp.audit(c,'chat_bulk_'+p.action,'memory',old['id'])
        return {'changed':len(pending)}
