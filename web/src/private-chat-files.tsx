import {useEffect,useRef,useState} from 'react';
import type {ChangeEvent} from 'react';
import type {ChatDocument} from './chat-workspace';
import {isActivePrivateChat,isActivePrivateFileRequest,privateOcrSupported,privatePdfPageValid,privatePreviewKind,privateTranscriptionSupported} from './private-file-preview';
import {subscribePrivateFolderStateChange} from './private-folder-events';
import {useDialogFocusTrap} from './dialog-focus';

type PrivateFile={id:string;filename:string;media_type:string;size:number;created:string;encrypted_at_rest:true;metadata_encrypted:true;searchable:false};
type PrivateFilesResult={files:PrivateFile[];total_files:number;private:true};

async function request<T>(path:string,init?:RequestInit):Promise<T>{
 const response=await fetch('/api/setup/chat-private'+path,{...init,cache:'no-store'});
 const result=await response.json().catch(()=>({}));
 if(!response.ok)throw Object.assign(new Error(typeof result.detail==='string'?result.detail:'Private attachment request failed.'),{status:response.status});
 return result as T;
}

/** Per-chat files whose bytes and descriptive metadata use the private-folder key. */
export function PrivateChatFiles({active,disabled,onProtectedChange}:{active:ChatDocument|null;disabled:boolean;onProtectedChange:(value:boolean)=>void}){
 const [files,setFiles]=useState<PrivateFile[]>([]);const [pdfPages,setPdfPages]=useState<Record<string,number>>({});const [available,setAvailable]=useState(false);const [loading,setLoading]=useState(false);const [working,setWorking]=useState(false);const [processing,setProcessing]=useState<{fileId:string;kind:'ocr'|'transcription'}|null>(null);const [extractedText,setExtractedText]=useState<{chatId:string;fileId:string;kind:'ocr'|'transcription';text:string}|null>(null);const [error,setError]=useState('');const [notice,setNotice]=useState('');const [preview,setPreview]=useState<{file:PrivateFile;url:string;renderedPdf:boolean}|null>(null);
 const previewDialog=useDialogFocusTrap<HTMLDivElement>(Boolean(preview),()=>setPreview(null));
 const privateScope=useRef(false),activeChatId=useRef(active?.id),fileRequest=useRef<AbortController|null>(null),processingRequest=useRef<AbortController|null>(null);activeChatId.current=active?.id;
 function cancelFileRequest(){fileRequest.current?.abort();fileRequest.current=null;}
 function cancelPrivateProcessing(){processingRequest.current?.abort();processingRequest.current=null;setProcessing(null);setExtractedText(null);}
 useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview.url);},[preview]);
 async function refresh(chatId:string){
  const value=await request<PrivateFilesResult>('/chats/'+encodeURIComponent(chatId)+'/files');
  if(!isActivePrivateChat(chatId,activeChatId.current))return;
  setFiles(value.files);setAvailable(true);
 }
 useEffect(()=>{
  let alive=true;cancelFileRequest();cancelPrivateProcessing();privateScope.current=false;setFiles([]);setPdfPages({});setAvailable(false);setError('');setNotice('');setPreview(null);
  onProtectedChange(false);
  if(!active||!active.meta.folder)return;
  setLoading(true);
  void request<PrivateFilesResult>('/chats/'+encodeURIComponent(active.id)+'/files').then(value=>{if(alive){privateScope.current=true;setFiles(value.files);setAvailable(true);onProtectedChange(true);}}).catch(e=>{
   if(!alive)return;
   if((e as {status?:number}).status===409&&e instanceof Error&&e.message.includes('require a protected-folder chat')){privateScope.current=false;setAvailable(false);onProtectedChange(false);return;}
   // Only the explicit unprotected-folder response enables ordinary linked
   // Knowledge files. Locked or unavailable protected-folder checks fail closed.
   privateScope.current=true;onProtectedChange(true);
   setError(e instanceof Error?e.message:'Could not load private attachments.');
  }).finally(()=>{if(alive)setLoading(false);});
  return()=>{alive=false;cancelFileRequest();cancelPrivateProcessing();};
 },[active?.id,active?.revision]);
 useEffect(()=>{
  const chatId=active?.id;
  const folderId=active?.meta.folder;
  if(!chatId||!folderId)return;
  let alive=true;
  let checking=false;
  const revalidate=async()=>{
   if(checking||!alive||!privateScope.current)return;
   checking=true;
   try{
    const response=await fetch('/api/chat-workspace/folders/'+encodeURIComponent(folderId)+'/key-protection',{cache:'no-store'});
    if(!response.ok)throw Error();
    const state=await response.json() as {protected?:boolean;unlocked?:boolean};
    if(alive&&(!state.protected||!state.unlocked)){
     cancelFileRequest();cancelPrivateProcessing();
     setPreview(current=>{if(current)URL.revokeObjectURL(current.url);return null;});
     privateScope.current=true;setFiles([]);setAvailable(false);setError('This private folder is locked or unavailable. Its attachment view was cleared.');
     onProtectedChange(true);
    }else if(alive&&state.protected&&state.unlocked){
     const files=await request<PrivateFilesResult>('/chats/'+encodeURIComponent(chatId)+'/files');
     if(alive){setFiles(files.files);setAvailable(true);setError('');onProtectedChange(true);}
    }
   }catch{
    if(alive){cancelFileRequest();cancelPrivateProcessing();setPreview(current=>{if(current)URL.revokeObjectURL(current.url);return null;});setFiles([]);setAvailable(false);setError('Private-folder access could not be verified. Its attachment view was cleared.');onProtectedChange(true);}
   }finally{checking=false;}
  };
  const unsubscribe=subscribePrivateFolderStateChange(()=>void revalidate());
  const onVisible=()=>{if(document.visibilityState==='visible')void revalidate();};
  window.addEventListener('focus',onVisible);document.addEventListener('visibilitychange',onVisible);
  const timer=window.setInterval(()=>void revalidate(),2000);
  return()=>{alive=false;unsubscribe();window.removeEventListener('focus',onVisible);document.removeEventListener('visibilitychange',onVisible);window.clearInterval(timer);};
 },[active?.id,active?.meta.folder,onProtectedChange]);
 async function upload(event:ChangeEvent<HTMLInputElement>){
  const file=event.target.files?.[0];event.target.value='';if(!file||!active||working)return;const chatId=active.id;
  if(file.size>25_000_000){setError('Private attachment exceeds the 25 MB limit.');return;}
  const form=new FormData();form.set('file',file);setWorking(true);setError('');setNotice('');
  try{await request('/chats/'+encodeURIComponent(chatId)+'/files',{method:'POST',body:form});await refresh(chatId);if(isActivePrivateChat(chatId,activeChatId.current))setNotice('Encrypted private attachment added to this chat.');}
  catch(e){if(isActivePrivateChat(chatId,activeChatId.current))setError(e instanceof Error?e.message:'Could not encrypt this attachment.');}
  finally{setWorking(false);}
 }
 async function remove(file:PrivateFile){
  if(!active||working||!window.confirm('Permanently remove this private attachment?'))return;
  const chatId=active.id;
  setWorking(true);setError('');setNotice('');
  try{await request('/files/'+encodeURIComponent(file.id),{method:'DELETE'});await refresh(chatId);if(isActivePrivateChat(chatId,activeChatId.current))setNotice('Private attachment removed.');}
  catch(e){if(isActivePrivateChat(chatId,activeChatId.current))setError(e instanceof Error?e.message:'Could not remove this attachment.');}
  finally{setWorking(false);}
 }
 async function download(file:PrivateFile){
  setError('');
  const chatId=active?.id;if(!chatId)return;cancelFileRequest();const controller=new AbortController();fileRequest.current=controller;
  try{
   const response=await fetch('/api/setup/chat-private/files/'+encodeURIComponent(file.id)+'/download',{cache:'no-store',signal:controller.signal});
   if(!response.ok){const result=await response.json().catch(()=>({}));throw Error(typeof result.detail==='string'?result.detail:'Could not download the protected attachment.');}
   const blob=await response.blob();if(!isActivePrivateFileRequest(chatId,activeChatId.current,controller.signal))return;const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=file.filename;link.style.display='none';document.body.append(link);link.click();link.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Could not download the protected attachment.');}
  finally{if(fileRequest.current===controller)fileRequest.current=null;}
 }
 async function openPreview(file:PrivateFile,page=1){
  const chatId=active?.id;if(!chatId)return;
  setError('');cancelFileRequest();const controller=new AbortController();fileRequest.current=controller;
  try{
   const renderedPdf=file.media_type==='application/pdf';
   const path=renderedPdf?'/api/setup/chat-private/files/'+encodeURIComponent(file.id)+'/preview?page='+page:'/api/setup/chat-private/files/'+encodeURIComponent(file.id)+'/content';
   const response=await fetch(path,{cache:'no-store',signal:controller.signal});
   if(!response.ok){const result=await response.json().catch(()=>({}));throw Error(typeof result.detail==='string'?result.detail:'Could not preview the protected attachment.');}
   const blob=await response.blob();if(!isActivePrivateFileRequest(chatId,activeChatId.current,controller.signal))return;const url=URL.createObjectURL(blob);setPreview(current=>{if(current)URL.revokeObjectURL(current.url);return{file,url,renderedPdf};});
  }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Could not preview the protected attachment.');}
  finally{if(fileRequest.current===controller)fileRequest.current=null;}
 }
 async function transcribe(file:PrivateFile){
  const chatId=active?.id,folderId=active?.meta.folder;
  if(!chatId||!folderId||disabled||working||processing||processingRequest.current||!privateTranscriptionSupported(file.media_type))return;
  cancelFileRequest();const controller=new AbortController();processingRequest.current=controller;setProcessing({fileId:file.id,kind:'transcription'});setExtractedText(null);setError('');setNotice('');
  try{
   const check=await fetch('/api/chat-workspace/folders/'+encodeURIComponent(folderId)+'/key-protection',{cache:'no-store',signal:controller.signal});
   const state=await check.json().catch(()=>({}));if(!check.ok||!state.protected||!state.unlocked)throw Error('Unlock the protected folder before transcribing its media.');
   const response=await fetch('/api/setup/chat-private/files/'+encodeURIComponent(file.id)+'/content',{cache:'no-store',signal:controller.signal});
   if(!response.ok){const result=await response.json().catch(()=>({}));throw Error(typeof result.detail==='string'?result.detail:'Could not read the protected audio.');}
   const blob=await response.blob();if(!isActivePrivateFileRequest(chatId,activeChatId.current,controller.signal))return;
   const form=new FormData();form.set('audio',blob,file.filename);form.set('local_only','true');
   const result=await fetch('/api/voice/transcribe',{method:'POST',body:form,cache:'no-store',signal:controller.signal});
   const data=await result.json().catch(()=>({}));if(!result.ok)throw Error(typeof data.detail==='string'?data.detail:'Local transcription failed.');
   const verified=await fetch('/api/chat-workspace/folders/'+encodeURIComponent(folderId)+'/key-protection',{cache:'no-store',signal:controller.signal});
   const current=await verified.json().catch(()=>({}));if(!verified.ok||!current.protected||!current.unlocked)throw Error('The protected folder locked before transcription finished.');
   if(!isActivePrivateFileRequest(chatId,activeChatId.current,controller.signal))return;
   const text=typeof data.text==='string'?data.text:'';setExtractedText({chatId,fileId:file.id,kind:'transcription',text});setNotice(text?'Local transcript ready. It is held in this view only and was not saved to Knowledge.':'No speech was recognized. The protected attachment remains unchanged.');
  }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Local transcription failed.');}
  finally{if(processingRequest.current===controller){processingRequest.current=null;setProcessing(null);}}
 }
 async function extractText(file:PrivateFile,page=1){
  const chatId=active?.id,folderId=active?.meta.folder;
  if(!chatId||!folderId||disabled||working||processing||processingRequest.current||!privateOcrSupported(file.media_type))return;
  if(file.media_type==='application/pdf'&&!privatePdfPageValid(page)){setError('Choose a PDF page from 1 to 1000.');return;}
  cancelFileRequest();const controller=new AbortController();processingRequest.current=controller;setProcessing({fileId:file.id,kind:'ocr'});setExtractedText(null);setError('');setNotice('');
  try{
   const check=await fetch('/api/chat-workspace/folders/'+encodeURIComponent(folderId)+'/key-protection',{cache:'no-store',signal:controller.signal});
   const state=await check.json().catch(()=>({}));if(!check.ok||!state.protected||!state.unlocked)throw Error('Unlock the protected folder before extracting text.');
   const response=await fetch('/api/setup/chat-private/files/'+encodeURIComponent(file.id)+'/content',{cache:'no-store',signal:controller.signal});
   if(!response.ok){const result=await response.json().catch(()=>({}));throw Error(typeof result.detail==='string'?result.detail:'Could not read the protected attachment.');}
   const blob=await response.blob();if(!isActivePrivateFileRequest(chatId,activeChatId.current,controller.signal))return;
   const form=new FormData();form.set('file',blob,file.filename);form.set('options',JSON.stringify({mode:'ocr',local_only_request:true,page:file.media_type==='application/pdf'?page:1}));
   const result=await fetch('/api/vision/analyze',{method:'POST',body:form,cache:'no-store',signal:controller.signal});
   const data=await result.json().catch(()=>({}));if(!result.ok)throw Error(typeof data.detail==='string'?data.detail:'Local OCR failed.');
   const verified=await fetch('/api/chat-workspace/folders/'+encodeURIComponent(folderId)+'/key-protection',{cache:'no-store',signal:controller.signal});
   const current=await verified.json().catch(()=>({}));if(!verified.ok||!current.protected||!current.unlocked)throw Error('The protected folder locked before text extraction finished.');
   if(!isActivePrivateFileRequest(chatId,activeChatId.current,controller.signal))return;
   const text=typeof data.reply==='string'?data.reply:'';setExtractedText({chatId,fileId:file.id,kind:'ocr',text});setNotice(text?'Text extracted locally ('+(typeof data.scope==='string'?data.scope:'selected content')+'). It is held in this view only and was not saved to Knowledge.':'No readable text was detected. The protected attachment remains unchanged.');
  }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Local OCR failed.');}
  finally{if(processingRequest.current===controller){processingRequest.current=null;setProcessing(null);}}
 }
 if(!active||(!available&&!loading&&!error))return null;
 return <section className="private-chat-files" aria-label="Protected chat attachments"><h3>Private chat attachments</h3><p>Files and descriptive metadata are encrypted with this folder key. Content is not added to Knowledge or full-text search.</p>{loading&&<p role="status">Checking protected attachments…</p>}{available&&<><label className="chat-editor">Add an encrypted file<input type="file" disabled={disabled||working||!!processing} onChange={event=>void upload(event)}/></label>{files.map(file=>{const page=pdfPages[file.id]??1;return <article className="platform-record" key={file.id}><strong>{file.filename}</strong><small>{file.media_type} · {file.size.toLocaleString()} bytes · Encrypted</small><div>{privatePreviewKind(file.media_type)&&<button type="button" disabled={disabled||working||!!processing} onClick={()=>void openPreview(file,page)}>Preview</button>}{privateTranscriptionSupported(file.media_type)&&<button type="button" disabled={disabled||working||!!processing} onClick={()=>void transcribe(file)}>{processing?.fileId===file.id&&processing.kind==='transcription'?'Transcribing locally…':'Transcribe locally'}</button>}{file.media_type==='application/pdf'&&<label>PDF page <input aria-label={'PDF page for '+file.filename} type="number" min="1" max="1000" step="1" disabled={disabled||working||!!processing} value={page} onChange={event=>{const value=Number(event.currentTarget.value);setPdfPages(current=>({...current,[file.id]:privatePdfPageValid(value)?value:1}));}}/></label>}{privateOcrSupported(file.media_type)&&<button type="button" disabled={disabled||working||!!processing} onClick={()=>void extractText(file,page)}>{processing?.fileId===file.id&&processing.kind==='ocr'?'Extracting text locally…':file.media_type==='application/pdf'?`Extract page ${page} text locally`:'Extract text locally'}</button>}<button type="button" disabled={disabled||working||!!processing} onClick={()=>void download(file)}>Download</button><button type="button" disabled={disabled||working||!!processing} onClick={()=>void remove(file)}>Remove</button></div>{extractedText?.chatId===active?.id&&extractedText.fileId===file.id&&extractedText.text&&<p className="voice-muted" aria-label={extractedText.kind==='ocr'?'Extracted text':'Local transcript'}>{extractedText.text}</p>}</article>;})}{!files.length&&!loading&&<p>No private attachments in this chat.</p>}<p className="voice-muted">Local OCR and transcription require their installed local engines. Protected media is never sent to a cloud provider; extracted text stays in this view and is not saved to Knowledge.</p></>}{notice&&<p role="status">{notice}</p>}{error&&<p className="error" role="alert">{error}</p>}{preview&&<div ref={previewDialog} tabIndex={-1} role="dialog" aria-modal="true" aria-label={'Preview '+preview.file.filename} className="managed-file-preview"><div><strong>{preview.file.filename}</strong><button type="button" onClick={()=>setPreview(null)}>Close preview</button></div>{(preview.renderedPdf||privatePreviewKind(preview.file.media_type)==='image')?<img src={preview.url} alt={preview.file.filename}/>:privatePreviewKind(preview.file.media_type)==='audio'?<audio controls src={preview.url}/>:privatePreviewKind(preview.file.media_type)==='video'?<video controls src={preview.url}/>:<iframe title={'Preview '+preview.file.filename} src={preview.url} sandbox=""/>}</div>}</section>;
}
