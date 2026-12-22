"""Local-first shared setup platform. No tool execution, remote control or cloud sync is implied by records."""
import base64
import binascii
import hashlib
import hmac
import io
import json
import math
import os
import platform
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit, quote

from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from backend import voice, attachment_crypto, chat_private

router = APIRouter(prefix='/api/setup')
ROOT = Path(os.getenv('VAIKUNTH_SETUP_DIR', str(Path.home()/'.vaikunth'/'setup')))
ATTACHMENT_CLEANUP_RUNTIME_ID=str(uuid.uuid4())
_ATTACHMENT_CLEANUP_LOCK=threading.Lock()
ATTACHMENT_CLEANUP_RESCAN_SECONDS=5*60
MAX_RECORDS = 3000
MAX_BACKUP = 8_000_000
MAX_CHAT_ARCHIVE = 48_000_000
MAX_ATTACHMENT = 25_000_000
MAX_ATTACHMENT_STORAGE = 250_000_000
ORPHAN_ATTACHMENT_GRACE_SECONDS=60*60
ATTACHMENT_TYPES = {
    '.txt': ('text/plain',), '.md': ('text/markdown','text/plain'), '.json': ('application/json','text/plain'),
    '.csv': ('text/csv','text/plain','application/vnd.ms-excel'), '.pdf': ('application/pdf',),
    '.png': ('image/png',), '.jpg': ('image/jpeg',), '.jpeg': ('image/jpeg',), '.webp': ('image/webp',),
    '.gif': ('image/gif',), '.wav': ('audio/wav','audio/x-wav'), '.mp3': ('audio/mpeg',), '.mp4': ('video/mp4',),
    '.py': ('text/plain',), '.ts': ('text/plain',), '.tsx': ('text/plain',),
    '.js': ('text/plain',), '.jsx': ('text/plain',), '.rs': ('text/plain',),
    '.css': ('text/plain',), '.xml': ('text/plain',),
    '.docx': ('application/vnd.openxmlformats-officedocument.wordprocessingml.document',),
    '.xlsx': ('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',),
    '.pptx': ('application/vnd.openxmlformats-officedocument.presentationml.presentation',),
}
MAX_ATTACHMENT_EXTRACTED = 50_000
MAX_OFFICE_UNPACKED = 50_000_000
MAX_ATTACHMENT_IMAGE_PIXELS = 20_000_000
MAX_PDF_PAGES = 200
MAX_PDF_PAGE_STREAM = 2_000_000
MAX_PDF_OCR_PAGES = 10
MAX_PDF_OCR_SECONDS = 90

def validate_image_content(data):
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width*image.height>MAX_ATTACHMENT_IMAGE_PIXELS:raise ValueError('Image exceeds the local OCR pixel limit.')
            image.verify()
    except (OSError,ValueError,Image.DecompressionBombError) as exc:
        raise ValueError('Invalid or oversized image attachment.') from exc

def extract_image_text(data):
    """Use a local Tesseract install when available; never upload the image."""
    validate_image_content(data)
    executable=shutil.which('tesseract')
    if not executable and os.name=='nt':
        candidate=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Tesseract-OCR'/'tesseract.exe'
        if candidate.is_file():executable=str(candidate)
    if not executable:return ''
    try:
        result=subprocess.run([executable,'stdin','stdout','-l','eng','--psm','3'],input=data,capture_output=True,timeout=15,check=False)
        if result.returncode!=0:return ''
        return result.stdout.decode('utf-8','replace')[:MAX_ATTACHMENT_EXTRACTED].strip()
    except (OSError,subprocess.TimeoutExpired):return ''

def extract_office_text(ext, data):
    """Extract bounded plain text from inert OOXML parts; never execute macros."""
    required={'.docx':'word/document.xml','.xlsx':'xl/workbook.xml','.pptx':'ppt/presentation.xml'}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos=archive.infolist()
            if len(infos)>2000 or sum(item.file_size for item in infos)>MAX_OFFICE_UNPACKED:
                raise ValueError('Office document expands beyond the extraction limit.')
            names={item.filename for item in infos}
            if required[ext] not in names or any(name.startswith('/') or '\\' in name or ':' in name or '..' in Path(name).parts for name in names):
                raise ValueError('Invalid Office document structure.')
            if ext=='.docx': selected=[required[ext]]
            elif ext=='.pptx': selected=[required[ext],*sorted(name for name in names if name.startswith('ppt/slides/slide') and name.endswith('.xml'))]
            else: selected=[required[ext],*sorted(name for name in names if name=='xl/sharedStrings.xml' or name.startswith('xl/worksheets/sheet') and name.endswith('.xml'))]
            output=[]
            for name in selected:
                root=ET.fromstring(archive.read(name))
                output.extend(node.text.strip() for node in root.iter() if node.tag.endswith('}t') and node.text and node.text.strip())
                if sum(map(len,output))>=MAX_ATTACHMENT_EXTRACTED: break
            return '\n'.join(output)[:MAX_ATTACHMENT_EXTRACTED]
    except (zipfile.BadZipFile,KeyError,ET.ParseError,RuntimeError) as exc:
        raise ValueError('Invalid Office document structure.') from exc

def pdf_renderer_executable():
    executable=shutil.which('pdftoppm')
    if executable or os.name!='nt':return executable
    local=os.environ.get('LOCALAPPDATA')
    if not local:return None
    packages=Path(local)/'Microsoft'/'WinGet'/'Packages'
    candidates=[]
    try:
        for package in packages.glob('oschwartz10612.Poppler_*'):
            candidates.extend(package.glob('poppler-*/Library/bin/pdftoppm.exe'))
    except OSError:
        return None
    return str(sorted(candidates,key=lambda path:path.parts[-4],reverse=True)[0]) if candidates else None

def extract_pdf_text(data):
    """Extract embedded PDF text and bounded local OCR from scanned pages."""
    from pypdf import PdfReader
    try:
        reader=PdfReader(io.BytesIO(data),strict=True,root_object_recovery_limit=1000,xref_stream_maximum_entries=100_000,xref_rebuild_maximum_entries=100_000)
        if reader.is_encrypted:return ''
        if len(reader.pages)>MAX_PDF_PAGES:raise ValueError('PDF exceeds the 200-page extraction limit.')
        output=[];total=0;scanned=[]
        for index,page in enumerate(reader.pages,1):
            stream=page.get_contents()
            if stream and len(stream.get_data())>MAX_PDF_PAGE_STREAM:raise ValueError('PDF page content exceeds the extraction limit.')
            text=page.extract_text() or ''
            if text.strip():
                piece=text[:MAX_ATTACHMENT_EXTRACTED-total]
                output.append(piece);total+=len(piece)
            elif index<=MAX_PDF_OCR_PAGES:
                scanned.append(index)
            if total>=MAX_ATTACHMENT_EXTRACTED:break
        pdftoppm=pdf_renderer_executable()
        tesseract=shutil.which('tesseract')
        if not tesseract and os.name=='nt':
            candidate=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Tesseract-OCR'/'tesseract.exe'
            if candidate.is_file():tesseract=str(candidate)
        if scanned and pdftoppm and tesseract and total<MAX_ATTACHMENT_EXTRACTED:
            deadline=time.monotonic()+MAX_PDF_OCR_SECONDS
            for index in scanned:
                if time.monotonic()>=deadline or total>=MAX_ATTACHMENT_EXTRACTED:break
                try:
                    with tempfile.TemporaryDirectory(prefix='vaikunth-pdf-ocr-') as temporary:
                        prefix=Path(temporary)/'page'
                        rendered=subprocess.run([pdftoppm,'-f',str(index),'-l',str(index),'-singlefile','-png','-r','120','-scale-to','2000','-',str(prefix)],input=data,capture_output=True,timeout=max(1,min(10,deadline-time.monotonic())),check=False)
                        image_path=prefix.with_suffix('.png')
                        if rendered.returncode!=0 or not image_path.is_file() or image_path.stat().st_size>15_000_000:continue
                        image=image_path.read_bytes();validate_image_content(image)
                        if time.monotonic()>=deadline:break
                        result=subprocess.run([tesseract,str(image_path),'stdout','-l','eng','--psm','3'],capture_output=True,timeout=max(1,min(10,deadline-time.monotonic())),check=False)
                        if result.returncode==0:
                            text=result.stdout.decode('utf-8','replace').strip()
                            if text:
                                piece=text[:MAX_ATTACHMENT_EXTRACTED-total]
                                output.append(piece);total+=len(piece)
                except (OSError,ValueError,subprocess.TimeoutExpired):
                    continue
        return '\n'.join(output)[:MAX_ATTACHMENT_EXTRACTED].strip()
    except ValueError:raise
    except Exception as exc:
        raise ValueError('Invalid or unsupported PDF structure.') from exc

def validate_pdf_content(data):
    """Validate a PDF without invoking optional rasterizers or OCR engines."""
    from pypdf import PdfReader
    try:
        reader=PdfReader(io.BytesIO(data),strict=True,root_object_recovery_limit=1000,xref_stream_maximum_entries=100_000,xref_rebuild_maximum_entries=100_000)
        if reader.is_encrypted:return True
        if len(reader.pages)>MAX_PDF_PAGES:raise ValueError('PDF exceeds the 200-page extraction limit.')
        for page in reader.pages:
            stream=page.get_contents()
            if stream and len(stream.get_data())>MAX_PDF_PAGE_STREAM:raise ValueError('PDF page content exceeds the extraction limit.')
        return True
    except ValueError:raise
    except Exception as exc:raise ValueError('Invalid or unsupported PDF structure.') from exc

