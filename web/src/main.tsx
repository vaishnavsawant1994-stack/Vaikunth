import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import type { FormEvent, KeyboardEvent } from 'react';
import './styles.css';
import {useVoice, VoiceSetup} from './voice';
import {AISetup} from './ai';
import {WakeVoice} from './wake';
import {VisionSetup} from './vision';
import type {VisionTab} from './vision';
import {modules,PlatformSetup,platformApi,defaultPreferences} from './platform';
import type {ModuleId,Preferences} from './platform';
import {NavIcon,EverydayPage} from './navigation';
import type {Page} from './navigation';
import {ChatSidebar,MainNavigation,ConversationDetails,detailTabs,chatApi,emptyMeta} from './chat-workspace';
import type {ChatDocument,ChatInfo,Meta,DetailTab} from './chat-workspace';

type DesktopRuntimeConfig = {apiBaseUrl:string;token:string};
let desktopShell=false;
async function installDesktopBridge(){
  const {isTauri,invoke}=await import('@tauri-apps/api/core');
  if(!isTauri())return;
  desktopShell=true;
  const config=await invoke<DesktopRuntimeConfig>('desktop_runtime_config');
  const original=window.fetch.bind(window);
  window.fetch=((input:RequestInfo|URL,init?:RequestInit)=>{
    const source=input instanceof Request?input.url:String(input);
    if(!source.startsWith('/api/'))return original(input,init);
    const headers=new Headers(input instanceof Request?input.headers:undefined);
    new Headers(init?.headers).forEach((value,key)=>headers.set(key,value));
    headers.set('X-Vaikunth-Token',config.token);
    return original(config.apiBaseUrl+source,{...init,headers});
  }) as typeof window.fetch;
  const {listen}=await import('@tauri-apps/api/event');
  await listen<string>('desktop-action',event=>window.dispatchEvent(new CustomEvent('vaikunth-desktop-action',{detail:event.payload})));
}
async function sendDesktopTestNotification(){
  if(!desktopShell)throw Error('This capability is available in Vaikunth Desktop.');
  const {isPermissionGranted,requestPermission,sendNotification}=await import('@tauri-apps/plugin-notification');
  let granted=await isPermissionGranted();
  if(!granted)granted=(await requestPermission())==='granted';
  if(!granted)throw Error('Windows notification permission was not granted.');
  await sendNotification({title:'Vaikunth Desktop',body:'Desktop notification test. No conversation content is included.'});
}
await installDesktopBridge();

type Message = { id?:string;created?:string;parent_id?:string;provider?:string;model?:string;role: 'user' | 'assistant'; content: string };
type Health = { ready: boolean; model: string; detail: string; provider?:string };

