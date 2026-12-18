import {useCallback,useEffect,useRef,useState} from 'react';
import type {CSSProperties,FormEvent} from 'react';
import {chatApi,ConversationDetails,emptyMeta} from './chat-workspace';
import type {ChatDocument,ChatInfo,ChatMessage,Meta} from './chat-workspace';
import {withInferenceSlot} from './inference-queue';
import {airContextConflict,chatInferencePolicy} from './chat-request-policy';
import {appendAssistantProvenance} from './chat-provenance-index';
import {AUTO_LOCAL_MODEL_CHOICE,splitModelRequest} from './model-picker-state';
import {readSplitPanePreferences,shouldClearSplitPaneDraft,splitPaneHasUnsavedChanges,writeSplitPanePreferences} from './split-pane-state';
import {cancelSplitInference,requestSplitInferenceCancellation} from './split-inference-cancel';
import {chatCancellationDisposition} from './chat-request-cancellation';
import {isSplitHistoryRevisionCurrent,SplitHistoryGate} from './split-history';
import {clearSplitDraftRecoveryId,splitDraftRecoveryAllowed,splitDraftRecoveryId,splitFolderIsProtected,shouldPersistSplitDraft} from './split-draft-recovery';
import {calculateVirtualWindow,sliceVirtualWindow} from './virtual-window';
import type {FloatingPaneGeometry} from './floating-pane-state';
import type {DockDirection} from './workspace-docking';
import {contextCitations,relatedMessageTarget} from './chat-context';
import {useDialogFocusTrap} from './dialog-focus';
import type {ContextCitation} from './chat-context';
import {canOpenActionDesk} from './action-desk-state';

function MeasuredSplitMessage({id,onMeasure,children}:{id:string;onMeasure:(id:string,height:number)=>void;children:import('react').ReactNode}){
 const row=useRef<HTMLElement|null>(null);
 useEffect(()=>{const element=row.current;if(!element||typeof ResizeObserver==='undefined')return;const observer=new ResizeObserver(()=>onMeasure(id,element.getBoundingClientRect().height));observer.observe(element);onMeasure(id,element.getBoundingClientRect().height);return()=>observer.disconnect();},[id,onMeasure]);
 return <article ref={element=>{row.current=element;}} data-virtual-row={id}>{children}</article>;
}