def render_pdf_page_preview(data,page):
    """Render one validated PDF page to a bounded PNG instead of loading PDF bytes in a WebView."""
    from pypdf import PdfReader
    if not isinstance(data,(bytes,bytearray)) or len(data)>MAX_ATTACHMENT:
        raise HTTPException(413,'PDF exceeds the attachment size limit.')
    if not isinstance(page,int) or isinstance(page,bool) or page<1 or page>MAX_PDF_PAGES:
        raise HTTPException(422,'Choose a PDF page from 1 to 200.')
    try:
        reader=PdfReader(io.BytesIO(data),strict=True,root_object_recovery_limit=1000,xref_stream_maximum_entries=100_000,xref_rebuild_maximum_entries=100_000)
        if reader.is_encrypted:raise HTTPException(422,'Password-encrypted PDFs cannot be previewed.')
        if len(reader.pages)>MAX_PDF_PAGES:raise HTTPException(413,'PDF exceeds the 200-page preview limit.')
        if page>len(reader.pages):raise HTTPException(422,'The selected PDF page does not exist.')
        stream=reader.pages[page-1].get_contents()
        if stream and len(stream.get_data())>MAX_PDF_PAGE_STREAM:raise HTTPException(413,'PDF page content exceeds the preview limit.')
    except HTTPException:raise
    except Exception as exc:raise HTTPException(422,'Invalid or unsupported PDF structure.') from exc
    executable=pdf_renderer_executable()
    if not executable:raise HTTPException(503,'Local PDF preview requires the Poppler renderer.')
    try:
        with tempfile.TemporaryDirectory(prefix='vaikunth-pdf-preview-') as temporary:
            prefix=Path(temporary)/'page'
            rendered=subprocess.run([executable,'-f',str(page),'-l',str(page),'-singlefile','-png','-r','120','-scale-to','2000','-',str(prefix)],input=data,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
            image_path=prefix.with_suffix('.png')
            if rendered.returncode!=0 or not image_path.is_file():raise HTTPException(422,'The selected PDF page could not be rendered.')
            if image_path.stat().st_size>15_000_000:raise HTTPException(413,'Rendered PDF page exceeds the preview size limit.')
            image=image_path.read_bytes()
            try:validate_image_content(image)
            except ValueError as exc:raise HTTPException(422,'The PDF renderer returned an invalid preview image.') from exc
            return image
    except subprocess.TimeoutExpired as exc:raise HTTPException(422,'PDF page rendering exceeded its time limit.') from exc
    except OSError as exc:raise HTTPException(503,'The local PDF renderer could not be started.') from exc

def valid_attachment_content(ext,data):
    signatures={'.png':lambda b:b.startswith(b'\x89PNG\r\n\x1a\n'),'.jpg':lambda b:b.startswith(b'\xff\xd8\xff'),'.jpeg':lambda b:b.startswith(b'\xff\xd8\xff'),'.webp':lambda b:len(b)>=12 and b[:4]==b'RIFF' and b[8:12]==b'WEBP','.gif':lambda b:b.startswith((b'GIF87a',b'GIF89a')),'.pdf':lambda b:b.startswith(b'%PDF-'),'.wav':lambda b:len(b)>=12 and b[:4]==b'RIFF' and b[8:12]==b'WAVE','.mp3':lambda b:b.startswith(b'ID3') or len(b)>1 and b[0]==0xff and b[1]&0xe0==0xe0,'.mp4':lambda b:len(b)>=12 and b[4:8]==b'ftyp','.docx':lambda b:b.startswith(b'PK\x03\x04'),'.xlsx':lambda b:b.startswith(b'PK\x03\x04'),'.pptx':lambda b:b.startswith(b'PK\x03\x04')}
    check=signatures.get(ext)
    if check:
        if not check(data):return False
        if ext in ('.png','.jpg','.jpeg','.webp','.gif'):
            try:validate_image_content(data)
            except ValueError:return False
        if ext=='.pdf':
            try:validate_pdf_content(data)
            except ValueError:return False
        if ext in ('.docx','.xlsx','.pptx'):
            try:extract_office_text(ext,data)
            except ValueError:return False
        return True
    try:
        text=data.decode('utf-8')
        if any(ord(ch)<32 and ch not in '\r\n\t' for ch in text):return False
        if ext=='.json':json.loads(text)
        return True
    except (UnicodeDecodeError,ValueError):return False
# Records are inert user-owned data, never executable instructions.
KINDS = {
    'memory': ('fact','experience','preference','procedure','conversation'),
    'knowledge': ('note','document','source'),
    'skills': ('prompt','reference'),
    'tools': ('reference',),
    'computer': ('procedure',),
    'browser': ('bookmark',),
    'connections': ('reference',),
    'agents': ('profile',),
    'automation': ('reminder','timer','alarm'),
    'workspace': ('project','list','task','milestone','goal','note'),
    'communication': ('draft','contact','meeting','calendar_event'),
    'creation': ('document','brief','code'),
    'devices': ('inventory',),
}
class Record(BaseModel):
    model_config = ConfigDict(extra='forbid')
    module: str = Field(max_length=30)
    kind: str = Field(max_length=30)
    title: str = Field(min_length=1,max_length=160)
    content: str = Field(min_length=1,max_length=50000)
    tags: str = Field(default='',max_length=200)
    status: Literal['active','review','done','archived'] = 'active'
    due: str = Field(default='',max_length=40)
    expires_at: str = Field(default='',max_length=40)
    repeat_days: int = Field(default=0,ge=0,le=365)
    parent_id: str = Field(default='',max_length=36)
    project_id: str = Field(default='',max_length=36)
    @field_validator('title','content')
    @classmethod
    def nonblank(cls,v):
        if not v.strip(): raise ValueError('Blank record')
        return v.strip()
    @field_validator('due')
    @classmethod
    def valid_due(cls,v):
        if not v: return v
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        if d.tzinfo is None: raise ValueError('Due date requires timezone')
        return d.astimezone(timezone.utc).isoformat()
    @field_validator('expires_at')
    @classmethod
    def valid_expiration(cls,v):
        if not v:return v
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        if d.tzinfo is None:raise ValueError('Memory expiration requires timezone')
        return d.astimezone(timezone.utc).isoformat()

class Preferences(BaseModel):
    model_config=ConfigDict(extra='forbid')
    owner_name:str=Field('',max_length=100)
    language:Literal['auto','en','hi','mr','de','es','fr']='auto'
    personalization: str=Field('',max_length=2000)
    personality: Literal['balanced','concise','professional','friendly','technical']='balanced'
    custom_instructions:str=Field('',max_length=2000)
    context_enabled:bool=False
    theme:Literal['dark','light','system']='dark'
    accent:Literal['cyan','blue','violet','green']='cyan'
    reduced_motion:bool=False
    avatar:Literal['orb','minimal','none']='orb'
    avatar_scale:Literal['small','normal','large']='normal'

class Password(BaseModel):
    model_config=ConfigDict(extra='forbid')
    password:str=Field(min_length=12,max_length=256)
class Restore(Password):
    envelope:str=Field(min_length=20,max_length=MAX_BACKUP*2)
    confirm:bool=False
class EncryptLegacyAttachments(BaseModel):
    model_config=ConfigDict(extra='forbid')
    confirm:bool=False
    expected_count:int=Field(ge=0,le=MAX_RECORDS)
class Calculation(BaseModel):
    operation:Literal['add','subtract','multiply','divide']
    a:float=Field(allow_inf_nan=False,ge=-1e100,le=1e100)
    b:float=Field(allow_inf_nan=False,ge=-1e100,le=1e100)

class SnoozeReminder(BaseModel):
    model_config=ConfigDict(extra='forbid')
    minutes:Literal[5,10,15,30,60,120]
    idempotency_key:str=Field(min_length=36,max_length=36)
    @field_validator('idempotency_key')
    @classmethod
    def valid_idempotency_key(cls,value):
        try:return str(uuid.UUID(value))
        except ValueError as exc:raise ValueError('Snooze idempotency key must be a UUID.') from exc

class CompleteAutomation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_due:str=Field(min_length=1,max_length=64)
    @field_validator('expected_due')
    @classmethod
    def valid_expected_due(cls,value):
        try:due=datetime.fromisoformat(value.replace('Z','+00:00'))
        except ValueError as exc:raise ValueError('Expected due time must be a timezone-aware ISO datetime.') from exc
        if due.tzinfo is None or due.utcoffset() is None:raise ValueError('Expected due time must be a timezone-aware ISO datetime.')
        return due.astimezone(timezone.utc).isoformat()


def now(): return datetime.now(timezone.utc).isoformat()

def attachment_path(storage_name:str)->Path:
    if not storage_name or Path(storage_name).name!=storage_name or storage_name in ('.','..') or '/' in storage_name or '\\' in storage_name:
        raise ValueError('Invalid managed attachment storage name.')
    directory=(ROOT/'attachments').resolve()
    path=directory/storage_name
    try:resolved=path.resolve(strict=False)
    except (OSError,RuntimeError) as exc:raise ValueError('Invalid managed attachment storage path.') from exc
    if resolved.parent!=directory:raise ValueError('Managed attachment path escapes its storage directory.')
    return resolved

def private_chat_attachment_context(chat_id:str):
    """Resolve a canonical chat's unlocked private-folder key for one operation."""
    if not isinstance(chat_id,str) or not chat_id or len(chat_id)>64:
        raise HTTPException(404,'Protected chat not found.')
    # Import lazily: chat_workspace itself depends on this module's database.
    from backend import chat_workspace as cw
    with cw.store() as c:
        chat=cw.conversation(c,chat_id,include_messages=False)
        folder_id=chat['meta']['folder']
        if not folder_id:
            raise HTTPException(409,'Managed private attachments require a protected-folder chat.')
        key_folder_id=cw.protected_folder_ancestor(c,folder_id)
        if not key_folder_id:
            raise HTTPException(409,'Managed private attachments require a protected-folder chat.')
        key=cw.private_folder_key(c,folder_id)
        if key is None:
            raise HTTPException(423,'Unlock this folder before accessing its managed attachments.')
        return key_folder_id,key

def private_attachment_metadata(row,key):
    try:
        raw=chat_private.unseal(row['folder_id'],f"attachment-meta:{row['id']}",row['metadata'],key)
        value=json.loads(raw.decode('utf-8'))
        if not isinstance(value,dict) or set(value)!={'filename','media_type','sha256'}:
            raise ValueError('Invalid protected attachment metadata.')
        filename=value['filename'];media_type=value['media_type'];digest=value['sha256']
        if not isinstance(filename,str) or not isinstance(media_type,str) or not isinstance(digest,str) or len(filename)>240 or len(digest)!=64:
            raise ValueError('Invalid protected attachment metadata.')
        return value
    except (ValueError,UnicodeError,TypeError,KeyError) as exc:
        raise HTTPException(409,'Protected attachment metadata failed authentication or validation.') from exc

def migrate_private_chat_attachments(c,chat_id:str,old_folder_id:str,new_folder_id:str,old_key:bytes,new_key:bytes):
    """Re-encrypt a chat's private files for another protected key scope.

    New encrypted blobs are written under fresh managed names before their
    canonical rows are changed in the caller's SQLite transaction. If the
    transaction later rolls back, the unreferenced encrypted files are
    reclaimed by the existing managed-attachment orphan sweep.
    """
    if not old_folder_id or not new_folder_id or old_folder_id==new_folder_id:
        raise HTTPException(409,'Protected attachments can move only between distinct unlocked protected-folder keys.')
    rows=c.execute('SELECT id,chat_id,folder_id,storage_name,size,metadata,created FROM private_attachments WHERE chat_id=? ORDER BY id',(chat_id,)).fetchall()
    written=[]
    try:
        for row in rows:
            if row['folder_id']!=old_folder_id:
                raise HTTPException(409,'Protected attachment key scope does not match the conversation; verify the attachment before moving it.')
            try:
                source=attachment_path(row['storage_name'])
                if row['size']<1 or row['size']>chat_private.MAX_PRIVATE_ATTACHMENT_BYTES or source.stat().st_size>len(chat_private.PRIVATE_ATTACHMENT_MAGIC)+chat_private.NONCE_BYTES+chat_private.MAX_PRIVATE_ATTACHMENT_BYTES+16:
                    raise HTTPException(409,'Protected attachment exceeds its verified storage bounds; scope migration was stopped.')
                ciphertext=source.read_bytes()
                plaintext=chat_private.unseal_attachment(old_folder_id,row['id'],ciphertext,old_key)
            except (OSError,ValueError) as exc:
                raise HTTPException(409,'Protected attachment is missing or failed authentication; scope migration was stopped.') from exc
            metadata=private_attachment_metadata(row,old_key)
            if len(plaintext)!=row['size'] or not hmac.compare_digest(hashlib.sha256(plaintext).hexdigest(),metadata['sha256']):
                raise HTTPException(409,'Protected attachment integrity validation failed; scope migration was stopped.')
            storage=str(uuid.uuid4())+'.vpa'
            target=attachment_path(storage)
            sealed=chat_private.seal_attachment(new_folder_id,row['id'],plaintext,new_key)
            metadata_bytes=json.dumps(metadata,separators=(',',':'),ensure_ascii=False).encode('utf-8')
            sealed_metadata=chat_private.seal(new_folder_id,f"attachment-meta:{row['id']}",metadata_bytes,new_key)
            fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            written.append(target)
            with os.fdopen(fd,'wb') as output:
                output.write(sealed);output.flush();os.fsync(output.fileno())
            updated=c.execute('UPDATE private_attachments SET folder_id=?,storage_name=?,metadata=? WHERE id=? AND chat_id=? AND folder_id=? AND storage_name=?',(new_folder_id,storage,sealed_metadata,row['id'],chat_id,old_folder_id,row['storage_name']))
            if updated.rowcount!=1:
                raise HTTPException(409,'Protected attachment changed during scope migration; retry after refreshing the conversation.')
            c.execute('INSERT OR IGNORE INTO private_attachment_cleanup(id,storage_name,created) VALUES (?,?,?)',(str(uuid.uuid4()),row['storage_name'],now()))
    except BaseException:
        for path in written:
            try:path.unlink(missing_ok=True)
            except OSError:pass
        raise

def private_backup_key_folder(snapshot,folder_id):
    """Resolve the protected key ancestor from the portable snapshot routing tree."""
    folders=snapshot.get('folders',{}) if isinstance(snapshot,dict) else {}
    keys=snapshot.get('folder_keys',{}) if isinstance(snapshot,dict) else {}
    current=folder_id;seen=set()
    while current:
        if current in seen or len(seen)>=32:raise ValueError('Invalid private attachment folder ancestry.')
        seen.add(current)
        if current in keys:return current
        folder=folders.get(current)
        if not isinstance(folder,dict):raise ValueError('Private attachment references an unknown folder.')
        current=folder.get('parent','')
        if not isinstance(current,str):raise ValueError('Invalid private attachment folder ancestry.')
    return ''

def validate_private_backup_attachments(items,snapshot,record_map):
    """Validate sealed private attachment rows without decrypting their payloads."""
    if not isinstance(items,list) or len(items)>MAX_RECORDS:raise ValueError('Invalid private attachment list.')
    if items and not isinstance(snapshot,dict):raise ValueError('Private attachments require a Chat Workspace snapshot.')
    meta=snapshot.get('meta',{}) if isinstance(snapshot,dict) else {}
    seen=set();result=[]
    for item in items:
        if not isinstance(item,dict) or set(item)!={'id','chat_id','folder_id','size','metadata','created','ciphertext'}:raise ValueError('Invalid private attachment entry.')
        ident=str(uuid.UUID(item['id']));chat_id=str(uuid.UUID(item['chat_id']));folder_id=str(uuid.UUID(item['folder_id']))
        if ident in seen:raise ValueError('Duplicate private attachment ID.')
        seen.add(ident)
        if chat_id not in record_map or record_map[chat_id].module!='memory' or record_map[chat_id].kind!='conversation':raise ValueError('Private attachment references a missing canonical chat.')
        raw_meta=meta.get(chat_id)
        if not isinstance(raw_meta,dict):raise ValueError('Private attachment references missing Chat Workspace metadata.')
        from backend.chat_workspace import Meta
        chat_meta=Meta.model_validate(raw_meta)
        if not chat_meta.folder or private_backup_key_folder(snapshot,chat_meta.folder)!=folder_id:raise ValueError('Private attachment folder key does not match its canonical chat.')
        if isinstance(item['size'],bool) or not isinstance(item['size'],int) or not 1<=item['size']<=MAX_ATTACHMENT:raise ValueError('Invalid private attachment size.')
        if not isinstance(item['created'],str) or len(item['created'])>64:raise ValueError('Invalid private attachment timestamp.')
        sealed_metadata=item['metadata']
        if not isinstance(sealed_metadata,str) or not sealed_metadata.startswith('v1.') or len(sealed_metadata)>16_384:raise ValueError('Invalid sealed private attachment metadata.')
        try:
            raw_metadata=chat_private._unb64(sealed_metadata[3:],max_bytes=12_288)
            if len(raw_metadata)<chat_private.NONCE_BYTES+16:raise ValueError()
            blob=base64.b64decode(item['ciphertext'],validate=True)
        except (ValueError,TypeError,binascii.Error):raise ValueError('Invalid private attachment ciphertext.')
        expected=len(chat_private.PRIVATE_ATTACHMENT_MAGIC)+chat_private.NONCE_BYTES+item['size']+16
        if len(blob)!=expected or not blob.startswith(chat_private.PRIVATE_ATTACHMENT_MAGIC):raise ValueError('Private attachment ciphertext size or version is invalid.')
        result.append({'id':ident,'chat_id':chat_id,'folder_id':folder_id,'size':item['size'],'metadata':sealed_metadata,'created':item['created'],'blob':blob})
    return result

def cleanup_attachment_migration(c):
    """Finish post-commit plaintext cleanup; repeating after a crash is safe."""
    pending=c.execute('SELECT id,storage_name FROM attachment_migration_cleanup').fetchall()
    for row in pending:
        if c.execute('SELECT 1 FROM attachments WHERE storage_name=?',(row['storage_name'],)).fetchone():
            continue
        try:
            attachment_path(row['storage_name']).unlink(missing_ok=True)
        except (OSError,ValueError):
            continue
        c.execute('DELETE FROM attachment_migration_cleanup WHERE id=?',(row['id'],))

def cleanup_deleted_attachments(c):
    """Retry ordinary managed-file deletion after a committed record removal."""
    for row in c.execute('SELECT id,storage_name FROM attachment_delete_cleanup').fetchall():
        if c.execute('SELECT 1 FROM attachments WHERE storage_name=?',(row['storage_name'],)).fetchone():
            continue
        try:attachment_path(row['storage_name']).unlink(missing_ok=True)
        except (OSError,ValueError):continue
        c.execute('DELETE FROM attachment_delete_cleanup WHERE id=?',(row['id'],))

def cleanup_orphaned_managed_attachments(c):
    """On a new backend runtime, remove abandoned UUID-managed blobs only.

    Every managed blob uses a random UUID filename. Files younger than a one-hour
    grace window are preserved because upload/import creates the blob before its
    SQLite row. Scanning is protected by a
    per-database runtime marker and a SQLite write lock, so regular requests do
    not race the cleanup. Unrecognized files and symlinks are deliberately
    preserved. Referenced blobs and all retry-journal entries are protected.
    """
    directory=ROOT/'attachments'
    try:entries=list(directory.iterdir())
    except FileNotFoundError:return True
    except OSError:return False
    try:
        references={row[0] for row in c.execute('''
            SELECT storage_name FROM attachments
            UNION SELECT storage_name FROM private_attachments
            UNION SELECT storage_name FROM attachment_migration_cleanup
            UNION SELECT storage_name FROM attachment_delete_cleanup
            UNION SELECT storage_name FROM private_attachment_cleanup
        ''')}
    except sqlite3.Error:return False
    managed_name=re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.[a-z0-9]{1,10}$',re.IGNORECASE)
    complete=True
    for path in entries:
        if not managed_name.fullmatch(path.name) or path.name in references:continue
        try:
            if path.is_symlink() or not path.is_file():continue
            if time.time()-path.stat().st_mtime<ORPHAN_ATTACHMENT_GRACE_SECONDS:continue
            path.unlink()
        except OSError:
            complete=False
    return complete

def recover_orphaned_managed_attachments(c):
    """Run a throttled orphan sweep; old crash leftovers are eventually reclaimed."""
    with _ATTACHMENT_CLEANUP_LOCK:
        row=c.execute('SELECT runtime_id,last_scan FROM attachment_cleanup_runtime WHERE id=1').fetchone()
        now=time.monotonic()
        if row and row['runtime_id']==ATTACHMENT_CLEANUP_RUNTIME_ID and now-row['last_scan']<ATTACHMENT_CLEANUP_RESCAN_SECONDS:return
        # Do not perform filesystem cleanup inside the schema transaction. Take
        # an immediate lock so another initializer cannot scan concurrently.
        c.commit()
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT runtime_id,last_scan FROM attachment_cleanup_runtime WHERE id=1').fetchone()
        now=time.monotonic()
        if row and row['runtime_id']==ATTACHMENT_CLEANUP_RUNTIME_ID and now-row['last_scan']<ATTACHMENT_CLEANUP_RESCAN_SECONDS:
            c.commit();return
        complete=cleanup_orphaned_managed_attachments(c)
        # Do not throttle away a retry after a filesystem failure. The sweep
        # runs during database initialization; recording a failed scan as
        # complete would otherwise strand an old orphan for the rest of this
        # backend runtime.
        if complete:
            c.execute('INSERT INTO attachment_cleanup_runtime(id,runtime_id,last_scan) VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET runtime_id=excluded.runtime_id,last_scan=excluded.last_scan',(ATTACHMENT_CLEANUP_RUNTIME_ID,time.monotonic()))
        c.commit()

def validate_record(r):
    if r.kind not in KINDS.get(r.module,()): raise HTTPException(422,'Unknown record type.')
    if r.expires_at and (r.module!='memory' or r.kind=='conversation'):
        raise HTTPException(422,'Expiration dates are supported only for ordinary Memory records.')
    if r.module=='browser':
        try: u=urlsplit(r.content)
        except ValueError: raise HTTPException(422,'Invalid URL.')
        if u.scheme not in ('https','http') or not u.hostname or u.username or u.password or any(ord(c)<33 for c in r.content): raise HTTPException(422,'Use a public-style HTTP(S) URL without embedded credentials.')
    if r.module=='memory' and r.kind=='conversation':
        try:
            messages=json.loads(r.content)
            # [] is the normalized Chat Workspace metadata placeholder. Older v1/v2
            # imports remain accepted and are migrated into chat_messages on access.
            if messages!=[] and (not isinstance(messages,list) or not 1<=len(messages)<=40 or any(not isinstance(m,dict) or set(m)!={'role','content'} or m['role'] not in ('user','assistant') or not isinstance(m['content'],str) or not 1<=len(m['content'])<=12000 or not m['content'].strip() for m in messages)):raise ValueError()
        except (ValueError,TypeError,KeyError):raise HTTPException(422,'Invalid saved conversation.')
    if r.module=='automation' and not r.due: raise HTTPException(422,'Reminders and timers require a due date.')
    if r.module=='communication' and r.kind=='calendar_event' and not r.due: raise HTTPException(422,'Calendar events require a date and time.')
    if r.module=='workspace' and r.kind=='milestone' and not r.project_id: raise HTTPException(422,'Milestones must be linked to a Workspace project.')
    if r.repeat_days and not ((r.module=='automation' and r.kind=='reminder') or (r.module=='communication' and r.kind=='calendar_event')): raise HTTPException(422,'Only reminders and calendar events may repeat.')
    if r.parent_id:
        try:
            if str(uuid.UUID(r.parent_id))!=r.parent_id:raise ValueError()
        except (ValueError,TypeError,AttributeError):raise HTTPException(422,'Task parent ID must be a canonical UUID.')
        if r.module!='workspace' or r.kind!='task':raise HTTPException(422,'Only Workspace tasks may have a parent.')
    if r.project_id:
        try:
            if str(uuid.UUID(r.project_id))!=r.project_id:raise ValueError()
        except (ValueError,TypeError,AttributeError):raise HTTPException(422,'Project ID must be a canonical UUID.')
        if r.module!='workspace' or r.kind not in ('task','milestone'):raise HTTPException(422,'Only Workspace tasks and milestones may be linked to a project.')
    return r

def validate_task_parent(c,r,ident=''):
    if r.parent_id:
        if r.parent_id==ident:raise HTTPException(422,'A task cannot be its own parent.')
        try:parent=get_record(c,r.parent_id)
        except HTTPException as exc:
            if exc.status_code==404:raise HTTPException(422,'Choose an existing task or to-do list as the parent.') from exc
            raise
        if parent['module']!='workspace' or parent['kind'] not in ('list','task') or parent['status']=='archived':
            raise HTTPException(422,'A task parent must be an active Workspace task or to-do list.')
        if parent['kind']=='task' and parent.get('parent_id'):
            raise HTTPException(422,'Subtasks cannot contain further subtasks.')
        visited=set();current=parent
        while current:
            current_id=current['id']
            if current_id==ident:raise HTTPException(422,'Task parent links cannot form a cycle.')
            if current_id in visited:raise HTTPException(409,'Existing task parent links contain a cycle.')
            visited.add(current_id)
            next_id=current.get('parent_id','')
            current=get_record(c,next_id) if next_id else None
    if r.project_id:
        if r.project_id==ident:raise HTTPException(422,'A project cannot be its own task association.')
        try:project=get_record(c,r.project_id)
        except HTTPException as exc:
            if exc.status_code==404:raise HTTPException(422,'Choose an existing Workspace project.') from exc
            raise
        if project['module']!='workspace' or project['kind']!='project' or project['status']=='archived':
            raise HTTPException(422,'Tasks and milestones must be linked to an active Workspace project.')

def validate_restored_task_relationships(c,validated_records):
    all_records={row['id']:Record.model_validate_json(row['payload']) for row in c.execute('SELECT id,payload FROM records WHERE module=\'workspace\'')}
    all_records.update({ident:record for ident,record in validated_records if record.module=='workspace'})
    for ident,record in all_records.items():
        if record.kind=='milestone' and not record.project_id:raise ValueError()
        if record.parent_id:
            parent=all_records.get(record.parent_id)
            if record.kind!='task' or not parent or parent.kind not in ('list','task') or parent.status=='archived':raise ValueError()
            if parent.kind=='task' and parent.parent_id:raise ValueError()
            visited=set();current_id=record.parent_id
            while current_id:
                if current_id==ident or current_id in visited:raise ValueError()
                visited.add(current_id);current=all_records.get(current_id)
                current_id=current.parent_id if current else ''
        if record.project_id:
            project=all_records.get(record.project_id)
            if record.kind not in ('task','milestone') or not project or project.kind!='project' or project.status=='archived':raise ValueError()

@contextmanager
def db():
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    file=ROOT/'platform.sqlite3'
    # SQLite uses parameterized SQL, serialized writes, and transactional restore.
    if not file.exists():
        fd=os.open(file,os.O_CREAT|os.O_WRONLY,0o600);os.close(fd)
    c=sqlite3.connect(file,timeout=10);c.row_factory=sqlite3.Row
    try:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, module TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL)')
        c.execute('CREATE INDEX IF NOT EXISTS module_index ON records(module,updated)')
        c.execute('CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, action TEXT NOT NULL, module TEXT NOT NULL, record_id TEXT NOT NULL, at TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS action_receipts(id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, action TEXT NOT NULL, payload_hash TEXT NOT NULL, result_json TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN (\'completed\',\'undone\')), created TEXT NOT NULL, updated TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS reminder_delivery_claims(event_id TEXT PRIMARY KEY, reminder_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE, due TEXT NOT NULL, claimed_by TEXT NOT NULL DEFAULT \'\', lease_until TEXT NOT NULL DEFAULT \'\', delivered_at TEXT NOT NULL DEFAULT \'\', created TEXT NOT NULL)')
        c.execute('CREATE INDEX IF NOT EXISTS reminder_delivery_due_index ON reminder_delivery_claims(delivered_at,lease_until)')
        # Keep Notification Centre clearing separate from delivery claims: those claims are the scheduler's idempotency guard.
        c.execute('CREATE TABLE IF NOT EXISTS notification_center_dismissals(event_id TEXT PRIMARY KEY REFERENCES reminder_delivery_claims(event_id) ON DELETE CASCADE,dismissed_at TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS notification_center_preferences(id INTEGER PRIMARY KEY CHECK(id=1),retention_days INTEGER NOT NULL CHECK(retention_days BETWEEN 0 AND 365))')
        c.execute('INSERT OR IGNORE INTO notification_center_preferences(id,retention_days) VALUES(1,90)')
        c.execute('CREATE TABLE IF NOT EXISTS reminder_snoozes(idempotency_key TEXT PRIMARY KEY,reminder_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,payload_hash TEXT NOT NULL,result_due TEXT NOT NULL,created TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS attachments(id TEXT PRIMARY KEY, record_id TEXT NOT NULL UNIQUE REFERENCES records(id) ON DELETE CASCADE, filename TEXT NOT NULL, media_type TEXT NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL, storage_name TEXT NOT NULL UNIQUE, created TEXT NOT NULL, encrypted INTEGER NOT NULL DEFAULT 0 CHECK(encrypted IN (0,1)))')
        if 'encrypted' not in {r[1] for r in c.execute('PRAGMA table_info(attachments)')}:
            c.execute('ALTER TABLE attachments ADD COLUMN encrypted INTEGER NOT NULL DEFAULT 0 CHECK(encrypted IN (0,1))')
        c.execute('CREATE INDEX IF NOT EXISTS attachment_record_index ON attachments(record_id)')
        c.execute('CREATE TABLE IF NOT EXISTS attachment_migration_cleanup(id TEXT PRIMARY KEY,storage_name TEXT NOT NULL UNIQUE,created TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS attachment_delete_cleanup(id TEXT PRIMARY KEY,storage_name TEXT NOT NULL UNIQUE,created TEXT NOT NULL)')
        # Additive private-file store: never creates a Knowledge record or FTS row.
        # Chat/folder IDs are routing references; descriptive metadata is sealed.
        c.execute('CREATE TABLE IF NOT EXISTS private_attachments(id TEXT PRIMARY KEY,chat_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,folder_id TEXT NOT NULL,storage_name TEXT NOT NULL UNIQUE,size INTEGER NOT NULL,metadata TEXT NOT NULL,created TEXT NOT NULL)')
        c.execute('CREATE INDEX IF NOT EXISTS private_attachment_chat_index ON private_attachments(chat_id,created)')
        c.execute('CREATE TABLE IF NOT EXISTS private_attachment_cleanup(id TEXT PRIMARY KEY,storage_name TEXT NOT NULL UNIQUE,created TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS attachment_cleanup_runtime(id INTEGER PRIMARY KEY CHECK(id=1),runtime_id TEXT NOT NULL,last_scan REAL NOT NULL DEFAULT 0)')
        if 'last_scan' not in {r[1] for r in c.execute('PRAGMA table_info(attachment_cleanup_runtime)')}:
            c.execute('ALTER TABLE attachment_cleanup_runtime ADD COLUMN last_scan REAL NOT NULL DEFAULT 0')
        c.execute("CREATE TRIGGER IF NOT EXISTS private_attachment_blob_cleanup BEFORE DELETE ON private_attachments BEGIN INSERT OR IGNORE INTO private_attachment_cleanup(id,storage_name,created) VALUES (OLD.id,OLD.storage_name,strftime('%Y-%m-%dT%H:%M:%fZ','now')); END")
        cleanup_private_attachment_files(c)
        cleanup_attachment_migration(c)
        cleanup_deleted_attachments(c)
        recover_orphaned_managed_attachments(c)
        # Startup schema/cleanup work may have performed DML. Commit it before
        # yielding so request handlers can safely begin their own transaction.
        # Cleanup remains retryable if this commit fails because its journal
        # rows are deleted in the same transaction as the filesystem replay.
        c.commit()
        yield c;c.commit()
    except BaseException:
        c.rollback();raise
    finally:c.close()

