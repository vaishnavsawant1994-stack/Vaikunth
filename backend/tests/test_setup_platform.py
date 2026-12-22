import base64
import json
import io
import os
import sqlite3
import zipfile
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from datetime import datetime, timedelta, timezone
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from backend import main, setup_platform as s, ai_setup, voice

def test_chat_archive_encryption_is_separate_from_setup_backup_format():
    payload=b'{"version":2,"chats":[]}'
    password='synthetic-archive-domain-separation'
    archive=s.encrypt_chat_archive(payload,password)
    assert s.decrypt_chat_archive(archive,password)=={'version':2,'chats':[]}
    with pytest.raises(Exception):s.decrypt(archive,password)
    backup=s.encrypt(payload,password)
    with pytest.raises(Exception):s.decrypt_chat_archive(backup,password)

@pytest.fixture
def c(monkeypatch,tmp_path):
    monkeypatch.setattr(s,'ROOT',tmp_path/'setup')
    monkeypatch.setattr(ai_setup,'ROOT',tmp_path/'ai')
    monkeypatch.setattr(main,'OLLAMA_URL','http://127.0.0.1:11434')
    credentials={}
    class TestKeyring:
        def get_password(self, service, username): return credentials.get((service,username))
        def set_password(self, service, username, value): credentials[(service,username)]=value
        def delete_password(self, service, username): credentials.pop((service,username),None)
    monkeypatch.setattr(voice,'keyring',lambda:TestKeyring())
    return TestClient(main.app)

def create(c,module='memory',kind='fact',**kw):
    v={'module':module,'kind':kind,'title':'Vaikunth preference','content':'I prefer Marathi answers','tags':'language,personal',**kw}
    r=c.post('/api/setup/records',json=v); assert r.status_code==201,r.text
    return r.json()

def prefs(c,**kw):
    p=c.get('/api/setup/preferences').json();p.update(kw)
    r=c.put('/api/setup/preferences',json=p);assert r.status_code==200,r.text;return r.json()

def test_defaults(c):
    r=c.get('/api/setup/preferences');assert r.status_code==200 and r.json()['context_enabled'] is False
    assert c.get('/api/setup/status').json()['integrity']=='ok'