function Mark({ small = false }: { small?: boolean }) {
  return <svg className={small ? 'mark small' : 'mark'} viewBox="0 0 64 64" fill="none" aria-hidden="true"><circle cx="32" cy="32" r="29" stroke="currentColor" strokeOpacity=".24"/><circle cx="32" cy="32" r="20" stroke="currentColor" strokeOpacity=".4"/><ellipse cx="32" cy="32" rx="12" ry="25" transform="rotate(40 32 32)" stroke="currentColor" strokeOpacity=".75"/><ellipse cx="32" cy="32" rx="12" ry="25" transform="rotate(-40 32 32)" stroke="currentColor" strokeOpacity=".75"/><path d="M32 15 37 27 49 32 37 37 32 49 27 37 15 32 27 27Z" fill="currentColor" fillOpacity=".12" stroke="currentColor"/><circle cx="32" cy="32" r="3" fill="currentColor"/></svg>;
}
function Arrow(){return <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6"/></svg>}
function MenuIcon() {return <svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16"/></svg>}
function ChatIcon() {return <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.5-3.5a7.5 7.5 0 1 1 13.5-4Z"/></svg>}
function SettingsIcon() {return <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10.3 3h3.4l.6 2.5 2 .9 2.3-1.3 2.4 2.4-1.3 2.3.9 2 2.4.6v3.4l-2.4.6-.9 2 1.3 2.3-2.4 2.4-2.3-1.3-2 .9-.6 2.3h-3.4l-.6-2.3-2-.9-2.3 1.3L3 20.7l1.3-2.3-.9-2L1 15.8v-3.4l2.4-.6.9-2L3 7.5l2.4-2.4 2.3 1.3 2-.9.6-2.5Z" transform="translate(1 0) scale(.91)"/><circle cx="12" cy="12" r="3"/></svg>}
function App() {
  const voice=useVoice();
  const [wakeOpen,setWakeOpen]=useState(false);
  const visionSpeakAfterClose=useRef<string|null>(null);
  const [visionStartTab,setVisionStartTab]=useState<VisionTab>('local');
  const [voiceStartTab,setVoiceStartTab]=useState<'local'|'live'>('local');
  const [sidebarOpen,setSidebarOpen] = useState(false);
  const [chatPanel,setChatPanel]=useState(false);
  const [activeChat,setActiveChat]=useState<ChatDocument|null>(null);
  const [newMeta,setNewMeta]=useState<Meta>(emptyMeta);
  const [temporary,setTemporary]=useState(false);
  const [autosave,setAutosave]=useState(false);
  const [draftRecovery,setDraftRecovery]=useState(()=>{try{return localStorage.getItem('vaikunth.chat.draft_recovery')==='true';}catch{return false;}});
  const [chatRefresh,setChatRefresh]=useState(0);
  const [contextPreview,setContextPreview]=useState('');
  const currentMeta=newMeta;
  const scoped=!!(currentMeta.folder||currentMeta.project||currentMeta.task||currentMeta.linked_files.length||currentMeta.linked_memories.length);
  const protectedChat=temporary||currentMeta.local_only||scoped;
  const [detailTab,setDetailTab]=useState<DetailTab>('Chat');
  const [installedModels,setInstalledModels]=useState<string[]>([]);
  const [editIndex,setEditIndex]=useState<number|null>(null);
  const [editText,setEditText]=useState('');
  const editRequest=useRef<{messageId:string;content:string;key:string}|null>(null);
  const [page,setPage]=useState<Page>('chat');
  const [savingChat,setSavingChat]=useState(false);
  const dialogOrigin=useRef<HTMLElement|null>(null);
  const [compact,setCompact] = useState(()=>window.matchMedia('(max-width: 760px)').matches);
  const menuButton = useRef<HTMLButtonElement>(null);
  const settingsButton = useRef<HTMLButtonElement>(null);
  const settingsDialog = useRef<HTMLDialogElement>(null);
  const [settingsPage,setSettingsPage] = useState<'general' | 'setup' | 'ai' | 'voice' | 'vision' | 'platform'>('general');
  const [setupModule,setSetupModule]=useState<ModuleId>('memory');
  const [platformPrefs,setPlatformPrefs]=useState<Preferences>(defaultPreferences);
  const [useContext,setUseContext]=useState(false);
  const [savedNotice,setSavedNotice]=useState('');
  const [contextCount,setContextCount]=useState(0);
  const [dueCount,setDueCount]=useState(0);
  const [setupSearch,setSetupSearch]=useState('');
  const setupButton = useRef<HTMLButtonElement>(null);
  const setupBack = useRef<HTMLButtonElement>(null);
  const [messages,setMessages] = useState<Message[]>([]);
  const [historyOffset,setHistoryOffset]=useState(0);
  const [historyTotal,setHistoryTotal]=useState(0);
  const [historyLoading,setHistoryLoading]=useState(false);
  const [draft,setDraft] = useState(()=>{try{if(localStorage.getItem('vaikunth.chat.draft_recovery')==='true'){const saved=localStorage.getItem('vaikunth.chat.draft.new');if(saved){const value=JSON.parse(saved) as {text?:unknown};if(typeof value.text==='string')return value.text.slice(0,12000);}}}catch{}return '';});
  const [pending,setPending] = useState(false);
  const [error,setError] = useState('');
  const [health,setHealth] = useState<Health | null>(null);
  const [checking,setChecking] = useState(false);
  const activeDirty=!!activeChat&&(JSON.stringify(messages)!==JSON.stringify(activeChat.messages)||JSON.stringify(currentMeta)!==JSON.stringify(activeChat.meta));
  const unsaved=(!activeChat&&messages.length>0)||activeDirty||!!draft.trim();
  const busy = useRef(false);
  const saveInFlight=useRef(false);
  const createIdempotencyKey=useRef('');
  const input = useRef<HTMLTextAreaElement>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const historyRequest=useRef(0);
  const historySnapshot=useRef<Message[]>([]);
  const appendIdempotency=useRef('');
  const scrollBox=useRef<HTMLDivElement>(null);
  const preserveScroll=useRef<number|null>(null);
  const jumpTarget=useRef('');
  async function check() {
    setChecking(true);
    try {const response = await fetch('/api/health', {cache:'no-store'}); if(!response.ok) throw new Error(); setHealth(await response.json());}
    catch {setHealth({ready:false,model:'',detail:'Cannot reach the Vaikunth backend. Start it on port 8000.'});}
    finally {setChecking(false);}
  }
  async function refreshModels(){try{const r=await fetch('/api/ai/status');if(r.ok){const j=await r.json();setInstalledModels((j.installed||[]).map((m:{name?:string;model?:string})=>m.name||m.model).filter((m:unknown):m is string=>typeof m==='string'));}}catch{setInstalledModels([]);}}
  useEffect(()=>{void check();void refreshModels();void platformApi('/preferences').then(setPlatformPrefs).catch(()=>{});void chatApi<{auto_save:boolean}>('/preferences').then(p=>setAutosave(p.auto_save)).catch(()=>{});},[]);
  function changeAutosave(v:boolean){setAutosave(v);void chatApi<{auto_save:boolean}>('/preferences','PUT',{auto_save:v}).catch(e=>{setAutosave(!v);setSavedNotice('Auto-save preference could not be saved: '+e.message);});}
  useEffect(()=>{if(!draftRecovery||temporary)return;const key='vaikunth.chat.draft.'+(activeChat?.id||'new');try{if(draft){localStorage.setItem(key,JSON.stringify({text:draft,updated:new Date().toISOString()}));}else localStorage.removeItem(key);}catch{setSavedNotice('Local draft recovery could not write to browser storage.');}},[draft,draftRecovery,temporary,activeChat?.id]);
  function changeDraftRecovery(value:boolean){setDraftRecovery(value);try{localStorage.setItem('vaikunth.chat.draft_recovery',String(value));if(!value)for(let i=localStorage.length-1;i>=0;i--){const key=localStorage.key(i);if(key?.startsWith('vaikunth.chat.draft.'))localStorage.removeItem(key);}}catch{setSavedNotice('Draft recovery preference could not be saved locally.');}}
  function recoveredDraft(id:string){if(!draftRecovery)return '';try{const raw=localStorage.getItem('vaikunth.chat.draft.'+id);if(!raw)return '';const value=JSON.parse(raw) as {text?:unknown};return typeof value.text==='string'?value.text.slice(0,12000):'';}catch{return '';}}

  useEffect(()=>{let alive=true;const refresh=()=>void platformApi('/automation/due').then(j=>{if(alive)setDueCount(j.records.length);}).catch(()=>{});refresh();const id=window.setInterval(refresh,60000);return ()=>{alive=false;window.clearInterval(id);};},[]);
  useEffect(()=>{document.documentElement.dataset.theme=platformPrefs.theme;document.documentElement.dataset.accent=platformPrefs.accent;document.documentElement.dataset.motion=platformPrefs.reduced_motion?'reduced':'normal';document.documentElement.dataset.avatar=platformPrefs.avatar;document.documentElement.dataset.avatarScale=platformPrefs.avatar_scale;if(!platformPrefs.context_enabled)setUseContext(false);},[platformPrefs]);
  useEffect(()=>{if(health?.provider&&health.provider!=='local'&&!currentMeta.preferred_model)setUseContext(false);},[health?.provider,currentMeta.preferred_model]);
  useEffect(()=>{
    const query=window.matchMedia('(max-width: 760px)');
    const update=()=>setCompact(query.matches);
    query.addEventListener('change',update);
    update();
    return ()=>query.removeEventListener('change',update);
  },[]);
  useEffect(()=>{
    if(!sidebarOpen)return;
    function onEscape(event: globalThis.KeyboardEvent) {
      if(event.key==='Escape'&&!settingsDialog.current?.open){setSidebarOpen(false);menuButton.current?.focus();}
    }
    window.addEventListener('keydown',onEscape);
    return ()=>window.removeEventListener('keydown',onEscape);
  },[sidebarOpen]);
  useEffect(()=>{if(jumpTarget.current){const ident=jumpTarget.current;jumpTarget.current='';document.querySelector(`[data-message-id="${CSS.escape(ident)}"]`)?.scrollIntoView({block:'center'});return;}if(preserveScroll.current!==null){const box=scrollBox.current;if(box)box.scrollTop+=box.scrollHeight-preserveScroll.current;preserveScroll.current=null;return;}bottom.current?.scrollIntoView({block:'end'});},[messages,pending,error]);
  async function submit(event?: FormEvent,regenerate=false,continueEdited=false) {
    event?.preventDefault();
    const text = draft.trim();
    if ((!regenerate&&!continueEdited&&!text)||busy.current||savingChat||voice.recording||voice.busy||activeChat?.meta.deleted||activeChat?.meta.archived) return;
    if(continueEdited&&(!activeChat||messages.at(-1)?.role!=='user'))return;
    if(regenerate&&(messages.at(-1)?.role!=='assistant'||messages.at(-2)?.role!=='user'))return;
    voice.stopPlayback();busy.current=true;setPending(true);setError('');if(!regenerate)setDraft('');
    const next:Message[]=continueEdited?messages:regenerate?messages.slice(0,-1):[...messages,{id:crypto.randomUUID(),created:new Date().toISOString(),role:'user',content:text}];
    setMessages(next);
    try {
      const response=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages:next.slice(-40).map(({role,content})=>({role,content})),use_local_context:!temporary&&useContext,workspace_chat_id:activeChat?.id||'',workspace_folder_id:activeChat?'':currentMeta.folder,local_only:protectedChat,local_model:currentMeta.preferred_model})});
      const result=await response.json();
      if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'The request was not accepted.');
      if(typeof result.reply!=='string'||!result.reply.trim())throw Error('The model returned an empty reply.');
      const completed:Message[]=[...next,{id:crypto.randomUUID(),created:new Date().toISOString(),role:'assistant',content:result.reply,parent_id:next.at(-1)?.id||'',provider:typeof result.provider==='string'?result.provider:'',model:typeof result.model==='string'?result.model:''}];
      const assistantIndex=activeChat?historyTotal+(next.length-historySnapshot.current.length):next.length;const provenance={...currentMeta.provenance};delete provenance[String(assistantIndex)];if(typeof result.model==='string')provenance[String(assistantIndex)]={model:result.model,provider:result.provider||'unknown'};
      const updated={...currentMeta,provenance,bookmarks:regenerate?currentMeta.bookmarks.filter(i=>i<next.length):currentMeta.bookmarks};
      setNewMeta(updated);setMessages(completed);setContextCount(Array.isArray(result.context_sources)?result.context_sources.length:0);
      if(!temporary&&(autosave||regenerate&&!!activeChat||continueEdited&&!!activeChat))await persistChat(completed,updated);
      if(voice.prefs.auto_speak&&!protectedChat)void voice.speak(result.reply);
    } catch(e){setMessages(messages);if(!regenerate&&!continueEdited)setDraft(text);setError(e instanceof Error?e.message:'Unable to connect. Try again.');}
    finally{busy.current=false;setPending(false);input.current?.focus();}
  }
  function onKey(e: KeyboardEvent<HTMLTextAreaElement>){if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void submit();}}
  const navBlocked=pending||savingChat||voice.recording||voice.busy||voice.speaking;
  function navigate(next:Page){if(navBlocked)return;setWakeOpen(false);if(next==='conversations'){setPage('chat');setChatPanel(true);setSidebarOpen(true);return;}setPage(next);if(next!=='chat')setChatPanel(false);if(compact)setSidebarOpen(false);requestAnimationFrame(()=>{if(next==='chat')input.current?.focus();else document.getElementById('everyday-main')?.focus();});}
  function loadConversation(m:Message[],id?:string){if(id){void chatApi<ChatDocument>('/chats/'+id).then(openDocument).catch(e=>setSavedNotice(String(e.message||e)));return;}if(navBlocked||busy.current)return;if(unsaved&&!window.confirm('Replace current session? Save unsaved changes first.'))return;setActiveChat(null);setNewMeta(emptyMeta);setTemporary(false);setMessages(m);setDraft('');setError('');setUseContext(false);setContextCount(0);setSavedNotice('');setDetailTab('Chat');navigate('chat');settingsDialog.current?.close();}
  async function applyDocument(c:ChatDocument){const request=++historyRequest.current;createIdempotencyKey.current='';appendIdempotency.current='';setActiveChat({...c,messages:[]});setNewMeta(c.meta);setTemporary(false);setMessages([]);historySnapshot.current=[];setHistoryOffset(0);setHistoryTotal(c.message_count||0);setHistoryLoading(true);setDraft(recoveredDraft(c.id));setError('');setUseContext(false);setContextPreview('');setContextCount(0);setSavedNotice('');setDetailTab('Chat');setEditIndex(null);setChatPanel(true);navigate('chat');settingsDialog.current?.close();try{const total=c.message_count||0,offset=Math.max(0,total-50);const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+c.id+'/messages?offset='+offset+'&limit=50');if(request!==historyRequest.current)return;setMessages(page.messages);historySnapshot.current=page.messages;setActiveChat({...c,revision:page.revision,messages:page.messages});setHistoryOffset(page.offset);setHistoryTotal(page.total);}catch(e){if(request===historyRequest.current)setError(e instanceof Error?e.message:'Could not load conversation history.');}finally{if(request===historyRequest.current)setHistoryLoading(false);}}
  function openDocument(c:ChatDocument){if(navBlocked||busy.current||saveInFlight.current||c.meta.archived||c.meta.deleted)return;if(unsaved&&!window.confirm('Replace current session? Save unsaved changes first.'))return;void applyDocument(c);}
  async function loadOlder(){if(!activeChat||historyLoading||historyOffset<=0)return;const request=historyRequest.current,revision=activeChat.revision,offset=Math.max(0,historyOffset-50),box=scrollBox.current;preserveScroll.current=box?.scrollHeight??null;setHistoryLoading(true);try{const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages?offset='+offset+'&limit=50');if(request!==historyRequest.current)return;if(page.revision!==revision){preserveScroll.current=null;setSavedNotice('This conversation changed elsewhere. Reopen it to load the latest revision.');return;}let added:Message[]=[];setMessages(old=>{const seen=new Set(old.map(m=>m.id).filter(Boolean));const unique=page.messages.filter(m=>{if(m.id&&seen.has(m.id))return false;if(m.id)seen.add(m.id);return true;});added=unique;return [...unique,...old];});historySnapshot.current=[...page.messages,...historySnapshot.current].filter((m,i,a)=>a.findIndex(x=>x.id===m.id)===i);setHistoryOffset(page.offset);setHistoryTotal(page.total);}catch(e){preserveScroll.current=null;setError(e instanceof Error?e.message:'Could not load older messages.');}finally{if(request===historyRequest.current)setHistoryLoading(false);}}
  async function jumpToMessage(ident:string){if(!activeChat||historyLoading)return;const request=++historyRequest.current;setHistoryLoading(true);try{const target=await chatApi<{ordinal:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages/'+encodeURIComponent(ident));if(request!==historyRequest.current)return;if(target.revision!==activeChat.revision){setSavedNotice('This conversation changed elsewhere. Reopen it before jumping to a bookmark.');return;}const offset=Math.floor(target.ordinal/50)*50;const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages?offset='+offset+'&limit=50');if(request!==historyRequest.current)return;if(page.revision!==activeChat.revision){setSavedNotice('This conversation changed elsewhere. Reopen it before jumping to a bookmark.');return;}historySnapshot.current=page.messages;setHistoryOffset(page.offset);setHistoryTotal(page.total);jumpTarget.current=ident;setMessages(page.messages);}catch(e){if(request===historyRequest.current)setError(e instanceof Error?e.message:'Could not open bookmarked message.');}finally{if(request===historyRequest.current)setHistoryLoading(false);}}
  async function openBookmarkedMessage(chat:ChatInfo,ident:string){if(navBlocked||busy.current||saveInFlight.current)return;if(unsaved&&!window.confirm('Replace current session? Save unsaved changes first.'))return;const request=++historyRequest.current;setHistoryLoading(true);try{const target=await chatApi<{ordinal:number;total:number;revision:string}>('/chats/'+chat.id+'/messages/'+encodeURIComponent(ident));if(request!==historyRequest.current)return;const offset=Math.floor(target.ordinal/50)*50;const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+chat.id+'/messages?offset='+offset+'&limit=50');if(request!==historyRequest.current)return;const full=await chatApi<ChatDocument>('/chats/'+chat.id+'?include_messages=false');if(request!==historyRequest.current)return;setActiveChat({...full,revision:page.revision,messages:page.messages});setNewMeta(full.meta);setTemporary(false);historySnapshot.current=page.messages;setHistoryOffset(page.offset);setHistoryTotal(page.total);setMessages(page.messages);setDraft('');setError('');setNewMeta(full.meta);setDetailTab('Chat');setChatPanel(true);jumpTarget.current=ident;setPage('chat');settingsDialog.current?.close();}catch(e){if(request===historyRequest.current)setError(e instanceof Error?e.message:'Could not open bookmarked message.');}finally{if(request===historyRequest.current)setHistoryLoading(false);}}
  function organized(c:ChatDocument){if(activeChat?.id!==c.id)return;if(c.meta.archived||c.meta.deleted){setActiveChat(null);setNewMeta(emptyMeta);setMessages([]);setDraft('');setUseContext(false);setContextPreview('');setContextCount(0);setDetailTab('Chat');setSavedNotice('Conversation moved.');return;}setActiveChat(c);setNewMeta(c.meta);setUseContext(false);setContextPreview('');setContextCount(0);}
  function openExisting(p:'ai'|'voice'|'vision'){setWakeOpen(false);setVoiceStartTab('local');setVisionStartTab('local');dialogOrigin.current=document.activeElement as HTMLElement;setSettingsPage(p);const d=settingsDialog.current;if(d&&!d.open)d.showModal();}
  function closeSidebar(){setSidebarOpen(false);menuButton.current?.focus();}
  function openSettings(){
    setWakeOpen(false);setVoiceStartTab('local');dialogOrigin.current=document.activeElement as HTMLElement;
    const dialog=settingsDialog.current;
    if(dialog&&!dialog.open){setSettingsPage('general');dialog.showModal();}
  }
  function openLiveVoice(){setWakeOpen(false);setVoiceStartTab('live');setSettingsPage('voice');const dialog=settingsDialog.current;if(dialog&&!dialog.open)dialog.showModal();}
  function openVision(tab:VisionTab){setWakeOpen(false);voice.cancelCapture();voice.stopPlayback();setVisionStartTab(tab);setSettingsPage('vision');const d=settingsDialog.current;if(d&&!d.open)d.showModal();}
  function addVision(question:string,reply:string,scope:string){if(busy.current||protectedChat){setSavedNotice('Visual results cannot be added to protected chats until local capture routing is qualified.');return;}const now=new Date().toISOString();const next:Message[]=[...messages,{id:crypto.randomUUID(),created:now,role:'user',content:`[Visual input: ${scope}] ${question}`},{id:crypto.randomUUID(),created:now,role:'assistant',content:reply}];setMessages(next);if(autosave&&!temporary)void persistChat(next);if(voice.prefs.auto_speak)visionSpeakAfterClose.current=reply;settingsDialog.current?.close();}
  function openSetup(){setSettingsPage('setup');void check();requestAnimationFrame(()=>setupBack.current?.focus());}
  function backToSettings(){setSettingsPage('general');requestAnimationFrame(()=>setupButton.current?.focus());}
  function restoreSettingsFocus(){
    setSettingsPage('general');
    voice.cancelCapture();
    voice.stopPlayback();
    const visualReply=visionSpeakAfterClose.current;visionSpeakAfterClose.current=null;
    if(visualReply)void voice.speak(visualReply);
    requestAnimationFrame(()=>{const origin=dialogOrigin.current;dialogOrigin.current=null;if(origin?.isConnected&&!origin.closest('[inert]'))origin.focus();else if(sidebarOpen)settingsButton.current?.focus();else menuButton.current?.focus();});
  }
  function reset(folder='',temp=false){setWakeOpen(false);if(busy.current||voice.recording||voice.busy||savingChat||saveInFlight.current)return;if(unsaved&&!window.confirm('Start a new chat? Save any unsaved changes first.'))return;voice.stopPlayback();createIdempotencyKey.current='';setActiveChat(null);setNewMeta({...emptyMeta,folder,local_only:temp||!!folder});setTemporary(temp);setContextPreview('');setDetailTab('Chat');setEditIndex(null);setPage('chat');setChatPanel(true);setMessages([]);setDraft('');setError('');setSavedNotice('');setContextCount(0);setUseContext(false);if(compact)setSidebarOpen(false);requestAnimationFrame(()=>input.current?.focus());}
  const desktopAction=useRef<(action:string)=>void>(()=>{});
  desktopAction.current=(action)=>{if(action==='new-chat')reset();else if(action==='search')navigate('search');else if(action==='today')navigate('today');else if(action==='settings')settingsButton.current?.click();else if(action==='open'||action==='toggle'){if(compact)setSidebarOpen(true);}else if(action==='stop-capture'){voice.cancelCapture();voice.stopPlayback();setWakeOpen(false);window.dispatchEvent(new Event('vaikunth-stop-visual-capture'));}};
  useEffect(()=>{const listener=(event:Event)=>desktopAction.current((event as CustomEvent<string>).detail);window.addEventListener('vaikunth-desktop-action',listener);return()=>window.removeEventListener('vaikunth-desktop-action',listener);},[]);
  async function persistChat(m:Message[],meta:Meta=currentMeta){if(temporary||!m.length||saveInFlight.current)return;const snapshot=historySnapshot.current;const appending=!!activeChat&&m.length>snapshot.length&&snapshot.every((x,i)=>x.id===m[i]?.id&&x.content===m[i]?.content&&x.role===m[i]?.role);if(activeChat&&(historyOffset>0||m.length!==historyTotal)&&!appending){setSavedNotice('This conversation is only partially loaded. Load all history before saving edits; partial history is protected from overwriting saved messages.');return;}if(appending){if(!appendIdempotency.current)appendIdempotency.current=crypto.randomUUID();}else if(!activeChat&&!createIdempotencyKey.current)createIdempotencyKey.current=crypto.randomUUID();saveInFlight.current=true;setSavingChat(true);try{if(appending&&activeChat){const suffix=m.slice(snapshot.length);const result=await chatApi<{revision:string;message_count:number;messages:Message[];meta:Meta}>('/chats/'+activeChat.id+'/messages/append','POST',{revision:activeChat.revision,expected_count:historyTotal,messages:suffix,idempotency_key:appendIdempotency.current,meta});const persisted=[...snapshot,...result.messages];appendIdempotency.current='';historySnapshot.current=persisted;setActiveChat({...activeChat,revision:result.revision,message_count:result.message_count,meta:result.meta,messages:persisted});setNewMeta(result.meta);setMessages(persisted);setHistoryTotal(result.message_count);setSavedNotice('Conversation saved.');setChatRefresh(x=>x+1);return;}const title=activeChat?.title||m.find(x=>x.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,160)||'Conversation';const c=await chatApi<ChatDocument>('/chats'+(activeChat?'/'+activeChat.id:''),activeChat?'PUT':'POST',{title,messages:m,revision:activeChat?.revision||'',tags:activeChat?.tags||'',meta,idempotency_key:activeChat?'':createIdempotencyKey.current});if(!activeChat)createIdempotencyKey.current='';historySnapshot.current=c.messages;setActiveChat(c);setNewMeta(c.meta);setMessages(c.messages);setHistoryOffset(0);setHistoryTotal(c.messages.length);setSavedNotice('Conversation saved.');setChatRefresh(x=>x+1);}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save conversation.');}finally{saveInFlight.current=false;setSavingChat(false);}}
  async function saveChat(){if(savingChat||busy.current||temporary||!messages.length)return;await persistChat(messages);}
  function saveDetails(m:Meta){if(navBlocked||temporary||!messages.length)return;void persistChat(messages,m);setUseContext(false);setContextPreview('');}
  async function bookmark(absoluteIndex:number){if(navBlocked||temporary)return;const localIndex=absoluteIndex-historyOffset;const message=messages[localIndex];if(!message)return;const ident=message.id||crypto.randomUUID();const bookmark_ids=currentMeta.bookmark_ids.includes(ident)?currentMeta.bookmark_ids.filter(x=>x!==ident):[...currentMeta.bookmark_ids,ident];const next={...currentMeta,bookmark_ids};if(activeChat){try{const updated=await chatApi<ChatDocument>('/chats/'+activeChat.id+'/organize?include_messages=false','PUT',{title:activeChat.title,tags:activeChat.tags,revision:activeChat.revision,meta:next});setNewMeta(updated.meta);setActiveChat({...activeChat,...updated,messages});setChatRefresh(x=>x+1);setSavedNotice('Bookmark saved.');}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save bookmark.');}return;}const updatedMessages=messages.map((m,i)=>i===localIndex?{...m,id:ident}:m);setMessages(updatedMessages);void persistChat(updatedMessages,next);}
  async function editMessage(i:number){if(navBlocked||!editText.trim())return;const message=messages[i];if(!message||message.role!=='user')return;if(activeChat&&!temporary&&message.id){if(!window.confirm('Save this edit as a new active branch? The original response branch will remain available in conversation versions.'))return;try{const content=editText.trim(),prior=editRequest.current,key=prior?.messageId===message.id&&prior.content===content?prior.key:crypto.randomUUID();editRequest.current={messageId:message.id,content,key};setHistoryLoading(true);const result=await chatApi<{revision:string;message_count:number;offset:number;messages:Message[];meta:Meta}>(`/chats/${activeChat.id}/messages/${encodeURIComponent(message.id)}`,'PATCH',{revision:activeChat.revision,content,idempotency_key:key});editRequest.current=null;historySnapshot.current=result.messages;setMessages(result.messages);setHistoryOffset(result.offset);setHistoryTotal(result.message_count);setActiveChat({...activeChat,revision:result.revision,message_count:result.message_count,meta:result.meta,messages:result.messages});setNewMeta(result.meta);setDraft('');setEditIndex(null);setChatRefresh(x=>x+1);setSavedNotice('Edit saved. Generate a response to continue this branch; the prior response is preserved in Versions.');}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save message edit.');}finally{setHistoryLoading(false);}return;}if(!window.confirm('Use this edited question as a draft and remove following messages from the active view?'))return;setMessages(messages.slice(0,i));setDraft(editText.trim());setNewMeta({...currentMeta,bookmarks:currentMeta.bookmarks.filter(n=>n<historyOffset+i),provenance:Object.fromEntries(Object.entries(currentMeta.provenance).filter(([n])=>Number(n)<historyOffset+i))});setEditIndex(null);input.current?.focus();}
  function branchFrom(i:number){if(!activeChat||activeDirty||navBlocked)return;void chatApi<ChatDocument>('/chats/'+activeChat.id+'/fork','POST',{title:(activeChat.title+' (branch)').slice(0,160),through:i+1}).then(c=>{setChatRefresh(x=>x+1);openDocument(c);}).catch(e=>setSavedNotice(e.message));}
  const chatTitle=activeChat?.title||messages.find(m=>m.role==='user')?.content.replace(/\s+/g,' ').trim()||'New conversation';
  return <div className="app">
    <header className="topbar"><div className="brand-group"><button ref={menuButton} className={'menu-toggle'+(sidebarOpen?' active':'')} type="button" aria-label={sidebarOpen?'Close sidebar':'Open sidebar'} aria-expanded={sidebarOpen} aria-controls="chat-sidebar" title={sidebarOpen?'Close sidebar':'Open sidebar'} onClick={()=>setSidebarOpen(open=>!open)}><MenuIcon/></button><div className="brand"><Mark small/><div><strong>Vaikunth<span className="brand-dot">.</span></strong><div className="subtitle">PERSONAL AI</div></div></div></div><div className="top-actions"><button className="status" onClick={()=>void check()} disabled={checking} title={health?.detail ?? 'Checking connection'}><span className={'indicator '+(health?.ready?'online':'')}/>{checking?'Checking…':health?.ready?(health.provider==='local'?'Local AI connected':'Cloud key configured'):health?'AI offline':'Connecting…'}</button></div></header>
    <div className={'workspace'+(sidebarOpen?' sidebar-open':'')}>
      <aside id="chat-sidebar" className="sidebar" aria-label="Chat sidebar" inert={!sidebarOpen} aria-hidden={!sidebarOpen}>
        <div className="sidebar-inner">
          <div className="sidebar-scroll">{chatPanel?<ChatSidebar disabled={navBlocked||savingChat} active={activeChat} refreshKey={chatRefresh} onBack={()=>setChatPanel(false)} onNew={reset} onOpen={openDocument} onJumpMessage={openBookmarkedMessage} onSave={()=>void saveChat()} canSave={!!messages.length} temporary={temporary} autosave={autosave} setAutosave={changeAutosave} draftRecovery={draftRecovery} setDraftRecovery={changeDraftRecovery} onOrganized={organized} activeDirty={activeDirty||!!draft.trim()}/>:<MainNavigation page={page} disabled={navBlocked||savingChat} dueCount={dueCount} onNavigate={navigate} onChat={()=>{if(!navBlocked){setWakeOpen(false);setChatPanel(true);setPage('chat');setDetailTab('Chat');}}}/>}</div>
          <div className="sidebar-footer">{savedNotice&&<p className="sidebar-note" role="status">{savedNotice}</p>}<p className="sidebar-note">Chat history and folders are inside Chat.</p><button ref={settingsButton} type="button" className="sidebar-settings" disabled={navBlocked} aria-haspopup="dialog" aria-controls="vaikunth-settings" onClick={openSettings}><SettingsIcon/><span>Settings</span></button><button type="button" className={'sidebar-link profile-link'+(page==='profile'?' active':'')} aria-current={page==='profile'?'page':undefined} disabled={navBlocked} onClick={()=>navigate('profile')}><NavIcon name="profile"/><span>My Profile{platformPrefs.owner_name&&<small>{platformPrefs.owner_name}</small>}</span></button></div>
        </div>
      </aside>
      {sidebarOpen&&compact&&<button type="button" className="sidebar-backdrop" aria-label="Dismiss sidebar" tabIndex={-1} onClick={closeSidebar}/>}
    <main className="main" aria-label="Chat conversation" hidden={page!=='chat'} inert={page!=='chat'||(compact&&sidebarOpen)}><div className="chat-session-bar"><strong>{chatTitle.slice(0,100)}</strong><span>{temporary?'Temporary · Not saved':protectedChat?'Local-only chat':autosave?'Auto-save on':'Manual save'}</span>{messages.length>0&&!temporary&&<button disabled={navBlocked||savingChat} onClick={()=>void saveChat()}>{savingChat?'Saving…':'Save'}</button>}{(activeChat||currentMeta.folder)&&platformPrefs.context_enabled&&scoped&&!temporary&&<button disabled={navBlocked} onClick={()=>void chatApi<{references:{title:string;kind:string;content:string}[]}>(activeChat?'/chats/'+activeChat.id+'/context':'/folders/'+currentMeta.folder+'/context').then(x=>setContextPreview(x.references.map(r=>r.kind+': '+r.title+'\n'+r.content).join('\n\n')||'No linked references.')).catch(e=>setContextPreview(String(e.message||e)))}>Preview linked context</button>}<label>Type <select aria-label="Conversation type" disabled={navBlocked||temporary} value={currentMeta.mode} onChange={e=>setNewMeta({...currentMeta,mode:e.target.value})}>{['general','personal','project','task','research','coding','learning','planning','creative','live','agent'].map(m=><option key={m}>{m}</option>)}</select></label><label>Model <select aria-label="Chat model" disabled={navBlocked} value={currentMeta.preferred_model} onChange={e=>{setNewMeta({...currentMeta,preferred_model:e.target.value});setUseContext(false);}}><option value="">Default ({health?.model||'AI'})</option>{[...new Set([...installedModels,...(currentMeta.preferred_model?[currentMeta.preferred_model]:[])])].map(m=><option key={m} value={m}>{m}</option>)}</select></label><button disabled={navBlocked} onClick={()=>void refreshModels()}>Refresh models</button>{!temporary&&<label className="chat-check"><input type="checkbox" checked={currentMeta.local_only||scoped} disabled={scoped||navBlocked} onChange={e=>{setNewMeta({...currentMeta,local_only:e.target.checked});setUseContext(false);}}/> Local only</label>}{protectedChat&&<span>Voice and vision disabled in protected chats pending scoped routing.</span>}{activeDirty&&<span>Unsaved changes</span>}{savedNotice&&detailTab!=='Chat'&&<span role="status">{savedNotice}</span>}{contextPreview&&<pre className="chat-context-preview">{contextPreview}</pre>}</div><nav className="voice-tabs chat-detail-tabs" aria-label="Conversation tabs">{detailTabs.map(t=><button type="button" key={t} disabled={navBlocked} className={detailTab===t?'active':''} onClick={()=>{setWakeOpen(false);setDetailTab(t);}}>{t}</button>)}</nav>{detailTab!=='Chat'?<ConversationDetails key={detailTab} tab={detailTab} active={activeChat} meta={currentMeta} disabled={navBlocked||temporary||(activeDirty||!!draft.trim())&&detailTab==='Activity'} onSave={saveDetails} onRestored={c=>{applyDocument(c);setChatRefresh(x=>x+1);}}/>:<><div className="scroll" ref={scrollBox} role="log" aria-live="polite" aria-relevant="additions text"><div className="content">
      {activeChat&&historyTotal>0&&<div className="history-controls"><span>{messages.length} of {historyTotal} messages loaded</span>{historyOffset>0&&<button type="button" disabled={historyLoading} onClick={()=>void loadOlder()}>Load older messages</button>}<button type="button" onClick={()=>bottom.current?.scrollIntoView({block:"end",behavior:"smooth"})}>Jump to latest</button>{currentMeta.bookmark_ids.length>0&&<select aria-label="Jump to bookmarked message" defaultValue="" onChange={e=>{if(e.target.value)void jumpToMessage(e.target.value);e.target.value="";}}><option value="">Jump to bookmark…</option>{currentMeta.bookmark_ids.map((id,i)=><option key={id} value={id}>Bookmarked message {i+1}</option>)}</select>}</div>}{historyLoading&&messages.length===0?<p className="voice-muted">Loading conversation…</p>:messages.length===0 ? <section className="welcome"><div className="glow"><Mark/></div><div className="eyebrow">YOUR PERSONAL AI</div><h1>How can I help you today?</h1><p>A space for your thoughts, questions and ideas.</p></section> : <div className="conversation">{messages.map((m,i)=><article key={m.id||i} data-message-id={m.id||undefined} className={'turn '+m.role+((currentMeta.bookmark_ids.includes(m.id||'')||currentMeta.bookmarks.includes(historyOffset+i))?' bookmarked-turn':'')}>{m.role==='assistant'&&<div className="avatar"><Mark small/></div>}<div className="turn-body"><div className="author">{m.role==='assistant'?'Vaikunth':'You'}</div><div className="bubble">{m.content}</div>{currentMeta.provenance[String(historyOffset+i)]&&<small className="voice-muted">{currentMeta.provenance[String(historyOffset+i)].provider} · {currentMeta.provenance[String(historyOffset+i)].model}</small>}{m.role==='assistant'&&!protectedChat&&<button type="button" className="voice-inline" disabled={voice.recording||voice.busy} onClick={()=>void voice.speak(m.content)}>Read aloud</button>}<div className="chat-message-actions">{m.role==='user'&&<button disabled={navBlocked} onClick={()=>{setEditIndex(i);setEditText(m.content);}}>Edit</button>}{m.role==='assistant'&&i===messages.length-1&&messages[i-1]?.role==='user'&&<button disabled={navBlocked} onClick={()=>void submit(undefined,true)}>{activeChat?'Regenerate & save version':'Regenerate'}</button>}{activeChat&&!temporary&&m.role==='user'&&i===messages.length-1&&<button disabled={navBlocked} onClick={()=>void submit(undefined,false,true)}>Generate response</button>}{!temporary&&<button disabled={navBlocked} onClick={()=>bookmark(historyOffset+i)}>{currentMeta.bookmark_ids.includes(m.id||'')||currentMeta.bookmarks.includes(historyOffset+i)?'Remove bookmark':'Bookmark & save'}</button>}{activeChat&&!temporary&&<button disabled={navBlocked||activeDirty} onClick={()=>branchFrom(historyOffset+i)}>Branch here</button>}</div>{editIndex===i&&<div className="chat-editor"><textarea value={editText} maxLength={12000} rows={3} onChange={e=>setEditText(e.target.value)}/><button disabled={navBlocked||!editText.trim()} onClick={()=>editMessage(i)}>{activeChat?'Save edit and branch':'Use edited question as draft'}</button><button onClick={()=>setEditIndex(null)}>Cancel</button></div>}</div></article>)}{pending&&<article className="turn assistant"><div className="avatar"><Mark small/></div><div className="turn-body"><div className="author">Vaikunth</div><div className="thinking"><span/><span/><span/><span className="sr-only">Thinking</span></div></div></article>}</div>}
      <div ref={bottom}/></div></div>
      <div className="composer-wrap"><div className="composer-inner">{dueCount>0&&<p className="voice-message">{dueCount} due reminder(s) <button className="voice-inline" type="button" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>{setWakeOpen(false);setSetupModule('automation');setSettingsPage('platform');settingsDialog.current?.showModal();}}>Open reminders</button></p>}{savedNotice&&<p className="voice-message" role="status">{savedNotice}</p>}{platformPrefs.context_enabled&&!temporary&&(health?.provider==='local'||!!currentMeta.preferred_model)&&<label className="platform-context"><input type="checkbox" checked={useContext} disabled={pending} onChange={e=>setUseContext(e.target.checked)}/> {scoped?'Include linked folder/project/task context':'Include local memory and knowledge in this chat'} {contextCount>0&&`· ${contextCount} references used last reply`}</label>}{wakeOpen&&<div className="voice-message"><WakeVoice initialPhrase={voice.prefs.wake_phrase} trained={voice.prefs.wake_engine==='onnx'} available={voice.prefs.wake_engine==='onnx'?!!voice.status?.engines.wake_onnx:!!voice.status?.engines.whisper&&!!voice.status?.models.some(m=>m.id===voice.prefs.stt&&m.installed)} blocked={pending||voice.recording||voice.busy||voice.speaking} mic={voice.mic} noise={voice.prefs.noise} echo={voice.prefs.echo} onActivate={()=>{setWakeOpen(false);void voice.capture(t=>setDraft(old=>(old+' '+t).trim().slice(0,12000)),'transcribe',true);}}/></div>}{health&&!health.ready&&<div className="notice" role="status">{health.detail} <button type="button" onClick={()=>void check()}>Check again</button></div>}{error&&<div className="error" role="alert">{error}</div>}<form className="composer" onSubmit={submit}><textarea ref={input} value={draft} onChange={e=>setDraft(e.target.value)} onKeyDown={onKey} placeholder="Message Vaikunth…" aria-label="Message Vaikunth" maxLength={12000} rows={2} disabled={pending}/><div className="composer-bottom"><span className="model"><span className="model-icon">✧</span> {currentMeta.preferred_model||health?.model||'Local AI'}</span><div className="voice-composer">{!protectedChat&&<><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('image')}>＋ Image</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('screen')}>Screen</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('camera')}>Camera</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={openLiveVoice}>Live voice</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>setWakeOpen(x=>!x)}>{wakeOpen?'Close wake':'Wake word'}</button><button type="button" className="voice-inline" disabled={pending||voice.busy} aria-label={voice.recording?'Stop recording':'Voice dictation'} onClick={()=>voice.recording?voice.stop():void voice.capture(t=>setDraft(old=>(old+' '+t).trim().slice(0,12000)))}>{voice.recording?'■ Stop':'🎙 Dictate'}</button>{voice.speaking&&<button type="button" className="voice-inline" onClick={voice.stopPlayback}>Stop audio</button>}</>}<button className="send" aria-label="Send message" disabled={pending||voice.recording||voice.busy||!draft.trim()} type="submit"><Arrow/></button></div></div></form>{voice.notice&&<p className="voice-muted" role="status">{voice.notice}</p>}<div className="foot">Enter to send · Shift + Enter for a new line <span>Vaikunth can make mistakes.</span></div></div></div></>}
    </main>{page!=='chat'&&<main id="everyday-main" className="main everyday-main" aria-label="Vaikunth workspace" tabIndex={-1} inert={compact&&sidebarOpen}><EverydayPage key={page} page={page} prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={s=>{if(protectedChat){setSavedNotice('Start a general chat before using a global record as a draft.');return;}setDraft(s);navigate('chat');}} onConversation={loadConversation} onExisting={openExisting} onNavigate={navigate} onNew={()=>reset()}/></main>}</div>
    <dialog ref={settingsDialog} id="vaikunth-settings" className={'settings-dialog'+(settingsPage==='voice'||settingsPage==='ai'||settingsPage==='vision'||settingsPage==='platform'||settingsPage==='setup'?' wide-dialog':'')} aria-labelledby="settings-title" onClose={restoreSettingsFocus} onClick={e=>{if(e.target===e.currentTarget)e.currentTarget.close();}}>
      <div className="settings-panel">
        <header className="settings-header"><div className="settings-heading"><SettingsIcon/><h2 id="settings-title">{settingsPage==='setup'?'Setup Vaikunth':settingsPage==='ai'?'Setup AI':settingsPage==='voice'?'Setup Voice':settingsPage==='vision'?'Setup Vision':settingsPage==='platform'?'Setup '+modules.find(x=>x[0]===setupModule)?.[1]:'Settings'}</h2></div><button type="button" className="settings-close" aria-label="Close settings" onClick={()=>settingsDialog.current?.close()} autoFocus>×</button></header>
        <div className="settings-content">
          {settingsPage==='general'?<>
          <h3>Setup</h3>
          <button ref={setupButton} type="button" className="setup-entry" onClick={openSetup}><span className="setup-mark"><Mark small/></span><span className="setup-entry-text"><strong>Setup Vaikunth</strong><small>Get your personal AI ready to use.</small></span><span className="setup-chevron" aria-hidden="true">›</span></button>
          <h3>AI connection</h3>
          <div className="settings-row"><span>Provider</span><strong>{health?.provider==='local'?'Ollama':health?.provider||'Unknown'}</strong></div>
          <div className="settings-row"><span>Model</span><strong>{health?.model || 'Not detected'}</strong></div>
          <div className="settings-row"><span>Status</span><strong className="settings-status" role="status"><span className={'indicator '+(health?.ready?'online':'')}/>{checking?'Checking…':health?.ready?'Connected':health?'Offline':'Unknown'}</strong></div>
          {health&&!health.ready&&<p className="settings-detail">{health.detail}</p>}
          <button type="button" className="settings-refresh" disabled={checking} onClick={()=>void check()}>{checking?'Checking…':'Check connection'}</button>
          {desktopShell&&<><h3>Desktop</h3><div className="settings-row"><span>Native runtime</span><strong>Connected</strong></div><div className="settings-row"><span>Window shortcut</span><strong>Ctrl+Alt+Shift+V</strong></div><button type="button" className="settings-refresh" onClick={()=>void sendDesktopTestNotification().then(()=>setSavedNotice('Windows notification sent.')).catch(e=>setSavedNotice(e instanceof Error?e.message:'Notification failed.'))}>Test Windows notification</button></>}
          <h3>About</h3><div className="settings-row"><span>Application</span><strong>Vaikunth</strong></div><div className="settings-row"><span>Version</span><strong>0.7.0</strong></div>
          </>:settingsPage==='setup'?<>
          <button ref={setupBack} type="button" className="setup-back" onClick={backToSettings}>← Back to Settings</button>
          <p className="setup-intro">Configure your personal AI. Advanced integrations are labeled with their actual limitations.</p>
          <button type="button" className="setup-entry" onClick={()=>setSettingsPage('ai')}><span className="setup-number">01</span><span className="setup-entry-text"><strong>Setup AI</strong><small>Local LLM and Air LLM</small></span><span className="setup-chevron">›</span></button>
          <button type="button" className="setup-entry voice-entry" onClick={()=>setSettingsPage('voice')}><span className="setup-number">02</span><span className="setup-entry-text"><strong>Setup Voice</strong><small>Listening, speaking, voice library and audio devices</small></span><span className="setup-chevron">›</span></button>
          <button type="button" className="setup-entry voice-entry" onClick={()=>{setVisionStartTab('local');setSettingsPage('vision');}}><span className="setup-number">03</span><span className="setup-entry-text"><strong>Setup Vision</strong><small>Local and cloud vision, camera, screen and OCR</small></span><span className="setup-chevron">›</span></button>
          <label className="platform-search">Find more setup modules<input value={setupSearch} onChange={e=>setSetupSearch(e.target.value)} placeholder="Search setup modules"/></label>
          {modules.map((m,i)=>({m,i})).filter(({m})=>m.join(' ').toLowerCase().includes(setupSearch.toLowerCase())).map(({m,i})=><button key={m[0]} type="button" className="setup-entry voice-entry" onClick={()=>{setSetupModule(m[0]);setSettingsPage('platform');}}><span className="setup-number">{String(i+4).padStart(2,'0')}</span><span className="setup-entry-text"><strong>Setup {m[1]}</strong><small>{m[2]}</small></span><span className="setup-chevron">›</span></button>)}
          </>:settingsPage==='platform'?<><button type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button><PlatformSetup key={setupModule} module={setupModule} prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={s=>{if(protectedChat){setSavedNotice('Start a general chat before using a global record as a draft.');return;}setDraft(s);settingsDialog.current?.close();}} onConversation={loadConversation} onExisting={p=>setSettingsPage(p)}/></>:settingsPage==='vision'?<><button type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button><VisionSetup initialTab={visionStartTab} onChat={addVision} onSpeak={text=>void voice.speak(text)} onAI={()=>setSettingsPage('ai')} voice={voice}/></>:settingsPage==='voice'?<><button type="button" className="setup-back" onClick={()=>{voice.cancelCapture();setSettingsPage('setup');}}>← Back to Setup Vaikunth</button><VoiceSetup v={voice} initialTab={voiceStartTab}/></>:<>
          <button ref={setupBack} type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button>
          <AISetup onSelect={()=>void check()}/>
          </>}
        </div>
      </div>
    </dialog></div>;
}
createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>);