def audit(c,action,module,ident=''):
    c.execute('INSERT INTO audit(action,module,record_id,at) VALUES (?,?,?,?)',(action,module,ident,now()))
    c.execute('DELETE FROM audit WHERE id NOT IN (SELECT id FROM audit ORDER BY id DESC LIMIT 1000)')

def unpack(row,c=None,allow_locked_private=False):
    payload=json.loads(row['payload'])
    if 'private_metadata' in payload:
        if c is None:raise HTTPException(423,'Unlock this folder before accessing private conversation metadata.')
        from backend.chat_workspace import reveal_private_record_metadata
        try:payload=reveal_private_record_metadata(c,row['id'],payload)
        except HTTPException as exc:
            if exc.status_code!=423 or not allow_locked_private:raise
            envelope=payload.pop('private_metadata')
            payload['private_metadata_envelope']=envelope
    return {'id':row['id'],**payload,'created':row['created'],'updated':row['updated']}

def preferences(c):
    row=c.execute('SELECT payload FROM settings WHERE id=1').fetchone()
    return Preferences.model_validate_json(row[0]) if row else Preferences()

def write_preferences(c,p):
    c.execute('INSERT INTO settings VALUES(1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(p.model_dump_json(),))

def get_record(c,ident):
    row=c.execute('SELECT * FROM records WHERE id=?',(ident,)).fetchone()
    if not row: raise HTTPException(404,'Record not found.')
    return unpack(row,c)

def search_records(c,modules,query='',limit=100,active_only=False,kind=''):
    marks=','.join('?' for _ in modules)
    rows=[]
    for row in c.execute(f'SELECT * FROM records WHERE module IN ({marks}) ORDER BY updated DESC',tuple(modules)):
        try:rows.append(unpack(row,c))
        except HTTPException as exc:
            if exc.status_code!=423:raise
    rows=[r for r in rows if not (r['kind']=='conversation' and r['status']=='archived')]
    if kind: rows=[r for r in rows if r['kind']==kind]
    if active_only:
        current=datetime.now(timezone.utc).isoformat()
        rows=[r for r in rows if r['status']=='active' and r['kind']!='conversation' and (not r.get('expires_at') or r['expires_at']>current)]
    if query.strip():
        terms=list(dict.fromkeys(re.findall(r'[^\W_]+',query.casefold(),re.UNICODE)))[:40]
        if not terms:return []
        def rank(r):
            title=(r['title']+' '+r['tags']).casefold();body=r['content'].casefold()
            return sum(3*(t in title)+(t in body) for t in terms)
        rows=sorted((r for r in rows if rank(r)>0),key=rank,reverse=True)
    return rows[:limit]

def local_context(query):
    """Explicit caller opt-in only. Do not send this context to any cloud model."""
    with db() as c:
        p=preferences(c)
        if not p.context_enabled:raise HTTPException(403,'Enable local context in Setup Memory first.')
        records=search_records(c,['memory','knowledge'],query,5,True)
        # Bounds are per record, and raw content is clearly distinguished from instructions.
        ctx=[{'source':r['id'],'title':r['title'],'kind':r['kind'],'content':r['content'][:1800]} for r in records]
        profile={'name':p.owner_name,'language':p.language,'preferences':p.personalization,'style':p.personality,'custom_instructions':p.custom_instructions}
        audit(c,'local_context','memory')
        return json.dumps({'profile':profile,'references':ctx},ensure_ascii=False), [r['id'] for r in records]

@router.get('/preferences')
def read_preferences(request:Request):
    voice.guard(request)
    with db() as c:return preferences(c)
@router.put('/preferences')
def put_preferences(p:Preferences,request:Request):
    voice.guard(request)
    with db() as c:write_preferences(c,p);audit(c,'preferences_saved','settings')
    return p

@router.get('/records')
def records(request:Request,module:str,query:str='',limit:int=100,kind:str='',record_id:str='',parent_id:str='',project_id:str=''):
    voice.guard(request)
    if module not in KINDS or len(query)>500 or not 1<=limit<=300 or (kind and kind not in KINDS[module]):raise HTTPException(422,'Invalid search.')
    if len(record_id)>64:raise HTTPException(422,'Invalid record ID.')
    if parent_id and module!='workspace':raise HTTPException(422,'Parent filtering is available only for Workspace tasks.')
    if project_id and module!='workspace':raise HTTPException(422,'Project filtering is available only for Workspace records.')
    with db() as c:
        if record_id:
            r=get_record(c,record_id)
            if r['module']!=module or (kind and r['kind']!=kind) or (r['kind']=='conversation' and r['status']=='archived'):raise HTTPException(404,'Record not found.')
            if r['module']=='memory' and r['kind']=='conversation':
                from backend.chat_workspace import conversation,ensure_tables
                ensure_tables(c);r=conversation(c,record_id)
            return {'records':[r]}
        rows=search_records(c,[module],query,MAX_RECORDS,kind=kind)
        if parent_id:
            try:
                if str(uuid.UUID(parent_id))!=parent_id:raise ValueError()
            except (ValueError,TypeError,AttributeError):raise HTTPException(422,'Invalid parent task ID.')
            rows=[r for r in rows if r.get('parent_id','')==parent_id]
        if project_id:
            try:
                if str(uuid.UUID(project_id))!=project_id:raise ValueError()
            except (ValueError,TypeError,AttributeError):raise HTTPException(422,'Invalid project ID.')
            rows=[r for r in rows if r.get('project_id','')==project_id]
        return {'records':rows[:limit]}

@router.get('/navigation/search')
def navigation_search(request:Request,query:str='',limit:int=50):
    voice.guard(request)
    if not query.strip() or len(query)>500 or not 1<=limit<=100:raise HTTPException(422,'Enter a search term.')
    with db() as c:
        rows=search_records(c,list(KINDS),query,limit)
        return {'records':[{k:r[k] for k in ('id','module','kind','title','tags','status','updated')} for r in rows]}

@router.post('/records',status_code=201)
def create_record(r:Record,request:Request):
    voice.guard(request);validate_record(r);ident=str(uuid.uuid4());at=now()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        validate_task_parent(c,r)
        if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=MAX_RECORDS:raise HTTPException(409,'Record limit reached.')
        c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(ident,r.module,r.model_dump_json(),at,at));audit(c,'created',r.module,ident)
        if r.module=='memory' and r.kind=='conversation':
            from backend.chat_workspace import ensure_tables,migrate_legacy_records
            ensure_tables(c);migrate_legacy_records(c,[ident])
        created=get_record(c,ident)
        if r.module=='memory' and r.kind=='conversation':created['content']=r.content
        return created