type Page={messages:ChatMessage[];offset:number;limit:number;total:number;has_more:boolean;revision:string};
type DockTarget={id:string;label:string};
type Props={conversationId:string;otherChats:ChatInfo[];installedModels:string[];dockTargets:DockTarget[];ratio:number;paneIndex?:number;focused:boolean;focusMode:boolean;compact:boolean;allowFloating:boolean;allowDetach:boolean;layoutStyle?:CSSProperties;floating?:FloatingPaneGeometry;onFloat:()=>void;onDock:()=>void;onDockBeside:(targetId:string,direction:DockDirection)=>void;onDetach:()=>Promise<boolean>;onMove:(x:number,y:number)=>void;onResize:(width:number,height:number)=>void;onMinimize:()=>void;onMaximize:()=>void;onRaise:()=>void;unsavedState:{current:boolean};onSelect:(id:string)=>void;onFocus:(v:boolean)=>void;onClose:()=>void;onSwap:()=>void;onPersisted:(id:string)=>void;onOpenSource:(citation:ContextCitation)=>void;onOpenActions:()=>void};
const PAGE_SIZE=50;
export function SplitChatPane({conversationId,otherChats,installedModels,dockTargets,ratio,paneIndex=0,focused,focusMode,compact,allowFloating,allowDetach,layoutStyle,floating,onFloat,onDock,onDockBeside,onDetach,onMove,onResize,onMinimize,onMaximize,onRaise,unsavedState,onSelect,onFocus,onClose,onSwap,onPersisted,onOpenSource,onOpenActions}:Props){
 const [chat,setChat]=useState<ChatDocument|null>(null),[messages,setMessages]=useState<ChatMessage[]>([]),[unsaved,setUnsaved]=useState<ChatMessage[]>([]),[total,setTotal]=useState(0),[offset,setOffset]=useState(0),[draft,setDraft]=useState(''),[draftRecoveryEnabled,setDraftRecoveryEnabled]=useState(false),[recoveryReady,setRecoveryReady]=useState(false),[draftNeedsReview,setDraftNeedsReview]=useState(false),[model,setModel]=useState(''),[providerPreference,setProviderPreference]=useState<'default'|'local'|'air'>('default'),[useContext,setUseContext]=useState(false),[contextAllowed,setContextAllowed]=useState(false),[collaborationSourceIds,setCollaborationSourceIds]=useState<string[]>([]),[collaborationSources,setCollaborationSources]=useState<Array<{id:string;title:string;updated:string;message_count:number}>>([]),[sourcePickerOpen,setSourcePickerOpen]=useState(false),[sourceLoading,setSourceLoading]=useState(false),[contextReceipts,setContextReceipts]=useState<ContextCitation[]>([]),[globalAutosave,setGlobalAutosave]=useState(false),[pending,setPending]=useState(false),[saving,setSaving]=useState(false),[paging,setPaging]=useState(false),[error,setError]=useState(''),[status,setStatus]=useState(''),[dockTargetId,setDockTargetId]=useState(''),[dockDirection,setDockDirection]=useState<DockDirection>('right');
 const sourceDialog=useDialogFocusTrap(sourcePickerOpen,()=>setSourcePickerOpen(false));
 const controller=useRef<AbortController|null>(null),activeRequest=useRef(''),requestSnapshot=useRef<{before:ChatMessage[];userId:string;text:string}|null>(null),saveKey=useRef(''),saveBatch=useRef<ChatMessage[]|null>(null),recoveryId=useRef(''),draftFlush=useRef(false),loadGeneration=useRef(0),loadedConversationId=useRef(conversationId),historyGate=useRef(new SplitHistoryGate()),list=useRef<HTMLDivElement>(null),virtualList=useRef<HTMLDivElement>(null),paneElement=useRef<HTMLElement|null>(null),scrollByConversation=useRef(new Map<string,number>()),rowHeights=useRef(new Map<string,number>());
 const [layoutVersion,setLayoutVersion]=useState(0),[virtualWindow,setVirtualWindow]=useState({start:0,end:20,top:0,bottom:0,total:0}),[paneSection,setPaneSection]=useState<'Chat'|'Files'>('Chat');
 useEffect(()=>{if(!dockTargets.some(target=>target.id===dockTargetId))setDockTargetId(dockTargets[0]?.id||'');},[dockTargets,dockTargetId]);
 useEffect(()=>{
  let live=true;
  const generation=++loadGeneration.current;
  if(shouldClearSplitPaneDraft(loadedConversationId.current,conversationId))setDraft('');
  loadedConversationId.current=conversationId;
  setPaneSection('Chat');
  recoveryId.current='';setRecoveryReady(false);setDraftNeedsReview(false);
  unsavedState.current=false;historyGate.current.switchConversation();setPaging(false);
  controller.current?.abort();controller.current=null;activeRequest.current='';setChat(null);
  rowHeights.current.clear();setVirtualWindow({start:0,end:20,top:0,bottom:0,total:0});
  setMessages([]);setUnsaved([]);setTotal(0);setOffset(0);setError('');setStatus('');setProviderPreference('default');setUseContext(false);setCollaborationSourceIds([]);setCollaborationSources([]);setSourcePickerOpen(false);setContextReceipts([]);setPending(false);
  void Promise.all([
   chatApi<ChatDocument>('/chats/'+conversationId+'?include_messages=false'),
   fetch('/api/setup/preferences',{cache:'no-store'}).then(async r=>r.ok?await r.json():{context_enabled:false}),
   chatApi<{auto_save:boolean;draft_recovery?:boolean}>('/preferences').catch(()=>({auto_save:false,draft_recovery:false})),
  ]).then(async([doc,prefs,chatPrefs])=>{
   if(!live||generation!==loadGeneration.current)return;
   const savedPrefs=readSplitPanePreferences(localStorage,conversationId);
   const initialModel=savedPrefs?.model??(doc.meta.auto_model?AUTO_LOCAL_MODEL_CHOICE:doc.meta.preferred_model??'');
   setChat(doc);setModel(initialModel);setProviderPreference(doc.meta.local_only?'local':savedPrefs?.providerPreference??(initialModel?'local':doc.meta.provider_preference||'default'));
   setUseContext(savedPrefs?.useContext??false);setContextAllowed(prefs.context_enabled===true);
   setGlobalAutosave(chatPrefs.auto_save===true);setDraftRecoveryEnabled(chatPrefs.draft_recovery===true);
   const nextOffset=Math.max(0,(doc.message_count||0)-PAGE_SIZE);
   const page=await chatApi<Page>('/chats/'+conversationId+'/messages?offset='+nextOffset+'&limit='+PAGE_SIZE);
   if(!live||generation!==loadGeneration.current)return;
   setMessages(page.messages);setOffset(page.offset);setTotal(page.total);
   if(chatPrefs.draft_recovery){
    let protectedFolder=false,unlocked=false;
    if(doc.meta.folder){
     try{const key=await chatApi<{key_protection_configured:boolean;protected?:boolean;protected_by_ancestor?:boolean;unlocked:boolean}>('/folders/'+encodeURIComponent(doc.meta.folder)+'/key-protection');protectedFolder=splitFolderIsProtected(key);unlocked=key.unlocked;}
     catch{protectedFolder=true;unlocked=false;}
    }
    if(!live||generation!==loadGeneration.current)return;
    if(splitDraftRecoveryAllowed(true,protectedFolder,unlocked)){
     const id=splitDraftRecoveryId(localStorage,conversationId,true,()=>crypto.randomUUID());
     recoveryId.current=id;
     if(id){
      try{
       const recovered=await chatApi<{content:string;conflict:boolean}>('/drafts/'+encodeURIComponent(id));
       if(!live||generation!==loadGeneration.current)return;
       const content=typeof recovered.content==='string'?recovered.content.slice(0,12000):'';
       if(content)setDraft(content);
       if(content&&recovered.conflict){setDraftNeedsReview(true);setStatus('Recovered split draft is based on an earlier conversation revision. Review it before sending.');}
      }catch(e){if(live)setStatus('Split draft recovery could not be loaded: '+(e instanceof Error?e.message:'recovery error'));}
     }else setStatus('Split draft recovery is unavailable because local browser storage could not save its recovery ID.');
    }else{
     setStatus('Unlock this protected folder before recovering a split-pane draft.');
    }
   }else{
    clearSplitDraftRecoveryId(localStorage,conversationId);
   }
   if(!live||generation!==loadGeneration.current)return;
   setRecoveryReady(true);
   requestAnimationFrame(()=>{if(!list.current)return;const saved=scrollByConversation.current.get(conversationId);list.current.scrollTop=saved??list.current.scrollHeight;});
  }).catch(e=>{if(live)setError(e instanceof Error?e.message:'Could not open this conversation.');});
  return()=>{live=false;loadGeneration.current++;draftFlush.current=false;if(list.current)scrollByConversation.current.set(conversationId,list.current.scrollTop);cancelSplitInference(activeRequest.current,controller.current,fetch,conversationId);controller.current=null;activeRequest.current='';requestSnapshot.current=null;unsavedState.current=false;};
 },[conversationId,unsavedState]);
 async function openSourcePicker(){
  if(!chat||pending||!contextAllowed)return;
  setSourcePickerOpen(true);setSourceLoading(true);setError('');
  try{const result=await chatApi<{sources:Array<{id:string;title:string;updated:string;message_count:number}>}>('/collaboration/sources?chat_id='+encodeURIComponent(chat.id));if(chat.id===conversationId)setCollaborationSources(result.sources);}
  catch(e){setError(e instanceof Error?e.message:'Could not load source conversations.');}
  finally{setSourceLoading(false);}
 }
 useEffect(()=>{
  const changed=(event:Event)=>{
   const enabled=(event as CustomEvent<unknown>).detail;
   if(typeof enabled!=='boolean')return;
   setDraftRecoveryEnabled(enabled);
   if(!enabled){
    recoveryId.current='';clearSplitDraftRecoveryId(localStorage,conversationId);setRecoveryReady(true);
    setDraftNeedsReview(false);setStatus(draft.trim()?'Draft recovery is off. This split draft remains only in memory.':'');
    return;
   }
   if(!chat)return;
   let protectedFolder=false,unlocked=false;
   const ensureId=async()=>{
    if(chat.meta.folder){
     try{const key=await chatApi<{key_protection_configured:boolean;protected?:boolean;protected_by_ancestor?:boolean;unlocked:boolean}>('/folders/'+encodeURIComponent(chat.meta.folder)+'/key-protection');protectedFolder=splitFolderIsProtected(key);unlocked=key.unlocked;}
     catch{protectedFolder=true;unlocked=false;}
    }
    if(!splitDraftRecoveryAllowed(true,protectedFolder,unlocked)){
     recoveryId.current='';setStatus('Unlock this protected folder before recovering a split-pane draft.');return;
    }
    const id=splitDraftRecoveryId(localStorage,conversationId,true,()=>crypto.randomUUID());
    recoveryId.current=id;setRecoveryReady(true);
    if(id&&draft.trim())setStatus('Split draft recovery enabled.');
    else if(!id)setStatus('Split draft recovery is unavailable because local browser storage could not save its recovery ID.');
   };
   void ensureId();
  };
  window.addEventListener('vaikunth-draft-recovery-changed',changed);
  return()=>window.removeEventListener('vaikunth-draft-recovery-changed',changed);
 },[chat?.id,chat?.meta.folder,conversationId,draft]);
 useEffect(()=>{
  if(!chat||!shouldPersistSplitDraft({enabled:draftRecoveryEnabled,ready:recoveryReady,pending,needsReview:draftNeedsReview,draftId:recoveryId.current}))return;
  const id=recoveryId.current,content=draft,revision=chat.revision,chatId=chat.id,folderId=chat.meta.folder;
  const timer=window.setTimeout(()=>{
   void chatApi('/drafts/'+encodeURIComponent(id),'PUT',{content,revision,chat_id:chatId,folder_id:folderId}).then(()=>{
    if(recoveryId.current===id&&draft===content)setStatus(content?'Split draft recovery saved.':'');
   }).catch(e=>{
    if(recoveryId.current!==id)return;
    const message=e instanceof Error?e.message:'draft save error';
    if(message.includes('Enable draft recovery')){setDraftRecoveryEnabled(false);clearSplitDraftRecoveryId(localStorage,chatId);setStatus('Draft recovery is disabled. This split draft remains only in memory.');}
    else setStatus('Split draft recovery failed: '+message);
   });
  },500);
  return()=>window.clearTimeout(timer);
 },[chat?.id,chat?.revision,chat?.meta.folder,draft,draftRecoveryEnabled,recoveryReady,draftNeedsReview,pending]);
 useEffect(()=>{if(chat)writeSplitPanePreferences(localStorage,chat.id,{model,providerPreference,useContext});},[chat?.id,model,providerPreference,useContext]);
 const unsavedChanges=splitPaneHasUnsavedChanges(unsaved.length,draft);
 async function loadOlder(){if(!chat||offset<=0)return;const token=historyGate.current.begin();if(token===null)return;const generation=loadGeneration.current,chatId=chat.id,revision=chat.revision,box=list.current,oldHeight=box?.scrollHeight||0,oldTop=box?.scrollTop||0;setPaging(true);try{const next=Math.max(0,offset-PAGE_SIZE),page=await chatApi<Page>('/chats/'+chatId+'/messages?offset='+next+'&limit='+Math.min(PAGE_SIZE,offset-next));if(generation!==loadGeneration.current||!historyGate.current.isCurrent(token))return;if(!isSplitHistoryRevisionCurrent(revision,page.revision)){setError('This conversation changed elsewhere. Close and reopen the split pane to load its latest history.');return;}setMessages(old=>[...page.messages,...old].slice(0,200));setOffset(page.offset);setTotal(page.total);requestAnimationFrame(()=>{if(generation===loadGeneration.current&&list.current)list.current.scrollTop=oldTop+(list.current.scrollHeight-oldHeight);});}catch(e){if(generation===loadGeneration.current&&historyGate.current.isCurrent(token))setError(e instanceof Error?e.message:'Could not load older messages.');}finally{if(historyGate.current.finish(token))setPaging(false);}}
 async function loadNewer(){if(!chat||offset+messages.length>=total)return;const token=historyGate.current.begin();if(token===null)return;const generation=loadGeneration.current,chatId=chat.id,revision=chat.revision;setPaging(true);try{const next=Math.min(total-PAGE_SIZE,offset+PAGE_SIZE),page=await chatApi<Page>('/chats/'+chatId+'/messages?offset='+next+'&limit='+PAGE_SIZE);if(generation!==loadGeneration.current||!historyGate.current.isCurrent(token))return;if(!isSplitHistoryRevisionCurrent(revision,page.revision)){setError('This conversation changed elsewhere. Close and reopen the split pane to load its latest history.');return;}setMessages(page.messages);setOffset(page.offset);setTotal(page.total);if(list.current)list.current.scrollTop=0;}catch(e){if(generation===loadGeneration.current&&historyGate.current.isCurrent(token))setError(e instanceof Error?e.message:'Could not load newer messages.');}finally{if(historyGate.current.finish(token))setPaging(false);}}
 async function persist(items:ChatMessage[],draftAfterSave:string){if(!chat||!items.length||saving)return;setSaving(true);setError('');if(!saveKey.current)saveKey.current=crypto.randomUUID();const batch=saveBatch.current||items;saveBatch.current=batch;const meta={...chat.meta,provenance:appendAssistantProvenance(chat.meta.provenance,batch,total)};try{const result=await chatApi<{revision:string;message_count:number;messages:ChatMessage[];meta:Meta}>('/chats/'+chat.id+'/messages/append','POST',{revision:chat.revision,expected_count:total,messages:batch,idempotency_key:saveKey.current,meta});const updated={...chat,revision:result.revision,message_count:result.message_count,meta:result.meta};setChat(updated);setMessages(old=>{const merged=new Map(old.map(m=>[m.id||crypto.randomUUID(),m]));for(const m of result.messages)merged.set(m.id||crypto.randomUUID(),m);return [...merged.values()].slice(-200);});setTotal(result.message_count);setOffset(Math.max(0,result.message_count-200));setUnsaved([]);unsavedState.current=splitPaneHasUnsavedChanges(0,draftAfterSave);saveKey.current='';saveBatch.current=null;setStatus('Saved.');onPersisted(chat.id);}catch(e){setError(e instanceof Error?e.message:'Save failed.');}finally{setSaving(false);}}
 async function submit(e:FormEvent){e.preventDefault();const text=draft.trim();if(draftNeedsReview){setStatus('Review the recovered split draft before sending it.');return;}if(collaborationSourceIds.length&&!contextAllowed){setError('Enable local context in Setup Memory before using selected source chats.');return;}if(!text||!chat||pending||draftFlush.current)return;if(airContextConflict({...chat.meta,provider_preference:providerPreference},false,false,useContext,collaborationSourceIds.length>0)){setError('Air AI cannot be used with Temporary/Local-only, Auto Local, or local-context settings. Adjust those settings or choose Local AI.');return;}
 if(draftRecoveryEnabled&&recoveryReady&&recoveryId.current){
  const id=recoveryId.current,generation=loadGeneration.current,currentChat=chat;
  draftFlush.current=true;setPending(true);setStatus('Saving split draft for recovery�');
  try{await chatApi('/drafts/'+encodeURIComponent(id),'PUT',{content:text,revision:currentChat.revision,chat_id:currentChat.id,folder_id:currentChat.meta.folder});}
  catch(e){draftFlush.current=false;setPending(false);setStatus('Could not protect the split draft before sending: '+(e instanceof Error?e.message:'draft save error'));return;}
  draftFlush.current=false;
  if(generation!==loadGeneration.current)return;
  setPending(false);
 }
 unsavedState.current=true;setDraft('');setError('');setContextReceipts([]);setStatus('Request running.');const user:ChatMessage={id:crypto.randomUUID(),created:new Date().toISOString(),role:'user',content:text};const before=unsaved;setMessages(old=>[...old,user]);setUnsaved(old=>[...old,user]);setPending(true);const requestId=crypto.randomUUID(),abort=new AbortController();controller.current=abort;activeRequest.current=requestId;requestSnapshot.current={before,userId:user.id!,text};try{const policy=chatInferencePolicy({...chat.meta,provider_preference:providerPreference},false,!!(chat.meta.folder||chat.meta.project||chat.meta.task||chat.meta.linked_files.length||chat.meta.linked_memories.length));const modelRequest=splitModelRequest(model,policy,collaborationSourceIds.length>0);const response=await withInferenceSlot(()=>fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},signal:abort.signal,body:JSON.stringify({messages:[{role:'user',content:text}],user_message_id:user.id,use_local_context:contextAllowed&&(useContext||collaborationSourceIds.length>0),workspace_chat_id:chat.id,collaboration_chat_ids:collaborationSourceIds,...policy,...modelRequest,request_id:requestId})}),abort.signal);const result=await response.json();if(activeRequest.current!==requestId||abort.signal.aborted)return;if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'The request was not accepted.');if(typeof result.reply!=='string'||!result.reply.trim())throw Error('The model returned an empty response.');const assistant:ChatMessage={id:crypto.randomUUID(),created:new Date().toISOString(),role:'assistant',content:result.reply,parent_id:user.id,provider:result.provider||'',model:result.model||model};setMessages(old=>[...old,assistant]);const pendingMessages=[...before,user,assistant];unsavedState.current=true;setUnsaved(pendingMessages);const citations=contextCitations(result.context_citations),autoModelNotice=result.auto_selected===true&&typeof result.model==='string'?'Automatically selected local model: '+result.model+'. ':'';setContextReceipts(citations);setStatus(autoModelNotice+(result.context_retrieval==='semantic'?'Semantic local context used.':result.context_retrieval==='lexical_fallback'?'Keyword context fallback used.':'Response received.'));if(chat.meta.auto_save==='always'||chat.meta.auto_save==='inherit'&&globalAutosave)await persist(pendingMessages,'');}catch(e){if(!abort.signal.aborted){setDraft(text);setMessages(old=>old.filter(m=>m.id!==user.id));setUnsaved(before);unsavedState.current=splitPaneHasUnsavedChanges(before.length,text);setError(e instanceof Error?e.message:'Inference failed.');setStatus('');}}finally{if(activeRequest.current===requestId){controller.current=null;activeRequest.current='';requestSnapshot.current=null;setPending(false);}}}
 async function cancelCurrentRequest(){const requestId=activeRequest.current,requestController=controller.current,snapshot=requestSnapshot.current;if(!requestId||!requestController||!snapshot)return;setStatus('Checking request state…');try{const state=await requestSplitInferenceCancellation(requestId,fetch,conversationId),disposition=chatCancellationDisposition(state),sameRequest=activeRequest.current===requestId;if(disposition==='abort'){if(sameRequest||!activeRequest.current){requestController.abort();setMessages(old=>old.filter(m=>m.id===snapshot.userId));setUnsaved(snapshot.before);setDraft(snapshot.text);unsavedState.current=splitPaneHasUnsavedChanges(snapshot.before.length,snapshot.text);setStatus('Request cancelled.');}return;}if(!sameRequest)return;if(disposition==='keep-response'){setStatus('The response completed before cancellation; keeping the response.');return;}setStatus(`Request is ${state}; it was not cancelled.`);}catch(e){if(activeRequest.current===requestId)setStatus(e instanceof Error?e.message:'Could not confirm cancellation. The request is still running.');}}
 const visible=[...messages,...unsaved.filter(m=>!messages.some(x=>x.id===m.id))];
 const recordRowHeight=useCallback((id:string,height:number)=>{const previous=rowHeights.current.get(id)||0;if(Math.abs(previous-height)>1){rowHeights.current.set(id,height);setLayoutVersion(version=>version+1);}},[]);
 function jumpToLatest(){const box=list.current;if(!box)return;box.scrollTo({top:box.scrollHeight,behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});}
 async function savePaneMeta(next:Meta){
  if(!chat||saving||pending)return;
  setSaving(true);setError('');
  try{
   const updated=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(chat.id)+'/organize?include_messages=false','PUT',{title:chat.title,tags:chat.tags,revision:chat.revision,meta:next});
   setChat(current=>current?.id===updated.id?{...updated,messages:current.messages}:updated);
   onPersisted(chat.id);setStatus('Files saved.');
  }catch(e){setError(e instanceof Error?e.message:'Could not save Chat file links.');}
  finally{setSaving(false);}
 }
 const refreshVirtualWindow=()=>{const box=list.current,rows=virtualList.current;if(!box||!rows)return;const ids=visible.map((m,i)=>m.id||`split-${offset+i}`),rect=rows.getBoundingClientRect(),boxRect=box.getBoundingClientRect(),origin=rect.top-boxRect.top+box.scrollTop,next=calculateVirtualWindow(ids,rowHeights.current,box.scrollTop-origin,box.clientHeight,150,360,26);setVirtualWindow(old=>old.start===next.start&&old.end===next.end&&Math.abs(old.top-next.top)<1&&Math.abs(old.bottom-next.bottom)<1?old:next);};
 useEffect(()=>{const box=list.current;if(!box)return;const observer=new ResizeObserver(refreshVirtualWindow);observer.observe(box);refreshVirtualWindow();return()=>observer.disconnect();},[conversationId,messages,unsaved,offset,layoutVersion,focused,compact]);
 useEffect(()=>{const element=paneElement.current;if(!floating||floating.minimized||floating.maximized||!element||typeof ResizeObserver==='undefined')return;let previous='';const observer=new ResizeObserver(()=>{const rect=element.getBoundingClientRect(),size=`${Math.round(rect.width)}:${Math.round(rect.height)}`;if(size!==previous){previous=size;onResize(rect.width,rect.height);}});observer.observe(element);return()=>observer.disconnect();},[floating?.x,floating?.y,floating?.width,floating?.height,floating?.minimized,floating?.maximized,conversationId,onResize]);
 return <section ref={element=>{paneElement.current=element;}} className={'split-chat-pane'+(focused?' focused':'')+(floating?' floating':'')+(floating?.minimized?' minimized':'')} data-pane-index={paneIndex} aria-label={'Split conversation '+(chat?.title||'loading')} style={floating?{position:'fixed',left:floating.x,top:floating.y,width:floating.width,height:floating.minimized?52:floating.height,zIndex:floating.zIndex,resize:floating.maximized||floating.minimized?'none':'both',overflow:'hidden',minWidth:320,minHeight:floating.minimized?52:280,'--floating-width':`${floating.width}px`} as CSSProperties:layoutStyle||{flexBasis:compact?'100%':`calc(${100-ratio}% - 9px)`}} onPointerDown={floating?onRaise:undefined} hidden={!focused&&(compact||focusMode)}>
  <header className="split-pane-header"><strong title={chat?.title}>{chat?.title||'Opening conversation…'}</strong>{floating&&<button type="button" className="split-pane-drag-handle" aria-label={'Move '+(chat?.title||'Chat window')} title="Drag to move this window" onKeyDown={event=>{const step=event.shiftKey?40:10;if(event.key==='ArrowLeft'){event.preventDefault();onMove(floating.x-step,floating.y);}else if(event.key==='ArrowRight'){event.preventDefault();onMove(floating.x+step,floating.y);}else if(event.key==='ArrowUp'){event.preventDefault();onMove(floating.x,floating.y-step);}else if(event.key==='ArrowDown'){event.preventDefault();onMove(floating.x,floating.y+step);}}} onPointerDown={event=>{event.preventDefault();const handle=event.currentTarget;handle.focus({preventScroll:true});handle.setPointerCapture(event.pointerId);const startX=event.clientX,startY=event.clientY,baseX=floating.x,baseY=floating.y;const move=(moveEvent:PointerEvent)=>onMove(baseX+moveEvent.clientX-startX,baseY+moveEvent.clientY-startY);const up=()=>{handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',up);};handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',up,{once:true});}}>↕</button>}<div>{floating&&<><button type="button" onClick={onMinimize}>{floating.minimized?'Restore':'Minimize'}</button><button type="button" onClick={onMaximize}>{floating.maximized?'Restore size':'Maximize'}</button></>}{allowDetach&&<button type="button" onClick={()=>void (async()=>{if(unsavedChanges&&!window.confirm("The detached window opens the saved conversation. Unsaved messages and draft stay here until this pane closes. Continue?"))return;if(await onDetach())onClose();})()}>Detach</button>}{floating&&dockTargets.length>0&&<><label>Dock beside <select aria-label="Dock beside conversation" value={dockTargetId} onChange={event=>setDockTargetId(event.target.value)}>{dockTargets.map(target=><option key={target.id} value={target.id}>{target.label}</option>)}</select></label><label>Position <select aria-label="Dock position" value={dockDirection} onChange={event=>setDockDirection(event.target.value as DockDirection)}><option value="left">Left</option><option value="right">Right</option><option value="top">Top</option><option value="bottom">Bottom</option></select></label><button type="button" disabled={!dockTargetId} onClick={()=>onDockBeside(dockTargetId,dockDirection)}>Dock beside</button></>}<select aria-label="Choose split conversation" value={conversationId} onChange={e=>{if(unsavedChanges&&!window.confirm('Switch this split pane with unsaved messages or draft?'))return;onSelect(e.target.value);}}>{otherChats.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}</select><button type="button" disabled={!allowFloating&&!floating} onClick={floating?onDock:onFloat}>{floating?'Dock':'Float'}</button><button type="button" onClick={()=>onFocus(!focused)}>{focused?'Show primary':'Focus pane'}</button><button type="button" onClick={()=>{if(unsavedChanges&&!window.confirm('Swap panes with unsaved messages or draft?'))return;onSwap();}}>Swap</button><button type="button" onClick={()=>{if(unsavedChanges&&!window.confirm('Close split pane with unsaved messages or draft?'))return;onClose();}}>Close</button></div></header>
  <nav className="split-pane-view-tabs" aria-label="Split conversation sections" role="tablist"><button type="button" role="tab" aria-selected={paneSection==='Chat'} onClick={()=>setPaneSection('Chat')}>Chat</button><button type="button" role="tab" aria-selected={paneSection==='Files'} disabled={!chat} onClick={()=>setPaneSection('Files')}>Files</button></nav>
  {paneSection==='Files'?<div className="split-pane-details"><ConversationDetails tab="Files" active={chat} meta={chat?.meta||emptyMeta} disabled={!chat||pending||saving} onSave={savePaneMeta} onRestored={updated=>{setChat(updated);onPersisted(updated.id);}}/>{status&&<p role="status">{status}</p>}{error&&<p className="error" role="alert">{error}</p>}</div>:<><div className="split-pane-settings"><span>{messages.length} loaded; {total} saved</span><button type="button" onClick={jumpToLatest}>Jump to latest</button><label>AI source <select aria-label="Split Chat AI source" disabled={pending||!!chat?.meta.local_only} value={providerPreference} onChange={e=>{const next=e.target.value as 'default'|'local'|'air';setProviderPreference(next);if(next!=='local')setModel('');}}><option value="default">Configured default</option><option value="air">Air AI (Gemini)</option><option value="local">Local AI</option></select></label><label>Model <select aria-label="Split chat model" disabled={pending||providerPreference!=='local'} value={model} onChange={e=>setModel(e.target.value)}><option value="">Default</option><option value={AUTO_LOCAL_MODEL_CHOICE}>Auto (best available local)</option>{[...new Set([...installedModels,...(model&&model!==AUTO_LOCAL_MODEL_CHOICE?[model]:[])])].map(name=><option key={name} value={name}>{name}</option>)}</select></label>{contextAllowed&&!chat?.meta.archived&&!chat?.meta.deleted&&(chat?.meta.folder||chat?.meta.project||chat?.meta.task)&&<label><input type="checkbox" checked={useContext} onChange={e=>setUseContext(e.target.checked)}/> Include linked context</label>}{contextAllowed&&chat&&!chat.meta.archived&&!chat.meta.deleted&&<button type="button" disabled={pending} onClick={()=>void openSourcePicker()}>Choose source chats{collaborationSourceIds.length?` (${collaborationSourceIds.length})`:''}</button>}{unsaved.length>0&&<button type="button" disabled={saving||pending} onClick={()=>void persist(unsaved,draft)}>{saving?'Saving…':'Save messages'}</button>}</div>
  {sourcePickerOpen&&<div className="workspace-source-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget)setSourcePickerOpen(false);}}><section ref={sourceDialog} tabIndex={-1} className="workspace-source-dialog" role="dialog" aria-modal="true" aria-label={'Select source conversations for '+(chat?.title||'split Chat')}><header><h2>Select source conversations</h2><button type="button" onClick={()=>setSourcePickerOpen(false)}>Close</button></header><p>Choose up to three saved chats in the same folder, project, and task scope. Only bounded excerpts from selected chats are sent to the local model.</p><button type="button" disabled={sourceLoading} onClick={()=>void openSourcePicker()}>{sourceLoading?'Loading…':'Refresh sources'}</button>{sourceLoading?<p role="status">Loading eligible source chats…</p>:<ul className="control-request-list">{collaborationSources.map(source=><li key={source.id}><label><input type="checkbox" checked={collaborationSourceIds.includes(source.id)} disabled={!collaborationSourceIds.includes(source.id)&&collaborationSourceIds.length>=3} onChange={event=>setCollaborationSourceIds(current=>event.target.checked?[...current,source.id].slice(0,3):current.filter(id=>id!==source.id))}/><span><strong>{source.title}</strong><small>{source.message_count} saved messages</small></span></label></li>)}</ul>}{!sourceLoading&&collaborationSources.length===0&&<p>No eligible saved conversations share this scope.</p>}<button type="button" onClick={()=>setSourcePickerOpen(false)}>Done ({collaborationSourceIds.length}/3 selected)</button></section></div>}
  <div className="split-pane-messages" ref={list} onScroll={e=>{scrollByConversation.current.set(conversationId,e.currentTarget.scrollTop);refreshVirtualWindow();}}>{offset>0&&<button type="button" disabled={!chat||paging} onClick={()=>void loadOlder()}>Load older messages</button>}{offset+messages.length<total&&<button type="button" disabled={!chat||paging} onClick={()=>void loadNewer()}>Load newer messages</button>}<div className="split-pane-virtual-list" ref={virtualList} role="list" aria-label="Split conversation messages">{virtualWindow.start>0&&<div className="split-pane-virtual-spacer" aria-hidden="true" style={{height:virtualWindow.top}}/>}{sliceVirtualWindow(visible,virtualWindow).map((m,j)=>{const i=virtualWindow.start+j,id=m.id||`split-${offset+i}`;return <MeasuredSplitMessage key={id} id={id} onMeasure={recordRowHeight}><div className={'split-pane-message '+m.role} role="listitem" aria-posinset={offset+i+1} aria-setsize={total}><strong>{m.role==='user'?'You':'Vaikunth'}</strong><p>{m.content}</p>{m.role==='assistant'&&m.provider&&m.model&&<small className="voice-muted">{m.provider} · {m.model}</small>}</div></MeasuredSplitMessage>;})}{virtualWindow.end<visible.length&&<div className="split-pane-virtual-spacer" aria-hidden="true" style={{height:virtualWindow.bottom}}/>}</div>{error&&<p className="error" role="alert">{error}</p>}</div>
  <footer className="split-pane-composer">{status&&<p role="status">{status}</p>}{contextReceipts.some(citation=>relatedMessageTarget(citation))&&<nav className="chat-context-sources" aria-label="Split chat source messages">{contextReceipts.map(citation=>{const target=relatedMessageTarget(citation);return target?<button type="button" key={citation.id} title={target.title} onClick={()=>onOpenSource(citation)}>Open {target.title}</button>:null;})}</nav>}{draftNeedsReview&&<button type="button" onClick={()=>{setDraftNeedsReview(false);setStatus('Recovered split draft accepted for review.');}}>Use recovered draft</button>}<form onSubmit={submit}><textarea aria-label="Split chat message" value={draft} maxLength={12000} rows={2} disabled={!chat||pending||saving} placeholder="Message this conversation?" onChange={e=>{setDraftNeedsReview(false);setDraft(e.target.value);unsavedState.current=splitPaneHasUnsavedChanges(unsaved.length,e.target.value);}}/><button type="button" disabled={!chat||!canOpenActionDesk({temporary:false,folder:chat.meta.folder,project:chat.meta.project,task:chat.meta.task,linked_files:chat.meta.linked_files,linked_memories:chat.meta.linked_memories})} title="Open local Actions for an unscoped conversation; only the action instruction is used" onClick={onOpenActions}>Actions</button><button type="submit" disabled={!chat||pending||saving||!draft.trim()||draftNeedsReview}>Send</button>{pending&&<button type="button" onClick={cancelCurrentRequest}>Cancel</button>}</form></footer></>}
 </section>;
}
