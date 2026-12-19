import {useEffect,useRef,useState} from 'react';
import type {FormEvent} from 'react';
import {chatApi,emptyMeta} from './chat-workspace';
import type {ChatDocument,Meta} from './chat-workspace';
import {useVoice} from './voice';
import {UniversalActionDesk} from './universal-action-desk';
import './mini-vaikunth.css';
import {miniCloseNeedsConfirmation,miniInferencePayload,miniMessagesChanged} from './mini-vaikunth-state';

type MiniMessage={id:string;created:string;role:'user'|'assistant';content:string;provider?:string;model?:string};
type MiniModel={name?:string;model?:string};
type AiStatus={selected:{provider:string;model:string};installed:MiniModel[];ollama_online:boolean};
type Reply={reply:string;provider:string;model:string;request_id:string};

async function api<T>(path:string,init?:RequestInit):Promise<T>{
 const response=await fetch(path,{...init,headers:{'Content-Type':'application/json',...(init?.headers||{})},cache:'no-store'});
 const body=await response.json().catch(()=>({}));
 if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:`Request failed (${response.status}).`);
 return body as T;
}

function modelName(model:MiniModel){return model.name||model.model||'';}
function miniTitle(messages:MiniMessage[]){return messages.find(message=>message.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,160)||'Mini Vaikunth chat';}