@router.put('/records/{ident}')
def update_record(ident:str,r:Record,request:Request):
    voice.guard(request);validate_record(r)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');old=get_record(c,ident)
        validate_task_parent(c,r,ident)
        if old['module']!=r.module:raise HTTPException(422,'Module cannot be changed.')
        if old['kind']=='conversation' or r.kind=='conversation':raise HTTPException(409,'Use Chat workspace to modify conversations.')
        attachment=c.execute('SELECT 1 FROM attachments WHERE record_id=?',(ident,)).fetchone()
        if attachment and r.kind!='document':
            raise HTTPException(409,'Managed attachment document type is controlled by the Files manager.')
        if old['kind']=='project' and (r.kind!='project' or r.status=='archived') and c.execute("SELECT 1 FROM records WHERE module='workspace' AND json_extract(payload,'$.project_id')=? LIMIT 1",(ident,)).fetchone():
            raise HTTPException(409,'Move or remove linked Workspace records before archiving or changing this project.')
        if old['kind']!=r.kind or r.status=='archived':
            from backend.chat_workspace import unlink_workspace_record
            unlink_workspace_record(c,ident)
        c.execute('UPDATE records SET payload=?, updated=? WHERE id=?',(r.model_dump_json(),now(),ident));audit(c,'updated',r.module,ident)
        return get_record(c,ident)
@router.delete('/records/{ident}')
def delete_record(ident:str,request:Request):
    voice.guard(request)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');r=get_record(c,ident)
        if r['kind']=='conversation':raise HTTPException(409,'Use Chat workspace Recently Deleted to remove conversations.')
        if r['module']=='workspace' and r['kind'] in ('list','task'):
            if c.execute("SELECT 1 FROM records WHERE module='workspace' AND json_extract(payload,'$.parent_id')=? LIMIT 1",(ident,)).fetchone():
                raise HTTPException(409,'Move or remove the child tasks before deleting this task or list.')
        if r['module']=='workspace' and r['kind']=='project' and c.execute("SELECT 1 FROM records WHERE module='workspace' AND json_extract(payload,'$.project_id')=? LIMIT 1",(ident,)).fetchone():
            raise HTTPException(409,'Move or remove linked Workspace records before deleting this project.')
        if r['module'] in ('workspace','knowledge','memory'):
            from backend.chat_workspace import unlink_workspace_record
            unlink_workspace_record(c,ident)
        attachment=c.execute('SELECT id,storage_name FROM attachments WHERE record_id=?',(ident,)).fetchone()
        if attachment:
            c.execute('INSERT OR IGNORE INTO attachment_delete_cleanup(id,storage_name,created) VALUES (?,?,?)',(attachment['id'],attachment['storage_name'],now()))
        c.execute('DELETE FROM records WHERE id=?',(ident,));audit(c,'deleted',r['module'],ident)
    if attachment:
        # The cleanup journal is durable recovery state. Replay it after the
        # record deletion transaction commits so a successful immediate unlink
        # also clears its journal row; on failure the row remains for retry.
        with db() as cleanup_db:
            cleanup_deleted_attachments(cleanup_db)
    return {'deleted':True}

@router.get('/files')
def list_attachments(request:Request,query:str=''):
    voice.guard(request)
    if len(query)>500:raise HTTPException(422,'Search query is too long.')
    with db() as c:
        summary=c.execute('SELECT COUNT(*),COALESCE(SUM(size),0) FROM attachments').fetchone()
        legacy_count=c.execute('SELECT COUNT(*) FROM attachments WHERE encrypted=0').fetchone()[0]
        cleanup_pending=c.execute('SELECT COUNT(*) FROM attachment_migration_cleanup').fetchone()[0]
        rows=c.execute('SELECT a.id,a.record_id,a.filename,a.media_type,a.size,a.sha256,a.created,a.encrypted,r.payload FROM attachments a JOIN records r ON r.id=a.record_id ORDER BY a.created DESC LIMIT ?', (MAX_RECORDS,)).fetchall()
        items=[]
        for row in rows:
            payload=json.loads(row['payload'])
            if query.casefold() not in (row['filename']+' '+payload.get('title','')+' '+payload.get('tags','')).casefold():continue
            items.append({k:row[k] for k in ('id','record_id','filename','media_type','size','sha256','created')}|{'title':payload.get('title',''),'encrypted_at_rest':bool(row['encrypted'])})
        return {'files':items,'total_files':summary[0],'total_bytes':summary[1],
                'legacy_plaintext_files':legacy_count,'plaintext_cleanup_pending':cleanup_pending}

@router.post('/files/encrypt-legacy')
def encrypt_legacy_attachments(p:EncryptLegacyAttachments,request:Request):
    """Migrate legacy plaintext attachment binaries using staged encrypted copies."""
    voice.guard(request)
    if not p.confirm:
        raise HTTPException(409,'Explicitly confirm migration after reviewing the legacy file count and key-loss warning.')
    staged=[]
    committed=False
    directory=ROOT/'attachments'
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            rows=c.execute('SELECT id,storage_name,size,sha256 FROM attachments WHERE encrypted=0 ORDER BY id').fetchall()
            if len(rows)!=p.expected_count:
                raise HTTPException(409,'The legacy attachment count changed. Refresh the file list and retry.')
            # Validate the persistent OS key before creating any migrated copies.
            attachment_crypto.encrypt('keyring-preflight',b'')
            for row in rows:
                source=attachment_path(row['storage_name'])
                try:plaintext=source.read_bytes()
                except OSError:raise HTTPException(409,'A legacy attachment is missing; repair it before migration.')
                if len(plaintext)!=row['size'] or not hmac.compare_digest(hashlib.sha256(plaintext).hexdigest(),row['sha256']):
                    raise HTTPException(409,'A legacy attachment failed integrity validation; repair it before migration.')
                extension=Path(row['storage_name']).suffix.casefold()
                new_name=str(uuid.uuid4())+extension
                target=attachment_path(new_name)
                ciphertext=attachment_crypto.encrypt(row['id'],plaintext)
                try:
                    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                    with os.fdopen(fd,'wb') as output:
                        output.write(ciphertext);output.flush();os.fsync(output.fileno())
                except OSError:
                    try:target.unlink(missing_ok=True)
                    except OSError:pass
                    raise
                staged.append(target)
                # Read back and authenticate the exact bytes that will be pointed to by SQLite.
                checked=attachment_crypto.decrypt(row['id'],target.read_bytes())
                if checked!=plaintext:
                    raise HTTPException(409,'A staged encrypted attachment failed verification.')
                c.execute('INSERT INTO attachment_migration_cleanup VALUES (?,?,?)',(str(uuid.uuid4()),row['storage_name'],now()))
                updated=c.execute('UPDATE attachments SET storage_name=?,encrypted=1 WHERE id=? AND encrypted=0',(new_name,row['id']))
                if updated.rowcount!=1:
                    raise HTTPException(409,'Attachment changed during migration; retry after refreshing.')
            if rows:
                audit(c,'legacy_attachments_encrypted','knowledge',str(len(rows)))
            c.commit()
            committed=True
            cleanup_attachment_migration(c)
            pending=c.execute('SELECT COUNT(*) FROM attachment_migration_cleanup').fetchone()[0]
        return {'migrated':len(rows),'legacy_plaintext_files':0,'plaintext_cleanup_pending':pending}
    except HTTPException:
        if not committed:
            for path in staged:
                try:path.unlink(missing_ok=True)
                except OSError:pass
        raise
    except (OSError,ValueError,RuntimeError) as exc:
        if not committed:
            for path in staged:
                try:path.unlink(missing_ok=True)
                except OSError:pass
        if isinstance(exc,HTTPException):raise
        raise HTTPException(503,'Attachment migration could not complete. No plaintext files were removed; verify OS credential-store availability and retry.') from exc