def test_managed_attachment_upload_preview_link_and_delete(c):
    uploaded=c.post('/api/setup/files',files={'file':('notes.txt',b'local attachment text','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json();assert item['size']==21 and len(item['sha256'])==64 and item['encrypted_at_rest'] is True
    listed=c.get('/api/setup/files').json()['files'];assert listed[0]['id']==item['id']
    assert c.get('/api/setup/status').json()['storage']['attachment_bytes']==21
    assert c.get('/api/setup/files/'+item['id']+'/content').content==b'local attachment text'
    assert c.get('/api/setup/files/'+item['id']+'/download').headers['content-disposition'].startswith('attachment;')
    linked=c.get('/api/setup/records',params={'module':'knowledge','record_id':item['record_id']}).json()['records'][0]
    assert linked['kind']=='document' and linked['title']=='notes.txt'
    assert linked['content']=='local attachment text'
    assert c.get('/api/setup/records',params={'module':'knowledge','query':'attachment text'}).json()['records'][0]['id']==item['record_id']
    with s.db() as db:
        attachment=db.execute('SELECT storage_name,encrypted FROM attachments WHERE id=?',(item['id'],)).fetchone()
        stored=attachment['storage_name'];assert attachment['encrypted']==1
    path=s.ROOT/'attachments'/stored;assert path.exists()
    assert path.read_bytes().startswith(b'VAF1') and b'local attachment text' not in path.read_bytes()
    assert c.delete('/api/setup/records/'+item['record_id']).status_code==200
    assert not path.exists() and not c.get('/api/setup/files/'+item['id']+'/content').status_code==200

def test_startup_attachment_recovery_removes_only_unreferenced_managed_blobs(c):
    ordinary=c.post('/api/setup/files',files={'file':('kept.txt',b'ordinary attachment stays linked','text/plain')})
    assert ordinary.status_code==201,ordinary.text
    folder,chat=make_protected_chat(c,'Synthetic orphan-recovery private folder')
    private=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('private-kept.txt',b'private attachment stays linked','text/plain')})
    assert private.status_code==201,private.text
    orphan_id='c5e68fbd-6430-4bbd-8e8a-a88e153e4678'
    orphan=s.ROOT/'attachments'/(orphan_id+'.pdf')
    orphan.write_bytes(b'abandoned interrupted-upload ciphertext')
    os.utime(orphan,(1,1))
    recent_id='61d8b72e-b4a5-4fb3-b2ee-122bdfd9b568'
    recent=s.ROOT/'attachments'/(recent_id+'.txt')
    recent.write_bytes(b'recent staged attachment is not an orphan yet')
    unrelated=s.ROOT/'attachments'/'legacy-unmanaged.dat'
    unrelated.write_bytes(b'preserve unrecognized file')
    with s.db() as db:
        db.execute("UPDATE attachment_cleanup_runtime SET runtime_id='simulated-previous-process' WHERE id=1")
        ordinary_name=db.execute('SELECT storage_name FROM attachments WHERE id=?',(ordinary.json()['id'],)).fetchone()['storage_name']
        private_name=db.execute('SELECT storage_name FROM private_attachments WHERE id=?',(private.json()['id'],)).fetchone()['storage_name']
    # The next database open represents a restarted backend and runs the recovery sweep.
    status=c.get('/api/setup/status')
    assert status.status_code==200,status.text
    assert not orphan.exists()
    assert recent.is_file()
    assert unrelated.read_bytes()==b'preserve unrecognized file'
    assert (s.ROOT/'attachments'/ordinary_name).is_file()
    assert (s.ROOT/'attachments'/private_name).is_file()
    assert c.get('/api/setup/files/'+ordinary.json()['id']+'/content').content==b'ordinary attachment stays linked'
    assert c.get(f"/api/setup/chat-private/files/{private.json()['id']}/content").status_code==200
    # A just-created but unreferenced file survives the grace interval. Once it
    # is old and the rescan cooldown has elapsed, the next DB open reclaims it.
    os.utime(recent,(1,1))
    with s.db() as db:db.execute('UPDATE attachment_cleanup_runtime SET last_scan=0 WHERE id=1')
    assert c.get('/api/setup/status').status_code==200
    assert not recent.exists()

def test_failed_orphan_sweep_does_not_mark_cleanup_runtime_scanned(c,monkeypatch):
    with s.db():pass
    orphan_id='c5e68fbd-6430-4bbd-8e8a-a88e153e4678'
    orphan=s.ROOT/'attachments'/(orphan_id+'.txt')
    orphan.parent.mkdir(parents=True,exist_ok=True)
    orphan.write_bytes(b'synthetic interrupted attachment write')
    os.utime(orphan,(1,1))
    db=sqlite3.connect(s.ROOT/'platform.sqlite3');db.row_factory=sqlite3.Row
    db.execute("UPDATE attachment_cleanup_runtime SET runtime_id='simulated-previous-process',last_scan=17 WHERE id=1")
    db.commit()
    real_unlink=Path.unlink
    def fail_orphan_once(path,*args,**kwargs):
        if path==orphan:raise OSError('synthetic transient cleanup failure')
        return real_unlink(path,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',fail_orphan_once)
    s.recover_orphaned_managed_attachments(db)
    marker=db.execute('SELECT runtime_id,last_scan FROM attachment_cleanup_runtime WHERE id=1').fetchone()
    assert marker['runtime_id']=='simulated-previous-process' and marker['last_scan']==17
    monkeypatch.setattr(Path,'unlink',real_unlink)
    s.recover_orphaned_managed_attachments(db)
    assert not orphan.exists()
    assert db.execute('SELECT runtime_id FROM attachment_cleanup_runtime WHERE id=1').fetchone()['runtime_id']==s.ATTACHMENT_CLEANUP_RUNTIME_ID
    db.close()

def test_ordinary_upload_respects_shared_private_attachment_storage_quota(c):
    chat=create(c,'memory','conversation',title='Synthetic quota owner',content=json.dumps([
        {'role':'user','content':'Synthetic quota fixture.'},
    ]))
    with s.db() as db:
        db.execute('INSERT INTO private_attachments(id,chat_id,folder_id,storage_name,size,metadata,created) VALUES (?,?,?,?,?,?,?)',(
            'synthetic-private-quota-file',chat['id'],'synthetic-folder','synthetic-private-quota.vpa',s.MAX_ATTACHMENT_STORAGE-1,'sealed-metadata',s.now()))
    before_records=len(c.get('/api/setup/records',params={'module':'knowledge'}).json()['records'])
    response=c.post('/api/setup/files',files={'file':('quota.txt',b'ok','text/plain')})
    assert response.status_code==413 and response.json()['detail']=='Managed attachment storage quota reached.'
    assert c.get('/api/setup/files').json()['total_files']==0
    assert len(c.get('/api/setup/records',params={'module':'knowledge'}).json()['records'])==before_records
    assert not list((s.ROOT/'attachments').glob('*'))

def test_managed_attachment_filename_and_type_are_separate_from_record_metadata(c):
    uploaded=c.post('/api/setup/files',files={'file':('identity.txt',b'original managed attachment bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json();record_path='/api/setup/records/'+item['record_id']
    renamed=c.put(record_path,json={'module':'knowledge','kind':'document','title':'Friendly attachment title','content':'renamed metadata','tags':'synthetic'})
    assert renamed.status_code==200,renamed.text
    reclassified=c.put(record_path,json={'module':'knowledge','kind':'note','title':item['filename'],'content':'changed record kind','tags':'synthetic'})
    assert reclassified.status_code==409 and 'controlled by the Files manager' in reclassified.json()['detail']

    updated=c.put(record_path,json={'module':'knowledge','kind':'document','title':'Friendly attachment title','content':'edited extracted text','tags':'synthetic'})
    assert updated.status_code==200,updated.text
    listed=c.get('/api/setup/files').json()['files']
    listed_item=next(value for value in listed if value['id']==item['id'])
    assert listed_item['filename']==item['filename'] and listed_item['title']=='Friendly attachment title'
    assert c.get('/api/setup/files/'+item['id']+'/content').content==b'original managed attachment bytes'
    with s.db() as db:
        row=db.execute('SELECT r.payload,a.filename FROM records r JOIN attachments a ON a.record_id=r.id WHERE r.id=?',(item['record_id'],)).fetchone()
        payload=json.loads(row['payload'])
        assert payload['kind']=='document' and payload['title']=='Friendly attachment title' and row['filename']==item['filename']
        assert payload['content']=='edited extracted text'

def test_record_delete_retries_managed_attachment_blob_cleanup_after_unlink_failure(c,monkeypatch):
    uploaded=c.post('/api/setup/files',files={'file':('retry-delete.txt',b'retry encrypted delete','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    with s.db() as db:storage=db.execute('SELECT storage_name FROM attachments WHERE id=?',(item['id'],)).fetchone()['storage_name']
    path=s.ROOT/'attachments'/storage
    real_unlink=Path.unlink
    def fail_target(self,*args,**kwargs):
        if self==path:raise OSError('synthetic temporary filesystem failure')
        return real_unlink(self,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',fail_target)
    deleted=c.delete('/api/setup/records/'+item['record_id'])
    assert deleted.status_code==200 and path.exists()
    with sqlite3.connect(s.ROOT/'platform.sqlite3') as db:
        assert db.execute('SELECT COUNT(*) FROM attachment_delete_cleanup WHERE id=?',(item['id'],)).fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM attachments WHERE id=?',(item['id'],)).fetchone()[0]==0
    monkeypatch.setattr(Path,'unlink',real_unlink)
    with s.db() as db:
        assert db.execute('SELECT COUNT(*) FROM attachment_delete_cleanup WHERE id=?',(item['id'],)).fetchone()[0]==0
    assert not path.exists()

def test_record_delete_clears_managed_attachment_cleanup_journal_after_success(c):
    uploaded=c.post('/api/setup/files',files={'file':('normal-delete.txt',b'synthetic lifecycle bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    with s.db() as db:storage=db.execute('SELECT storage_name FROM attachments WHERE id=?',(item['id'],)).fetchone()['storage_name']
    path=s.ROOT/'attachments'/storage
    assert path.is_file()
    deleted=c.delete('/api/setup/records/'+item['record_id'])
    assert deleted.status_code==200,deleted.text
    assert not path.exists()
    with sqlite3.connect(s.ROOT/'platform.sqlite3') as db:
        assert db.execute('SELECT COUNT(*) FROM attachment_delete_cleanup WHERE id=?',(item['id'],)).fetchone()[0]==0

def test_upload_after_startup_attachment_cleanup_can_begin_transaction(c,monkeypatch):
    uploaded=c.post('/api/setup/files',files={'file':('retry-then-upload.txt',b'first synthetic attachment','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    with s.db() as db:storage=db.execute('SELECT storage_name FROM attachments WHERE id=?',(item['id'],)).fetchone()['storage_name']
    path=s.ROOT/'attachments'/storage
    real_unlink=Path.unlink
    def fail_target(self,*args,**kwargs):
        if self==path:raise OSError('synthetic temporary filesystem failure')
        return real_unlink(self,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',fail_target)
    deleted=c.delete('/api/setup/records/'+item['record_id'])
    assert deleted.status_code==200 and path.exists()
    monkeypatch.setattr(Path,'unlink',real_unlink)

    # The next database open replays and commits the cleanup journal before the
    # upload handler starts its own IMMEDIATE transaction.
    second=c.post('/api/setup/files',files={'file':('after-cleanup.txt',b'second synthetic attachment','text/plain')})
    assert second.status_code==201,second.text
    assert not path.exists()
    with s.db() as db:
        assert db.execute('SELECT COUNT(*) FROM attachment_delete_cleanup WHERE id=?',(item['id'],)).fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM attachments WHERE id=?',(second.json()['id'],)).fetchone()[0]==1

def test_managed_attachment_upload_removes_partial_file_after_write_failure(c,monkeypatch):
    real_fdopen=s.os.fdopen
    def fail_after_partial_write(fd,mode):
        output=real_fdopen(fd,mode)
        class FailingWriter:
            def __enter__(self):return self
            def write(self,data):
                output.write(data[:8]);output.flush()
                raise OSError('synthetic disk full')
            def __exit__(self,*args):output.close()
        return FailingWriter()
    monkeypatch.setattr(s.os,'fdopen',fail_after_partial_write)
    with pytest.raises(OSError,match='synthetic disk full'):
        c.post('/api/setup/files',files={'file':('partial.txt',b'failure cleanup payload','text/plain')})
    assert not list((s.ROOT/'attachments').glob('*'))
    with s.db() as db:
        assert db.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==0

def test_managed_attachment_readers_reject_storage_paths_outside_attachment_root(c):
    payload=b'synthetic outside attachment root payload'
    uploaded=c.post('/api/setup/files',files={'file':('path-check.txt',payload,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    outside=s.ROOT/'outside.txt'
    outside.write_bytes(payload)
    with s.db() as db:
        db.execute('UPDATE attachments SET storage_name=?,encrypted=0 WHERE id=?',('../outside.txt',item['id']))

    preview=c.get('/api/setup/files/'+item['id']+'/content')
    assert preview.status_code==409 and preview.json()['detail']=='Attachment storage reference is invalid.'
    backup=c.post('/api/setup/backup/export',json={'password':'synthetic path validation password'})
    assert backup.status_code==409 and 'invalid storage reference' in backup.json()['detail']
    assert outside.read_bytes()==payload

def make_attachment_legacy(c,payload=b'legacy attachment bytes'):
    uploaded=c.post('/api/setup/files',files={'file':('legacy.txt',payload,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    with s.db() as db:
        row=db.execute('SELECT storage_name FROM attachments WHERE id=?',(item['id'],)).fetchone()
        storage=row['storage_name']
        db.execute('UPDATE attachments SET encrypted=0 WHERE id=?',(item['id'],))
    path=s.ROOT/'attachments'/storage
    path.write_bytes(payload)
    return item,path

def make_protected_chat(c,name='Synthetic private attachment folder'):
    folder=c.post('/api/chat-workspace/folders',json={'name':name}).json()
    protected=c.put(f"/api/chat-workspace/folders/{folder['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic private attachment passphrase'})
    assert protected.status_code==200,protected.text
    chat=c.post('/api/chat-workspace/chats',json={'title':'Synthetic protected attachment chat','messages':[{'role':'user','content':'Private test conversation.'}],'meta':{'folder':folder['id']}})
    assert chat.status_code==201,chat.text
    return folder,chat.json()

def test_protected_chat_managed_attachment_is_encrypted_scoped_and_not_indexed(c,tmp_path):
    folder,chat=make_protected_chat(c)
    payload=b'PRIVATE_ATTACHMENT_PAYLOAD_SENTINEL_9b32'
    filename='PRIVATE_ATTACHMENT_FILENAME_SENTINEL.txt'
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':(filename,payload,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    assert item['chat_id']==chat['id'] and item['encrypted_at_rest'] and item['metadata_encrypted'] and item['searchable'] is False

    with s.db() as db:
        row=db.execute('SELECT * FROM private_attachments WHERE id=?',(item['id'],)).fetchone()
        assert row and row['chat_id']==chat['id'] and row['folder_id']==folder['id']
        assert filename not in row['metadata'] and payload.decode() not in row['metadata']
        assert db.execute("SELECT COUNT(*) FROM records WHERE payload LIKE ?",(f'%{filename}%',)).fetchone()[0]==0
    stored=(s.ROOT/'attachments'/row['storage_name']).read_bytes()
    assert stored.startswith(b'VPA1') and payload not in stored

    private_list=c.get(f"/api/setup/chat-private/chats/{chat['id']}/files")
    assert private_list.status_code==200 and private_list.json()['files'][0]['filename']==filename
    assert private_list.headers.get('cache-control')=='no-store'
    assert item['id'] not in [file['id'] for file in c.get('/api/setup/files').json()['files']]
    assert not [hit for hit in c.get('/api/setup/navigation/search',params={'query':'PRIVATE_ATTACHMENT'}).json().get('results',[]) if item['id'] in str(hit)]
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").content==payload
    download=c.get(f"/api/setup/chat-private/files/{item['id']}/download")
    assert download.content==payload and 'attachment;' in download.headers['content-disposition']

    locked=c.post(f"/api/chat-workspace/folders/{folder['id']}/lock")
    assert locked.status_code==200
    assert c.get(f"/api/setup/chat-private/chats/{chat['id']}/files").status_code==423
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").status_code==423
    unlocked=c.post(f"/api/chat-workspace/folders/{folder['id']}/unlock",json={'method':'passphrase','passphrase':'synthetic private attachment passphrase'})
    assert unlocked.status_code==200
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").content==payload

    tampered=bytearray(stored);tampered[-1]^=1;(s.ROOT/'attachments'/row['storage_name']).write_bytes(tampered)
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").status_code==409
    removed=c.delete(f"/api/setup/chat-private/files/{item['id']}")
    assert removed.status_code==200 and removed.json()=={'deleted':True,'cleanup_pending':False}
    assert not (s.ROOT/'attachments'/row['storage_name']).exists()
    with s.db() as db:assert db.execute('SELECT 1 FROM private_attachments WHERE id=?',(item['id'],)).fetchone() is None

def test_private_attachment_upload_rechecks_folder_unlock_before_commit(c,monkeypatch):
    folder,chat=make_protected_chat(c,'Synthetic attachment lock-during-upload')
    original=s.chat_private.seal_attachment
    def lock_before_encrypt(folder_id,ident,data,key):
        locked=c.post(f"/api/chat-workspace/folders/{folder['id']}/lock")
        assert locked.status_code==200,locked.text
        return original(folder_id,ident,data,key)
    monkeypatch.setattr(s.chat_private,'seal_attachment',lock_before_encrypt)

    response=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('synthetic-lock-race.txt',b'synthetic private attachment','text/plain')})
    assert response.status_code==423,response.text
    with s.db() as db:
        assert db.execute('SELECT COUNT(*) FROM private_attachments').fetchone()[0]==0
    assert not list((s.ROOT/'attachments').glob('*'))

def test_child_chat_uses_ancestor_key_for_private_generated_attachment_scope(c):
    root=c.post('/api/chat-workspace/folders',json={'name':'Synthetic inherited attachment protection'}).json()
    configured=c.put(f"/api/chat-workspace/folders/{root['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic inherited attachment phrase'})
    assert configured.status_code==200,configured.text
    child=c.post('/api/chat-workspace/folders',json={'name':'Synthetic inherited child','parent':root['id']})
    assert child.status_code==201,child.text
    child_id=child.json()['id']
    child_status=c.get(f'/api/chat-workspace/folders/{child_id}/key-protection').json()
    assert child_status['key_protection_configured'] is False and child_status['protected_by_ancestor'] is True and child_status['unlocked'] is True
    chat=c.post('/api/chat-workspace/chats',json={'title':'Synthetic inherited private attachment chat','messages':[{'role':'user','content':'Synthetic scoped content.'}],'meta':{'folder':child_id}})
    assert chat.status_code==201,chat.text
    payload=b'SYNTHETIC_INHERITED_ATTACHMENT_CANARY'
    upload=c.post(f"/api/setup/chat-private/chats/{chat.json()['id']}/files",files={'file':('synthetic-response.md',payload,'text/markdown')})
    assert upload.status_code==201,upload.text
    attachment=upload.json()
    with s.db() as db:
        row=db.execute('SELECT folder_id,storage_name,metadata FROM private_attachments WHERE id=?',(attachment['id'],)).fetchone()
        assert row['folder_id']==root['id'] and row['metadata'].startswith('v1.')
        assert db.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==0
    encrypted=(s.ROOT/'attachments'/row['storage_name']).read_bytes()
    assert encrypted.startswith(b'VPA1') and payload not in encrypted
    assert c.get(f"/api/setup/chat-private/files/{attachment['id']}/download").content==payload
    assert c.post(f"/api/chat-workspace/folders/{root['id']}/lock").status_code==200
    assert c.get(f"/api/setup/chat-private/files/{attachment['id']}/content").status_code==423

@pytest.mark.parametrize(('extension','media_type','payload'),[
    ('.mp3','audio/mpeg',b'ID3\x04\x00\x00\x00\x00\x00\x00\x00synthetic-private-audio'),
    ('.mp4','video/mp4',b'\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2'),
])
def test_protected_media_attachment_preserves_mime_and_requires_unlocked_folder(c,extension,media_type,payload):
    folder,chat=make_protected_chat(c,f'Synthetic protected {extension[1:]} media preview')
    filename=f'private-preview{extension}'
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':(filename,payload,media_type)})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    assert item['encrypted_at_rest'] and item['metadata_encrypted'] and item['searchable'] is False
    with s.db() as db:
        row=db.execute('SELECT folder_id,storage_name,metadata FROM private_attachments WHERE id=?',(item['id'],)).fetchone()
    assert row['folder_id']==folder['id'] and filename not in row['metadata'] and media_type not in row['metadata']
    stored=(s.ROOT/'attachments'/row['storage_name']).read_bytes()
    assert stored.startswith(b'VPA1') and payload not in stored

    preview=c.get(f"/api/setup/chat-private/files/{item['id']}/content")
    assert preview.status_code==200 and preview.content==payload
    assert preview.headers['content-type'].split(';',1)[0]==media_type
    assert preview.headers['cache-control']=='no-store' and preview.headers['x-content-type-options']=='nosniff'
    locked=c.post(f"/api/chat-workspace/folders/{folder['id']}/lock")
    assert locked.status_code==200
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").status_code==423
    unlocked=c.post(f"/api/chat-workspace/folders/{folder['id']}/unlock",json={'method':'passphrase','passphrase':'synthetic private attachment passphrase'})
    assert unlocked.status_code==200
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").content==payload

def test_protected_mp4_transcription_stays_local_transient_and_key_gated(c,monkeypatch):
    folder,chat=make_protected_chat(c,'Synthetic protected MP4 transcription')
    payload=b'\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2synthetic-audio-track'
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('private.mp4',payload,'video/mp4')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    with s.db() as db:
        before=db.execute('SELECT storage_name FROM private_attachments WHERE id=?',(item['id'],)).fetchone()
    blob=(s.ROOT/'attachments'/before['storage_name']).read_bytes()
    assert blob.startswith(b'VPA1') and payload not in blob

    class VoicePrefs:stt='whisper-tiny';language='en'
    monkeypatch.setattr(s.voice,'prefs',lambda:VoicePrefs())
    monkeypatch.setattr(s.voice,'installed',lambda model:model=='whisper-tiny')
    calls=[]
    monkeypatch.setattr(s.voice,'local_transcribe',lambda model,language,data,ext:(calls.append((model,language,data,ext)) or 'Protected synthetic video transcript'))

    content=c.get(f"/api/setup/chat-private/files/{item['id']}/content")
    assert content.status_code==200 and content.content==payload
    transcript=c.post('/api/voice/transcribe',files={'audio':('private.mp4',content.content,'video/mp4')},data={'local_only':'true'})
    assert transcript.status_code==200 and transcript.json()=={'text':'Protected synthetic video transcript'}
    assert calls==[('whisper-tiny','en',payload,'.mp4')]
    with s.db() as db:
        assert db.execute("SELECT COUNT(*) FROM records WHERE module='knowledge' AND payload LIKE '%Protected synthetic video transcript%'").fetchone()[0]==0
        current=db.execute('SELECT storage_name FROM private_attachments WHERE id=?',(item['id'],)).fetchone()
        assert (s.ROOT/'attachments'/current['storage_name']).read_bytes()==blob

    assert c.post(f"/api/chat-workspace/folders/{folder['id']}/lock").status_code==200
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").status_code==423

def test_private_attachment_requires_a_protected_canonical_chat_and_same_key_scope(c):
    ordinary=c.post('/api/chat-workspace/chats',json={'title':'Synthetic ordinary attachment chat','messages':[{'role':'user','content':'Ordinary.'}]})
    assert ordinary.status_code==201
    assert c.post(f"/api/setup/chat-private/chats/{ordinary.json()['id']}/files",files={'file':('no.txt',b'not allowed','text/plain')}).status_code==409
    assert c.post('/api/setup/chat-private/chats/missing-private-chat/files',files={'file':('no.txt',b'not allowed','text/plain')}).status_code==404

    folder,chat=make_protected_chat(c,'Synthetic private attachment moved folder')
    upload=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('bound.txt',b'folder key binding','text/plain')})
    assert upload.status_code==201,upload.text
    second=c.post('/api/chat-workspace/folders',json={'name':'Synthetic replacement scope'}).json()
    configured=c.put(f"/api/chat-workspace/folders/{second['id']}/key-protection",json={'method':'passphrase','passphrase':'synthetic replacement attachment passphrase'})
    assert configured.status_code==200
    detail=c.get(f"/api/chat-workspace/chats/{chat['id']}").json()
    changed={'title':detail['title'],'messages':detail['messages'],'revision':detail['revision'],'tags':detail['tags'],'meta':{**detail['meta'],'folder':second['id']}}
    update=c.put(f"/api/chat-workspace/chats/{chat['id']}",json=changed)
    assert update.status_code==200,update.text
    assert c.get(f"/api/setup/chat-private/files/{upload.json()['id']}/download").content==b'folder key binding'
    with s.db() as db:
        assert db.execute('SELECT folder_id FROM private_attachments WHERE id=?',(upload.json()['id'],)).fetchone()['folder_id']==second['id']
    # Simulate a stale/corrupt routing reference: reads must fail closed when
    # the attachment's recorded key scope no longer matches its canonical chat.
    with s.db() as db:db.execute('UPDATE private_attachments SET folder_id=? WHERE id=?',(folder['id'],upload.json()['id']))
    assert c.get(f"/api/setup/chat-private/files/{upload.json()['id']}/content").status_code==409

def test_permanent_chat_purge_cleans_private_attachment_blobs_after_commit(c):
    folder,chat=make_protected_chat(c,'Synthetic purge attachment cleanup')
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('purge-private.txt',b'purge private attachment bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment=uploaded.json()
    with s.db() as db:
        storage=db.execute('SELECT storage_name FROM private_attachments WHERE id=?',(attachment['id'],)).fetchone()['storage_name']
    blob=s.ROOT/'attachments'/storage
    assert blob.exists()

    detail=c.get(f"/api/chat-workspace/chats/{chat['id']}").json()
    deleted=c.put(f"/api/chat-workspace/chats/{chat['id']}/organize",json={
        'title':detail['title'],'tags':detail['tags'],'revision':detail['revision'],
        'meta':{**detail['meta'],'deleted':True},
    })
    assert deleted.status_code==200,deleted.text
    purged=c.delete(f"/api/chat-workspace/chats/{chat['id']}",params={'confirm':True})
    assert purged.status_code==200 and purged.json()=={'deleted':True,'private_attachment_cleanup_pending':False}
    assert not blob.exists()
    with s.db() as db:
        assert db.execute('SELECT 1 FROM private_attachments WHERE id=?',(attachment['id'],)).fetchone() is None
        assert db.execute('SELECT 1 FROM private_attachment_cleanup WHERE id=?',(attachment['id'],)).fetchone() is None

def test_permanent_chat_purge_keeps_private_blob_cleanup_retryable(c,monkeypatch):
    folder,chat=make_protected_chat(c,'Synthetic retry purge attachment cleanup')
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('purge-retry-private.txt',b'retry private attachment bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    attachment=uploaded.json()
    with s.db() as db:
        storage=db.execute('SELECT storage_name FROM private_attachments WHERE id=?',(attachment['id'],)).fetchone()['storage_name']
    blob=s.ROOT/'attachments'/storage
    real_unlink=Path.unlink
    def fail_target(self,*args,**kwargs):
        if self==blob:raise OSError('synthetic temporary filesystem failure')
        return real_unlink(self,*args,**kwargs)
    detail=c.get(f"/api/chat-workspace/chats/{chat['id']}").json()
    deleted=c.put(f"/api/chat-workspace/chats/{chat['id']}/organize",json={
        'title':detail['title'],'tags':detail['tags'],'revision':detail['revision'],
        'meta':{**detail['meta'],'deleted':True},
    })
    assert deleted.status_code==200,deleted.text
    monkeypatch.setattr(Path,'unlink',fail_target)
    purged=c.delete(f"/api/chat-workspace/chats/{chat['id']}",params={'confirm':True})
    assert purged.status_code==200 and purged.json()=={'deleted':True,'private_attachment_cleanup_pending':True}
    assert blob.exists()
    with s.db() as db:
        assert db.execute('SELECT 1 FROM private_attachment_cleanup WHERE id=?',(attachment['id'],)).fetchone()

    monkeypatch.setattr(Path,'unlink',real_unlink)
    with s.db() as db:
        assert db.execute('SELECT 1 FROM private_attachment_cleanup WHERE id=?',(attachment['id'],)).fetchone() is None
    assert not blob.exists()

def test_private_attachment_store_migrates_additively_for_existing_setup_database(monkeypatch,tmp_path):
    old_root=tmp_path/'legacy-setup';old_root.mkdir()
    monkeypatch.setattr(s,'ROOT',old_root)
    import sqlite3
    connection=sqlite3.connect(old_root/'platform.sqlite3')
    connection.execute('CREATE TABLE records(id TEXT PRIMARY KEY,module TEXT NOT NULL,payload TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL)')
    connection.execute('CREATE TABLE attachments(id TEXT PRIMARY KEY,record_id TEXT NOT NULL UNIQUE REFERENCES records(id) ON DELETE CASCADE,filename TEXT NOT NULL,media_type TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,storage_name TEXT NOT NULL UNIQUE,created TEXT NOT NULL,encrypted INTEGER NOT NULL DEFAULT 0)')
    connection.execute("INSERT INTO records VALUES ('legacy-record','knowledge','{}','now','now')")
    connection.execute("INSERT INTO attachments VALUES ('legacy-attachment','legacy-record','legacy.txt','text/plain',6,'digest','legacy.txt','now',1)")
    connection.commit();connection.close()
    with s.db() as db:
        assert db.execute("SELECT filename FROM attachments WHERE id='legacy-attachment'").fetchone()[0]=='legacy.txt'
        columns={row['name'] for row in db.execute('PRAGMA table_info(private_attachments)')}
        assert {'id','chat_id','folder_id','storage_name','size','metadata','created'}<=columns
        assert db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='attachment_delete_cleanup'").fetchone()
        assert db.execute('SELECT COUNT(*) FROM private_attachments').fetchone()[0]==0
        foreign_keys=db.execute('PRAGMA foreign_key_list(private_attachments)').fetchall()
        assert any(row['table']=='records' and row['from']=='chat_id' and row['to']=='id' and row['on_delete'].upper()=='CASCADE' for row in foreign_keys)

def test_deleting_canonical_chat_cascades_private_attachment_and_recovers_blob_cleanup(c):
    _,chat=make_protected_chat(c,'Synthetic private attachment cascade folder')
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('cascade.txt',b'cascade cleanup bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    with s.db() as db:
        storage=db.execute('SELECT storage_name FROM private_attachments WHERE id=?',(uploaded.json()['id'],)).fetchone()['storage_name']
    path=s.ROOT/'attachments'/storage
    assert path.exists()
    # Isolated direct canonical-record deletion exercises the declared SQLite FK.
    with s.db() as db:
        db.execute('DELETE FROM records WHERE id=?',(chat['id'],))
        assert db.execute('SELECT 1 FROM private_attachments WHERE id=?',(uploaded.json()['id'],)).fetchone() is None
        assert db.execute('SELECT 1 FROM private_attachment_cleanup WHERE id=?',(uploaded.json()['id'],)).fetchone() is not None
    # Startup reconciliation completes interrupted post-commit file deletion.
    with s.db() as db:
        assert db.execute('SELECT 1 FROM private_attachment_cleanup WHERE id=?',(uploaded.json()['id'],)).fetchone() is None
    assert not path.exists()

def test_legacy_attachment_encryption_requires_explicit_fresh_count_and_removes_plaintext(c):
    payload=b'legacy migration payload'
    item,source=make_attachment_legacy(c,payload)
    listing=c.get('/api/setup/files').json()
    assert listing['legacy_plaintext_files']==1 and listing['files'][0]['encrypted_at_rest'] is False
    assert c.post('/api/setup/files/encrypt-legacy',json={'confirm':False,'expected_count':1}).status_code==409
    assert c.post('/api/setup/files/encrypt-legacy',json={'confirm':True,'expected_count':2}).status_code==409
    assert source.read_bytes()==payload
    migrated=c.post('/api/setup/files/encrypt-legacy',json={'confirm':True,'expected_count':1})
    assert migrated.status_code==200,migrated.text
    assert migrated.json()=={'migrated':1,'legacy_plaintext_files':0,'plaintext_cleanup_pending':0}
    assert not source.exists()
    with s.db() as db:
        row=db.execute('SELECT storage_name,encrypted FROM attachments WHERE id=?',(item['id'],)).fetchone()
    ciphertext=(s.ROOT/'attachments'/row['storage_name']).read_bytes()
    assert row['encrypted']==1 and ciphertext.startswith(b'VAF1') and payload not in ciphertext
    assert c.get('/api/setup/files/'+item['id']+'/content').content==payload
    assert c.get('/api/setup/files').json()['legacy_plaintext_files']==0
    assert c.post('/api/setup/files/encrypt-legacy',json={'confirm':True,'expected_count':0}).json()['migrated']==0

def test_legacy_attachment_migration_failure_keeps_plaintext_recoverable(c,monkeypatch):
    first,first_path=make_attachment_legacy(c,b'first legacy bytes')
    second,second_path=make_attachment_legacy(c,b'second legacy bytes')
    original=s.attachment_crypto.encrypt
    calls=0
    def fail_after_first_migration(identifier,data):
        nonlocal calls
        calls+=1
        if calls==3:raise ValueError('synthetic key interruption')
        return original(identifier,data)
    monkeypatch.setattr(s.attachment_crypto,'encrypt',fail_after_first_migration)
    result=c.post('/api/setup/files/encrypt-legacy',json={'confirm':True,'expected_count':2})
    assert result.status_code==503
    assert first_path.read_bytes()==b'first legacy bytes' and second_path.read_bytes()==b'second legacy bytes'
    with s.db() as db:
        rows=db.execute('SELECT id,encrypted FROM attachments ORDER BY id').fetchall()
        assert len(rows)==2 and all(row['encrypted']==0 for row in rows)
        assert db.execute('SELECT COUNT(*) FROM attachment_migration_cleanup').fetchone()[0]==0
    assert len(list((s.ROOT/'attachments').glob('*')))==2

def test_attachment_migration_cleanup_recovers_after_database_commit(c):
    item,source=make_attachment_legacy(c,b'cleanup after commit')
    encrypted=s.attachment_crypto.encrypt(item['id'],b'cleanup after commit')
    replacement=s.ROOT/'attachments'/'recovered-encrypted.txt'
    replacement.write_bytes(encrypted)
    with s.db() as db:
        db.execute('UPDATE attachments SET storage_name=?,encrypted=1 WHERE id=?',(replacement.name,item['id']))
        db.execute('INSERT INTO attachment_migration_cleanup VALUES (?,?,?)',('synthetic-cleanup',source.name,s.now()))
    # The next database open replays the post-commit deletion journal.
    listing=c.get('/api/setup/files').json()
    assert listing['plaintext_cleanup_pending']==0 and listing['legacy_plaintext_files']==0
    assert not source.exists() and replacement.exists()

@pytest.mark.parametrize('name,media', [('payload.html','text/html'),('payload.exe','application/octet-stream'),('../notes.txt','text/plain')])
def test_managed_attachment_rejects_unsafe_type_or_name(c,name,media):
    assert c.post('/api/setup/files',files={'file':(name,b'x',media)}).status_code==415

@pytest.mark.parametrize('name,media,content', [('fake.png','image/png',b'not an image'),('bad.json','application/json',b'{broken}')])
def test_managed_attachment_checks_content_signature_and_json(c,name,media,content):
    assert c.post('/api/setup/files',files={'file':(name,content,media)}).status_code==415

def test_managed_attachment_storage_quota(c,monkeypatch):
    monkeypatch.setattr(s,'MAX_ATTACHMENT_STORAGE',10)
    rejected=c.post('/api/setup/files',files={'file':('quota.txt',b'eleven bytes','text/plain')})
    assert rejected.status_code==413 and c.get('/api/setup/files').json()['total_files']==0
    assert not list((s.ROOT/'attachments').glob('*'))

def test_managed_attachment_per_file_limit_accepts_boundary_and_rejects_overage(c,monkeypatch):
    monkeypatch.setattr(s,'MAX_ATTACHMENT',8)
    accepted=c.post('/api/setup/files',files={'file':('boundary.txt',b'12345678','text/plain')})
    assert accepted.status_code==201,accepted.text
    assert accepted.json()['size']==8 and accepted.json()['encrypted_at_rest'] is True
    rejected=c.post('/api/setup/files',files={'file':('over.txt',b'123456789','text/plain')})
    assert rejected.status_code==413 and '25 MB' in rejected.json()['detail']
    listing=c.get('/api/setup/files').json()
    assert listing['total_files']==1 and listing['total_bytes']==8
    with s.db() as connection:
        assert connection.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==1
        assert connection.execute('SELECT COUNT(*) FROM records').fetchone()[0]==1
    assert len(list((s.ROOT/'attachments').glob('*')))==1

def test_managed_attachment_tampering_fails_closed_for_preview_and_download(c):
    uploaded=c.post('/api/setup/files',files={'file':('tamper.txt',b'protected synthetic bytes','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    with s.db() as connection:
        row=connection.execute('SELECT id,storage_name FROM attachments WHERE id=?',(uploaded.json()['id'],)).fetchone()
    path=s.attachment_path(row['storage_name'])
    ciphertext=bytearray(path.read_bytes());ciphertext[-1]^=1;path.write_bytes(ciphertext)
    for route in ('content','download'):
        response=c.get(f"/api/setup/files/{row['id']}/{route}")
        assert response.status_code==409
        assert response.json()['detail']=='Attachment could not be decrypted or failed integrity validation.'
    assert c.get('/api/setup/files').json()['total_files']==1

def test_managed_docx_extracts_bounded_text_for_local_search(c):
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w',zipfile.ZIP_DEFLATED) as office:
        office.writestr('[Content_Types].xml','<Types/>')
        office.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Vaikunth searchable office phrase</w:t></w:r></w:p></w:body></w:document>')
    uploaded=c.post('/api/setup/files',files={'file':('notes.docx',raw.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
    assert uploaded.status_code==201,uploaded.text
    record=c.get('/api/setup/records',params={'module':'knowledge','query':'searchable office'}).json()['records'][0]
    assert record['id']==uploaded.json()['record_id'] and record['content']=='Vaikunth searchable office phrase'

@pytest.mark.parametrize('name,media,parts,query',[
    ('slides.pptx','application/vnd.openxmlformats-officedocument.presentationml.presentation',{'ppt/presentation.xml':'<p:presentation xmlns:p="urn:p"/>','ppt/slides/slide1.xml':'<p:sld xmlns:p="urn:p"><p:t>Vaikunth slide phrase</p:t></p:sld>'},'slide phrase'),
    ('sheet.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',{'xl/workbook.xml':'<workbook/>','xl/worksheets/sheet1.xml':'<worksheet><is><t>Vaikunth spreadsheet phrase</t></is></worksheet>'},'spreadsheet phrase'),
])
def test_managed_presentation_and_spreadsheet_extract_text(c,name,media,parts,query):
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w',zipfile.ZIP_DEFLATED) as office:
        office.writestr('[Content_Types].xml','<Types/>')
        for path,xml in parts.items():office.writestr(path,xml)
    uploaded=c.post('/api/setup/files',files={'file':(name,raw.getvalue(),media)})
    assert uploaded.status_code==201,uploaded.text
    records=c.get('/api/setup/records',params={'module':'knowledge','query':query}).json()['records']
    assert records and records[0]['id']==uploaded.json()['record_id']

def test_managed_office_attachment_rejects_invalid_package(c):
    rejected=c.post('/api/setup/files',files={'file':('invalid.docx',b'PK\\x03\\x04not-a-package','application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
    assert rejected.status_code==415

def test_managed_image_uses_local_ocr_text_for_search(c,monkeypatch):
    raw=io.BytesIO();Image.new('RGB',(4,3),'white').save(raw,format='PNG')
    calls=[]
    class Result: returncode=0; stdout=b'Vaikunth local OCR phrase\n'
    monkeypatch.setattr(s.shutil,'which',lambda name:'tesseract.exe' if name=='tesseract' else None)
    monkeypatch.setattr(s.subprocess,'run',lambda args,**kw:(calls.append((args,kw)) or Result()))
    uploaded=c.post('/api/setup/files',files={'file':('ocr.png',raw.getvalue(),'image/png')})
    assert uploaded.status_code==201 and calls and calls[0][1]['input']==raw.getvalue()
    record=c.get('/api/setup/records',params={'module':'knowledge','query':'local OCR phrase'}).json()['records'][0]
    assert record['id']==uploaded.json()['record_id'] and record['content']=='Vaikunth local OCR phrase'

def make_text_pdf(text):
    stream=f'BT /F1 18 Tf 20 100 Td ({text}) Tj ET'.encode()
    bodies=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
    data=bytearray(b'%PDF-1.4\n');offsets=[0]
    for i,body in enumerate(bodies,1):
        offsets.append(len(data));data.extend(f'{i} 0 obj\n'.encode()+body+b'\nendobj\n')
    xref=len(data);data.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for offset in offsets[1:]:data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode())
    return bytes(data)

def test_pdf_page_preview_with_installed_poppler_returns_valid_png():
    if not s.pdf_renderer_executable():pytest.skip('Poppler is not installed in this environment.')
    image=s.render_pdf_page_preview(make_text_pdf('Vaikunth local raster preview'),1)
    assert image.startswith(b'\x89PNG\r\n\x1a\n') and len(image)<15_000_000
    with Image.open(io.BytesIO(image)) as rendered:
        assert rendered.format=='PNG' and rendered.width<=2000 and rendered.height<=2000

def test_managed_pdf_extracts_embedded_text_for_local_search(c):
    uploaded=c.post('/api/setup/files',files={'file':('notes.pdf',make_text_pdf('Vaikunth searchable PDF phrase'),'application/pdf')})
    assert uploaded.status_code==201,uploaded.text
    record=c.get('/api/setup/records',params={'module':'knowledge','query':'searchable PDF'}).json()['records'][0]
    assert record['id']==uploaded.json()['record_id'] and 'Vaikunth searchable PDF phrase' in record['content']

def test_pdf_page_preview_renders_bounded_png_with_poppler_input_isolated_to_temp_path(monkeypatch):
    pdf=make_text_pdf('Synthetic safe PDF preview')
    png=io.BytesIO();Image.new('RGB',(8,6),'white').save(png,format='PNG');expected=png.getvalue();calls=[]
    monkeypatch.setattr(s,'pdf_renderer_executable',lambda:'pdftoppm.exe')
    def run(args,**kwargs):
        calls.append((args,kwargs));Path(args[-1]).with_suffix('.png').write_bytes(expected)
        return SimpleNamespace(returncode=0,stdout=b'')
    monkeypatch.setattr(s.subprocess,'run',run)
    rendered=s.render_pdf_page_preview(pdf,1)
    assert rendered==expected and len(calls)==1
    args,kwargs=calls[0]
    assert args[1:6]==['-f','1','-l','1','-singlefile'] and kwargs['input']==pdf and kwargs['timeout']==10
    assert kwargs['stdout'] is s.subprocess.DEVNULL and kwargs['stderr'] is s.subprocess.DEVNULL
    with pytest.raises(HTTPException):s.render_pdf_page_preview(pdf,0)
    with pytest.raises(HTTPException):s.render_pdf_page_preview(pdf,2)
    monkeypatch.setattr(s,'MAX_ATTACHMENT',len(pdf)-1)
    with pytest.raises(HTTPException):s.render_pdf_page_preview(pdf,1)

def test_managed_pdf_page_preview_returns_raster_png_instead_of_pdf(c,monkeypatch):
    uploaded=c.post('/api/setup/files',files={'file':('notes.pdf',make_text_pdf('Safe preview route'),'application/pdf')})
    assert uploaded.status_code==201,uploaded.text
    image=b'validated synthetic PNG bytes'
    seen=[]
    monkeypatch.setattr(s,'render_pdf_page_preview',lambda data,page:(seen.append((data,page)) or image))
    response=c.get(f"/api/setup/files/{uploaded.json()['id']}/preview",params={'page':1})
    assert response.status_code==200 and response.content==image
    assert response.headers['content-type']=='image/png' and response.headers['x-content-type-options']=='nosniff'
    assert response.headers['cache-control']=='no-store' and 'inline;' in response.headers['content-disposition']
    assert seen==[(make_text_pdf('Safe preview route'),1)]

def test_protected_pdf_page_preview_rechecks_folder_unlock(c,monkeypatch):
    folder,chat=make_protected_chat(c,'Synthetic protected raster preview')
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('private.pdf',make_text_pdf('Protected preview route'),'application/pdf')})
    assert uploaded.status_code==201,uploaded.text
    image=b'validated protected PNG bytes'
    monkeypatch.setattr(s,'render_pdf_page_preview',lambda data,page:image)
    path=f"/api/setup/chat-private/files/{uploaded.json()['id']}/preview"
    response=c.get(path,params={'page':1})
    assert response.status_code==200 and response.content==image and response.headers['content-type']=='image/png'
    assert c.post(f"/api/chat-workspace/folders/{folder['id']}/lock").status_code==200
    locked=c.get(path,params={'page':1})
    assert locked.status_code==423 and locked.headers['cache-control']=='no-store'

def test_scanned_pdf_uses_bounded_local_ocr_for_search(c,monkeypatch):
    image=io.BytesIO();Image.new('RGB',(32,24),'white').save(image,format='PNG');png=image.getvalue();calls=[]
    monkeypatch.setattr(s.shutil,'which',lambda name:{'pdftoppm':'pdftoppm.exe','tesseract':'tesseract.exe'}.get(name))
    def run(args,**kwargs):
        calls.append((args,kwargs))
        if Path(args[0]).stem.casefold()=='pdftoppm':
            Path(args[-1]).with_suffix('.png').write_bytes(png);return SimpleNamespace(returncode=0,stdout=b'')
        return SimpleNamespace(returncode=0,stdout=b'Vaikunth scanned PDF OCR marker 9281\n')
    monkeypatch.setattr(s.subprocess,'run',run)
    uploaded=c.post('/api/setup/files',files={'file':('scanned.pdf',make_text_pdf(''),'application/pdf')})
    assert uploaded.status_code==201,uploaded.text
    assert len(calls)==2 and Path(calls[0][0][0]).stem.casefold()=='pdftoppm' and calls[0][1]['input'].startswith(b'%PDF-')
    assert calls[0][1]['timeout']<=10 and calls[1][1]['timeout']<=10
    record=c.get('/api/setup/records',params={'module':'knowledge','query':'scanned PDF OCR marker'}).json()['records'][0]
    assert record['id']==uploaded.json()['record_id'] and record['content']=='Vaikunth scanned PDF OCR marker 9281'

def test_managed_pdf_rejects_malformed_document(c):
    rejected=c.post('/api/setup/files',files={'file':('invalid.pdf',b'%PDF-not-a-valid-pdf','application/pdf')})
    assert rejected.status_code==415

def test_poppler_winget_install_is_discovered_when_not_on_path(monkeypatch,tmp_path):
    binary=tmp_path/'Microsoft'/'WinGet'/'Packages'/'oschwartz10612.Poppler_Microsoft.Winget.Source_8wekyb3d8bbwe'/'poppler-26.09.0'/'Library'/'bin'/'pdftoppm.exe'
    binary.parent.mkdir(parents=True);binary.write_bytes(b'fixture executable marker')
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path));monkeypatch.setattr(s.shutil,'which',lambda _:None)
    assert s.pdf_renderer_executable()==str(binary)

def test_audio_attachment_transcription_uses_only_selected_local_model(c,monkeypatch):
    audio=b'RIFF'+bytes([24,0,0,0])+b'WAVEfmt '
    uploaded=c.post('/api/setup/files',files={'file':('clip.wav',audio,'audio/wav')});assert uploaded.status_code==201
    class VoicePrefs:stt='whisper-tiny';language='en'
    monkeypatch.setattr(s.voice,'prefs',lambda:VoicePrefs())
    monkeypatch.setattr(s.voice,'installed',lambda model:model=='whisper-tiny')
    calls=[]
    monkeypatch.setattr(s.voice,'local_transcribe',lambda model,language,data,ext:(calls.append((model,language,data,ext)) or 'Vaikunth local audio transcript'))
    response=c.post('/api/setup/files/'+uploaded.json()['id']+'/transcribe')
    assert response.status_code==200 and response.json()['local_only'] is True
    assert calls==[('whisper-tiny','en',audio,'.wav')]
    record=c.get('/api/setup/records',params={'module':'knowledge','query':'local audio transcript'}).json()['records'][0]
    assert record['id']==uploaded.json()['record_id'] and 'Vaikunth local audio transcript' in record['content']

@pytest.mark.parametrize(('filename','media_type','data','extension'),[
    ('clip.mp3','audio/mpeg',b'ID3\x04\x00\x00\x00\x00\x00\x00synthetic-mp3','.mp3'),
    ('clip.mp4','video/mp4',b'\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2synthetic-mp4','.mp4'),
])
def test_supported_audio_video_attachments_use_selected_local_whisper(c,monkeypatch,filename,media_type,data,extension):
    uploaded=c.post('/api/setup/files',files={'file':(filename,data,media_type)})
    assert uploaded.status_code==201,uploaded.text
    class VoicePrefs:stt='whisper-tiny';language='en'
    monkeypatch.setattr(s.voice,'prefs',lambda:VoicePrefs())
    monkeypatch.setattr(s.voice,'installed',lambda model:model=='whisper-tiny')
    calls=[]
    monkeypatch.setattr(s.voice,'local_transcribe',lambda model,language,blob,ext:(calls.append((model,language,blob,ext)) or 'Vaikunth local media transcript'))

    response=c.post('/api/setup/files/'+uploaded.json()['id']+'/transcribe')

    assert response.status_code==200,response.text
    assert response.json()=={'transcript':'Vaikunth local media transcript','model':'whisper-tiny','local_only':True,'record_id':uploaded.json()['record_id']}
    assert calls==[('whisper-tiny','en',data,extension)]
    record=c.get('/api/setup/records',params={'module':'knowledge','query':'local media transcript'}).json()['records'][0]
    assert record['id']==uploaded.json()['record_id'] and 'Vaikunth local media transcript' in record['content']

def test_audio_attachment_transcription_never_falls_back_to_cloud(c,monkeypatch):
    uploaded=c.post('/api/setup/files',files={'file':('clip.wav',b'RIFF'+bytes([24,0,0,0])+b'WAVEfmt ','audio/wav')});assert uploaded.status_code==201
    class VoicePrefs:stt='openai';language='en'
    monkeypatch.setattr(s.voice,'prefs',lambda:VoicePrefs())
    monkeypatch.setattr(s.voice,'local_transcribe',lambda *args:pytest.fail('Transcription must not switch providers.'))
    response=c.post('/api/setup/files/'+uploaded.json()['id']+'/transcribe')
    assert response.status_code==409 and 'local Whisper model' in response.json()['detail']

def test_encrypted_backup_roundtrips_managed_attachment(c,tmp_path,monkeypatch):
    uploaded=c.post('/api/setup/files',files={'file':('backup-note.txt',b'Attachment backup sample','text/plain')});assert uploaded.status_code==201
    password='attachment-backup-test-password';export=c.post('/api/setup/backup/export',json={'password':password});assert export.status_code==200,export.text
    envelope=export.json()['envelope'];assert b'Attachment backup sample' not in envelope.encode()
    monkeypatch.setattr(s,'ROOT',tmp_path/'restored')
    payload={'password':password,'envelope':envelope,'confirm':False};preview=c.post('/api/setup/backup/restore',json=payload)
    assert preview.status_code==200 and preview.json()['new_attachments']==1
    tampered=s.decrypt(envelope,password);tampered['attachments'][0]['sha256']='0'*64
    bad_envelope=s.encrypt(json.dumps(tampered).encode(),password)
    assert c.post('/api/setup/backup/restore',json={**payload,'envelope':bad_envelope,'confirm':True}).status_code==422
    restored=c.post('/api/setup/backup/restore',json={**payload,'confirm':True});assert restored.status_code==200 and restored.json()['restored_attachments']==1
    item=c.get('/api/setup/files').json()['files'][0]
    with s.db() as db:
        row=db.execute('SELECT storage_name,encrypted FROM attachments WHERE id=?',(item['id'],)).fetchone()
    stored=(s.ROOT/'attachments'/row['storage_name']).read_bytes()
    assert row['encrypted']==1 and stored.startswith(b'VAF1') and b'Attachment backup sample' not in stored
    assert c.get('/api/setup/files/'+item['id']+'/content').content==b'Attachment backup sample'
    repeated=c.post('/api/setup/backup/restore',json={**payload,'confirm':True});assert repeated.status_code==200 and repeated.json()['restored_attachments']==0

def test_backup_restore_removes_partial_managed_attachment_after_write_failure(c,tmp_path,monkeypatch):
    uploaded=c.post('/api/setup/files',files={'file':('partial-restore.txt',b'backup restore partial write payload','text/plain')})
    assert uploaded.status_code==201,uploaded.text
    password='synthetic partial restore password'
    exported=c.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    monkeypatch.setattr(s,'ROOT',tmp_path/'restore-target')
    real_fdopen=s.os.fdopen
    def fail_after_partial_write(fd,mode):
        output=real_fdopen(fd,mode)
        class FailingWriter:
            def __enter__(self):return self
            def write(self,data):
                output.write(data[:8]);output.flush()
                raise OSError('synthetic restore disk full')
            def __exit__(self,*args):output.close()
        return FailingWriter()
    monkeypatch.setattr(s.os,'fdopen',fail_after_partial_write)
    with pytest.raises(OSError,match='synthetic restore disk full'):
        c.post('/api/setup/backup/restore',json={'password':password,'envelope':exported.json()['envelope'],'confirm':True})
    assert not list((s.ROOT/'attachments').glob('*'))
    with s.db() as db:
        assert db.execute('SELECT COUNT(*) FROM attachments').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM records').fetchone()[0]==0

def test_v3_backup_roundtrips_private_attachment_as_ciphertext_without_plaintext(c,tmp_path,monkeypatch):
    folder,chat=make_protected_chat(c,'Synthetic private backup folder')
    payload=b'PRIVATE_BACKUP_CONTENT_SENTINEL_51fd'
    filename='PRIVATE_BACKUP_FILENAME_SENTINEL.txt'
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':(filename,payload,'text/plain')})
    assert uploaded.status_code==201,uploaded.text
    item=uploaded.json()
    password='synthetic setup backup password'
    assert c.post(f"/api/chat-workspace/folders/{folder['id']}/lock").status_code==200
    exported=c.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    backup=s.decrypt(exported.json()['envelope'],password)
    encoded=json.dumps(backup,ensure_ascii=False)
    assert backup['version']==3 and len(backup['private_attachments'])==1
    private=backup['private_attachments'][0]
    assert private['id']==item['id'] and private['chat_id']==chat['id'] and private['folder_id']==folder['id']
    assert private['metadata'].startswith('v1.') and base64.b64decode(private['ciphertext']).startswith(b'VPA1')
    assert payload.decode() not in encoded and filename not in encoded
    assert payload.decode() not in exported.json()['envelope'] and filename not in exported.json()['envelope']

    monkeypatch.setattr(s,'ROOT',tmp_path/'private-restore-target')
    preview=c.post('/api/setup/backup/restore',json={'password':password,'envelope':exported.json()['envelope'],'confirm':False})
    assert preview.status_code==200,preview.text
    assert preview.json()['new_private_attachments']==1 and preview.json()['private_attachment_bytes']==len(payload)
    with s.db() as db:assert db.execute('SELECT COUNT(*) FROM private_attachments').fetchone()[0]==0
    restored=c.post('/api/setup/backup/restore',json={'password':password,'envelope':exported.json()['envelope'],'confirm':True})
    assert restored.status_code==200,restored.text
    assert restored.json()['restored_private_attachments']==1
    with s.db() as db:
        row=db.execute('SELECT * FROM private_attachments WHERE id=?',(item['id'],)).fetchone()
        stored=(s.ROOT/'attachments'/row['storage_name']).read_bytes()
        assert row['metadata']==private['metadata'] and stored==base64.b64decode(private['ciphertext'])
        assert db.execute("SELECT COUNT(*) FROM records WHERE payload LIKE ?",(f'%{filename}%',)).fetchone()[0]==0
    repeated=c.post('/api/setup/backup/restore',json={'password':password,'envelope':exported.json()['envelope'],'confirm':True})
    assert repeated.status_code==200 and repeated.json()['restored_private_attachments']==0,repeated.text
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").status_code==423
    unlocked=c.post(f"/api/chat-workspace/folders/{folder['id']}/unlock",json={'method':'passphrase','passphrase':'synthetic private attachment passphrase'})
    assert unlocked.status_code==200
    assert c.get(f"/api/setup/chat-private/chats/{chat['id']}/files").json()['files'][0]['filename']==filename
    assert c.get(f"/api/setup/chat-private/files/{item['id']}/content").content==payload

def test_private_backup_rejects_duplicate_or_mismatched_chat_folder_associations(c):
    folder,chat=make_protected_chat(c,'Synthetic malformed private backup folder')
    uploaded=c.post(f"/api/setup/chat-private/chats/{chat['id']}/files",files={'file':('private.txt',b'private backup validation','text/plain')})
    assert uploaded.status_code==201
    password='synthetic backup validation password';envelope=c.post('/api/setup/backup/export',json={'password':password}).json()['envelope']
    original=s.decrypt(envelope,password)
    duplicated=json.loads(json.dumps(original));duplicated['private_attachments'].append(dict(duplicated['private_attachments'][0]))
    duplicate_envelope=s.encrypt(json.dumps(duplicated,separators=(',',':')).encode(),password)
    assert c.post('/api/setup/backup/restore',json={'password':password,'envelope':duplicate_envelope,'confirm':False}).status_code==422
    mismatched=json.loads(json.dumps(original));mismatched['private_attachments'][0]['folder_id']=str(__import__('uuid').uuid4())
    mismatched_envelope=s.encrypt(json.dumps(mismatched,separators=(',',':')).encode(),password)
    assert c.post('/api/setup/backup/restore',json={'password':password,'envelope':mismatched_envelope,'confirm':False}).status_code==422
    missing_chat=json.loads(json.dumps(original));missing_chat['private_attachments'][0]['chat_id']=str(__import__('uuid').uuid4())
    missing_chat_envelope=s.encrypt(json.dumps(missing_chat,separators=(',',':')).encode(),password)
    assert c.post('/api/setup/backup/restore',json={'password':password,'envelope':missing_chat_envelope,'confirm':False}).status_code==422
    ordinary=c.post('/api/setup/files',files={'file':('ordinary.txt',b'ordinary attachment for duplicate check','text/plain')})
    assert ordinary.status_code==201
    latest_backup=c.post('/api/setup/backup/export',json={'password':password})
    assert latest_backup.status_code==200
    cross_duplicate=s.decrypt(latest_backup.json()['envelope'],password);cross_duplicate['private_attachments'][0]['id']=ordinary.json()['id']
    cross_duplicate_envelope=s.encrypt(json.dumps(cross_duplicate,separators=(',',':')).encode(),password)
    assert c.post('/api/setup/backup/restore',json={'password':password,'envelope':cross_duplicate_envelope,'confirm':False}).status_code==422

def test_setup_backup_preserves_action_and_reminder_idempotency_state(c,monkeypatch,tmp_path):
    task_preview=c.post('/api/actions/preview',json={'instruction':'create task: Backup lifecycle task'})
    assert task_preview.status_code==200,task_preview.text
    action_key=str(__import__('uuid').uuid4())
    action_request={**task_preview.json(),'idempotency_key':action_key,'approved':True}
    executed=c.post('/api/actions/execute',json=action_request)
    assert executed.status_code==201,executed.text
    task_id=executed.json()['record']['id'];receipt_id=executed.json()['receipt_id']
    todo_list=create(c,'workspace','list',title='Backup to-do list',content='Synthetic list')
    linked_task=create(c,'workspace','task',title='Backup subtask',content='Child task',parent_id=todo_list['id'])

    due=(datetime.now(timezone.utc)-timedelta(seconds=5)).isoformat()
    reminder=create(c,'automation','reminder',title='Backup reminder',content='Synthetic reminder',due=due)
    calendar_event=create(c,'communication','calendar_event',title='Backup calendar event',content='Private agenda',due=due)
    owner=str(__import__('uuid').uuid4())
    claims=c.post('/api/scheduler/reminders/claim',json={'owner_id':owner}).json()['claims']
    reminder_claim=next(item for item in claims if item['kind']=='reminder')
    calendar_claim=next(item for item in claims if item['kind']=='calendar_event')
    for claim in (reminder_claim,calendar_claim):
        ack=c.post('/api/scheduler/reminders/ack',json={'owner_id':owner,'event_id':claim['event_id']})
        assert ack.status_code==200 and ack.json()['delivered'] is True
    with s.db() as db:
        db.execute('UPDATE notification_center_preferences SET retention_days=30 WHERE id=1')
        db.execute('INSERT INTO notification_center_dismissals(event_id,dismissed_at) VALUES (?,?)',(reminder_claim['event_id'],s.now()))
    snooze_key=str(__import__('uuid').uuid4())
    snooze_request={'minutes':10,'idempotency_key':snooze_key}
    snoozed=c.post('/api/setup/automation/'+reminder['id']+'/snooze',json=snooze_request)
    assert snoozed.status_code==200,snoozed.text

    password='synthetic action backup lifecycle password'
    exported=c.post('/api/setup/backup/export',json={'password':password})
    assert exported.status_code==200,exported.text
    backup=s.decrypt(exported.json()['envelope'],password)
    assert backup['version']==3 and len(backup['action_receipts'])==1
    assert len(backup['reminder_deliveries'])==2 and len(backup['reminder_snoozes'])==1
    assert backup['notification_center']['retention_days']==30
    assert [item['event_id'] for item in backup['notification_center']['dismissals']]==[reminder_claim['event_id']]
    receipt_json=json.dumps(backup['action_receipts'])
    assert 'Backup lifecycle task' not in receipt_json and task_id in receipt_json

    monkeypatch.setattr(s,'ROOT',tmp_path/'action-backup-target')
    malformed=json.loads(json.dumps(backup));malformed['action_receipts'].append(dict(malformed['action_receipts'][0]))
    malformed_envelope=s.encrypt(json.dumps(malformed,separators=(',',':')).encode(),password)
    invalid=c.post('/api/setup/backup/restore',json={'password':password,'envelope':malformed_envelope,'confirm':True})
    assert invalid.status_code==422
    malformed=json.loads(json.dumps(backup));malformed['notification_center']['dismissals'].append({'event_id':'f'*64,'dismissed_at':s.now()})
    malformed_envelope=s.encrypt(json.dumps(malformed,separators=(',',':')).encode(),password)
    invalid=c.post('/api/setup/backup/restore',json={'password':password,'envelope':malformed_envelope,'confirm':True})
    assert invalid.status_code==422
    with s.db() as db:
        db.execute("INSERT INTO action_receipts(id,idempotency_key,action,payload_hash,result_json,status,created,updated) VALUES (?,?,?,?,?,?,?,?)",(str(__import__('uuid').uuid4()),action_key,'task.create','0'*64,json.dumps({'record_id':task_id}),'completed',s.now(),s.now()))
    payload={'password':password,'envelope':exported.json()['envelope'],'confirm':True}
    conflict=c.post('/api/setup/backup/restore',json=payload)
    assert conflict.status_code==409
    with s.db() as db:
        assert db.execute('SELECT COUNT(*) FROM records').fetchone()[0]==0
        db.execute('DELETE FROM action_receipts WHERE idempotency_key=?',(action_key,))

    preview=c.post('/api/setup/backup/restore',json={**payload,'confirm':False})
    assert preview.status_code==200,preview.text
    assert preview.json()['new_action_receipts']==1 and preview.json()['new_reminder_deliveries']==2 and preview.json()['new_reminder_snoozes']==1
    assert preview.json()['new_notification_dismissals']==1 and preview.json()['notification_retention_will_change'] is True
    restored=c.post('/api/setup/backup/restore',json=payload)
    assert restored.status_code==200,restored.text
    assert restored.json()['restored_action_receipts']==1 and restored.json()['restored_reminder_deliveries']==2 and restored.json()['restored_reminder_snoozes']==1
    assert restored.json()['restored_notification_dismissals']==1 and restored.json()['notification_retention_restored'] is True
    with s.db() as db:
        assert db.execute('SELECT retention_days FROM notification_center_preferences WHERE id=1').fetchone()['retention_days']==30
        assert db.execute('SELECT event_id FROM notification_center_dismissals WHERE event_id=?',(reminder_claim['event_id'],)).fetchone()['event_id']==reminder_claim['event_id']
        for claim in (reminder_claim,calendar_claim):
            claim_row=db.execute('SELECT * FROM reminder_delivery_claims WHERE event_id=?',(claim['event_id'],)).fetchone()
            assert claim_row['delivered_at'] and claim_row['claimed_by']=='' and claim_row['lease_until']==''
        assert db.execute('SELECT id FROM records WHERE id=?',(calendar_event['id'],)).fetchone()['id']==calendar_event['id']
        assert db.execute('SELECT id FROM action_receipts WHERE idempotency_key=?',(action_key,)).fetchone()['id']==receipt_id
    restored_child=c.get('/api/setup/records',params={'module':'workspace','record_id':linked_task['id']}).json()['records'][0]
    assert restored_child['parent_id']==todo_list['id']
    replay=c.post('/api/actions/execute',json=action_request)
    assert replay.status_code==201 and replay.json()['replayed'] is True and replay.json()['record']['id']==task_id
    snooze_replay=c.post('/api/setup/automation/'+reminder['id']+'/snooze',json=snooze_request)
    assert snooze_replay.status_code==200 and snooze_replay.json()['replayed'] is True and snooze_replay.json()['due']==snoozed.json()['due']
    repeated=c.post('/api/setup/backup/restore',json=payload)
    assert repeated.status_code==200 and repeated.json()['restored_action_receipts']==0 and repeated.json()['restored_reminder_deliveries']==0 and repeated.json()['restored_reminder_snoozes']==0 and repeated.json()['restored_notification_dismissals']==0

def test_workspace_to_do_lists_and_subtasks_enforce_canonical_relationships(c):
    todo_list=create(c,'workspace','list',title='Acceptance list',content='List description')
    top_level=create(c,'workspace','task',title='Acceptance parent task',content='Parent task')
    child=create(c,'workspace','task',title='Acceptance subtask',content='Subtask',parent_id=top_level['id'])
    listed=create(c,'workspace','task',title='Acceptance list item',content='List item',parent_id=todo_list['id'])
    assert [row['id'] for row in c.get('/api/setup/records',params={'module':'workspace','parent_id':top_level['id']}).json()['records']]==[child['id']]
    assert [row['id'] for row in c.get('/api/setup/records',params={'module':'workspace','parent_id':todo_list['id']}).json()['records']]==[listed['id']]
    assert c.delete('/api/setup/records/'+top_level['id']).status_code==409
    update={k:v for k,v in top_level.items() if k in s.Record.model_fields};update.update(parent_id=child['id'])
    assert c.put('/api/setup/records/'+top_level['id'],json=update).status_code==422
    bad=create(c,'workspace','task',title='Candidate child',content='candidate')
    update={k:v for k,v in bad.items() if k in s.Record.model_fields};update.update(parent_id=child['id'])
    assert c.put('/api/setup/records/'+bad['id'],json=update).status_code==422
    assert c.get('/api/setup/records',params={'module':'memory','parent_id':top_level['id']}).status_code==422
    assert c.delete('/api/setup/records/'+child['id']).status_code==200
    assert c.delete('/api/setup/records/'+top_level['id']).status_code==200
    assert c.delete('/api/setup/records/'+todo_list['id']).status_code==409
    assert c.delete('/api/setup/records/'+listed['id']).status_code==200
    assert c.delete('/api/setup/records/'+todo_list['id']).status_code==200

def test_workspace_tasks_enforce_project_links_and_project_lifecycle(c):
    project=create(c,'workspace','project',title='Project association target',content='Synthetic project')
    task=create(c,'workspace','task',title='Project-associated task',content='Synthetic task',project_id=project['id'])
    assert task['project_id']==project['id']
    assert [r['id'] for r in c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']]==[task['id']]
    assert c.get('/api/setup/records',params={'module':'memory','project_id':project['id']}).status_code==422
    assert c.post('/api/setup/records',json={'module':'workspace','kind':'list','title':'Invalid project list','content':'x','project_id':project['id']}).status_code==422
    assert c.post('/api/setup/records',json={'module':'workspace','kind':'task','title':'Missing project task','content':'x','project_id':str(__import__('uuid').uuid4())}).status_code==422
    assert c.delete('/api/setup/records/'+project['id']).status_code==409
    archived={k:v for k,v in project.items() if k in s.Record.model_fields};archived['status']='archived'
    assert c.put('/api/setup/records/'+project['id'],json=archived).status_code==409
    changed_kind={k:v for k,v in project.items() if k in s.Record.model_fields};changed_kind['kind']='note'
    assert c.put('/api/setup/records/'+project['id'],json=changed_kind).status_code==409
    updated={k:v for k,v in task.items() if k in s.Record.model_fields};updated['project_id']=''
    assert c.put('/api/setup/records/'+task['id'],json=updated).status_code==200
    assert c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']==[]
    assert c.delete('/api/setup/records/'+project['id']).status_code==200

def test_workspace_milestones_require_a_live_project_and_round_trip_in_project_queries(c):
    invalid=c.post('/api/setup/records',json={'module':'workspace','kind':'milestone','title':'Unlinked milestone','content':'Synthetic milestone'})
    assert invalid.status_code==422
    project=create(c,'workspace','project',title='Milestone project',content='Synthetic project')
    due=(datetime.now(timezone.utc)+timedelta(days=3)).isoformat()
    milestone=create(c,'workspace','milestone',title='Release candidate',content='Synthetic milestone',project_id=project['id'],due=due)
    assert milestone['project_id']==project['id']
    assert [row['id'] for row in c.get('/api/setup/records',params={'module':'workspace','project_id':project['id']}).json()['records']]==[milestone['id']]
    assert c.delete('/api/setup/records/'+project['id']).status_code==409
    archived={key:value for key,value in project.items() if key in s.Record.model_fields};archived['status']='archived'
    assert c.put('/api/setup/records/'+project['id'],json=archived).status_code==409
    changed={key:value for key,value in milestone.items() if key in s.Record.model_fields};changed['status']='done'
    assert c.put('/api/setup/records/'+milestone['id'],json=changed).json()['status']=='done'
    assert c.delete('/api/setup/records/'+milestone['id']).status_code==200
    assert c.delete('/api/setup/records/'+project['id']).status_code==200

def test_setup_backup_preserves_and_validates_project_milestone_links(c,monkeypatch,tmp_path):
    project=create(c,'workspace','project',title='Backup milestone project',content='Synthetic project')
    milestone=create(c,'workspace','milestone',title='Backup milestone',content='Synthetic milestone',project_id=project['id'])
    password='synthetic project milestone backup'
    exported=c.post('/api/setup/backup/export',json={'password':password});assert exported.status_code==200
    backup=s.decrypt(exported.json()['envelope'],password)
    assert next(row for row in backup['records'] if row['id']==milestone['id'])['project_id']==project['id']
    monkeypatch.setattr(s,'ROOT',tmp_path/'milestone-link-target')
    restored=c.post('/api/setup/backup/restore',json={'password':password,'envelope':exported.json()['envelope'],'confirm':True})
    assert restored.status_code==200,restored.text
    loaded=c.get('/api/setup/records',params={'module':'workspace','record_id':milestone['id']}).json()['records'][0]
    assert loaded['kind']=='milestone' and loaded['project_id']==project['id']
    malformed=s.decrypt(exported.json()['envelope'],password)
    next(row for row in malformed['records'] if row['id']==milestone['id'])['project_id']=str(__import__('uuid').uuid4())
    bad_envelope=s.encrypt(json.dumps(malformed,separators=(',',':')).encode(),password)
    monkeypatch.setattr(s,'ROOT',tmp_path/'milestone-link-invalid')
    invalid=c.post('/api/setup/backup/restore',json={'password':password,'envelope':bad_envelope,'confirm':True})
    assert invalid.status_code==422
    with s.db() as db:assert db.execute('SELECT COUNT(*) FROM records').fetchone()[0]==0

def test_setup_backup_preserves_and_validates_project_task_links(c,monkeypatch,tmp_path):
    project=create(c,'workspace','project',title='Backup project link',content='Synthetic project')
    task=create(c,'workspace','task',title='Backup linked task',content='Synthetic task',project_id=project['id'])
    password='synthetic project relationship backup'
    exported=c.post('/api/setup/backup/export',json={'password':password});assert exported.status_code==200
    backup=s.decrypt(exported.json()['envelope'],password)
    assert next(r for r in backup['records'] if r['id']==task['id'])['project_id']==project['id']
    monkeypatch.setattr(s,'ROOT',tmp_path/'project-link-target')
    payload={'password':password,'envelope':exported.json()['envelope'],'confirm':True}
    restored=c.post('/api/setup/backup/restore',json=payload);assert restored.status_code==200,restored.text
    loaded=c.get('/api/setup/records',params={'module':'workspace','record_id':task['id']}).json()['records'][0]
    assert loaded['project_id']==project['id']
    repeated=c.post('/api/setup/backup/restore',json=payload);assert repeated.status_code==200 and repeated.json()['restored']==0
    malformed=s.decrypt(exported.json()['envelope'],password)
    next(r for r in malformed['records'] if r['id']==task['id'])['project_id']=str(__import__('uuid').uuid4())
    bad_envelope=s.encrypt(json.dumps(malformed,separators=(',',':')).encode(),password)
    monkeypatch.setattr(s,'ROOT',tmp_path/'project-link-invalid')
    invalid=c.post('/api/setup/backup/restore',json={'password':password,'envelope':bad_envelope,'confirm':True})
    assert invalid.status_code==422
    with s.db() as db:assert db.execute('SELECT COUNT(*) FROM records').fetchone()[0]==0

@pytest.mark.parametrize('module,kind',[(m,k[0]) for m,k in s.KINDS.items()])
def test_records_all_modules(c,module,kind):
    extra={'content':'https://example.com'} if module=='browser' else {'due':'2025-01-01T10:00:00Z'} if module=='automation' else {}
    owner_project=None
    if module=='workspace' and kind=='milestone':
        owner_project=create(c,'workspace','project',title='Parameterized milestone project',content='Synthetic project')
        extra['project_id']=owner_project['id']
    r=create(c,module,kind,**extra)
    assert c.get('/api/setup/records',params={'module':module}).json()['records'][0]['id']==r['id']
    upd={k:v for k,v in r.items() if k in s.Record.model_fields};upd['title']='Updated'
    assert c.put('/api/setup/records/'+r['id'],json=upd).json()['title']=='Updated'
    assert c.delete('/api/setup/records/'+r['id']).json()=={'deleted':True}
    if owner_project:assert c.delete('/api/setup/records/'+owner_project['id']).status_code==200
    assert c.get('/api/setup/records',params={'module':module}).json()['records']==[]

def test_search_graph_isolation(c):
    a=create(c);b=create(c,'knowledge','note',title='Marathi grammar',content='Marathi notes',tags='language')
    create(c,'workspace','project',title='Marathi project')
    r=c.get('/api/setup/records',params={'module':'memory','query':'Marathi'}).json()['records'];assert [x['id'] for x in r]==[a['id']]
    g=c.get('/api/setup/memory/graph').json();assert len(g['nodes'])==2 and len(g['edges'])==1 and {g['edges'][0]['source'],g['edges'][0]['target']}=={a['id'],b['id']}
    assert c.get('/api/setup/records',params={'module':'memory','query':'unknown'}).json()['records']==[]

def test_conversation_validation(c):
    r=create(c,kind='conversation',content=json.dumps([{'role':'user','content':'Hello'},{'role':'assistant','content':'Hi'}]));assert r['kind']=='conversation'
    assert c.post('/api/setup/records',json={'module':'memory','kind':'conversation','title':'x','content':'[{"role":"system","content":"bad"}]'}).status_code==422

def test_invalid_record_and_cross_module(c):
    r=create(c);data={k:v for k,v in r.items() if k in s.Record.model_fields};data.update(module='knowledge',kind='note')
    assert c.put('/api/setup/records/'+r['id'],json=data).status_code==422
    assert c.post('/api/setup/records',json={'module':'computer','kind':'execute','title':'x','content':'x'}).status_code==422
    assert c.post('/api/setup/records',json={'module':'browser','kind':'bookmark','title':'x','content':'javascript:alert(1)'}).status_code==422
    assert c.post('/api/setup/records',json={'module':'browser','kind':'bookmark','title':'x','content':'https://user:pass@example.com'}).status_code==422

def test_chat_context_opt_in(c,monkeypatch):
    a=create(c);create(c,kind='fact',title='Private review',status='review',content='Marathi REVIEW_SECRET');create(c,kind='conversation',content='[{"role":"user","content":"Marathi CHAT_SECRET"}]');create(c,'workspace','project',content='Marathi WORKSPACE_SECRET')
    seen=[]
    async def fake(*args,**kw):seen.append(kw['json']['messages'][0]['content']);return {'message':{'content':'done'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    data={'messages':[{'role':'user','content':'Marathi'}]}
    assert c.post('/api/chat',json=data).status_code==200 and 'prefer Marathi' not in seen[-1]
    assert c.post('/api/chat',json={**data,'use_local_context':True}).status_code==403
    prefs(c,context_enabled=True,owner_name='Test Owner')
    r=c.post('/api/chat',json={**data,'use_local_context':True});assert r.status_code==200 and r.json()['context_sources']==[a['id']]
    assert r.json()['context_citations']==[{'id':a['id'],'title':a['title'],'kind':'fact'}]
    assert r.json()['context_profile_included'] is True
    assert 'I prefer Marathi' in seen[-1] and 'Test Owner' in seen[-1] and all(x not in seen[-1] for x in ('REVIEW_SECRET','CHAT_SECRET','WORKSPACE_SECRET'))
    assert c.post('/api/chat',json=data).status_code==200 and 'Test Owner' not in seen[-1]
    monkeypatch.setattr(main,'OLLAMA_URL','http://192.0.2.1:11434')
    assert c.post('/api/chat',json={**data,'use_local_context':True}).status_code==403

def test_memory_expiration_is_local_and_excludes_expired_records_from_context(c,monkeypatch):
    now=datetime.now(timezone.utc)
    active=create(c,title='Expiring memory remains active',content='Synthetic current memory phrase',expires_at=(now+timedelta(days=1)).isoformat())
    expired=create(c,title='Expired memory stays reviewable',content='Synthetic expired memory phrase',expires_at=(now-timedelta(days=1)).isoformat())
    listed=c.get('/api/setup/records',params={'module':'memory'}).json()['records']
    listed_by_id={row['id']:row for row in listed}
    assert listed_by_id[active['id']]['expires_at']==active['expires_at']
    assert listed_by_id[expired['id']]['expires_at']==expired['expires_at']
    with s.db() as db:
        eligible=s.search_records(db,['memory'],'Synthetic',10,True)
    assert [row['id'] for row in eligible]==[active['id']]
    prefs(c,context_enabled=True)
    seen=[]
    async def fake(*args,**kw):seen.append(kw['json']['messages'][0]['content']);return {'message':{'content':'done'}}
    monkeypatch.setattr(main,'ollama_request',fake)
    result=c.post('/api/chat',json={'messages':[{'role':'user','content':'Synthetic memory phrase'}],'use_local_context':True})
    assert result.status_code==200 and result.json()['context_sources']==[active['id']]
    assert 'Synthetic expired memory phrase' not in seen[-1]
    backup=c.post('/api/setup/backup/export',json={'password':'memory-expiry-backup-pass'}).json()
    restored={row['id']:row for row in s.decrypt(backup['envelope'],'memory-expiry-backup-pass')['records']}
    assert restored[active['id']]['expires_at']==active['expires_at']
    assert restored[expired['id']]['expires_at']==expired['expires_at']

def test_memory_expiration_is_rejected_for_other_records_and_naive_times(c):
    expiry='2030-01-02T03:04:00+05:30'
    assert c.post('/api/setup/records',json={'module':'memory','kind':'fact','title':'Bad time','content':'Synthetic','expires_at':'2030-01-02T03:04:00'}).status_code==422
    assert c.post('/api/setup/records',json={'module':'knowledge','kind':'note','title':'Wrong module','content':'Synthetic','expires_at':expiry}).status_code==422
    assert c.post('/api/setup/records',json={'module':'memory','kind':'conversation','title':'Chat is not a memory','content':'[]','expires_at':expiry}).status_code==422

def test_cloud_context_rejected(c,monkeypatch):
    prefs(c,context_enabled=True)
    monkeypatch.setattr(ai_setup,'selection',lambda:ai_setup.Selection(provider='openai',model='test',cloud_allowed=True))
    async def fail(*a,**k):pytest.fail('cloud call was made')
    monkeypatch.setattr(ai_setup,'cloud_chat',fail)
    assert c.post('/api/chat',json={'messages':[{'role':'user','content':'hi'}],'use_local_context':True}).status_code==403

def test_preferences_persist(c):
    p=prefs(c,theme='light',avatar='minimal',owner_name='Test Owner',personality='concise');assert c.get('/api/setup/preferences').json()==p
    assert c.put('/api/setup/preferences',json={**p,'theme':'invalid'}).status_code==422

def test_due_and_repeat(c):
    scheduled_due=datetime.now(timezone.utc)-timedelta(days=10,hours=5)
    r=create(c,'automation','reminder',due=scheduled_due.isoformat(),repeat_days=2)
    assert c.get('/api/setup/automation/due').json()['records'][0]['id']==r['id']
    complete={'expected_due':r['due']}
    response=c.post('/api/setup/automation/'+r['id']+'/complete',json=complete);assert response.status_code==200
    new=response.json();next_due=datetime.fromisoformat(new['due'])
    assert next_due>datetime.now(timezone.utc) and (next_due-scheduled_due)%timedelta(days=2)==timedelta(0)
    assert c.post('/api/setup/automation/'+r['id']+'/complete',json=complete).status_code==409
    assert not c.get('/api/setup/automation/due').json()['records']

def test_calendar_events_can_repeat_but_meetings_cannot(c):
    event=create(c,'communication','calendar_event',title='Weekly planning',content='Synthetic recurring event',due='2030-01-01T15:30:00Z',repeat_days=7)
    assert event['repeat_days']==7
    meeting=c.post('/api/setup/records',json={'module':'communication','kind':'meeting','title':'One-time meeting','content':'Notes','due':'2030-01-01T15:30:00Z','repeat_days':1})
    assert meeting.status_code==422
    reminder=create(c,'automation','reminder',due='2030-01-01T15:30:00Z',repeat_days=2)
    assert reminder['repeat_days']==2
    future=create(c,'automation','reminder',due=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),repeat_days=2)
    assert c.post('/api/setup/automation/'+future['id']+'/complete',json={'expected_due':future['due']}).status_code==409
    assert c.post('/api/setup/automation/'+future['id']+'/complete',json={'expected_due':'2026-12-20T09:00:00'}).status_code==422
    # Completion timing does not shift the recurring reminder off its cadence.
    scheduled_due=datetime.now(timezone.utc)-timedelta(days=1,hours=2)
    r=create(c,'automation','reminder',due=scheduled_due.isoformat(),repeat_days=2)
    new=c.post('/api/setup/automation/'+r['id']+'/complete',json={'expected_due':r['due']}).json();next_due=datetime.fromisoformat(new['due'])
    assert next_due==scheduled_due+timedelta(days=2)
    r=create(c,'automation','reminder',due='2020-01-01T00:00:00Z')
    assert c.post('/api/setup/automation/'+r['id']+'/complete',json={'expected_due':r['due']}).json()['status']=='done'
    assert c.post('/api/setup/automation/'+r['id']+'/complete',json={'expected_due':r['due']}).status_code==409
    assert c.post('/api/setup/records',json={'module':'automation','kind':'timer','title':'Invalid repeating timer','content':'Timer','due':'2030-01-01T00:00:00Z','repeat_days':1}).status_code==422

def test_calculator(c):
    for op,n in [('add',10),('subtract',6),('multiply',16),('divide',4)]:assert c.post('/api/setup/tools/calculate',json={'operation':op,'a':8,'b':2}).json()['value']==n
    assert c.post('/api/setup/tools/calculate',json={'operation':'divide','a':8,'b':0}).status_code==422
    assert c.post('/api/setup/tools/calculate',json={'operation':'divide','a':1e100,'b':1e-300}).status_code==422

def test_backup_real_roundtrip(c,monkeypatch,tmp_path):
    a=create(c,content='Highly distinctive private plaintext');prefs(c,context_enabled=True,owner_name='Owner')
    password='long-example-password';x=c.post('/api/setup/backup/export',json={'password':password}).json();assert x['records']==1 and 'Highly distinctive' not in x['envelope']
    assert s.decrypt(x['envelope'],password)['records'][0]['id']==a['id']
    monkeypatch.setattr(s,'ROOT',tmp_path/'restore')
    data={'password':password,'envelope':x['envelope'],'confirm':False};assert c.post('/api/setup/backup/restore',json=data).json()['new_records']==1
    assert c.get('/api/setup/records',params={'module':'memory'}).json()['records']==[]
    assert c.post('/api/setup/backup/restore',json={**data,'password':'incorrect-long-password'}).status_code==422
    assert c.post('/api/setup/backup/restore',json={**data,'confirm':True}).json()['restored']==1
    p=c.get('/api/setup/preferences').json();assert p['owner_name']=='Owner' and not p['context_enabled']
    assert c.post('/api/setup/backup/restore',json={**data,'confirm':True}).json()['restored']==0
    r=c.get('/api/setup/records',params={'module':'memory'}).json()['records'][0];assert r['id']==a['id'] and r['content']==a['content']
    change={k:v for k,v in r.items() if k in s.Record.model_fields};change['content']='changed';assert c.put('/api/setup/records/'+a['id'],json=change).status_code==200
    assert c.post('/api/setup/backup/restore',json={**data,'confirm':True}).status_code==409
    assert c.get('/api/setup/records',params={'module':'memory'}).json()['records'][0]['content']=='changed'

def test_countdown_timer_survives_encrypted_backup_restore(c,monkeypatch,tmp_path):
    timer=create(c,'automation','timer',title='Backup countdown timer',content='Synthetic timer state',due='2030-01-01T00:00:00Z')
    password='timer-backup-roundtrip-password'
    envelope=c.post('/api/setup/backup/export',json={'password':password}).json()['envelope']
    monkeypatch.setattr(s,'ROOT',tmp_path/'timer-restore')
    request={'password':password,'envelope':envelope,'confirm':False}
    assert c.post('/api/setup/backup/restore',json=request).json()['new_records']==1
    restored=c.post('/api/setup/backup/restore',json={**request,'confirm':True});assert restored.json()['restored']==1
    record=c.get('/api/setup/records',params={'module':'automation','query':'Backup countdown timer'}).json()['records'][0]
    assert (record['id'],record['kind'],record['due'])==(timer['id'],'timer','2030-01-01T00:00:00+00:00')

def test_alarm_survives_encrypted_backup_restore(c,monkeypatch,tmp_path):
    alarm=create(c,'automation','alarm',title='Backup wake-up alarm',content='Local alarm',due='2030-01-02T06:30:00+05:30')
    password='alarm-backup-roundtrip-password'
    envelope=c.post('/api/setup/backup/export',json={'password':password}).json()['envelope']
    monkeypatch.setattr(s,'ROOT',tmp_path/'alarm-restore')
    request={'password':password,'envelope':envelope,'confirm':False}
    preview=c.post('/api/setup/backup/restore',json=request)
    assert preview.status_code==200 and preview.json()['new_records']==1
    restored=c.post('/api/setup/backup/restore',json={**request,'confirm':True})
    assert restored.status_code==200 and restored.json()['restored']==1
    record=c.get('/api/setup/records',params={'module':'automation','kind':'alarm','query':'Backup wake-up alarm'}).json()['records'][0]
    assert (record['id'],record['kind'],record['due'])==(alarm['id'],'alarm','2030-01-02T01:00:00+00:00')

def test_request_guard_and_audit(c):
    assert c.get('/api/setup/status',headers={'Origin':'https://evil.example'}).status_code==403
    assert c.get('/api/setup/status',headers={'Host':'evil.example'}).status_code==403
    assert c.post('/api/setup/records',headers={'Origin':'https://evil.example'},json={}).status_code==403
    r=create(c,content='Private data');a=c.get('/api/setup/status').json();assert a['integrity']=='ok' and a['counts']['memory']==1 and a['storage']['database_bytes']>0
    assert a['audit'][0]['record_id']==r['id'] and 'Private data' not in json.dumps(a['audit'])
    assert c.post('/api/setup/backup/export',json={'password':'short'}).json()=={'detail':'Invalid setup request. Check the selected values.'}

def test_sidebar_kind_filter_before_limit(c):
    p=create(c,'workspace','project',title='Project Alpha')
    t=create(c,'workspace','task',title='Task Alpha')
    r=c.get('/api/setup/records',params={'module':'workspace','kind':'project','limit':1}).json()['records']
    assert [x['id'] for x in r]==[p['id']]
    assert [x['id'] for x in c.get('/api/setup/records',params={'module':'workspace','kind':'task'}).json()['records']]==[t['id']]
    assert c.get('/api/setup/records',params={'module':'memory','kind':'task'}).status_code==422

def test_sidebar_search_cross_module_no_body(c):
    a=create(c,'memory','fact',title='Alpha',content='private body text')
    b=create(c,'workspace','project',title='Alpha project')
    create(c,'knowledge','note',title='Unrelated',content='no match')
    r=c.get('/api/setup/navigation/search',params={'query':'Alpha'});assert r.status_code==200
    records=r.json()['records'];assert {x['id'] for x in records}=={a['id'],b['id']}
    assert all('content' not in x for x in records)
    assert c.get('/api/setup/navigation/search',params={'query':' '}).status_code==422
    assert c.get('/api/setup/navigation/search',params={'query':'x','limit':101}).status_code==422

def test_sidebar_saved_chats_and_documents(c):
    a=create(c,kind='conversation',content=json.dumps([{'role':'user','content':'hello'}]))
    create(c,kind='fact');doc=create(c,'knowledge','document',title='test.txt');create(c,'knowledge','note')
    assert [x['id'] for x in c.get('/api/setup/records',params={'module':'memory','kind':'conversation'}).json()['records']]==[a['id']]
    assert [x['id'] for x in c.get('/api/setup/records',params={'module':'knowledge','kind':'document'}).json()['records']]==[doc['id']]

def test_sidebar_exact_search_target(c):
    a=create(c,'workspace','project',title='Same title');b=create(c,'workspace','project',title='Same title')
    r=c.get('/api/setup/records',params={'module':'workspace','kind':'project','record_id':b['id']})
    assert r.status_code==200 and [x['id'] for x in r.json()['records']]==[b['id']]
    assert c.get('/api/setup/records',params={'module':'memory','record_id':b['id']}).status_code==404
    assert c.get('/api/setup/records',params={'module':'workspace','kind':'task','record_id':b['id']}).status_code==404
