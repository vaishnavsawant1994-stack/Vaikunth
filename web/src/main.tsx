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
import {navigation,NavIcon,EverydayPage,decodeConversation} from './navigation';
import type {Page,Saved} from './navigation';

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

type Message = { role: 'user' | 'assistant'; content: string };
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
  const [page,setPage]=useState<Page>('chat');
  const [recent,setRecent]=useState<Saved[]>([]);
  const [recentError,setRecentError]=useState('');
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
  const [draft,setDraft] = useState('');
  const [pending,setPending] = useState(false);
  const [error,setError] = useState('');
  const [health,setHealth] = useState<Health | null>(null);
  const [checking,setChecking] = useState(false);
  const busy = useRef(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const bottom = useRef<HTMLDivElement>(null);
  async function check() {
    setChecking(true);
    try {const response = await fetch('/api/health', {cache:'no-store'}); if(!response.ok) throw new Error(); setHealth(await response.json());}
    catch {setHealth({ready:false,model:'',detail:'Cannot reach the Vaikunth backend. Start it on port 8000.'});}
    finally {setChecking(false);}
  }
  useEffect(()=>{void check();void platformApi('/preferences').then(setPlatformPrefs).catch(()=>{});},[]);
  useEffect(()=>{let alive=true;const refresh=()=>void platformApi('/automation/due').then(j=>{if(alive)setDueCount(j.records.length);}).catch(()=>{});refresh();const id=window.setInterval(refresh,60000);return ()=>{alive=false;window.clearInterval(id);};},[]);
  useEffect(()=>{document.documentElement.dataset.theme=platformPrefs.theme;document.documentElement.dataset.accent=platformPrefs.accent;document.documentElement.dataset.motion=platformPrefs.reduced_motion?'reduced':'normal';document.documentElement.dataset.avatar=platformPrefs.avatar;document.documentElement.dataset.avatarScale=platformPrefs.avatar_scale;if(!platformPrefs.context_enabled)setUseContext(false);},[platformPrefs]);
  useEffect(()=>{if(health?.provider&&health.provider!=='local')setUseContext(false);},[health?.provider]);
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
  useEffect(()=>{bottom.current?.scrollIntoView({block:'end'});},[messages,pending,error]);
  async function submit(event?: FormEvent) {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || busy.current || voice.recording || voice.busy) return;
    voice.stopPlayback();
    busy.current=true; setPending(true); setError(''); setDraft('');
    const next: Message[] = [...messages,{role:'user',content:text}];
    setMessages(next);
    try {
      const response=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages:next.slice(-40),use_local_context:useContext})});
      const result=await response.json();
      if(!response.ok) throw new Error(typeof result.detail==='string'?result.detail:'The request was not accepted.');
      if(typeof result.reply!=='string'||!result.reply.trim()) throw new Error('The model returned an empty reply.');
      setMessages([...next,{role:'assistant',content:result.reply}]);setContextCount(Array.isArray(result.context_sources)?result.context_sources.length:0);
      if(voice.prefs.auto_speak) void voice.speak(result.reply);
    } catch(e) {setMessages(messages); setDraft(text); setError(e instanceof Error?e.message:'Unable to connect. Try again.');}
    finally {busy.current=false;setPending(false); input.current?.focus();}
  }
  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault(); void submit();}}
  async function refreshRecent(){try{const j=await platformApi('/records?module=memory&kind=conversation&limit=8');setRecent(j.records);setRecentError('');}catch{setRecentError('Saved chats unavailable.');}}
  useEffect(()=>{if(sidebarOpen)void refreshRecent();},[sidebarOpen,page]);
  const navBlocked=pending||voice.recording||voice.busy||voice.speaking;
  function navigate(next:Page){if(navBlocked)return;setWakeOpen(false);setPage(next);if(compact)setSidebarOpen(false);requestAnimationFrame(()=>{if(next==='chat')input.current?.focus();else document.getElementById('everyday-main')?.focus();});}
  function loadConversation(m:Message[]){if(navBlocked||busy.current)return;if((messages.length||draft.trim())&&!window.confirm('Replace current session with saved conversation?'))return;setMessages(m);setDraft('');setError('');setUseContext(false);setContextCount(0);setSavedNotice('');navigate('chat');settingsDialog.current?.close();}
  function openExisting(p:'ai'|'voice'|'vision'){setWakeOpen(false);setVoiceStartTab('local');setVisionStartTab('local');dialogOrigin.current=document.activeElement as HTMLElement;setSettingsPage(p);const d=settingsDialog.current;if(d&&!d.open)d.showModal();}
  function closeSidebar(){setSidebarOpen(false);menuButton.current?.focus();}
  function openSettings(){
    setWakeOpen(false);setVoiceStartTab('local');dialogOrigin.current=document.activeElement as HTMLElement;
    const dialog=settingsDialog.current;
    if(dialog&&!dialog.open){setSettingsPage('general');dialog.showModal();}
  }
  function openLiveVoice(){setWakeOpen(false);setVoiceStartTab('live');setSettingsPage('voice');const dialog=settingsDialog.current;if(dialog&&!dialog.open)dialog.showModal();}
  function openVision(tab:VisionTab){setWakeOpen(false);voice.cancelCapture();voice.stopPlayback();setVisionStartTab(tab);setSettingsPage('vision');const d=settingsDialog.current;if(d&&!d.open)d.showModal();}
  function addVision(question:string,reply:string,scope:string){if(busy.current)return;setMessages(old=>[...old,{role:'user',content:`[Visual input: ${scope}] ${question}`},{role:'assistant',content:reply}]);if(voice.prefs.auto_speak)visionSpeakAfterClose.current=reply;settingsDialog.current?.close();}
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
  function reset(){setWakeOpen(false);if(busy.current||voice.recording||voice.busy)return;voice.stopPlayback();setPage('chat');setMessages([]);setDraft('');setError('');setSavedNotice('');setContextCount(0);setUseContext(false);if(compact)setSidebarOpen(false);requestAnimationFrame(()=>input.current?.focus());}
  const desktopAction=useRef<(action:string)=>void>(()=>{});
  desktopAction.current=(action)=>{if(action==='new-chat')reset();else if(action==='search')setPage('search');else if(action==='today')setPage('today');else if(action==='settings')settingsButton.current?.click();else if(action==='open'||action==='toggle'){if(compact)setSidebarOpen(true);}else if(action==='stop-capture'){voice.cancelCapture();voice.stopPlayback();setWakeOpen(false);window.dispatchEvent(new Event('vaikunth-stop-visual-capture'));}};
  useEffect(()=>{const listener=(event:Event)=>desktopAction.current((event as CustomEvent<string>).detail);window.addEventListener('vaikunth-desktop-action',listener);return()=>window.removeEventListener('vaikunth-desktop-action',listener);},[]);
  async function saveChat(){if(savingChat||busy.current||!messages.length)return;setSavingChat(true);try{const content=JSON.stringify(messages.slice(-40));if(content.length>50000)throw Error('Conversation exceeds the 50,000-character save limit.');await platformApi('/records','POST',{module:'memory',kind:'conversation',title:chatTitle.slice(0,160),content,tags:'chat',status:'active',due:'',repeat_days:0});setSavedNotice('Conversation saved.');await refreshRecent();}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save conversation.');}finally{setSavingChat(false);}}
  const chatTitle=messages.find(m=>m.role==='user')?.content.replace(/\s+/g,' ').trim() || 'New conversation';
  return <div className="app">
    <header className="topbar"><div className="brand-group"><button ref={menuButton} className={'menu-toggle'+(sidebarOpen?' active':'')} type="button" aria-label={sidebarOpen?'Close sidebar':'Open sidebar'} aria-expanded={sidebarOpen} aria-controls="chat-sidebar" title={sidebarOpen?'Close sidebar':'Open sidebar'} onClick={()=>setSidebarOpen(open=>!open)}><MenuIcon/></button><div className="brand"><Mark small/><div><strong>Vaikunth<span className="brand-dot">.</span></strong><div className="subtitle">PERSONAL AI</div></div></div></div><div className="top-actions"><button className="status" onClick={()=>void check()} disabled={checking} title={health?.detail ?? 'Checking connection'}><span className={'indicator '+(health?.ready?'online':'')}/>{checking?'Checking…':health?.ready?(health.provider==='local'?'Local AI connected':'Cloud key configured'):health?'AI offline':'Connecting…'}</button></div></header>
    <div className={'workspace'+(sidebarOpen?' sidebar-open':'')}>
      <aside id="chat-sidebar" className="sidebar" aria-label="Chat sidebar" inert={!sidebarOpen} aria-hidden={!sidebarOpen}>
        <div className="sidebar-inner">
          <button type="button" className="sidebar-new" onClick={reset} disabled={navBlocked}><span aria-hidden="true">+</span> New chat</button>
          <div className="sidebar-scroll"><nav aria-label="Everyday navigation" className="sidebar-nav">
            {navigation.map(([id,label,icon])=><button key={id} type="button" className={'sidebar-link'+(page===id?' active':'')} aria-current={page===id?'page':undefined} disabled={navBlocked} onClick={()=>navigate(id)}><NavIcon name={icon}/><span>{label}</span>{id==='tasks'&&dueCount>0&&<small className="sidebar-count">{dueCount}</small>}</button>)}
          </nav><div className="sidebar-label">CURRENT CHAT</div>
          <button type="button" className={'current-chat'+(page==='chat'?' active':'')} aria-current={page==='chat'?'page':undefined} title={chatTitle} disabled={navBlocked} onClick={()=>navigate('chat')}><ChatIcon/><span>{chatTitle}</span></button>
          <div className="sidebar-label">RECENT CONVERSATIONS</div>
          {recentError&&<p className="sidebar-note" role="status">{recentError}</p>}
          {recent.map(r=><button key={r.id} type="button" className="current-chat recent-chat" title={r.title} disabled={navBlocked} onClick={()=>{try{loadConversation(decodeConversation(r.content));}catch(e){setRecentError(e instanceof Error?e.message:'Cannot load conversation.');}}}><ChatIcon/><span>{r.title}</span></button>)}
          {!recent.length&&!recentError&&<p className="sidebar-note">No saved conversations yet.</p>}
          <button type="button" className="sidebar-link" disabled={navBlocked} onClick={()=>navigate('conversations')}><NavIcon name="chat"/><span>Saved conversations</span></button>
          </div>
          <div className="sidebar-footer">{messages.length>0&&<button type="button" className="voice-inline" disabled={pending||savingChat} onClick={()=>void saveChat()}>{savingChat?'Saving…':'Save conversation'}</button>}{savedNotice&&<p className="sidebar-note" role="status">{savedNotice}</p>}<p className="sidebar-note">Chats stay in this session unless you save them.</p><button ref={settingsButton} type="button" className="sidebar-settings" disabled={navBlocked} aria-haspopup="dialog" aria-controls="vaikunth-settings" onClick={openSettings}><SettingsIcon/><span>Settings</span></button><button type="button" className={'sidebar-link profile-link'+(page==='profile'?' active':'')} aria-current={page==='profile'?'page':undefined} disabled={navBlocked} onClick={()=>navigate('profile')}><NavIcon name="profile"/><span>My Profile{platformPrefs.owner_name&&<small>{platformPrefs.owner_name}</small>}</span></button></div>
        </div>
      </aside>
      {sidebarOpen&&compact&&<button type="button" className="sidebar-backdrop" aria-label="Dismiss sidebar" tabIndex={-1} onClick={closeSidebar}/>}
    <main className="main" aria-label="Chat conversation" hidden={page!=='chat'} inert={page!=='chat'||(compact&&sidebarOpen)}><div className="scroll" role="log" aria-live="polite" aria-relevant="additions text"><div className="content">
      {messages.length===0 ? <section className="welcome"><div className="glow"><Mark/></div><div className="eyebrow">YOUR PERSONAL AI</div><h1>How can I help you today?</h1><p>A space for your thoughts, questions and ideas.</p></section> : <div className="conversation">{messages.map((m,i)=><article key={i} className={'turn '+m.role}>{m.role==='assistant'&&<div className="avatar"><Mark small/></div>}<div className="turn-body"><div className="author">{m.role==='assistant'?'Vaikunth':'You'}</div><div className="bubble">{m.content}</div>{m.role==='assistant'&&<button type="button" className="voice-inline" disabled={voice.recording||voice.busy} onClick={()=>void voice.speak(m.content)}>Read aloud</button>}</div></article>)}{pending&&<article className="turn assistant"><div className="avatar"><Mark small/></div><div className="turn-body"><div className="author">Vaikunth</div><div className="thinking"><span/><span/><span/><span className="sr-only">Thinking</span></div></div></article>}</div>}
      <div ref={bottom}/></div></div>
      <div className="composer-wrap"><div className="composer-inner">{dueCount>0&&<p className="voice-message">{dueCount} due reminder(s) <button className="voice-inline" type="button" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>{setWakeOpen(false);setSetupModule('automation');setSettingsPage('platform');settingsDialog.current?.showModal();}}>Open reminders</button></p>}{savedNotice&&<p className="voice-message" role="status">{savedNotice}</p>}{platformPrefs.context_enabled&&health?.provider==='local'&&<label className="platform-context"><input type="checkbox" checked={useContext} disabled={pending} onChange={e=>setUseContext(e.target.checked)}/> Include local memory and knowledge in this chat {contextCount>0&&`· ${contextCount} references used last reply`}</label>}{wakeOpen&&<div className="voice-message"><WakeVoice initialPhrase={voice.prefs.wake_phrase} trained={voice.prefs.wake_engine==='onnx'} available={voice.prefs.wake_engine==='onnx'?!!voice.status?.engines.wake_onnx:!!voice.status?.engines.whisper&&!!voice.status?.models.some(m=>m.id===voice.prefs.stt&&m.installed)} blocked={pending||voice.recording||voice.busy||voice.speaking} mic={voice.mic} noise={voice.prefs.noise} echo={voice.prefs.echo} onActivate={()=>{setWakeOpen(false);void voice.capture(t=>setDraft(old=>(old+' '+t).trim().slice(0,12000)),'transcribe',true);}}/></div>}{health&&!health.ready&&<div className="notice" role="status">{health.detail} <button type="button" onClick={()=>void check()}>Check again</button></div>}{error&&<div className="error" role="alert">{error}</div>}<form className="composer" onSubmit={submit}><textarea ref={input} value={draft} onChange={e=>setDraft(e.target.value)} onKeyDown={onKey} placeholder="Message Vaikunth…" aria-label="Message Vaikunth" maxLength={12000} rows={2} disabled={pending}/><div className="composer-bottom"><span className="model"><span className="model-icon">✧</span> {health?.model || 'Local AI'}</span><div className="voice-composer"><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('image')}>＋ Image</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('screen')}>Screen</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('camera')}>Camera</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={openLiveVoice}>Live voice</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>setWakeOpen(x=>!x)}>{wakeOpen?'Close wake':'Wake word'}</button><button type="button" className="voice-inline" disabled={pending||voice.busy} aria-label={voice.recording?'Stop recording':'Voice dictation'} onClick={()=>voice.recording?voice.stop():void voice.capture(t=>setDraft(old=>(old+' '+t).trim().slice(0,12000)))}>{voice.recording?'■ Stop':'🎙 Dictate'}</button>{voice.speaking&&<button type="button" className="voice-inline" onClick={voice.stopPlayback}>Stop audio</button>}<button className="send" aria-label="Send message" disabled={pending||voice.recording||voice.busy||!draft.trim()} type="submit"><Arrow/></button></div></div></form>{voice.notice&&<p className="voice-muted" role="status">{voice.notice}</p>}<div className="foot">Enter to send · Shift + Enter for a new line <span>Vaikunth can make mistakes.</span></div></div></div>
    </main>{page!=='chat'&&<main id="everyday-main" className="main everyday-main" aria-label="Vaikunth workspace" tabIndex={-1} inert={compact&&sidebarOpen}><EverydayPage key={page} page={page} prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={s=>{setDraft(s);navigate('chat');}} onConversation={loadConversation} onExisting={openExisting} onNavigate={navigate} onNew={reset}/></main>}</div>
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
          </>:settingsPage==='platform'?<><button type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button><PlatformSetup key={setupModule} module={setupModule} prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={s=>{setDraft(s);settingsDialog.current?.close();}} onConversation={m=>{if(busy.current)return;if(messages.length&&!window.confirm('Replace current session with saved conversation?'))return;setMessages(m);setDraft('');setUseContext(false);setContextCount(0);settingsDialog.current?.close();}} onExisting={p=>setSettingsPage(p)}/></>:settingsPage==='vision'?<><button type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button><VisionSetup initialTab={visionStartTab} onChat={addVision} onSpeak={text=>void voice.speak(text)} onAI={()=>setSettingsPage('ai')} voice={voice}/></>:settingsPage==='voice'?<><button type="button" className="setup-back" onClick={()=>{voice.cancelCapture();setSettingsPage('setup');}}>← Back to Setup Vaikunth</button><VoiceSetup v={voice} initialTab={voiceStartTab}/></>:<>
          <button ref={setupBack} type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button>
          <AISetup onSelect={()=>void check()}/>
          </>}
        </div>
      </div>
    </dialog></div>;
}
createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>);