@router.post('/files',status_code=201)
def upload_attachment(request:Request,file:UploadFile=File(...)):
    voice.guard(request)
    raw_filename=file.filename or ''
    if '/' in raw_filename or '\\' in raw_filename:raise HTTPException(415,'Path components are not valid filenames.')
    filename=Path(raw_filename).name
    ext=Path(filename).suffix.casefold()
    media=(file.content_type or '').split(';',1)[0].strip().casefold()
    if not filename or len(filename)>240 or ext not in ATTACHMENT_TYPES or media not in ATTACHMENT_TYPES[ext]:
        raise HTTPException(415,'Unsupported filename or media type.')
    data=file.file.read(MAX_ATTACHMENT+1)
    if not data:raise HTTPException(422,'Empty files are not accepted.')
    if len(data)>MAX_ATTACHMENT:raise HTTPException(413,'File exceeds the 25 MB limit.')
    if not valid_attachment_content(ext,data):raise HTTPException(415,'File contents do not match the selected file type.')
    ident=str(uuid.uuid4());storage=str(uuid.uuid4())+ext;record_id=str(uuid.uuid4());digest=hashlib.sha256(data).hexdigest();at=now()
    directory=ROOT/'attachments';directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    target=directory/storage;created=False
    try:
        stored=attachment_crypto.encrypt(ident,data)
        fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        created=True
        with os.fdopen(fd,'wb') as out:out.write(stored)
        text_exts={'.txt','.md','.json','.csv','.py','.ts','.tsx','.js','.jsx','.rs','.css','.xml'}
        extracted=data.decode('utf-8-sig')[:MAX_ATTACHMENT_EXTRACTED] if ext in text_exts else extract_office_text(ext,data) if ext in ('.docx','.xlsx','.pptx') else extract_image_text(data) if ext in ('.png','.jpg','.jpeg','.webp','.gif') else extract_pdf_text(data) if ext=='.pdf' else ''
        record_content=extracted.strip() or f'Local attachment · {media} · {len(data)} bytes · SHA-256 {digest}'
        record=Record(module='knowledge',kind='document',title=filename,content=record_content)
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT COUNT(*) FROM records').fetchone()[0]>=MAX_RECORDS:raise HTTPException(409,'Record limit reached.')
            used=c.execute('SELECT COALESCE((SELECT SUM(size) FROM attachments),0)+COALESCE((SELECT SUM(size) FROM private_attachments),0)').fetchone()[0]
            if used+len(data)>MAX_ATTACHMENT_STORAGE:raise HTTPException(413,'Managed attachment storage quota reached.')
            c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(record_id,'knowledge',record.model_dump_json(),at,at))
            c.execute('INSERT INTO attachments(id,record_id,filename,media_type,size,sha256,storage_name,created,encrypted) VALUES (?,?,?,?,?,?,?,?,1)',(ident,record_id,filename,media,len(data),digest,storage,at))
            audit(c,'attachment_uploaded','knowledge',record_id)
        return {'id':ident,'record_id':record_id,'filename':filename,'media_type':media,'size':len(data),'sha256':digest,'created':at,'title':filename,'encrypted_at_rest':True}
    except BaseException:
        if created:
            try:target.unlink(missing_ok=True)
            except OSError:pass
        raise
    finally:file.file.close()

def attachment_file(ident:str,request:Request,download:bool):
    voice.guard(request)
    if len(ident)>64:raise HTTPException(404,'Attachment not found.')
    with db() as c:
        row=c.execute('SELECT id,filename,media_type,storage_name,size,sha256,encrypted FROM attachments WHERE id=?',(ident,)).fetchone()
        if not row:raise HTTPException(404,'Attachment not found.')
        try:path=attachment_path(row['storage_name'])
        except ValueError:raise HTTPException(409,'Attachment storage reference is invalid.')
        if not path.is_file():raise HTTPException(410,'Attachment data is missing.')
        try:data=attachment_crypto.decrypt(row['id'],path.read_bytes()) if row['encrypted'] else path.read_bytes()
        except (OSError,ValueError):raise HTTPException(409,'Attachment could not be decrypted or failed integrity validation.')
        if len(data)!=row['size'] or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),row['sha256']):
            raise HTTPException(409,'Attachment integrity validation failed.')
        disposition='attachment' if download else 'inline'
        return Response(data,media_type=row['media_type'],headers={'Content-Disposition':f"{disposition}; filename*=UTF-8''{quote(row['filename'])}",'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})

@router.get('/files/{ident}/content')
def preview_attachment(ident:str,request:Request):return attachment_file(ident,request,False)

@router.get('/files/{ident}/preview')
def preview_attachment_pdf_page(ident:str,request:Request,page:int=1):
    voice.guard(request)
    with db() as c:
        row=c.execute('SELECT id,media_type,storage_name,size,sha256,encrypted FROM attachments WHERE id=?',(ident,)).fetchone()
    if not row:raise HTTPException(404,'Attachment not found.')
    if row['media_type']!='application/pdf':raise HTTPException(415,'Only PDF attachments use the safe page-preview route.')
    try:path=attachment_path(row['storage_name'])
    except ValueError as exc:raise HTTPException(409,'Attachment storage reference is invalid.') from exc
    if not path.is_file():raise HTTPException(410,'Attachment data is missing.')
    try:data=attachment_crypto.decrypt(row['id'],path.read_bytes()) if row['encrypted'] else path.read_bytes()
    except (OSError,ValueError) as exc:raise HTTPException(409,'Attachment could not be decrypted or failed integrity validation.') from exc
    if len(data)!=row['size'] or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),row['sha256']):raise HTTPException(409,'Attachment integrity validation failed.')
    image=render_pdf_page_preview(data,page)
    return Response(image,media_type='image/png',headers={'Content-Disposition':'inline; filename="pdf-page-preview.png"','X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})

@router.get('/files/{ident}/download')
def download_attachment(ident:str,request:Request):return attachment_file(ident,request,True)

def private_attachment_file(ident:str,request:Request,download:bool):
    voice.guard(request)
    if len(ident)>64:raise HTTPException(404,'Protected attachment not found.')
    with db() as c:
        row=c.execute('SELECT id,chat_id,folder_id,storage_name,size,metadata,created FROM private_attachments WHERE id=?',(ident,)).fetchone()
    if not row:raise HTTPException(404,'Protected attachment not found.')
    key_folder_id,key=private_chat_attachment_context(row['chat_id'])
    if key_folder_id!=row['folder_id']:
        raise HTTPException(409,'The protected chat moved to a different key scope; relink or restore the attachment from a verified backup.')
    metadata=private_attachment_metadata(row,key)
    try:path=attachment_path(row['storage_name'])
    except ValueError as exc:raise HTTPException(409,'Protected attachment storage reference is invalid.') from exc
    if not path.is_file():raise HTTPException(410,'Protected attachment data is missing.')
    try:
        data=chat_private.unseal_attachment(row['folder_id'],row['id'],path.read_bytes(),key)
    except (OSError,ValueError):
        raise HTTPException(409,'Protected attachment could not be decrypted or failed authentication.')
    if len(data)!=row['size'] or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),metadata['sha256']):
        raise HTTPException(409,'Protected attachment integrity validation failed.')
    disposition='attachment' if download else 'inline'
    return Response(data,media_type=metadata['media_type'],headers={'Content-Disposition':f"{disposition}; filename*=UTF-8''{quote(metadata['filename'])}",'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})

def cleanup_private_attachment_files(c):
    """Finish encrypted blob cleanup after deletion commits; safe to retry on startup."""
    for row in c.execute('SELECT id,storage_name FROM private_attachment_cleanup').fetchall():
        if c.execute('SELECT 1 FROM private_attachments WHERE storage_name=?',(row['storage_name'],)).fetchone():
            continue
        try:attachment_path(row['storage_name']).unlink(missing_ok=True)
        except (OSError,ValueError):continue
        c.execute('DELETE FROM private_attachment_cleanup WHERE id=?',(row['id'],))

@router.delete('/chat-private/files/{ident}')
def delete_private_chat_attachment(ident:str,request:Request):
    voice.guard(request)
    if len(ident)>64:raise HTTPException(404,'Protected attachment not found.')
    with db() as c:
        row=c.execute('SELECT id,chat_id,folder_id,storage_name FROM private_attachments WHERE id=?',(ident,)).fetchone()
    if not row:raise HTTPException(404,'Protected attachment not found.')
    key_folder_id,_=private_chat_attachment_context(row['chat_id'])
    if key_folder_id!=row['folder_id']:
        raise HTTPException(409,'The protected chat moved to a different key scope; relink or restore the attachment from a verified backup.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        current=c.execute('SELECT id,chat_id,folder_id,storage_name FROM private_attachments WHERE id=?',(ident,)).fetchone()
        if not current:raise HTTPException(404,'Protected attachment not found.')
        if current['chat_id']!=row['chat_id'] or current['folder_id']!=row['folder_id'] or current['storage_name']!=row['storage_name']:
            raise HTTPException(409,'Protected attachment changed during deletion; refresh and retry.')
        c.execute('INSERT OR IGNORE INTO private_attachment_cleanup(id,storage_name,created) VALUES (?,?,?)',(ident,current['storage_name'],now()))
        c.execute('DELETE FROM private_attachments WHERE id=?',(ident,))
        cleanup_private_attachment_files(c)
        pending=c.execute('SELECT COUNT(*) FROM private_attachment_cleanup WHERE id=?',(ident,)).fetchone()[0]
        audit(c,'private_attachment_deleted','private_chat',row['chat_id'])
    return {'deleted':True,'cleanup_pending':bool(pending)}

@router.post('/chat-private/chats/{chat_id}/files',status_code=201)
def upload_private_chat_attachment(chat_id:str,request:Request,file:UploadFile=File(...)):
    """Attach opaque encrypted bytes to an unlocked protected canonical chat.

    This route deliberately skips Knowledge record creation, OCR/text extraction,
    ordinary Files listing, and FTS indexing. Routing IDs and byte size remain
    local SQLite metadata; filename, media type and digest are folder-key sealed.
    """
    voice.guard(request)
    key_folder_id,key=private_chat_attachment_context(chat_id)
    raw_filename=file.filename or ''
    if '/' in raw_filename or '\\' in raw_filename:raise HTTPException(415,'Path components are not valid filenames.')
    filename=Path(raw_filename).name
    ext=Path(filename).suffix.casefold()
    media=(file.content_type or '').split(';',1)[0].strip().casefold()
    if not filename or len(filename)>240 or ext not in ATTACHMENT_TYPES or media not in ATTACHMENT_TYPES[ext]:
        raise HTTPException(415,'Unsupported filename or media type.')
    data=file.file.read(MAX_ATTACHMENT+1)
    if not data:raise HTTPException(422,'Empty files are not accepted.')
    if len(data)>MAX_ATTACHMENT:raise HTTPException(413,'File exceeds the 25 MB limit.')
    if not valid_attachment_content(ext,data):raise HTTPException(415,'File contents do not match the selected file type.')
    ident=str(uuid.uuid4());storage=str(uuid.uuid4())+'.vpa';digest=hashlib.sha256(data).hexdigest();at=now()
    metadata=json.dumps({'filename':filename,'media_type':media,'sha256':digest},separators=(',',':'),ensure_ascii=False).encode('utf-8')
    encrypted_metadata=chat_private.seal(key_folder_id,f'attachment-meta:{ident}',metadata,key)
    stored=chat_private.seal_attachment(key_folder_id,ident,data,key)
    directory=ROOT/'attachments';directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    target=attachment_path(storage);created=False
    try:
        fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);created=True
        with os.fdopen(fd,'wb') as out:out.write(stored)
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            # Encryption can take time for a large upload. Re-check its canonical
            # chat/key scope under the same write transaction as the row insert;
            # a folder move or lock during encryption must not leave an
            # attachment that was encrypted under stale routing credentials.
            from backend import chat_workspace as cw
            chat=cw.conversation(c,chat_id,include_messages=False)
            current_folder_id=chat['meta']['folder']
            current_key_folder_id=cw.protected_folder_ancestor(c,current_folder_id) if current_folder_id else ''
            if current_key_folder_id!=key_folder_id:
                raise HTTPException(409,'Protected chat folder changed during upload. Retry after checking the folder.')
            current_key=cw.private_folder_key(c,current_folder_id)
            if not hmac.compare_digest(current_key,key):
                raise HTTPException(409,'Protected folder key changed during upload. Retry after unlocking the folder.')
            used=c.execute('SELECT COALESCE((SELECT SUM(size) FROM attachments),0)+COALESCE((SELECT SUM(size) FROM private_attachments),0)').fetchone()[0]
            if used+len(data)>MAX_ATTACHMENT_STORAGE:raise HTTPException(413,'Managed attachment storage quota reached.')
            c.execute('INSERT INTO private_attachments(id,chat_id,folder_id,storage_name,size,metadata,created) VALUES (?,?,?,?,?,?,?)',(ident,chat_id,key_folder_id,storage,len(data),encrypted_metadata,at))
            audit(c,'private_attachment_uploaded','private_chat',chat_id)
        return {'id':ident,'chat_id':chat_id,'filename':filename,'media_type':media,'size':len(data),'created':at,'encrypted_at_rest':True,'metadata_encrypted':True,'searchable':False}
    except BaseException:
        if created:
            try:target.unlink(missing_ok=True)
            except OSError:pass
        raise
    finally:file.file.close()

@router.get('/chat-private/chats/{chat_id}/files')
def list_private_chat_attachments(chat_id:str,request:Request,response:Response):
    voice.guard(request)
    # Names and media types are decrypted folder-key metadata. Prevent ordinary
    # HTTP caches from retaining this response after the protected view locks.
    response.headers['Cache-Control']='no-store'
    key_folder_id,key=private_chat_attachment_context(chat_id)
    with db() as c:
        rows=c.execute('SELECT id,chat_id,folder_id,storage_name,size,metadata,created FROM private_attachments WHERE chat_id=? ORDER BY created DESC LIMIT ?', (chat_id,MAX_RECORDS)).fetchall()
    files=[]
    for row in rows:
        if row['folder_id']!=key_folder_id:continue
        value=private_attachment_metadata(row,key)
        files.append({'id':row['id'],'chat_id':chat_id,'filename':value['filename'],'media_type':value['media_type'],'size':row['size'],'created':row['created'],'encrypted_at_rest':True,'metadata_encrypted':True,'searchable':False})
    return {'files':files,'total_files':len(files),'private':True}

@router.get('/chat-private/files/{ident}/content')
def preview_private_chat_attachment(ident:str,request:Request):return private_attachment_file(ident,request,False)

@router.get('/chat-private/files/{ident}/preview')
def preview_private_chat_attachment_pdf_page(ident:str,request:Request,response:Response,page:int=1):
    response.headers['Cache-Control']='no-store'
    try:
        voice.guard(request)
        if len(ident)>64:raise HTTPException(404,'Protected attachment not found.')
        with db() as c:
            row=c.execute('SELECT id,chat_id,folder_id,storage_name,size,metadata FROM private_attachments WHERE id=?',(ident,)).fetchone()
        if not row:raise HTTPException(404,'Protected attachment not found.')
        key_folder_id,key=private_chat_attachment_context(row['chat_id'])
        if key_folder_id!=row['folder_id']:raise HTTPException(409,'The protected chat moved to a different key scope; relink or restore the attachment from a verified backup.')
        metadata=private_attachment_metadata(row,key)
        if metadata['media_type']!='application/pdf':raise HTTPException(415,'Only PDF attachments use the safe page-preview route.')
        try:path=attachment_path(row['storage_name'])
        except ValueError as exc:raise HTTPException(409,'Protected attachment storage reference is invalid.') from exc
        if not path.is_file():raise HTTPException(410,'Protected attachment data is missing.')
        try:data=chat_private.unseal_attachment(row['folder_id'],row['id'],path.read_bytes(),key)
        except (OSError,ValueError) as exc:raise HTTPException(409,'Protected attachment could not be decrypted or failed authentication.') from exc
        if len(data)!=row['size'] or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),metadata['sha256']):raise HTTPException(409,'Protected attachment integrity validation failed.')
        image=render_pdf_page_preview(data,page)
        return Response(image,media_type='image/png',headers={'Content-Disposition':'inline; filename="protected-pdf-page-preview.png"','X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
    except HTTPException as exc:
        headers=dict(exc.headers or {});headers['Cache-Control']='no-store'
        raise HTTPException(exc.status_code,exc.detail,headers=headers) from exc

@router.get('/chat-private/files/{ident}/download')
def download_private_chat_attachment(ident:str,request:Request):return private_attachment_file(ident,request,True)

@router.post('/files/{ident}/transcribe')
def transcribe_attachment(ident:str,request:Request):
    """Explicitly transcribe one managed audio/video file with the selected local Whisper model."""
    voice.guard(request)
    with db() as c:
        row=c.execute('SELECT a.id,a.record_id,a.media_type,a.size,a.sha256,a.storage_name,a.encrypted,r.payload FROM attachments a JOIN records r ON r.id=a.record_id WHERE a.id=?',(ident,)).fetchone()
    if not row:raise HTTPException(404,'Attachment not found.')
    if row['media_type'] not in ('audio/wav','audio/x-wav','audio/mpeg','video/mp4'):
        raise HTTPException(415,'Only WAV, MP3 and MP4 attachments can be transcribed.')
    try:path=attachment_path(row['storage_name'])
    except ValueError:raise HTTPException(409,'Attachment storage reference is invalid.')
    if not path.is_file():raise HTTPException(410,'Attachment data is missing.')
    try:data=attachment_crypto.decrypt(ident,path.read_bytes()) if row['encrypted'] else path.read_bytes()
    except (OSError,ValueError):raise HTTPException(409,'Attachment could not be decrypted or failed integrity validation.')
    if len(data)!=row['size'] or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),row['sha256']):
        raise HTTPException(409,'Attachment integrity check failed.')
    prefs=voice.prefs();model=prefs.stt
    if model not in voice.CATALOG or voice.CATALOG[model]['kind']!='stt':
        raise HTTPException(409,'Select a local Whisper model in Voice settings before transcription; cloud providers are not used here.')
    if not voice.installed(model):raise HTTPException(409,'Download the selected local Whisper model before transcription.')
    ext={'audio/wav':'.wav','audio/x-wav':'.wav','audio/mpeg':'.mp3','video/mp4':'.mp4'}[row['media_type']]
    result=voice.local_transcribe(model,prefs.language,data,ext).strip()
    if not result:raise HTTPException(422,'No speech was recognized.')
    old=Record.model_validate_json(row['payload'])
    marker='\n\nLocal transcript:\n'
    base=old.content.split(marker,1)[0]
    record=old.model_copy(update={'content':(base+marker+result)[:50_000]})
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        current=c.execute('SELECT payload FROM records WHERE id=?',(row['record_id'],)).fetchone()
        if not current:raise HTTPException(409,'Linked Knowledge record was removed.')
        latest=Record.model_validate_json(current['payload'])
        latest_base=latest.content.split(marker,1)[0]
        record=latest.model_copy(update={'content':(latest_base+marker+result)[:50_000]})
        c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(record.model_dump_json(),now(),row['record_id']))
        audit(c,'attachment_transcribed','knowledge',row['record_id'])
    return {'transcript':result[:50_000],'model':model,'local_only':True,'record_id':row['record_id']}