export function MiniVaikunth(){
 const voice=useVoice();
 const [messages,setMessages]=useState<MiniMessage[]>([]),[draft,setDraft]=useState('');
 const [installed,setInstalled]=useState<string[]>([]),[model,setModel]=useState(''),[aiReady,setAiReady]=useState(false);
 const [saved,setSaved]=useState<ChatDocument|null>(null),[autoSave,setAutoSave]=useState(false);
 const [busy,setBusy]=useState(false),[requestId,setRequestId]=useState(''),[alwaysOnTop,setAlwaysOnTop]=useState(false);
 const [actionDeskOpen,setActionDeskOpen]=useState(false);
 const [notice,setNotice]=useState('Starting local AI…'),[error,setError]=useState('');
 const list=useRef<HTMLDivElement>(null),controller=useRef<AbortController|null>(null),messagesRef=useRef(messages);
 messagesRef.current=messages;
 const hasUnsavedMessages=miniMessagesChanged(messages,saved?.messages||[]);

 useEffect(()=>{
  let alive=true;
  void api<AiStatus>('/api/ai/status').then(status=>{
   if(!alive)return;
   const names=[...new Set(status.installed.map(modelName).filter(Boolean))];setInstalled(names);
   const selected=status.selected.provider==='local'&&names.includes(status.selected.model)?status.selected.model:'';
   setModel(selected);setAiReady(status.ollama_online);setNotice(selected?'Local model ready.':'Choose an installed local model to start.');
  }).catch(reason=>{if(alive){setNotice('Local AI status is unavailable.');setError(reason instanceof Error?reason.message:'Could not check local AI.');}});
  void chatApi<{auto_save:boolean}>('/preferences').then(p=>{if(alive)setAutoSave(p.auto_save);}).catch(()=>{});
  void import('@tauri-apps/api/core').then(({invoke})=>invoke<boolean>('desktop_mini_always_on_top')).then(value=>{if(alive)setAlwaysOnTop(value);}).catch(()=>{});
  return()=>{alive=false;controller.current?.abort();voice.stop();};
 },[]);

 useEffect(()=>{const node=list.current;if(node)node.scrollTop=node.scrollHeight;},[messages,busy]);

 useEffect(()=>{
  let alive=true,unlisten:(()=>void)|undefined;
  void import('@tauri-apps/api/event').then(({listen})=>listen('mini-close-requested',()=>void closeMini())).then(stop=>{if(alive)unlisten=stop;else stop();}).catch(()=>{});
  return()=>{alive=false;unlisten?.();};
 },[draft,messages.length,!!saved,busy]);

 async function persist(next:MiniMessage[],existing=saved){
  const payload={title:miniTitle(next),tags:existing?.tags||'',messages:next.map(({id,created,role,content,provider,model})=>({id,created,role,content,provider:provider||'',model:model||''})),revision:existing?.revision||'',meta:{...emptyMeta,local_only:true,preferred_model:model,auto_save:autoSave?'always':'manual'} satisfies Meta,idempotency_key:crypto.randomUUID()};
  const result=await chatApi<ChatDocument>(existing?'/chats/'+encodeURIComponent(existing.id):'/chats',existing?'PUT':'POST',payload);
  setSaved(result);return result;
 }

 async function send(event?:FormEvent){
  event?.preventDefault();const text=draft.trim();if(!text||busy)return;
  if(!model||!installed.includes(model)){setError('Choose an installed local model first.');return;}
  const user:MiniMessage={id:crypto.randomUUID(),created:new Date().toISOString(),role:'user',content:text};
  const next=[...messagesRef.current,user];setMessages(next);setDraft('');setBusy(true);setError('');
  const id=crypto.randomUUID();setRequestId(id);const abort=new AbortController();controller.current=abort;
  let canonical=saved;
  try{
   if(autoSave)canonical=await persist(next,canonical);
   const payload=miniInferencePayload({messages:next,requestId:id,userMessageId:user.id,model,autoSave,chatId:canonical?.id});
   const result=await api<Reply>('/api/chat',{method:'POST',signal:abort.signal,body:JSON.stringify(payload)});
   if(typeof result.reply!=='string'||!result.reply.trim())throw Error('The selected local model returned an empty response.');
   const answer:MiniMessage={id:crypto.randomUUID(),created:new Date().toISOString(),role:'assistant',content:result.reply,provider:result.provider,model:result.model};
   const complete=[...next,answer];setMessages(complete);
   if(autoSave)await persist(complete,canonical);
   setNotice(autoSave?'Response saved locally.':'Response received. Save this chat when you want to keep it.');
  }catch(reason){
   if(abort.signal.aborted){setNotice('Request cancelled.');return;}
   setError(reason instanceof Error?reason.message:'Local request failed.');setNotice('Request failed; your Mini Chat remains open.');
  }finally{if(controller.current===abort)controller.current=null;setBusy(false);setRequestId('');}
 }

 async function cancel(){
  const id=requestId;controller.current?.abort();
  if(id)void fetch('/api/chat/requests/'+encodeURIComponent(id)+'/cancel',{method:'POST'}).catch(()=>{});
 }
 async function closeMini(){
  if(miniCloseNeedsConfirmation(draft,hasUnsavedMessages)&&!window.confirm('Close Mini Vaikunth and discard this unsaved session?'))return;
  if(busy)await cancel();
  try{const {invoke}=await import('@tauri-apps/api/core');await invoke('desktop_close_mini_window');}catch{window.close();}
 }
 async function openFull(){
  try{const {invoke}=await import('@tauri-apps/api/core');await invoke('desktop_open_main_window');}catch{setError('Could not open the main Vaikunth window.');}
 }
 async function changeAlwaysOnTop(value:boolean){
  try{const {invoke}=await import('@tauri-apps/api/core');await invoke('desktop_set_mini_always_on_top',{enabled:value});setAlwaysOnTop(value);}
  catch(reason){setError(reason instanceof Error?reason.message:'Always-on-top is unavailable.');}
 }
 function save(){void persist(messagesRef.current).then(()=>setNotice('Mini Chat saved locally.')).catch(reason=>setError(reason instanceof Error?reason.message:'Could not save this Mini Chat.'));}
 function appendDictation(text:string){setDraft(current=>(current+' '+text).trim().slice(0,12000));}

 return <main className="mini-vaikunth" aria-label="Mini Vaikunth assistant">
  <header className="mini-header"><div><span className="mini-mark" aria-hidden="true">✧</span><div><strong>Mini Vaikunth</strong><small>Local assistant</small></div></div><div className="mini-window-actions">
   <button type="button" onClick={()=>void changeAlwaysOnTop(!alwaysOnTop)} aria-pressed={alwaysOnTop} title="Keep this window above other windows">{alwaysOnTop?'On top':'Pin window'}</button>
   <button type="button" onClick={()=>void openFull()}>Open Vaikunth</button>
   <button type="button" onClick={()=>void closeMini()} aria-label="Close Mini Vaikunth">Close</button>
  </div></header>
  <section className="mini-model-bar"><label>Local model<select aria-label="Mini Vaikunth local model" value={model} onChange={event=>setModel(event.target.value)}><option value="">Choose installed model</option>{installed.map(name=><option key={name} value={name}>{name}</option>)}</select></label><span role="status">{aiReady?'Local AI available':'Check Ollama and installed models'}</span></section>
  <div className="mini-messages" ref={list} role="log" aria-live="polite" aria-label="Mini Vaikunth conversation">
   {messages.length===0?<div className="mini-welcome"><span aria-hidden="true">✧</span><h1>What can I help with?</h1><p>This quick chat uses the selected installed local model. It does not include saved history or linked context.</p></div>:messages.map(message=><article key={message.id} className={'mini-message '+message.role}><strong>{message.role==='user'?'You':'Vaikunth'}</strong><p>{message.content}</p>{message.role==='assistant'&&message.model&&<small>{message.provider||'local'} · {message.model}</small>}</article>)}
   {busy&&<p className="mini-status" role="status">Working locally…</p>}
  </div>
  <footer className="mini-footer"><p role="status">{error||notice}</p><form onSubmit={event=>void send(event)}><textarea aria-label="Message Mini Vaikunth" value={draft} maxLength={12000} rows={2} disabled={busy} placeholder="Ask Vaikunth…" onChange={event=>setDraft(event.target.value)} onKeyDown={event=>{if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();void send();}}}/><div className="mini-controls"><label className="mini-autosave"><input type="checkbox" checked={autoSave} onChange={event=>setAutoSave(event.target.checked)}/> Auto-save this chat</label><div><button type="button" disabled={busy||voice.recording||voice.busy} onClick={()=>setActionDeskOpen(true)}>Actions</button>{voice.busy&&!voice.recording?<button type="button" onClick={voice.cancelCapture}>Cancel dictation</button>:voice.recording?<button type="button" onClick={voice.stop}>Stop dictation</button>:<button type="button" disabled={busy} onClick={()=>void voice.capture(appendDictation)}>Dictate</button>}{busy?<button type="button" onClick={()=>void cancel()}>Cancel</button>:<button type="submit" disabled={!draft.trim()||!model}>Send</button>}{hasUnsavedMessages&&!autoSave&&<button type="button" onClick={save}>Save chat</button>}</div></div></form>{voice.notice&&<p role="status">{voice.notice}</p>}<small>Voice starts only when you select Dictate. No automatic recording.</small></footer>
  <UniversalActionDesk open={actionDeskOpen} onClose={()=>setActionDeskOpen(false)} onDictate={onText=>void voice.capture(onText,'transcribe',true,true)} dictationReady={voice.localDictationReady} dictationUnavailableReason={voice.localDictationUnavailableReason||undefined} voiceRecording={voice.recording} voiceBusy={voice.busy} voiceNotice={voice.notice} onStopVoice={voice.stop} onCancelVoice={voice.cancelCapture}/>
 </main>;
}