@router.get('/memory/graph')
def memory_graph(request:Request):
    voice.guard(request)
    with db() as c:rows=search_records(c,['memory','knowledge'],limit=100,active_only=True)
    nodes=[{'id':r['id'],'title':r['title'],'module':r['module'],'updated':r['updated']} for r in rows]
    tags={r['id']:{s.strip().casefold() for s in r['tags'].split(',') if s.strip()} for r in rows}
    edges=[]
    for i,a in enumerate(nodes):
        for b in nodes[i+1:]:
            shared=tags[a['id']]&tags[b['id']]
            if shared:edges.append({'source':a['id'],'target':b['id'],'tags':sorted(shared)})
            if len(edges)>=300:return {'nodes':nodes,'edges':edges,'truncated':True}
    return {'nodes':nodes,'edges':edges,'truncated':False}

@router.get('/automation/due')
def due(request:Request):
    voice.guard(request)
    with db() as c:rows=search_records(c,['automation'],limit=MAX_RECORDS)
    return {'records':sorted([r for r in rows if r['status']=='active' and r['due']<=now()],key=lambda r:r['due'])[:100]}

@router.post('/automation/{ident}/snooze')
def snooze_reminder(ident:str,p:SnoozeReminder,request:Request):
    voice.guard(request)
    digest=hashlib.sha256(json.dumps({'reminder_id':ident,'minutes':p.minutes},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        prior=c.execute('SELECT payload_hash,result_due FROM reminder_snoozes WHERE idempotency_key=?',(p.idempotency_key,)).fetchone()
        if prior:
            if prior['payload_hash']!=digest:raise HTTPException(409,'This snooze request key was already used for a different reminder or duration.')
            return {'id':ident,'due':prior['result_due'],'replayed':True}
        r=get_record(c,ident)
        if r['module']!='automation' or r['kind']!='reminder' or r['status']!='active':raise HTTPException(409,'Only an active reminder can be snoozed.')
        due_at=datetime.fromisoformat(r['due'].replace('Z','+00:00'))
        current=datetime.now(timezone.utc)
        if due_at>current:raise HTTPException(409,'Only a reminder that is already due can be snoozed.')
        next_due=(current+timedelta(minutes=p.minutes)).isoformat()
        record=Record.model_validate({k:r[k] for k in Record.model_fields}).model_copy(update={'due':next_due})
        c.execute('UPDATE records SET payload=?,updated=? WHERE id=?',(record.model_dump_json(),now(),ident))
        c.execute('INSERT INTO reminder_snoozes(idempotency_key,reminder_id,payload_hash,result_due,created) VALUES (?,?,?,?,?)',(p.idempotency_key,ident,digest,next_due,now()))
        audit(c,'reminder_snoozed','automation',ident)
        return {'id':ident,'due':next_due,'replayed':False}

@router.post('/automation/{ident}/complete')
def complete(ident:str,p:CompleteAutomation,request:Request):
    voice.guard(request)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');r=get_record(c,ident)
        if r['module']!='automation' or r['status']!='active':raise HTTPException(409,'Not an active reminder or timer.')
        scheduled_due=datetime.fromisoformat(r['due'].replace('Z','+00:00'))
        if scheduled_due.astimezone(timezone.utc).isoformat()!=p.expected_due:raise HTTPException(409,'This reminder occurrence changed. Refresh the due list before completing it.')
        if scheduled_due.astimezone(timezone.utc)>datetime.now(timezone.utc):raise HTTPException(409,'This reminder or timer is not due yet.')
        if r['repeat_days']:
            interval=timedelta(days=r['repeat_days'])
            next_due=scheduled_due+interval
            current=datetime.now(timezone.utc)
            if next_due<=current:
                # Keep the original recurrence cadence and skip missed periods so
                # a long-closed app does not immediately redeliver the same event.
                next_due+=((current-next_due)//interval+1)*interval
            r['due']=next_due.isoformat()
        else:r['status']='done'
        p=Record.model_validate({k:v for k,v in r.items() if k in Record.model_fields})
        c.execute('UPDATE records SET payload=?, updated=? WHERE id=?',(p.model_dump_json(),now(),ident));audit(c,'reminder_completed','automation',ident)
        return get_record(c,ident)

@router.post('/tools/calculate')
def calculate(p:Calculation,request:Request):
    voice.guard(request)
    if p.operation=='divide' and p.b==0:raise HTTPException(422,'Cannot divide by zero.')
    value={'add':lambda:p.a+p.b,'subtract':lambda:p.a-p.b,'multiply':lambda:p.a*p.b,'divide':lambda:p.a/p.b}[p.operation]()
    if not math.isfinite(value):raise HTTPException(422,'Calculation exceeds supported range.')
    return {'value':value}

@router.get('/status')
def status(request:Request):
    voice.guard(request)
    with db() as c:
        counts={r[0]:r[1] for r in c.execute('SELECT module,count(*) FROM records GROUP BY module')}
        integrity=c.execute('PRAGMA quick_check').fetchone()[0];p=preferences(c)
        audit_rows=[dict(r) for r in c.execute('SELECT action,module,record_id,at FROM audit ORDER BY id DESC LIMIT 100')]
        attachment_bytes=c.execute('SELECT COALESCE(SUM(size),0) FROM attachments').fetchone()[0]
    disk=shutil.disk_usage(ROOT)
    return {'counts':counts,'integrity':integrity,'context_enabled':p.context_enabled,'audit':audit_rows,
            'hardware':{'platform':platform.system(),'release':platform.release(),'architecture':platform.machine(),'cpu_threads':os.cpu_count(), 'gpu_utility_available':bool(shutil.which('nvidia-smi'))},
            'storage':{'database_bytes':(ROOT/'platform.sqlite3').stat().st_size,'attachment_bytes':attachment_bytes,'free_bytes':disk.free,'total_bytes':disk.total},
            'engines':{x:bool(shutil.which(x)) for x in ('ollama','ffmpeg','tesseract','espeak','espeak-ng','node','git')},
            'security':{'local_request_guard':True,'remote_actions':False,'cloud_context':False,'at_rest_encryption':False}}

def derive(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**14,r=8,p=1,dklen=32)
def encrypt(payload,password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12)
    cipher=AESGCM(derive(password,salt)).encrypt(nonce,payload,b'Vaikunth setup backup v1')
    return base64.urlsafe_b64encode(b'VK1'+salt+nonce+cipher).decode()

def encrypt_chat_archive(payload,password):
    """Encrypt a portable Chat export with a Chat-specific format and AAD."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not isinstance(payload,bytes) or len(payload)>MAX_CHAT_ARCHIVE:raise HTTPException(413,'Encrypted Chat archive exceeds the 48 MB plaintext limit.')
    salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12)
    cipher=AESGCM(derive(password,salt)).encrypt(nonce,payload,b'Vaikunth Chat archive v1')
    return base64.urlsafe_b64encode(b'VKC1'+salt+nonce+cipher).decode()

def decrypt_chat_archive(envelope,password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    try:
        raw=base64.b64decode(envelope,altchars=b'-_',validate=True)
        if not raw.startswith(b'VKC1') or len(raw)>MAX_CHAT_ARCHIVE+64 or len(raw)<48:raise ValueError()
        data=AESGCM(derive(password,raw[4:20])).decrypt(raw[20:32],raw[32:],b'Vaikunth Chat archive v1')
        if len(data)>MAX_CHAT_ARCHIVE:raise ValueError()
        return json.loads(data)
    except (ValueError,TypeError,binascii.Error,InvalidTag,UnicodeDecodeError):raise HTTPException(422,'Invalid encrypted Chat archive or incorrect password.')

def decrypt(envelope,password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    try:
        raw=base64.b64decode(envelope,altchars=b'-_',validate=True)
        if not raw.startswith(b'VK1') or len(raw)>MAX_BACKUP+100 or len(raw)<48:raise ValueError()
        data=AESGCM(derive(password,raw[3:19])).decrypt(raw[19:31],raw[31:],b'Vaikunth setup backup v1')
        return json.loads(data)
    except (ValueError,TypeError,binascii.Error,InvalidTag,UnicodeDecodeError):raise HTTPException(422,'Invalid backup or incorrect password.')

def _backup_datetime(value):
    if not isinstance(value,str) or not value or len(value)>64:raise ValueError()
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.tzinfo is None:raise ValueError()
    return parsed.astimezone(timezone.utc).isoformat()

def validate_backup_action_receipts(items,record_map=None):
    if not isinstance(items,list) or len(items)>MAX_RECORDS*10:raise ValueError()
    allowed={'task.create','task.complete','task.reschedule','task.rename','list.create','list.rename','note.create','note.append','document.create','preference.remember','reminder.create','reminder.cancel','reminder.reschedule','alarm.create','project.create','project.rename','milestone.create','timer.create','calendar_event.create','application.open'};keys=set();ids=set();result=[]
    for item in items:
        if not isinstance(item,dict) or set(item)!={'id','idempotency_key','action','payload_hash','result_json','status','created','updated'}:raise ValueError()
        ident=str(uuid.UUID(item['id']));key=str(uuid.UUID(item['idempotency_key']))
        if ident in ids or key in keys or item['action'] not in allowed or item['status'] not in ('completed','undone'):raise ValueError()
        if not isinstance(item['payload_hash'],str) or not re.fullmatch(r'[0-9a-f]{64}',item['payload_hash']):raise ValueError()
        if not isinstance(item['result_json'],str) or len(item['result_json'])>512:raise ValueError()
        result_payload=json.loads(item['result_json'])
        if not isinstance(result_payload,dict):raise ValueError()
        if item['action']=='application.open':
            if set(result_payload)!={'record_id','native_launch'} or result_payload['record_id']!='':raise ValueError()
            launch=result_payload['native_launch']
            if not isinstance(launch,dict) or launch.get('app_id') not in ('notepad','calculator') or launch.get('status') not in ('pending','launching','launched','failed','interrupted'):raise ValueError()
            process_id=launch.get('process_id',0)
            if not isinstance(process_id,int) or process_id<0 or process_id>2**32-1:raise ValueError()
            # Restored approvals never cause a process launch. In-flight work becomes
            # explicit interrupted history and requires a new user-approved action.
            restored_status=launch['status'] if launch['status'] in ('launched','failed') else 'interrupted'
            normalized_result={'record_id':'','native_launch':{'app_id':launch['app_id'],'status':restored_status,'process_id':process_id if restored_status=='launched' else 0}}
        else:
            record_id=str(uuid.UUID(result_payload['record_id']))
        if item['action']=='reminder.cancel':
            if set(result_payload)!={'record_id','previous_status','applied_hash'} or result_payload['previous_status']!='active' or not isinstance(result_payload['applied_hash'],str) or not re.fullmatch(r'[0-9a-f]{64}',result_payload['applied_hash']):raise ValueError()
            if item['status']=='completed':
                reminder=(record_map or {}).get(record_id)
                if not reminder or reminder.module!='automation' or reminder.kind!='reminder' or reminder.status!='archived' or hashlib.sha256(reminder.model_dump_json().encode()).hexdigest()!=result_payload['applied_hash']:raise ValueError()
            normalized_result={'record_id':record_id,'previous_status':'active','applied_hash':result_payload['applied_hash']}
        elif item['action']=='task.complete':
            if set(result_payload)!={'record_id','previous_status','applied_hash'} or result_payload['previous_status'] not in ('active','review') or not isinstance(result_payload['applied_hash'],str) or not re.fullmatch(r'[0-9a-f]{64}',result_payload['applied_hash']):raise ValueError()
            if item['status']=='completed':
                task=(record_map or {}).get(record_id)
                if not task or task.module!='workspace' or task.kind!='task' or task.status!='done' or hashlib.sha256(task.model_dump_json().encode()).hexdigest()!=result_payload['applied_hash']:raise ValueError()
            normalized_result={'record_id':record_id,'previous_status':result_payload['previous_status'],'applied_hash':result_payload['applied_hash']}
        elif item['action'] in ('task.reschedule','reminder.reschedule'):
            if set(result_payload)!={'record_id','previous_due','applied_due','applied_hash'} or not isinstance(result_payload['previous_due'],str) or not isinstance(result_payload['applied_due'],str) or not isinstance(result_payload['applied_hash'],str) or not re.fullmatch(r'[0-9a-f]{64}',result_payload['applied_hash']):raise ValueError()
            try:
                if result_payload['previous_due']:_backup_datetime(result_payload['previous_due'])
                applied_due=_backup_datetime(result_payload['applied_due'])
            except Exception as exc:raise ValueError() from exc
            if item['status']=='completed':
                task=(record_map or {}).get(record_id)
                expected_module='automation' if item['action']=='reminder.reschedule' else 'workspace';expected_kind='reminder' if item['action']=='reminder.reschedule' else 'task'
                if not task or task.module!=expected_module or task.kind!=expected_kind or task.due!=applied_due or (item['action']=='reminder.reschedule' and task.status!='active') or hashlib.sha256(task.model_dump_json().encode()).hexdigest()!=result_payload['applied_hash']:raise ValueError()
            normalized_result={'record_id':record_id,'previous_due':result_payload['previous_due'],'applied_due':applied_due,'applied_hash':result_payload['applied_hash']}
        elif item['action'] in ('task.rename','list.rename','project.rename'):
            if set(result_payload)!={'record_id','previous_title','applied_title','applied_hash'} or not isinstance(result_payload['previous_title'],str) or not result_payload['previous_title'] or len(result_payload['previous_title'])>160 or not isinstance(result_payload['applied_title'],str) or not result_payload['applied_title'] or len(result_payload['applied_title'])>160 or result_payload['previous_title']==result_payload['applied_title'] or not isinstance(result_payload['applied_hash'],str) or not re.fullmatch(r'[0-9a-f]{64}',result_payload['applied_hash']):raise ValueError()
            if item['status']=='completed':
                task=(record_map or {}).get(record_id)
                expected_kind='project' if item['action']=='project.rename' else 'list' if item['action']=='list.rename' else 'task'
                if not task or task.module!='workspace' or task.kind!=expected_kind or task.title!=result_payload['applied_title'] or hashlib.sha256(task.model_dump_json().encode()).hexdigest()!=result_payload['applied_hash']:raise ValueError()
            normalized_result={'record_id':record_id,'previous_title':result_payload['previous_title'],'applied_title':result_payload['applied_title'],'applied_hash':result_payload['applied_hash']}
        elif item['action']=='note.append':
            previous_length=result_payload.get('previous_length');applied_hash=result_payload.get('applied_hash')
            if set(result_payload)!={'record_id','previous_length','applied_hash'} or not isinstance(previous_length,int) or isinstance(previous_length,bool) or not 1<=previous_length<50000 or not isinstance(applied_hash,str) or not re.fullmatch(r'[0-9a-f]{64}',applied_hash):raise ValueError()
            if item['status']=='completed':
                note=(record_map or {}).get(record_id)
                if not note or note.module!='knowledge' or note.kind!='note' or len(note.content)<=previous_length or hashlib.sha256(note.model_dump_json().encode()).hexdigest()!=applied_hash:raise ValueError()
            normalized_result={'record_id':record_id,'previous_length':previous_length,'applied_hash':applied_hash}
        elif item['action']!='application.open':
            if set(result_payload)!={'record_id'}:raise ValueError()
            normalized_result={'record_id':record_id}
        created=_backup_datetime(item['created']);updated=_backup_datetime(item['updated'])
        ids.add(ident);keys.add(key)
        result.append({'id':ident,'idempotency_key':key,'action':item['action'],'payload_hash':item['payload_hash'],'result_json':json.dumps(normalized_result,separators=(',',':')),'status':item['status'],'created':created,'updated':updated})
    return result

def validate_backup_reminder_state(claims,snoozes,record_map):
    if not isinstance(claims,list) or len(claims)>MAX_RECORDS*20 or not isinstance(snoozes,list) or len(snoozes)>MAX_RECORDS*20:raise ValueError()
    event_ids=set();validated_claims=[]
    for item in claims:
        if not isinstance(item,dict) or set(item)!={'event_id','reminder_id','due','delivered_at','created'}:raise ValueError()
        event_id=item['event_id'];reminder_id=str(uuid.UUID(item['reminder_id']));due=_backup_datetime(item['due']);delivered=_backup_datetime(item['delivered_at']);created=_backup_datetime(item['created'])
        if not isinstance(event_id,str) or not re.fullmatch(r'[0-9a-f]{64}',event_id) or event_id in event_ids:raise ValueError()
        record=record_map.get(reminder_id)
        valid_delivery_record=bool(record and ((record.module=='automation' and record.kind in {'reminder','alarm','timer'}) or (record.module=='communication' and record.kind=='calendar_event')))
        if not valid_delivery_record:raise ValueError()
        expected=hashlib.sha256(f'{reminder_id}\0{due}'.encode()).hexdigest()
        if event_id!=expected:raise ValueError()
        event_ids.add(event_id);validated_claims.append({'event_id':event_id,'reminder_id':reminder_id,'due':due,'delivered_at':delivered,'created':created})
    snooze_ids=set();validated_snoozes=[]
    for item in snoozes:
        if not isinstance(item,dict) or set(item)!={'idempotency_key','reminder_id','payload_hash','result_due','created'}:raise ValueError()
        key=str(uuid.UUID(item['idempotency_key']));reminder_id=str(uuid.UUID(item['reminder_id']))
        record=record_map.get(reminder_id)
        if key in snooze_ids or not record or record.module!='automation' or record.kind!='reminder':raise ValueError()
        if not isinstance(item['payload_hash'],str) or not re.fullmatch(r'[0-9a-f]{64}',item['payload_hash']):raise ValueError()
        snooze_ids.add(key);validated_snoozes.append({'idempotency_key':key,'reminder_id':reminder_id,'payload_hash':item['payload_hash'],'result_due':_backup_datetime(item['result_due']),'created':_backup_datetime(item['created'])})
    return validated_claims,validated_snoozes

def validate_backup_notification_center(state,delivered_claims):
    if state is None:return None,[]
    if not isinstance(state,dict) or set(state)!={'retention_days','dismissals'}:raise ValueError()
    retention=state['retention_days'];items=state['dismissals']
    if not isinstance(retention,int) or isinstance(retention,bool) or not 0<=retention<=365:raise ValueError()
    if not isinstance(items,list) or len(items)>MAX_RECORDS*20:raise ValueError()
    delivered={item['event_id'] for item in delivered_claims if item['delivered_at']}
    seen=set();validated=[]
    for item in items:
        if not isinstance(item,dict) or set(item)!={'event_id','dismissed_at'}:raise ValueError()
        event_id=item['event_id']
        if not isinstance(event_id,str) or not re.fullmatch(r'[0-9a-f]{64}',event_id) or event_id not in delivered or event_id in seen:raise ValueError()
        seen.add(event_id);validated.append({'event_id':event_id,'dismissed_at':_backup_datetime(item['dismissed_at'])})
    return retention,validated

def _backup_state_conflicts(c,receipts,claims,snoozes):
    receipt_keys={r['idempotency_key']:r for r in c.execute('SELECT * FROM action_receipts')};receipt_ids={r['id']:r for r in receipt_keys.values()}
    for item in receipts:
        old=receipt_keys.get(item['idempotency_key']) or receipt_ids.get(item['id'])
        if old and any(old[k]!=item[k] for k in ('id','idempotency_key','action','payload_hash','result_json','status','created','updated')):return True
    existing_claims={r['event_id']:r for r in c.execute('SELECT * FROM reminder_delivery_claims')}
    for item in claims:
        old=existing_claims.get(item['event_id'])
        if old and any(old[k]!=item[k] for k in ('reminder_id','due')):return True
    existing_snoozes={r['idempotency_key']:r for r in c.execute('SELECT * FROM reminder_snoozes')}
    for item in snoozes:
        old=existing_snoozes.get(item['idempotency_key'])
        if old and any(old[k]!=item[k] for k in ('reminder_id','payload_hash','result_due','created')):return True
    return False

@router.post('/backup/export')
def export_backup(p:Password,request:Request):
    voice.guard(request)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        from backend.chat_workspace import backup_snapshot
        snapshot=backup_snapshot(c) # also migrates legacy JSON chats before their metadata is serialized
        attachment_rows=c.execute('SELECT a.*,r.payload FROM attachments a JOIN records r ON r.id=a.record_id ORDER BY a.id').fetchall()
        attachments=[]
        for row in attachment_rows:
            try:file_path=attachment_path(row['storage_name'])
            except ValueError:raise HTTPException(409,'An attachment has an invalid storage reference; repair or remove it before backup.')
            try:stored=file_path.read_bytes();blob=attachment_crypto.decrypt(row['id'],stored) if row['encrypted'] else stored
            except OSError:raise HTTPException(409,'An attachment is missing; repair or remove it before backup.')
            except ValueError:raise HTTPException(409,'An attachment failed decryption; repair or remove it before backup.')
            if len(blob)!=row['size'] or hashlib.sha256(blob).hexdigest()!=row['sha256']:raise HTTPException(409,'An attachment failed integrity validation; repair or remove it before backup.')
            attachments.append({'id':row['id'],'record_id':row['record_id'],'filename':row['filename'],'media_type':row['media_type'],'size':row['size'],'sha256':row['sha256'],'content':base64.b64encode(blob).decode('ascii')})
        records=[unpack(r,c,allow_locked_private=True) for r in c.execute('SELECT * FROM records')]
        record_map={item['id']:Record.model_validate({k:v for k,v in item.items() if k in Record.model_fields}) for item in records}
        private_attachments=[]
        for row in c.execute('SELECT * FROM private_attachments ORDER BY id'):
            try:
                storage=attachment_path(row['storage_name']).read_bytes()
                item={'id':row['id'],'chat_id':row['chat_id'],'folder_id':row['folder_id'],'size':row['size'],'metadata':row['metadata'],'created':row['created'],'ciphertext':base64.b64encode(storage).decode('ascii')}
                validate_private_backup_attachments([item],snapshot,record_map)
            except (OSError,ValueError,TypeError,KeyError) as exc:
                raise HTTPException(409,'A protected attachment is missing or its chat/folder association is invalid; repair it before backup.') from exc
            if not storage.startswith(chat_private.PRIVATE_ATTACHMENT_MAGIC) or len(storage)!=row['size']+32:
                raise HTTPException(409,'A protected attachment ciphertext failed structural validation; repair it before backup.')
            private_attachments.append(item)
        for record in records:record.pop('private_metadata_envelope',None)
        action_receipts=[dict(row) for row in c.execute('SELECT * FROM action_receipts ORDER BY created,id')]
        reminder_deliveries=[{'event_id':row['event_id'],'reminder_id':row['reminder_id'],'due':row['due'],'delivered_at':row['delivered_at'],'created':row['created']} for row in c.execute("SELECT * FROM reminder_delivery_claims WHERE delivered_at!='' ORDER BY event_id")]
        reminder_snoozes=[dict(row) for row in c.execute('SELECT * FROM reminder_snoozes ORDER BY created,idempotency_key')]
        notification_pref=c.execute('SELECT retention_days FROM notification_center_preferences WHERE id=1').fetchone()
        notification_dismissals=[dict(row) for row in c.execute('''SELECT x.event_id,x.dismissed_at FROM notification_center_dismissals x JOIN reminder_delivery_claims d ON d.event_id=x.event_id WHERE d.delivered_at!='' ORDER BY x.dismissed_at,x.event_id''')]
        notification_center={'retention_days':notification_pref['retention_days'] if notification_pref else 90,'dismissals':notification_dismissals}
        payload={'version':3,'records':records,'preferences':preferences(c).model_dump(),'chat_workspace':snapshot,'attachments':attachments,'private_attachments':private_attachments,'action_receipts':action_receipts,'reminder_deliveries':reminder_deliveries,'reminder_snoozes':reminder_snoozes,'notification_center':notification_center}
        raw=json.dumps(payload,ensure_ascii=False).encode()
        if len(raw)>MAX_BACKUP:raise HTTPException(413,'Backup exceeds size limit.')
        envelope=encrypt(raw,p.password);audit(c,'exported','backup')
    return {'envelope':envelope,'records':len(payload['records'])}
@router.post('/backup/restore')
def restore_backup(p:Restore,request:Request):
    voice.guard(request);data=decrypt(p.envelope,p.password)
    try:
        if not isinstance(data,dict) or data['version'] not in (1,2,3) or not isinstance(data['records'],list) or len(data['records'])>MAX_RECORDS:raise ValueError()
        pref=Preferences.model_validate(data['preferences']);validated=[];ids=set()
        for raw in data['records']:
            ident=str(uuid.UUID(raw['id']))
            if ident in ids:raise ValueError()
            ids.add(ident);record=validate_record(Record.model_validate({k:v for k,v in raw.items() if k not in ('id','created','updated')}))
            validated.append((ident,record))
        incoming=[];attachment_ids=set();record_map=dict(validated)
        snapshot=data.get('chat_workspace') if data['version'] in (2,3) else None
        if data['version']<3 and 'private_attachments' in data:raise ValueError()
        private_incoming=validate_private_backup_attachments(data.get('private_attachments',[]),snapshot,record_map)
        if data['version']<3 and any(key in data for key in ('action_receipts','reminder_deliveries','reminder_snoozes','notification_center')):raise ValueError()
        backup_receipts=validate_backup_action_receipts(data.get('action_receipts',[]),record_map)
        backup_deliveries,backup_snoozes=validate_backup_reminder_state(data.get('reminder_deliveries',[]),data.get('reminder_snoozes',[]),record_map)
        notification_retention,backup_dismissals=validate_backup_notification_center(data.get('notification_center'),backup_deliveries)
        for item in data.get('attachments',[]):
            ident=str(uuid.UUID(item['id']));record_id=str(uuid.UUID(item['record_id']))
            if ident in attachment_ids or record_id not in record_map or record_map[record_id].module!='knowledge' or record_map[record_id].kind!='document':raise ValueError()
            attachment_ids.add(ident);filename=item['filename'];media=item['media_type'];ext=Path(filename).suffix.casefold()
            if not filename or len(filename)>240 or '/' in filename or '\\' in filename or ext not in ATTACHMENT_TYPES or media not in ATTACHMENT_TYPES[ext]:raise ValueError()
            blob=base64.b64decode(item['content'],validate=True);digest=hashlib.sha256(blob).hexdigest()
            if not blob or len(blob)>MAX_ATTACHMENT or item['size']!=len(blob) or item['sha256']!=digest or not valid_attachment_content(ext,blob):raise ValueError()
            incoming.append({'id':ident,'record_id':record_id,'filename':filename,'media_type':media,'size':len(blob),'sha256':digest,'blob':blob})
        if attachment_ids.intersection(item['id'] for item in private_incoming):raise ValueError()
    except (KeyError,TypeError,AttributeError,ValidationError,ValueError,binascii.Error):raise HTTPException(422,'Backup contains invalid data or attachments.')
    written=[]
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            existing={r['id']:unpack(r,c,allow_locked_private=True) for r in c.execute('SELECT * FROM records')}
            conflicts=[ident for ident,r in validated if ident in existing and any(existing[ident][k]!=v for k,v in r.model_dump().items())]
            additions=[(ident,r) for ident,r in validated if ident not in existing]
            if conflicts:raise HTTPException(409,'Backup conflicts with existing records; no records changed.')
            try:validate_restored_task_relationships(c,validated)
            except (ValueError,ValidationError,TypeError):raise HTTPException(422,'Backup contains invalid task or to-do-list relationships.')
            if len(existing)+len(additions)>MAX_RECORDS:raise HTTPException(409,'Restore exceeds record limit.')
            current_attachments={row['id']:row for row in c.execute('SELECT * FROM attachments')}
            for item in incoming:
                old=current_attachments.get(item['id'])
                if old and any(old[k]!=item[k] for k in ('record_id','filename','media_type','size','sha256')):raise HTTPException(409,'Backup attachment conflicts with existing data; no records changed.')
            new_attachments=[item for item in incoming if item['id'] not in current_attachments]
            current_private={row['id']:row for row in c.execute('SELECT * FROM private_attachments')}
            for item in private_incoming:
                old=current_private.get(item['id'])
                if old:
                    try:old_blob=attachment_path(old['storage_name']).read_bytes()
                    except (OSError,ValueError):raise HTTPException(409,'An existing protected attachment is missing; no backup data was changed.')
                    if any(old[k]!=item[v] for k,v in (('chat_id','chat_id'),('folder_id','folder_id'),('size','size'),('metadata','metadata'),('created','created'))) or old_blob!=item['blob']:
                        raise HTTPException(409,'Backup protected attachment conflicts with existing data; no records changed.')
            new_private=[item for item in private_incoming if item['id'] not in current_private]
            if _backup_state_conflicts(c,backup_receipts,backup_deliveries,backup_snoozes):raise HTTPException(409,'Backup action or reminder history conflicts with existing data; no records changed.')
            current_receipt_keys={row['idempotency_key'] for row in c.execute('SELECT idempotency_key FROM action_receipts')}
            current_receipt_ids={row['id'] for row in c.execute('SELECT id FROM action_receipts')}
            new_receipts=[item for item in backup_receipts if item['idempotency_key'] not in current_receipt_keys and item['id'] not in current_receipt_ids]
            existing_delivery_ids={row['event_id'] for row in c.execute('SELECT event_id FROM reminder_delivery_claims')}
            new_deliveries=[item for item in backup_deliveries if item['event_id'] not in existing_delivery_ids]
            existing_snooze_keys={row['idempotency_key'] for row in c.execute('SELECT idempotency_key FROM reminder_snoozes')}
            new_snoozes=[item for item in backup_snoozes if item['idempotency_key'] not in existing_snooze_keys]
            existing_dismissal_ids={row['event_id'] for row in c.execute('SELECT event_id FROM notification_center_dismissals')}
            new_dismissals=[item for item in backup_dismissals if item['event_id'] not in existing_dismissal_ids]
            used_attachments=c.execute('SELECT COALESCE((SELECT SUM(size) FROM attachments),0)+COALESCE((SELECT SUM(size) FROM private_attachments),0)').fetchone()[0]
            if used_attachments+sum(x['size'] for x in new_attachments)+sum(x['size'] for x in new_private)>MAX_ATTACHMENT_STORAGE:raise HTTPException(409,'Backup exceeds the managed attachment storage quota.')
            from backend.chat_workspace import restore_snapshot
            if data['version'] in (2,3) and snapshot is None:raise HTTPException(422,'Missing chat workspace backup.')
            chat_counts=restore_snapshot(c,snapshot,validated,False) if snapshot is not None else {}
            if not p.confirm:return {'preview':True,'new_records':len(additions),'existing_records':len(validated)-len(additions),'new_attachments':len(new_attachments),'attachment_bytes':sum(x['size'] for x in new_attachments),'new_private_attachments':len(new_private),'private_attachment_bytes':sum(x['size'] for x in new_private),'new_action_receipts':len(new_receipts),'new_reminder_deliveries':len(new_deliveries),'new_reminder_snoozes':len(new_snoozes),'new_notification_dismissals':len(new_dismissals),'preferences_will_change':pref!=preferences(c),'notification_retention_will_change':notification_retention is not None and notification_retention!=c.execute('SELECT retention_days FROM notification_center_preferences WHERE id=1').fetchone()['retention_days'],**chat_counts}
            pref.context_enabled=False
            for ident,r in additions:c.execute('INSERT INTO records VALUES (?,?,?,?,?)',(ident,r.module,r.model_dump_json(),now(),now()))
            from backend.chat_workspace import ensure_tables,migrate_legacy_records
            ensure_tables(c);migrate_legacy_records(c,[ident for ident,r in additions if r.module=='memory' and r.kind=='conversation'])
            if snapshot is not None:restore_snapshot(c,snapshot,validated,True)
            for item in new_attachments:
                directory=ROOT/'attachments';directory.mkdir(mode=0o700,parents=True,exist_ok=True);storage=str(uuid.uuid4())+Path(item['filename']).suffix.casefold();target=directory/storage
                stored=attachment_crypto.encrypt(item['id'],item['blob'])
                fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                written.append(target)
                with os.fdopen(fd,'wb') as out:out.write(stored)
                c.execute('INSERT INTO attachments(id,record_id,filename,media_type,size,sha256,storage_name,created,encrypted) VALUES (?,?,?,?,?,?,?, ?,1)',(item['id'],item['record_id'],item['filename'],item['media_type'],item['size'],item['sha256'],storage,now()))
            for item in new_private:
                directory=ROOT/'attachments';directory.mkdir(mode=0o700,parents=True,exist_ok=True);storage=str(uuid.uuid4())+'.vpa';target=attachment_path(storage)
                fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);written.append(target)
                with os.fdopen(fd,'wb') as out:out.write(item['blob'])
                c.execute('INSERT INTO private_attachments(id,chat_id,folder_id,storage_name,size,metadata,created) VALUES (?,?,?,?,?,?,?)',(item['id'],item['chat_id'],item['folder_id'],storage,item['size'],item['metadata'],item['created']))
            for item in new_receipts:c.execute('INSERT INTO action_receipts(id,idempotency_key,action,payload_hash,result_json,status,created,updated) VALUES (?,?,?,?,?,?,?,?)',(item['id'],item['idempotency_key'],item['action'],item['payload_hash'],item['result_json'],item['status'],item['created'],item['updated']))
            for item in backup_deliveries:
                c.execute("INSERT INTO reminder_delivery_claims(event_id,reminder_id,due,claimed_by,lease_until,delivered_at,created) VALUES (?,?,?,'','',?,?) ON CONFLICT(event_id) DO UPDATE SET claimed_by='',lease_until='',delivered_at=CASE WHEN reminder_delivery_claims.delivered_at='' THEN excluded.delivered_at ELSE reminder_delivery_claims.delivered_at END",(item['event_id'],item['reminder_id'],item['due'],item['delivered_at'],item['created']))
            for item in new_snoozes:c.execute('INSERT INTO reminder_snoozes(idempotency_key,reminder_id,payload_hash,result_due,created) VALUES (?,?,?,?,?)',(item['idempotency_key'],item['reminder_id'],item['payload_hash'],item['result_due'],item['created']))
            if notification_retention is not None:c.execute('INSERT INTO notification_center_preferences(id,retention_days) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET retention_days=excluded.retention_days',(notification_retention,))
            for item in backup_dismissals:c.execute('INSERT OR IGNORE INTO notification_center_dismissals(event_id,dismissed_at) VALUES(?,?)',(item['event_id'],item['dismissed_at']))
            write_preferences(c,pref);audit(c,'restored','backup')
            result={'restored':len(additions),'restored_attachments':len(new_attachments),'restored_private_attachments':len(new_private),'restored_action_receipts':len(new_receipts),'restored_reminder_deliveries':len(new_deliveries),'restored_reminder_snoozes':len(new_snoozes),'restored_notification_dismissals':len(new_dismissals),'notification_retention_restored':notification_retention is not None,'preferences_restored':True,**chat_counts}
        return result
    except BaseException:
        for target in written:
            try:target.unlink(missing_ok=True)
            except OSError:pass
        raise
