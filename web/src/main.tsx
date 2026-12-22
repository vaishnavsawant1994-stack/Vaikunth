import { StrictMode, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { getCurrentWindow } from '@tauri-apps/api/window';
import type { DragEvent as ReactDragEvent, FormEvent, KeyboardEvent, PointerEvent as ReactPointerEvent, ReactNode } from 'react';
import './styles.css';
import {useVoice, VoiceSetup} from './voice';
import {AISetup} from './ai';
import {WakeVoice} from './wake';
import {VisionSetup} from './vision';
import type {VisionTab} from './vision';
import {canDictateInChat} from './scoped-voice';
import {modules,PlatformSetup,platformApi,defaultPreferences} from './platform';
import type {ModuleId,Preferences} from './platform';
import {NavIcon,EverydayPage,navigation} from './navigation';
import type {Page} from './navigation';
import {ChatSidebar,MainNavigation,ConversationDetails,detailTabs,chatApi,emptyMeta,exportSavedMessage} from './chat-workspace';
import type {ChatDocument,ChatInfo,Meta,DetailTab} from './chat-workspace';
import {SplitChatPane} from './split-chat-pane';
import type {SplitPaneTabTransfer} from './split-chat-pane';
import {mergeSplitPaneTransferMessages,splitPaneTabTransferDisposition} from './split-pane-tab-transfer';
import {useDialogFocusTrap} from './dialog-focus';
import {MiniVaikunth} from './mini-vaikunth';
import {initialFloatingPanePosition,moveFloatingPane,resizeFloatingPane,toggleFloatingPaneMaximized,toggleFloatingPaneMinimized} from './floating-pane-state';
import type {FloatingPaneGeometry} from './floating-pane-state';
import {withInferenceSlot} from './inference-queue';
import {AUTO_LOCAL_MODEL_CHOICE,applyModelPickerChoice,modelPickerValue} from './model-picker-state';
import {canOpenSplitConversation,existingBookmarkTargetTab,hasConversationChanges,isFolderInSubtree} from './chat-state';
import {queuedAssistantProvenanceIndex} from './chat-provenance-index';
import {loadFolderScopedDraft as loadDraftContent} from './chat-recovery';
import {SerializedTaskQueue} from './draft-recovery-queue';
import {canDetachSavedChat,detachedChatDockEligible,dockedDraftsConflict,restoreDetachedChats} from './detached-chat-restore';
import {canRecoverChatDraft,canRestoreChatTab,restorableChatMeta} from './chat-persistence';
import {existingConversationTabIndex,workspaceTabAfterClose,workspaceTabFocusIndex,workspaceTabIndex,workspaceTabTabIndex} from './tab-navigation';
import {adjacentWorkspaceTabId,assignWorkspaceTabGroup,closeOtherWorkspaceTabs,closeUnpinnedWorkspaceTabs,closeWorkspaceTabGroup,duplicateWorkspaceTabView,moveWorkspaceTabGroup,orderWorkspaceTabs,readWorkspaceTabGroups,reconcileWorkspaceTabGroup,reorderWorkspaceTab as reorderTabsByPin,restorableWorkspaceTabGroups,toggleWorkspaceTabPin,workspaceTabGroupsForRestore,workspaceTabsHavePendingRequests} from './workspace-tabs';
import type {WorkspaceTabGroup} from './workspace-tabs';
import {createChatWorkspaceLayout,updateWorkspaceSplitRatios,workspaceGridForLayout,workspaceSplitNodes} from './workspace-grid';
import type {ChatArrangement} from './workspace-grid';
import {createWorkspaceExample,workspaceExamples} from './workspace-examples';
import type {WorkspaceExample} from './workspace-examples';
import {selectWorkspaceChatIds,workspaceQuickLayouts} from './workspace-quick-layouts';
import {readWorkspacePresets,writeWorkspacePresets} from './workspace-presets';
import type {WorkspacePreset} from './workspace-presets';
import {dockArrangement,dockDirectionAt,dockPanelOrder,dockTargetBounds,retainWorkspacePanelOrder} from './workspace-docking';
import type {DockDirection} from './workspace-docking';
import {collaborationSourcesForRequest,contextCitations,relatedMessageTarget} from './chat-context';
import {searchTargetPageMatches} from './chat-search-state';
import {shouldCreateInactiveOriginChat,shouldPersistFirstMessageBeforeInference,unsavedChatAutosavePayload} from './chat-autosave';
import {appendBoundedHistory} from './history-window';
import {WorkspaceCommandPalette} from './workspace-command-palette';
import {UniversalActionDesk} from './universal-action-desk';
import {installWorkspaceEventBridge} from './workspace-events';
import {canOpenActionDesk} from './action-desk-state';
import {WorkspacePanelDockControls} from './workspace-panel-dock-controls';
import {resolveWorkspaceShortcut} from './workspace-command-state';
import {announcePrivateFolderStateChange,subscribePrivateFolderStateChange} from './private-folder-events';
import {lockedFolderTabIds} from './private-workspace-lock';
import {clearSplitDraftRecoveryId} from './split-draft-recovery';
import {eligibleOpenSplitChatIds} from './workspace-split-selection';
import type {WorkspaceCommand} from './workspace-command-state';
import {calculateVirtualWindow,offsetForStableId,scrollTopForStableAnchor,scrollTopForStableId,sliceVirtualWindow} from './virtual-window';
import {canApplyAutoTitleToTab,canGenerateLocalTitle} from './chat-title-state';
import {canSaveGeneratedResponse,generatedAttachmentScope,generatedResponseFilename} from './generated-file-state';
import {isChatNavigationBlocked} from './chat-navigation-state';
import {airContextConflict,chatInferencePolicy,requiresLocalInference} from './chat-request-policy';
import {chatCancellationDisposition} from './chat-request-cancellation';
import {stopMediaSessions} from './media-session';
import {createDesktopWebSocket} from './desktop-websocket';
import {createAuthenticatedDesktopFetch} from './desktop-fetch';
import {visionSessionScopeKey} from './vision-session-scope';
import type {ContextCitation} from './chat-context';
import {canRestoreSplitConversation,clearSplitLayout,readSplitLayout,shouldRestoreSplitLayout,splitLayoutIds,writeSplitLayout,type SplitRestoreProtectionState} from './split-layout-state';
import {appendControlCentreHistory,controlCentreContextReceipt,controlCentreRequestRows,controlCentreResourceWarnings} from './workspace-control-centre';
import type {ControlCentreHistoryRow} from './workspace-control-centre';
import type {WorkspaceLayout,WorkspacePanelRef} from './workspace-layout';
import {createWorkspaceRestoreFallback,reconcileWorkspaceChatLayout,splitConversationsAfterPromotion} from './workspace-session-layout';
import {archiveVirtualWorkspace,createVirtualWorkspace,duplicateWorkspaceLayout,linkVirtualWorkspaceProject,readVirtualWorkspaceRegistry,removeVirtualWorkspace,renameVirtualWorkspace,setVirtualWorkspaceAppearance,switchVirtualWorkspace,writeVirtualWorkspaceRegistry,saveVirtualWorkspaceSession,setWorkspaceDetachedConversation,pruneWorkspaceDetachedConversations} from './virtual-workspaces';
import type {VirtualWorkspaceRegistry} from './virtual-workspaces';
import {addWorkspaceSnapshot,canRestoreSnapshotConversation,createWorkspaceSnapshot,deleteWorkspaceSnapshot,readAutomaticWorkspaceSnapshots,readWorkspaceSnapshots,upsertWorkspaceSnapshot,writeAutomaticWorkspaceSnapshots,writeWorkspaceSnapshots} from './workspace-snapshots';
import type {WorkspaceSnapshot,WorkspaceSnapshotTabRef} from './workspace-snapshots';
type DesktopRuntimeConfig = {apiBaseUrl:string;token:string;detachedChatId:string|null;detachedChatDraft:string|null;keepRemindersInTray:boolean};
function MeasuredVirtualRow({id,onMeasure,children}:{id:string;onMeasure:(id:string,height:number)=>void;children:ReactNode}){
  const ref=useRef<HTMLDivElement>(null);
  useEffect(()=>{const node=ref.current;if(!node)return;const measure=()=>onMeasure(id,node.getBoundingClientRect().height);measure();const observer=new ResizeObserver(measure);observer.observe(node);return()=>observer.disconnect();},[id,onMeasure]);
  return <div ref={ref} className="virtual-message-row" data-virtual-row={id}>{children}</div>;
}
function virtualListOrigin(box:HTMLElement,list:HTMLElement){
  const paddingTop=Number.parseFloat(getComputedStyle(list).paddingTop)||0;
  return list.getBoundingClientRect().top-box.getBoundingClientRect().top+box.scrollTop+paddingTop;
}

let desktopShell=false;
let detachedChatId:string|null=null;
let detachedChatDraft:{chatId:string;content:string}|null=null;
let desktopKeepRemindersInTray=false;
let desktopRestoreNotice:string|null=null;
function reportDesktopRestoreNotice(message:string){desktopRestoreNotice=message;window.dispatchEvent(new CustomEvent('vaikunth-detached-chat-restore-notice'));}
async function acknowledgeDetachedChatDraft(chatId:string){
  if(!desktopShell||detachedChatDraft?.chatId!==chatId)return;
  try{
    const {invoke}=await import('@tauri-apps/api/core');
    await invoke('desktop_ack_detached_chat_draft',{chatId});
    detachedChatDraft=null;
  }catch{/* Keep the native copy until the detached WebView confirms ownership. */}
}
async function installDesktopBridge(){
  const {isTauri,invoke}=await import('@tauri-apps/api/core');
  if(!isTauri())return;
  desktopShell=true;
  const config=await invoke<DesktopRuntimeConfig>('desktop_runtime_config');
  detachedChatId=config.detachedChatId;
  detachedChatDraft=config.detachedChatId&&config.detachedChatDraft?{chatId:config.detachedChatId,content:config.detachedChatDraft}:null;
  desktopKeepRemindersInTray=config.keepRemindersInTray;
  window.__vaikunthOpenDesktopWebSocket=(path)=>createDesktopWebSocket(config.apiBaseUrl,config.token,path);
  window.fetch=createAuthenticatedDesktopFetch(config.apiBaseUrl,config.token,window.fetch.bind(window));
  const {listen}=await import('@tauri-apps/api/event');
  await listen<string>('desktop-action',event=>window.dispatchEvent(new CustomEvent('vaikunth-desktop-action',{detail:event.payload})));
  await listen<{chat_id:string;draft:string}>('desktop-dock-chat',event=>window.dispatchEvent(new CustomEvent('vaikunth-desktop-dock-chat',{detail:event.payload})));
}
async function sendDesktopTestNotification(){
  if(!desktopShell)throw Error('This capability is available in Vaikunth Desktop.');
  const {isPermissionGranted,requestPermission}=await import('@tauri-apps/plugin-notification');
  let granted=await isPermissionGranted();
  if(!granted)granted=(await requestPermission())==='granted';
  if(!granted)throw Error('Windows notification permission was not granted.');
  const {invoke}=await import('@tauri-apps/api/core');
  await invoke('desktop_notify',{title:'Vaikunth Desktop',body:'Desktop notification test. No conversation content is included.'});
}
async function saveKeepRemindersInTray(enabled:boolean){
  if(!desktopShell)throw Error('This capability is available in Vaikunth Desktop.');
  const {invoke}=await import('@tauri-apps/api/core');
  await invoke('desktop_set_keep_reminders_in_tray',{enabled});
  desktopKeepRemindersInTray=enabled;
}
async function deliverReminderNotification(kind:'reminder'|'timer'|'alarm'|'calendar_event'='reminder'){
  const body=kind==='alarm'?'An alarm is due. Open Vaikunth to dismiss it.':kind==='timer'?'A timer is finished. Open Vaikunth to dismiss it.':kind==='calendar_event'?'A calendar event is due. Open Vaikunth to view it.':'A reminder is due. Open Vaikunth to view it.';
  const title=kind==='alarm'?'Vaikunth alarm':kind==='timer'?'Vaikunth timer':kind==='calendar_event'?'Vaikunth calendar event':'Vaikunth reminder';
  if(desktopShell){
    const {isPermissionGranted}=await import('@tauri-apps/plugin-notification');
    if(!await isPermissionGranted())return false;
    const {invoke}=await import('@tauri-apps/api/core');
    await invoke('desktop_notify',{title,body});
    return true;
  }
  if(!('Notification' in window)||Notification.permission!=='granted')return false;
  new Notification(title,{body});
  return true;
}
async function requestReminderNotificationPermission(){
  if(desktopShell){
    const {isPermissionGranted,requestPermission}=await import('@tauri-apps/plugin-notification');
    if(await isPermissionGranted())return true;
    return (await requestPermission())==='granted';
  }
  if(!('Notification' in window))return false;
  if(Notification.permission==='granted')return true;
  return (await Notification.requestPermission())==='granted';
}
await installDesktopBridge();

type Message = { id?:string;created?:string;parent_id?:string;provider?:string;model?:string;role: 'user' | 'assistant'; content: string };
type WorkspaceProjectOption={id:string;title:string;status?:string};
const HISTORY_WINDOW=200;
type WorkspaceTab={id:string;workspaceId?:string;recoveryId:string;unread?:boolean;title:string;chat:ChatDocument|null;messages:Message[];meta:Meta;temporary:boolean;pinned:boolean;groupId:string;draft:string;useContext:boolean;collaborationSourceIds:string[];detailTab:DetailTab;page:Page;chatPanel:boolean;historyOffset:number;historyTotal:number;historySnapshot:Message[];error:string;savedNotice:string;contextPreview:string;contextCitations:ContextCitation[];contextCount:number;scrollTop:number;createKey:string;appendKey:string};
type QueuedInference={requestId:string;tabId:string;text:string;before:Message[];next:Message[];meta:Meta;useContext:boolean;collaborationSourceIds:string[];chat:ChatDocument|null;folder:string;localOnly:boolean;protectedChat:boolean;model:string;provider:string;temporary:boolean;historyTotal:number;regenerate:boolean;continueEdited:boolean;autoSave:boolean;queuedAt:number};
type RunningInferenceSnapshot={tabId:string;requestId:string;chatId:string;before:Message[];draft:string;model:string;provider:string;startedAt:number};
type RestorableTab={id:string;workspaceId?:string;chatId:string;recoveryId:string;pinned?:boolean;groupId?:string;meta?:Partial<Meta>;useContext:boolean;detailTab:DetailTab;scrollTop:number;hasDraft:boolean};
function emptyWorkspaceTab(id:string,folder='',temporary=false,preferredModel=''):WorkspaceTab{return{id,recoveryId:id,title:'New conversation',chat:null,messages:[],meta:{...emptyMeta,folder,preferred_model:preferredModel,local_only:temporary||!!folder},temporary,pinned:false,groupId:'',draft:'',useContext:false,collaborationSourceIds:[],detailTab:'Chat',page:'chat',chatPanel:true,historyOffset:0,historyTotal:0,historySnapshot:[],error:'',savedNotice:'',contextPreview:'',contextCitations:[],contextCount:0,scrollTop:0,createKey:'',appendKey:''};}
function formatContextReceipt(result:{context_sources?:unknown;context_citations?:unknown;context_retrieval?:unknown;context_window_messages?:unknown;context_profile_included?:unknown},fallbackMessageCount:number):string{const sources=Array.isArray(result.context_citations)?result.context_citations.filter((item):item is {id?:string;title?:string;kind?:string}=>!!item&&typeof item==='object'):[];const retrieval=typeof result.context_retrieval==='string'?result.context_retrieval:'none';const messageCount=Number.isInteger(result.context_window_messages)?result.context_window_messages as number:fallbackMessageCount;const lines=[`Server context receipt · ${messageCount} conversation messages · ${retrieval} retrieval`];if(result.context_profile_included===true)lines.push('Local profile and personalization preferences were included.');if(sources.length)lines.push(...sources.map(source=>`• ${source.kind||'reference'}: ${source.title||'Untitled'} [${source.id||'source ID unavailable'}]`));else lines.push('No additional memory, knowledge, folder, project, task, or cross-chat records were selected.');return lines.join('\n');}
type Health = { ready: boolean; model: string; detail: string; provider?:string };
type ControlRuntimeSnapshot={
  ai:{selected?:{provider?:string;model?:string};installed?:Array<{name?:string;model?:string}>;ollama_online?:boolean;local_readiness?:{selected_model_installed?:boolean;selected_model_fits_memory?:boolean;eligible_local_model?:string|null;available_ram_bytes?:number|null};scheduler?:{limit:number;active:number;queued:number};hardware?:{os?:string;cpu_threads?:number|null;ram_bytes?:number|null;available_ram_bytes?:number|null;free_bytes?:number}};
  setup:{hardware?:{gpu_utility_available?:boolean}};
};
function formatRuntimeGiB(value:number|null|undefined){return typeof value==='number'&&Number.isFinite(value)&&value>=0?`${(value/1024**3).toFixed(1)} GB`:'Not reported';}

function Mark({ small = false }: { small?: boolean }) {
  return <svg className={small ? 'mark small' : 'mark'} viewBox="0 0 64 64" fill="none" aria-hidden="true"><circle cx="32" cy="32" r="29" stroke="currentColor" strokeOpacity=".24"/><circle cx="32" cy="32" r="20" stroke="currentColor" strokeOpacity=".4"/><ellipse cx="32" cy="32" rx="12" ry="25" transform="rotate(40 32 32)" stroke="currentColor" strokeOpacity=".75"/><ellipse cx="32" cy="32" rx="12" ry="25" transform="rotate(-40 32 32)" stroke="currentColor" strokeOpacity=".75"/><path d="M32 15 37 27 49 32 37 37 32 49 27 37 15 32 27 27Z" fill="currentColor" fillOpacity=".12" stroke="currentColor"/><circle cx="32" cy="32" r="3" fill="currentColor"/></svg>;
}
function Arrow(){return <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6"/></svg>}
function MenuIcon() {return <svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16"/></svg>}
function ChatIcon() {return <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.5-3.5a7.5 7.5 0 1 1 13.5-4Z"/></svg>}
function SettingsIcon() {return <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10.3 3h3.4l.6 2.5 2 .9 2.3-1.3 2.4 2.4-1.3 2.3.9 2 2.4.6v3.4l-2.4.6-.9 2 1.3 2.3-2.4 2.4-2.3-1.3-2 .9-.6 2.3h-3.4l-.6-2.3-2-.9-2.3 1.3L3 20.7l1.3-2.3-.9-2L1 15.8v-3.4l2.4-.6.9-2L3 7.5l2.4-2.4 2.3 1.3 2-.9.6-2.5Z" transform="translate(1 0) scale(.91)"/><circle cx="12" cy="12" r="3"/></svg>}
function App() {
  const voice=useVoice();
  useEffect(()=>installWorkspaceEventBridge(),[]);
  const [virtualWorkspaceRegistry,setVirtualWorkspaceRegistry]=useState<VirtualWorkspaceRegistry>(()=>readVirtualWorkspaceRegistry(localStorage));
  const [selectedArchivedWorkspaceId,setSelectedArchivedWorkspaceId]=useState('');
  const [workspaceProjectOptions,setWorkspaceProjectOptions]=useState<WorkspaceProjectOption[]>([]);
  const [workspaceProjectLoadFailed,setWorkspaceProjectLoadFailed]=useState(false);
  useEffect(()=>{let alive=true;const refresh=async()=>{try{const result=await platformApi('/records?module=workspace&kind=project&limit=300') as {records:WorkspaceProjectOption[]};if(alive){setWorkspaceProjectOptions(Array.isArray(result.records)?result.records.filter(project=>project.status!=='archived'):[]);setWorkspaceProjectLoadFailed(false);}}catch{if(alive)setWorkspaceProjectLoadFailed(true);}};void refresh();window.addEventListener('vaikunth:records-changed',refresh);return()=>{alive=false;window.removeEventListener('vaikunth:records-changed',refresh);};},[]);
  const [workspaceSnapshots,setWorkspaceSnapshots]=useState<WorkspaceSnapshot[]>(()=>readWorkspaceSnapshots(localStorage));
  const [automaticWorkspaceSnapshots,setAutomaticWorkspaceSnapshots]=useState(()=>readAutomaticWorkspaceSnapshots(localStorage));
  const [selectedWorkspaceSnapshotId,setSelectedWorkspaceSnapshotId]=useState('');
  const pendingSnapshotRestore=useRef('');
  const snapshotRestoreInFlight=useRef(false);
  const activeVirtualWorkspace=virtualWorkspaceRegistry.workspaces.find(workspace=>workspace.id===virtualWorkspaceRegistry.activeWorkspaceId)!;
  const archivedVirtualWorkspaces=virtualWorkspaceRegistry.workspaces.filter(workspace=>workspace.archived);
  const [wakeOpen,setWakeOpen]=useState(false);
  const visionSpeakAfterClose=useRef<string|null>(null);
  const [visionStartTab,setVisionStartTab]=useState<VisionTab>('local');
  const [voiceStartTab,setVoiceStartTab]=useState<'local'|'live'>('local');
  const [sidebarOpen,setSidebarOpen] = useState(false);
  const [tabs,setTabs]=useState<WorkspaceTab[]>(()=>{const first=emptyWorkspaceTab(crypto.randomUUID());first.recoveryId='new';first.workspaceId=activeVirtualWorkspace.id;return [first];});
  const [tabGroups,setTabGroups]=useState<WorkspaceTabGroup[]>(()=>readWorkspaceTabGroups(activeVirtualWorkspace.tabGroups));
  const [selectedTabGroupId,setSelectedTabGroupId]=useState('');
  const [splitChatId,setSplitChatId]=useState('');
  const [extraSplitChatIds,setExtraSplitChatIds]=useState<string[]>([]);
  const splitChatIds=splitChatId?[splitChatId,...extraSplitChatIds].slice(0,8):[];
  const splitChatIdsRef=useRef(splitChatIds);
  splitChatIdsRef.current=splitChatIds;
  const [supportWorkspacePanels,setSupportWorkspacePanels]=useState<Array<{id:string;kind:'files'|'tasks'|'memory'|'knowledge'|'notes'|'activity'|'control-centre';page?:Page}>>([]);
  const splitUnsavedState=useRef(false);
  const splitUnsavedStates=useRef(new Map<string,{current:boolean}>());
  const [splitRatio,setSplitRatio]=useState(52);
  const [splitFocus,setSplitFocus]=useState(false);
  const [focusedSplitChatId,setFocusedSplitChatId]=useState('');
  const [activeTabId,setActiveTabId]=useState(()=>tabs[0].id);
  const activeTabIdRef=useRef(activeTabId);
  activeTabIdRef.current=activeTabId;
  const tabsRef=useRef(tabs);
  tabsRef.current=tabs;
  const workspaceTabsRef=useRef(new Map<string,WorkspaceTab[]>([[activeVirtualWorkspace.id,tabs]]));
  const [closedTabs,setClosedTabs]=useState<WorkspaceTab[]>([]);
  const closedTabsRef=useRef(closedTabs);
  closedTabsRef.current=closedTabs;
  const [restoreTabs,setRestoreTabs]=useState(false);
  const [restorePreferencesLoaded,setRestorePreferencesLoaded]=useState(false);
  const [splitRestoreReady,setSplitRestoreReady]=useState(false);
  const detachedChatRestoreStarted=useRef(false);
  const dockedConversationHandler=useRef<(chat:ChatDocument,draft?:string)=>void>(()=>{});
  const pendingDockedChats=useRef(new Map<string,{chat:ChatDocument;draft:string}>());
  const restoreStarted=useRef(false);
  const protectedFoldersForRestore=useRef(new Map<string,{value:boolean;checkedAt:number}>());
  const tabRestoreWriteGeneration=useRef(0);
  const [queuedRequests,setQueuedRequests]=useState<QueuedInference[]>([]);
  const [controlRequestHistory,setControlRequestHistory]=useState<ControlCentreHistoryRow[]>([]);
  const [controlNow,setControlNow]=useState(()=>Date.now());
  const [health,setHealth] = useState<Health | null>(null);
  const queuedRequestsRef=useRef(queuedRequests);
  queuedRequestsRef.current=queuedRequests;
  const draftRecoveryQueue=useRef(new SerializedTaskQueue());
  const restoreScrollTop=useRef<number|null>(null);
  const draggedTab=useRef('');
  const runningTab=useRef('');
  const runningRequestId=useRef('');
  const runningController=useRef<AbortController|null>(null);
  const runningSnapshot=useRef<RunningInferenceSnapshot|null>(null);
  const cancelledRequestIds=useRef(new Set<string>());
  const [chatPanel,setChatPanel]=useState(false);
  const [activeChat,setActiveChat]=useState<ChatDocument|null>(null);
  const workspacePaneCapacity=Math.min(Math.max(1,9-supportWorkspacePanels.length),1+new Set(tabs.filter(tab=>tab.chat&&!tab.chat.meta.archived&&!tab.chat.meta.deleted&&tab.chat.id!==activeChat?.id).map(tab=>tab.chat!.id)).size);
  const [newMeta,setNewMeta]=useState<Meta>(emptyMeta);
  const [temporary,setTemporary]=useState(false);
  const [workspaceArrangement,setWorkspaceArrangement]=useState<ChatArrangement>('balanced');
  const [workspaceLayoutOverride,setWorkspaceLayoutOverride]=useState<WorkspaceLayout|null>(null);
  const [workspacePanelOrder,setWorkspacePanelOrder]=useState<string[]>([]);
  const [workspaceDraggedPanelId,setWorkspaceDraggedPanelId]=useState('');
  const [workspaceDropPreview,setWorkspaceDropPreview]=useState<{panelId:string;direction:DockDirection}|null>(null);
  const workspacePointerDrag=useRef<{pointerId:number;sourceId:string;targetId:string;direction:DockDirection|null}|null>(null);
  const [workspaceSplitRatios,setWorkspaceSplitRatios]=useState<Record<string,number>>({});
  const [workspacePresets,setWorkspacePresets]=useState<WorkspacePreset[]>(()=>{try{return readWorkspacePresets(localStorage);}catch{return [];}});
  const [selectedWorkspacePresetId,setSelectedWorkspacePresetId]=useState('');
  const [selectedWorkspaceExampleId,setSelectedWorkspaceExampleId]=useState<WorkspaceExample['id']>('development');
  const [floatingSplitPanes,setFloatingSplitPanes]=useState<Record<string,FloatingPaneGeometry>>({});
  const nextFloatingZ=useRef(100);
  const primaryWorkspacePanelId=`primary-${activeTabId}`;
  const workspacePanels=useMemo(()=>retainWorkspacePanelOrder([
    {id:primaryWorkspacePanelId,kind:'chat' as const,...(activeChat?.id?{conversationId:activeChat.id}:{}),...(temporary?{temporary:true as const}:{})},
    ...splitChatIds.map(id=>({id:`split-${id}`,kind:'chat' as const,conversationId:id})),
    ...supportWorkspacePanels.map(({id,kind})=>({id,kind})),
  ],workspacePanelOrder),[primaryWorkspacePanelId,activeChat?.id,temporary,splitChatId,extraSplitChatIds,workspacePanelOrder,supportWorkspacePanels]);
  const baseWorkspaceLayout=useMemo(()=>{if(workspaceLayoutOverride){const expected=new Set(workspacePanels.map(panel=>panel.id)),actual=new Set<string>();const visit=(node:WorkspaceLayout['root'])=>{if(node.type==='group'){node.panels.forEach(panel=>actual.add(panel.id));return;}visit(node.first);visit(node.second);};visit(workspaceLayoutOverride.root);if(expected.size===actual.size&&[...expected].every(id=>actual.has(id)))return workspaceLayoutOverride;}return createChatWorkspaceLayout(workspacePanels,workspaceArrangement);},[workspacePanels,workspaceArrangement,workspaceLayoutOverride]);
  const activeWorkspaceLayout=useMemo(()=>updateWorkspaceSplitRatios(baseWorkspaceLayout,workspaceSplitRatios),[baseWorkspaceLayout,workspaceSplitRatios]);
  const workspaceGrid=useMemo(()=>workspaceGridForLayout(activeWorkspaceLayout),[activeWorkspaceLayout]);
  const floatingSplitCount=Object.values(floatingSplitPanes).filter(pane=>!pane.minimized).length;
  const activeWorkspaceSplits=useMemo(()=>workspaceSplitNodes(activeWorkspaceLayout),[activeWorkspaceLayout]);
  const controlRequests=controlCentreRequestRows(
    runningSnapshot.current?{requestId:runningSnapshot.current.requestId,tabId:runningSnapshot.current.tabId,model:runningSnapshot.current.model,provider:runningSnapshot.current.provider,startedAt:runningSnapshot.current.startedAt}:null,
    queuedRequests.map(job=>({requestId:job.requestId,tabId:job.tabId,model:job.model||job.meta.preferred_model||(job.meta.auto_model?'Automatic local selection (pending)':health?.model||'Default model (runtime selection pending)'),provider:job.provider,queuedAt:job.queuedAt})),
    tabs,
    controlNow,
  );
  function recordControlRequest(row:ControlCentreHistoryRow){
    const needsEligibility=(row.state==='failed'||row.state==='cancelled')&&!!row.conversationId;
    const initial={...row,retryEligibility:needsEligibility?'checking' as const:'not eligible' as const};
    setControlRequestHistory(history=>appendControlCentreHistory(history,initial));
    if(!needsEligibility||!row.conversationId)return;
    const path='/chats/'+encodeURIComponent(row.conversationId)+'/requests?metadata_only=true';
    void chatApi<{requests:Array<{request_id:string;retryable:boolean;model:string;provider:string}>}>(path).then(({requests})=>{
      const saved=requests.find(item=>item.request_id===row.requestId);
      setControlRequestHistory(history=>history.map(item=>item.requestId!==row.requestId?item:{...item,retryEligibility:saved?.retryable?'eligible':'not eligible',...(saved?.model?{model:saved.model}:{}),...(saved?.provider?{provider:saved.provider}:{})}));
    }).catch(()=>setControlRequestHistory(history=>history.map(item=>item.requestId===row.requestId?{...item,retryEligibility:'unknown'}:item)));
  }
  function focusControlRequest(request:ControlCentreHistoryRow,openActivity=false){
    const openTab=tabsRef.current.find(tab=>tab.id===request.tabId);
    if(openTab){if(openActivity)updateWorkspaceTab(openTab.id,{detailTab:'Activity'});if(openTab.id===activeTabIdRef.current){if(openActivity)setDetailTab('Activity');return;}switchTab(openTab.id);return;}
    if(!request.conversationId){setSavedNotice('The originating unsaved Chat is no longer open.');return;}
    if(navigationBlocked||saveInFlight.current){setSavedNotice('Finish the active save or request before opening another conversation.');return;}
    const generation=historyRequest.current,workspaceId=activeVirtualWorkspace.id;
    void chatApi<ChatDocument>('/chats/'+encodeURIComponent(request.conversationId)+'?include_messages=false').then(chat=>{if(generation!==historyRequest.current||workspaceId!==activeVirtualWorkspace.id)return;const existing=tabsRef.current.find(tab=>tab.chat?.id===chat.id);if(existing){if(openActivity)updateWorkspaceTab(existing.id,{detailTab:'Activity'});if(existing.id===activeTabIdRef.current){if(openActivity)setDetailTab('Activity');}else switchTab(existing.id);return;}createWorkspaceTab();void applyDocument(chat).then(()=>{if(openActivity)setDetailTab('Activity');});}).catch(error=>setSavedNotice('The originating Chat could not be opened: '+(error instanceof Error?error.message:'request failed')));
  }
  useEffect(()=>{try{writeWorkspacePresets(localStorage,workspacePresets);}catch{/* Workspace presets are optional when browser storage is unavailable. */}},[workspacePresets]);
  useEffect(()=>{const clamp=()=>setFloatingSplitPanes(current=>Object.keys(current).length?Object.fromEntries(Object.entries(current).map(([id,pane])=>{const width=Math.min(pane.width,window.innerWidth),height=Math.min(pane.height,window.innerHeight);return [id,{...pane,width,height,x:Math.max(0,Math.min(window.innerWidth-width,pane.x)),y:Math.max(0,Math.min(window.innerHeight-height,pane.y))}];})):current);window.addEventListener('resize',clamp);return()=>window.removeEventListener('resize',clamp);},[]);
  function floatSplitPane(id:string){
    setFloatingSplitPanes(current=>{if(current[id])return current;const position=initialFloatingPanePosition(Object.keys(current).length,{width:window.innerWidth,height:window.innerHeight});return {...current,[id]:{...position,zIndex:++nextFloatingZ.current,minimized:false,maximized:false}};});
  }
  // Dashboard overlays retain their keyed SplitChatPane instance. Dock/focus
  // returns to Chat instead of hiding the user's conversation and draft.
  function showChatForFloatingAction(){
    if(page==='chat')return true;
    if(navigationBlocked){setSavedNotice('Finish the active capture or save before returning to Chat.');return false;}
    navigate('chat');return true;
  }
  function dockSplitPane(id:string){if(!showChatForFloatingAction())return false;setFloatingSplitPanes(current=>{const next={...current};delete next[id];return next;});return true;}
  function dockSplitPaneBeside(id:string,targetPanelId:string,direction:DockDirection){
    try{
      const order=dockPanelOrder(workspacePanels.map(panel=>panel.id),`split-${id}`,targetPanelId,direction);
      // The pane remains keyed by its conversation ID in the same React tree; its local draft,
      // loaded pages, scroll anchor, and request lifecycle stay attached while grid placement changes.
      if(!dockSplitPane(id))return;setWorkspaceLayoutOverride(null);setWorkspacePanelOrder(order);setWorkspaceArrangement(dockArrangement(direction));setWorkspaceSplitRatios({});
    }catch(error){setSavedNotice('Could not dock this pane: '+(error instanceof Error?error.message:'invalid destination'));}
  }
  function dockWorkspacePanelBeside(id:string,targetPanelId:string,direction:DockDirection){
    try{
      const order=dockPanelOrder(workspacePanels.map(panel=>panel.id),id,targetPanelId,direction);
      setWorkspaceLayoutOverride(null);setWorkspacePanelOrder(order);setWorkspaceArrangement(dockArrangement(direction));setWorkspaceSplitRatios({});
      setSavedNotice('Workspace panel docked '+direction+'.');
    }catch(error){setSavedNotice('Could not dock this panel: '+(error instanceof Error?error.message:'invalid destination'));}
  }
  function workspacePanelDragStart(event:ReactDragEvent<HTMLElement>,panelId:string){
    if(!workspacePanels.some(panel=>panel.id===panelId)){event.preventDefault();return;}
    event.dataTransfer.setData('application/x-vaikunth-workspace-panel',panelId);event.dataTransfer.effectAllowed='move';setWorkspaceDraggedPanelId(panelId);setWorkspaceDropPreview(null);
  }
  function workspacePanelDragOver(event:ReactDragEvent<HTMLElement>,targetPanelId:string){
    if(!workspaceDraggedPanelId||workspaceDraggedPanelId===targetPanelId)return;
    event.preventDefault();event.dataTransfer.dropEffect='move';
    const direction=dockDirectionAt(event.currentTarget.getBoundingClientRect(),event.clientX,event.clientY);
    setWorkspaceDropPreview(current=>current?.panelId===targetPanelId&&current.direction===direction?current:{panelId:targetPanelId,direction});
  }
  function workspacePanelDrop(event:ReactDragEvent<HTMLElement>,targetPanelId:string){
    const sourceId=event.dataTransfer.getData('application/x-vaikunth-workspace-panel'),preview=workspaceDropPreview;
    if(!sourceId||sourceId===targetPanelId){setWorkspaceDraggedPanelId('');setWorkspaceDropPreview(null);return;}
    event.preventDefault();const direction=preview?.panelId===targetPanelId?preview.direction:'right';dockWorkspacePanelBeside(sourceId,targetPanelId,direction);setWorkspaceDraggedPanelId('');setWorkspaceDropPreview(null);
  }
  function workspacePanelDragEnd(){setWorkspaceDraggedPanelId('');setWorkspaceDropPreview(null);}
  function workspacePanelPointerDown(event:ReactPointerEvent<HTMLButtonElement>,panelId:string){
    if((event.pointerType!=='touch'&&event.pointerType!=='pen')||event.button!==0)return;
    if(!supportWorkspacePanels.some(panel=>panel.id===panelId)){setSavedNotice('That panel is no longer active.');return;}
    event.preventDefault();event.currentTarget.setPointerCapture(event.pointerId);
    workspacePointerDrag.current={pointerId:event.pointerId,sourceId:panelId,targetId:'',direction:null};
    setWorkspaceDraggedPanelId(panelId);setWorkspaceDropPreview(null);
  }
  function workspacePanelPointerMove(event:ReactPointerEvent<HTMLButtonElement>){
    const drag=workspacePointerDrag.current;if(!drag||drag.pointerId!==event.pointerId)return;
    const target= document.elementFromPoint(event.clientX,event.clientY)?.closest<HTMLElement>('[data-workspace-panel-id]');
    const targetId=target?.dataset.workspacePanelId||'';
    if(!target||!targetId||targetId===drag.sourceId||!workspacePanels.some(panel=>panel.id===targetId)){
      drag.targetId='';drag.direction=null;setWorkspaceDropPreview(null);return;
    }
    try{
      const bounds=dockTargetBounds(target.getBoundingClientRect(),target.querySelector<HTMLElement>('.split-chat-pane')?.getBoundingClientRect());
      const direction=dockDirectionAt(bounds,event.clientX,event.clientY);
      drag.targetId=targetId;drag.direction=direction;
      setWorkspaceDropPreview(current=>current?.panelId===targetId&&current.direction===direction?current:{panelId:targetId,direction});
    }catch{drag.targetId='';drag.direction=null;setWorkspaceDropPreview(null);}
  }
  function workspacePanelPointerUp(event:ReactPointerEvent<HTMLButtonElement>){
    const drag=workspacePointerDrag.current;if(!drag||drag.pointerId!==event.pointerId)return;
    workspacePointerDrag.current=null;
    if(event.currentTarget.hasPointerCapture(event.pointerId))event.currentTarget.releasePointerCapture(event.pointerId);
    if(drag.targetId&&drag.direction&&workspacePanels.some(panel=>panel.id===drag.targetId))dockWorkspacePanelBeside(drag.sourceId,drag.targetId,drag.direction);
    else setSavedNotice('Choose a different visible panel edge to dock beside.');
    setWorkspaceDraggedPanelId('');setWorkspaceDropPreview(null);
  }
  function workspacePanelPointerCancel(event:ReactPointerEvent<HTMLButtonElement>){
    if(workspacePointerDrag.current?.pointerId!==event.pointerId)return;
    workspacePointerDrag.current=null;setWorkspaceDraggedPanelId('');setWorkspaceDropPreview(null);setSavedNotice('Dock cancelled. The panel stayed in its original place.');
  }
  function workspacePanelDragKeyDown(event:KeyboardEvent<HTMLElement>){
    if(event.key==='Escape'&&workspaceDraggedPanelId){event.preventDefault();workspacePanelDragEnd();setSavedNotice('Dock cancelled. The panel stayed in its original place.');}
  }
  function addWorkspaceModulePanel(kind:'files'|'tasks'|'memory'|'knowledge'|'notes'|'activity'|'control-centre'){
    if(workspacePanels.length>=9&&!supportWorkspacePanels.some(panel=>panel.kind===kind)){setSavedNotice('A workspace can show up to nine panels. Close or remove one before adding another.');return;}
    const existing=supportWorkspacePanels.find(panel=>panel.kind===kind);
    if(existing){setWorkspacePanelOrder(order=>[...order.filter(id=>id!==existing.id),existing.id]);return;}
    const id=`module-${kind}-${crypto.randomUUID()}`;
    const panelPage:Page|undefined=kind==='files'?'files':kind==='tasks'?'tasks':kind==='memory'||kind==='knowledge'?kind:undefined;
    setSupportWorkspacePanels(current=>[...current,{id,kind,...(panelPage?{page:panelPage}:{})}]);
    setWorkspacePanelOrder(order=>[...order,id]);
  }
  function supportPanelsFromLayout(panels:WorkspacePanelRef[]){
    return panels.filter(panel=>panel.kind!=='chat').map(panel=>({id:panel.id,kind:panel.kind as 'files'|'tasks'|'memory'|'knowledge'|'notes'|'activity'|'control-centre',...(['files','tasks','memory','knowledge'].includes(panel.kind)?{page:panel.kind as Page}:{})}));
  }
  function closeWorkspaceModulePanel(id:string){
    if(!window.confirm('Close this module panel? Unsaved form fields in it will be discarded.'))return;
    setSupportWorkspacePanels(current=>current.filter(panel=>panel.id!==id));
    setWorkspacePanelOrder(current=>current.filter(panelId=>panelId!==id));
  }
  function moveFloatingSplitPane(id:string,x:number,y:number){setFloatingSplitPanes(current=>{const pane=current[id];return pane?{...current,[id]:moveFloatingPane(pane,x,y,{width:window.innerWidth,height:window.innerHeight})}:current;});}
  function resizeFloatingSplitPane(id:string,width:number,height:number){setFloatingSplitPanes(current=>{const pane=current[id];if(!pane)return current;const next=resizeFloatingPane(pane,width,height,{width:window.innerWidth,height:window.innerHeight});return Math.abs(pane.width-next.width)<1&&Math.abs(pane.height-next.height)<1?current:{...current,[id]:next};});}
  function minimizeFloatingSplitPane(id:string){setFloatingSplitPanes(current=>current[id]?{...current,[id]:{...toggleFloatingPaneMinimized(current[id]),zIndex:++nextFloatingZ.current}}:current);}
  function maximizeFloatingSplitPane(id:string){setFloatingSplitPanes(current=>current[id]?{...current,[id]:{...toggleFloatingPaneMaximized(current[id],{width:window.innerWidth,height:window.innerHeight}),zIndex:++nextFloatingZ.current}}:current);}
  function raiseFloatingSplitPane(id:string){setFloatingSplitPanes(current=>current[id]?{...current,[id]:{...current[id],zIndex:++nextFloatingZ.current}}:current);}
  function selectFloatingSplitConversation(oldId:string,index:number,newId:string){const geometry=floatingSplitPanes[oldId];if(geometry){setFloatingSplitPanes(current=>{const next={...current};delete next[oldId];next[newId]={...geometry};return next;});}selectSplitPane(index,newId);}
  function saveWorkspacePreset(){
    if(workspacePresets.length>=20){setSavedNotice('Delete a saved layout before adding another; the limit is 20.');return;}
    const name=window.prompt('Name this workspace layout');if(name===null||!name.trim())return;
    const preset:WorkspacePreset={id:crypto.randomUUID(),name:name.trim().slice(0,48),arrangement:workspaceArrangement,ratios:activeWorkspaceSplits.map(split=>split.ratio)};
    setWorkspacePresets(current=>[...current,preset]);setSelectedWorkspacePresetId(preset.id);setSavedNotice('Workspace layout saved on this device.');
  }
  function applyWorkspacePreset(id:string){
    const preset=workspacePresets.find(item=>item.id===id);if(!preset)return;
    const layout=createChatWorkspaceLayout(workspacePanels,preset.arrangement),splits=workspaceSplitNodes(layout);
    setWorkspaceArrangement(preset.arrangement);setWorkspaceSplitRatios(Object.fromEntries(splits.map((split,index)=>[split.id,preset.ratios[index]??split.ratio])));setSelectedWorkspacePresetId(id);
  }
  function renameWorkspacePreset(){
    const preset=workspacePresets.find(item=>item.id===selectedWorkspacePresetId);if(!preset)return;
    const name=window.prompt('Rename saved layout',preset.name);if(name===null||!name.trim())return;
    setWorkspacePresets(current=>current.map(item=>item.id===preset.id?{...item,name:name.trim().slice(0,48)}:item));
  }
  function deleteWorkspacePreset(){
    const preset=workspacePresets.find(item=>item.id===selectedWorkspacePresetId);if(!preset||!window.confirm(`Delete saved layout “${preset.name}”?`))return;
    setWorkspacePresets(current=>current.filter(item=>item.id!==preset.id));setSelectedWorkspacePresetId('');
  }
  const [autosave,setAutosave]=useState(false);
  const [draftRecovery,setDraftRecovery]=useState(()=>{try{return localStorage.getItem('vaikunth.chat.draft_recovery')==='true';}catch{return false;}});
  const [chatRefresh,setChatRefresh]=useState(0);
  const [contextPreview,setContextPreview]=useState('');
  const [contextSourceCitations,setContextSourceCitations]=useState<ContextCitation[]>([]);
  const pendingContextJump=useRef<{chatId:string;messageId:string}|null>(null);
  const currentMeta=newMeta;
  const scoped=!!(currentMeta.folder||currentMeta.project||currentMeta.task||currentMeta.linked_files.length||currentMeta.linked_memories.length);
  const actionDeskAvailable=canOpenActionDesk({temporary,folder:currentMeta.folder,project:currentMeta.project,task:currentMeta.task,linked_files:currentMeta.linked_files,linked_memories:currentMeta.linked_memories});
  const protectedChat=temporary||currentMeta.local_only||scoped;
  const localProtectedDictation=canDictateInChat(protectedChat,voice.prefs.stt,voice.status?.models||[]);
  const [detailTab,setDetailTab]=useState<DetailTab>('Chat');
  const [installedModels,setInstalledModels]=useState<string[]>([]);
  const [editIndex,setEditIndex]=useState<number|null>(null);
  const [editText,setEditText]=useState('');
  const editRequest=useRef<{messageId:string;content:string;key:string}|null>(null);
  const [page,setPage]=useState<Page>('chat');
  const [actionDeskOpen,setActionDeskOpen]=useState(false);
  const [actionDeskEligible,setActionDeskEligible]=useState(false);
  function openGlobalActionDesk(){setActionDeskEligible(true);setActionDeskOpen(true);}
  function openActionDeskForMeta(meta:Meta,isTemporary=false){
    const eligible=canOpenActionDesk({temporary:isTemporary,folder:meta.folder,project:meta.project,task:meta.task,linked_files:meta.linked_files,linked_memories:meta.linked_memories});
    if(!eligible){setSavedNotice('Actions are unavailable in Temporary or linked-scope Chat. Open Actions from an unscoped conversation.');return;}
    setActionDeskEligible(true);setActionDeskOpen(true);
  }
  function openActionDeskForSplit(conversationId:string){
    const origin=tabsRef.current.find(tab=>tab.chat?.id===conversationId);
    if(!origin){setSavedNotice('This split conversation is not available for local Actions.');return;}
    openActionDeskForMeta(origin.meta,origin.temporary);
  }
  const [commandPaletteOpen,setCommandPaletteOpen]=useState(false);
  const [savingChat,setSavingChat]=useState(false);
  const [generatedFileMessageId,setGeneratedFileMessageId]=useState('');
  const generatedFileBusy=useRef(false);
  const dialogOrigin=useRef<HTMLElement|null>(null);
  const [compact,setCompact] = useState(()=>window.matchMedia('(max-width: 760px)').matches);
  const menuButton = useRef<HTMLButtonElement>(null);
  const settingsButton = useRef<HTMLButtonElement>(null);
  const settingsDialog = useRef<HTMLDialogElement>(null);
  const [settingsPage,setSettingsPage] = useState<'general' | 'setup' | 'ai' | 'voice' | 'vision' | 'platform'>('general');
  const [setupModule,setSetupModule]=useState<ModuleId>('memory');
  const [platformPrefs,setPlatformPrefs]=useState<Preferences>(defaultPreferences);
  const [useContext,setUseContext]=useState(false);
  const [collaborationSourceIds,setCollaborationSourceIds]=useState<string[]>([]);
  const [collaborationSources,setCollaborationSources]=useState<Array<{id:string;title:string;updated:string;message_count:number}>>([]);
  const [sourcePickerOpen,setSourcePickerOpen]=useState(false);
  const sourceDialog=useDialogFocusTrap(sourcePickerOpen,()=>setSourcePickerOpen(false));
  const [savedNotice,setSavedNotice]=useState('');
  const [keepRemindersInTray,setKeepRemindersInTray]=useState(desktopKeepRemindersInTray);
  const [contextCount,setContextCount]=useState(0);
  const [dueCount,setDueCount]=useState(0);
  const [setupSearch,setSetupSearch]=useState('');
  const setupButton = useRef<HTMLButtonElement>(null);
  const setupBack = useRef<HTMLButtonElement>(null);
  const [messages,setMessages] = useState<Message[]>([]);
  const [recoveryReadyFor,setRecoveryReadyFor]=useState('');
  const [historyOffset,setHistoryOffset]=useState(0);
  const [historyTotal,setHistoryTotal]=useState(0);
  const [historyLoading,setHistoryLoading]=useState(false);
  const [draft,setDraft] = useState('');
  const [pending,setPending] = useState(false);
  const [error,setError] = useState('');
  const [controlRuntime,setControlRuntime]=useState<{snapshot:ControlRuntimeSnapshot|null;loading:boolean;error:string}>({snapshot:null,loading:false,error:''});
  const [detachedChatCount,setDetachedChatCount]=useState(0);
  const hasControlCentrePanel=supportWorkspacePanels.some(panel=>panel.kind==='control-centre');
  const controlResourceWarnings=controlCentreResourceWarnings(controlRuntime.snapshot);
  const refreshControlRuntime=useCallback(async()=>{
    setControlRuntime(current=>({...current,loading:true,error:''}));
    try{
      const [aiResponse,setup,schedulerResponse]=await Promise.all([fetch('/api/ai/status',{cache:'no-store'}),platformApi('/status'),fetch('/api/ai/scheduler',{cache:'no-store'})]);
      const ai=await aiResponse.json();if(!aiResponse.ok)throw Error(typeof ai.detail==='string'?ai.detail:'AI runtime status is unavailable.');
      const scheduler=await schedulerResponse.json();if(!schedulerResponse.ok)throw Error(typeof scheduler.detail==='string'?scheduler.detail:'Local AI scheduler status is unavailable.');
      setControlRuntime({snapshot:{ai:{...ai,scheduler},setup},loading:false,error:''});
    }catch(error){setControlRuntime(current=>({...current,loading:false,error:error instanceof Error?error.message:'Runtime status is unavailable.'}));}
  },[]);
  useEffect(()=>{if(hasControlCentrePanel)void refreshControlRuntime();},[hasControlCentrePanel,refreshControlRuntime]);
  useEffect(()=>{if(!hasControlCentrePanel)return;const timer=window.setInterval(()=>setControlNow(Date.now()),1000);return()=>window.clearInterval(timer);},[hasControlCentrePanel]);
  const detachedWorkspaceRestores=useRef(new Set<string>());
  useEffect(()=>{
    if(!desktopShell||detachedChatId){setDetachedChatCount(0);return;}
    if(!restorePreferencesLoaded||!splitRestoreReady)return;
    let active=true;
    const refresh=async()=>{
      try{
        const {invoke}=await import('@tauri-apps/api/core');
        const ids=await invoke<string[]>('desktop_restorable_chat_ids');
        if(!active)return;
        const liveIds=new Set(ids);
        setDetachedChatCount(ids.length);
        let next=pruneWorkspaceDetachedConversations(virtualWorkspaceRegistry,liveIds);
        const hadAssociations=virtualWorkspaceRegistry.workspaces.some(workspace=>workspace.detachedConversationIds.length>0);
        const activeWorkspace=next.workspaces.find(workspace=>workspace.id===next.activeWorkspaceId);
        if(restoreTabs&&!hadAssociations&&ids.length&&activeWorkspace){
          for(const id of ids)next=setWorkspaceDetachedConversation(next,activeWorkspace.id,id,true);
        }
        if(JSON.stringify(next)!==JSON.stringify(virtualWorkspaceRegistry))persistVirtualWorkspaceRegistry(next);
        if(!restoreTabs)return;
        const workspace=next.workspaces.find(item=>item.id===next.activeWorkspaceId);
        if(!workspace)return;
        const restoreIds=workspace.detachedConversationIds.filter(id=>liveIds.has(id)&&!detachedWorkspaceRestores.current.has(`${workspace.id}/${id}`));
        if(!restoreIds.length)return;
        restoreIds.forEach(id=>detachedWorkspaceRestores.current.add(`${workspace.id}/${id}`));
        const failed=await restoreDetachedChats(restoreIds,id=>invoke('desktop_open_chat_window',{chatId:id}));
        if(failed.length)reportDesktopRestoreNotice('Some detached Chats in this workspace could not be restored. Reopen them from Chat history.');
      }catch{if(active)reportDesktopRestoreNotice('Detached Chats for this workspace could not be restored.');}
    };
    void refresh();
    const timer=window.setInterval(()=>void refresh(),2000);
    return()=>{active=false;window.clearInterval(timer);};
  },[desktopShell,restorePreferencesLoaded,splitRestoreReady,restoreTabs,activeVirtualWorkspace.id,virtualWorkspaceRegistry]);
  const [checking,setChecking] = useState(false);
  const busy = useRef(false);
  const saveInFlight=useRef(false);
  const createIdempotencyKey=useRef('');
  const input = useRef<HTMLTextAreaElement>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const historyRequest=useRef(0);
  const historySnapshot=useRef<Message[]>([]);
  const activeDirty=!!activeChat&&hasConversationChanges(messages,historySnapshot.current,currentMeta,activeChat.meta);
  const unsaved=(!activeChat&&messages.length>0)||activeDirty||!!draft.trim();
  const appendIdempotency=useRef('');
  const scrollBox=useRef<HTMLDivElement>(null);
  const virtualList=useRef<HTMLDivElement>(null);
  const messageHeights=useRef(new Map<string,number>());
  const [virtualLayoutVersion,setVirtualLayoutVersion]=useState(0);
  const [virtualWindow,setVirtualWindow]=useState({start:0,end:40,top:0,bottom:0,total:0});
  const preserveScroll=useRef<number|null>(null);
  const preserveAnchor=useRef<{id:string;top:number}|null>(null);
  const jumpTarget=useRef('');
  const lastFollowState=useRef<{messages:Message[];pending:boolean;error:string}>({messages,pending,error});
  const recordMessageHeight=useCallback((id:string,height:number)=>{if(!Number.isFinite(height)||height<=0)return;const prior=messageHeights.current.get(id);if(prior!==undefined&&Math.abs(prior-height)<1)return;messageHeights.current.set(id,height);setVirtualLayoutVersion(version=>version+1);},[]);
  const refreshVirtualWindow=useCallback(()=>{
    const box=scrollBox.current,list=virtualList.current;if(!box||!list||box.clientHeight<=0)return;
    const ids=messages.map((message,index)=>message.id||`history-${historyOffset+index}`);
    const listTop=virtualListOrigin(box,list);
    const localScroll=Math.max(0,box.scrollTop-listTop);
    const next=calculateVirtualWindow(ids,messageHeights.current,localScroll,box.clientHeight,180,420,29);
    setVirtualWindow(old=>old.start===next.start&&old.end===next.end&&Math.abs(old.top-next.top)<1&&Math.abs(old.bottom-next.bottom)<1?old:next);
  },[messages,historyOffset]);
  useEffect(()=>{
    const box=scrollBox.current,list=virtualList.current;if(!box||!list)return;
    let frame=0;const schedule=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(refreshVirtualWindow);};
    box.addEventListener('scroll',schedule,{passive:true});const observer=new ResizeObserver(schedule);observer.observe(box);observer.observe(list);schedule();
    return()=>{cancelAnimationFrame(frame);box.removeEventListener('scroll',schedule);observer.disconnect();};
  },[activeTabId,messages,historyOffset,virtualLayoutVersion,refreshVirtualWindow]);
  useEffect(()=>{const keep=new Set(messages.map((message,index)=>message.id||`history-${historyOffset+index}`));for(const id of messageHeights.current.keys())if(!keep.has(id))messageHeights.current.delete(id);},[messages,historyOffset]);
  const navigationBlocked=isChatNavigationBlocked({saving:savingChat,recording:voice.recording,captureBusy:voice.busy});
  const navBlocked=pending||navigationBlocked;
  function replaceTabs(next:WorkspaceTab[]){const owned=next.map(tab=>({...tab,workspaceId:tab.workspaceId||virtualWorkspaceRegistry.activeWorkspaceId}));tabsRef.current=owned;workspaceTabsRef.current.set(virtualWorkspaceRegistry.activeWorkspaceId,owned);setTabs(owned);}
  function persistVirtualWorkspaceRegistry(next:VirtualWorkspaceRegistry){if(writeVirtualWorkspaceRegistry(localStorage,next))setVirtualWorkspaceRegistry(next);else setSavedNotice('Workspace preferences could not be saved in browser storage.');}
  useEffect(()=>{if(!restorePreferencesLoaded||!splitRestoreReady||!restoreTabs)return;const timer=window.setTimeout(()=>{try{const tabGroupRefs=tabGroups.map(group=>({...group,tabIds:tabs.filter(tab=>!tab.temporary&&tab.groupId===group.id).map(tab=>tab.id)}));const next=saveVirtualWorkspaceSession(virtualWorkspaceRegistry,activeVirtualWorkspace.id,{layout:activeWorkspaceLayout,tabIds:tabs.map(tab=>tab.id),tabGroups:tabGroupRefs,detachedConversationIds:activeVirtualWorkspace.detachedConversationIds},new Set(tabs.filter(tab=>tab.temporary).map(tab=>tab.id)));const before=virtualWorkspaceRegistry.workspaces.find(workspace=>workspace.id===activeVirtualWorkspace.id),after=next.workspaces.find(workspace=>workspace.id===activeVirtualWorkspace.id);if(!before||!after)return;const fields=(workspace:typeof before)=>JSON.stringify({layout:workspace.layout,tabIds:workspace.tabIds,tabGroups:workspace.tabGroups,detachedConversationIds:workspace.detachedConversationIds});if(fields(before)!==fields(after))persistVirtualWorkspaceRegistry(next);}catch{setSavedNotice('Workspace layout could not be saved in browser storage.');}},250);return()=>window.clearTimeout(timer);},[activeVirtualWorkspace.id,activeWorkspaceLayout,tabs,tabGroups,restorePreferencesLoaded,splitRestoreReady,restoreTabs]);
  function persistWorkspaceSnapshots(next:WorkspaceSnapshot[]){if(writeWorkspaceSnapshots(localStorage,next))setWorkspaceSnapshots(next);else setError('Workspace snapshots could not be saved in browser storage.');}
  function setAutomaticWorkspaceSnapshotPreference(enabled:boolean){if(writeAutomaticWorkspaceSnapshots(localStorage,enabled))setAutomaticWorkspaceSnapshots(enabled);else setError('Automatic snapshot preference could not be saved in browser storage.');}
  async function saveWorkspaceSnapshotFromUi(){
    if(navBlocked||saveInFlight.current||busy.current||queuedRequestsRef.current.length){setError('Wait for the active save or request before taking a workspace snapshot.');return;}
    const name=window.prompt('Name this workspace snapshot (up to 48 characters):');if(!name?.trim())return;
    saveCurrentTab();
    try{
      const sourceTabs=tabsRef.current.filter(tab=>!tab.temporary),protectedIds=new Set<string>();
      for(const tab of sourceTabs){const folderId=tab.chat?.meta.folder||tab.meta.folder;if(folderId&&await isProtectedFolderForRestore(folderId))protectedIds.add(tab.id);}
      const eligible=sourceTabs.filter(tab=>!protectedIds.has(tab.id));
      if(!eligible.some(tab=>tab.id===activeTabId))throw new Error('The active Chat is temporary or protected and cannot be included in a snapshot.');
      const protectedConversations=new Set(sourceTabs.filter(tab=>protectedIds.has(tab.id)).map(tab=>tab.chat?.id).filter((id):id is string=>!!id));
      const excludedPanels=new Set(workspacePanels.filter(panel=>panel.kind==='chat'&&(('temporary' in panel&&panel.temporary)||panel.conversationId&&protectedConversations.has(panel.conversationId))).map(panel=>panel.id));
      const id='snapshot-'+crypto.randomUUID().replaceAll('-','');
      const snapshotTabs:WorkspaceSnapshotTabRef[]=eligible.map(tab=>({id:tab.id,conversationId:tab.chat?.id||null,recoveryId:tab.recoveryId,folderId:tab.chat?.meta.folder||tab.meta.folder||'',preferredModel:tab.meta.preferred_model||'',providerPreference:tab.meta.provider_preference||'default',useContext:tab.useContext,detailTab:tab.detailTab,scrollTop:tab.scrollTop,pinned:tab.pinned,groupId:tab.groupId}));
      const snapshot=createWorkspaceSnapshot({id,name:name.trim(),createdAt:new Date().toISOString(),workspaceId:activeVirtualWorkspace.id,activeTabId,layout:activeWorkspaceLayout,tabIds:snapshotTabs.map(tab=>tab.id),tabs:snapshotTabs,tabGroups:tabGroups.map(group=>({id:group.id,name:group.name,color:group.color,collapsed:group.collapsed,tabIds:eligible.filter(tab=>tab.groupId===group.id).map(tab=>tab.id)})),floatingPanes:Object.fromEntries(splitChatIds.flatMap(id=>{const geometry=floatingSplitPanes[id],tab=eligible.find(item=>item.chat?.id===id);return geometry&&tab?[[id,{x:geometry.x,y:geometry.y,width:geometry.width,height:geometry.height}]]:[]}))},new Set(sourceTabs.filter(tab=>tab.temporary).map(tab=>tab.id)),excludedPanels);
      persistWorkspaceSnapshots(addWorkspaceSnapshot(workspaceSnapshots,snapshot));setSelectedWorkspaceSnapshotId(snapshot.id);setSavedNotice('Workspace snapshot saved locally with tab and layout references only.');
    }catch(error){setError(error instanceof Error?error.message:'Could not save workspace snapshot.');}
  }
  async function restoreWorkspaceSnapshotFromUi(){
    if(snapshotRestoreInFlight.current||navBlocked||saveInFlight.current||busy.current||queuedRequestsRef.current.length){setError('Wait for the active save or request before restoring a snapshot.');return;}
    const snapshot=workspaceSnapshots.find(item=>item.id===selectedWorkspaceSnapshotId);if(!snapshot){setError('Choose a workspace snapshot first.');return;}
    if(snapshot.workspaceId!==activeVirtualWorkspace.id){pendingSnapshotRestore.current=snapshot.id;try{if(!switchWorkspaceFromUi(snapshot.workspaceId))pendingSnapshotRestore.current='';}catch(error){pendingSnapshotRestore.current='';setError(error instanceof Error?error.message:'Could not switch to the snapshot workspace.');}return;}
    snapshotRestoreInFlight.current=true;
    try{
      saveCurrentTab();const existing=workspaceTabsRef.current.get(activeVirtualWorkspace.id)||tabsRef.current,byId=new Map(existing.map(tab=>[tab.id,tab])),restored:WorkspaceTab[]=[];
      for(const ref of snapshot.tabs){
        let tab=byId.get(ref.id);
        if(tab?.chat&&tab.chat.id!==ref.conversationId)throw new Error('A snapshot tab now points to a different canonical conversation. Restore was cancelled.');
        if(ref.conversationId){
          const chat=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(ref.conversationId)+'?include_messages=false');
          const folderId=chat.meta.folder||ref.folderId;
          const protectedFolder=folderId?await isProtectedFolderForRestore(folderId,true):false;
          if(!canRestoreSnapshotConversation({archived:!!chat.meta.archived,deleted:!!chat.meta.deleted,protectedFolder}))continue;
          if(tab?.chat){
            tab={...tab,title:chat.title,chat:{...tab.chat,...chat,messages:tab.messages},meta:{...tab.meta,...chat.meta,preferred_model:ref.preferredModel||chat.meta.preferred_model}};
          }else{
            const pendingDraft=tab?.draft||'';
            const count=chat.message_count||0,offset=Math.max(0,count-50),page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+encodeURIComponent(chat.id)+'/messages?offset='+offset+'&limit=50');
            tab={...emptyWorkspaceTab(ref.id,folderId,false,ref.preferredModel),workspaceId:snapshot.workspaceId,recoveryId:ref.recoveryId,title:chat.title,chat:{...chat,revision:page.revision,messages:page.messages},meta:{...chat.meta,preferred_model:ref.preferredModel||chat.meta.preferred_model,provider_preference:ref.providerPreference},messages:page.messages,historyOffset:page.offset,historyTotal:page.total,historySnapshot:page.messages,draft:pendingDraft,pinned:ref.pinned,groupId:ref.groupId,useContext:ref.useContext,detailTab:ref.detailTab,scrollTop:ref.scrollTop};
          }
        }else if(!tab){
          tab={...emptyWorkspaceTab(ref.id,ref.folderId,false,ref.preferredModel),workspaceId:snapshot.workspaceId,recoveryId:ref.recoveryId,pinned:ref.pinned,groupId:ref.groupId,useContext:ref.useContext,detailTab:ref.detailTab,scrollTop:ref.scrollTop,meta:{...emptyMeta,folder:ref.folderId,preferred_model:ref.preferredModel,provider_preference:ref.providerPreference}};
          if(draftRecovery){
            if(ref.folderId&&await isProtectedFolderForRestore(ref.folderId,true))throw new Error('A snapshot draft is now inside a protected folder and was not restored.');
            tab.draft=await loadRecoveredDraft(ref.recoveryId,null,'',ref.folderId);
          }
        }
        const folderId=tab.chat?.meta.folder||tab.meta.folder;if(folderId&&await isProtectedFolderForRestore(folderId))continue;
        if(tab.temporary)continue;
            restored.push({...tab,pinned:ref.pinned,groupId:ref.groupId,useContext:ref.useContext,detailTab:ref.detailTab,scrollTop:ref.scrollTop,meta:{...tab.meta,preferred_model:ref.preferredModel||tab.meta.preferred_model,provider_preference:ref.providerPreference}});
      }
      const target=restored.find(tab=>tab.id===snapshot.activeTabId);if(!target)throw new Error('The snapshot active tab is unavailable or protected; no tabs were changed.');
      const dropped=existing.filter(tab=>!snapshot.tabIds.includes(tab.id));
      if(dropped.some(tab=>tab.draft.trim()||tab.messages.length>0&&!tab.chat)&&!window.confirm('Restoring this snapshot will close tabs with unsaved content. You can reopen the tabs from the closed-tab list, but unsaved content may be lost. Continue?'))return;
      if(dropped.length)setClosedTabs(current=>[...dropped,...current].slice(0,20));
      const groups=readWorkspaceTabGroups(snapshot.tabGroups),ordered=restored;
      replaceTabs(ordered);setTabGroups(groups);setSelectedTabGroupId(target.groupId||groups[0]?.id||'');
      if(target.id!==activeTabId)switchTab(target.id,true);
      const conversations=new Set(ordered.map(tab=>tab.chat?.id).filter((id):id is string=>!!id));
      const reconciled=reconcileWorkspaceChatLayout(snapshot.layout,target.id,target.chat?.id||'',conversations);
      setSupportWorkspacePanels(supportPanelsFromLayout(reconciled.modulePanels));setWorkspaceLayoutOverride(reconciled.layout);setSplitChatId(reconciled.splitConversationIds[0]||'');setExtraSplitChatIds(reconciled.splitConversationIds.slice(1,8));setWorkspaceSplitRatios({});setSavedNotice(`Restored ${ordered.length} eligible tabs from “${snapshot.name}”.`);
    }catch(error){setError(error instanceof Error?error.message:'Could not restore this workspace snapshot.');}
    finally{snapshotRestoreInFlight.current=false;}
  }  function deleteWorkspaceSnapshotFromUi(){const snapshot=workspaceSnapshots.find(item=>item.id===selectedWorkspaceSnapshotId);if(!snapshot)return;if(!window.confirm(`Delete workspace snapshot “${snapshot.name}”? This removes only its local layout references.`))return;persistWorkspaceSnapshots(deleteWorkspaceSnapshot(workspaceSnapshots,snapshot.id));setSelectedWorkspaceSnapshotId('');}
  useEffect(()=>{const id=pendingSnapshotRestore.current;if(!id)return;const snapshot=workspaceSnapshots.find(item=>item.id===id);if(!snapshot){pendingSnapshotRestore.current='';return;}if(snapshot.workspaceId!==activeVirtualWorkspace.id)return;pendingSnapshotRestore.current='';setSelectedWorkspaceSnapshotId(id);requestAnimationFrame(()=>void restoreWorkspaceSnapshotFromUi());},[activeVirtualWorkspace.id,workspaceSnapshots]);
  function createVirtualWorkspaceFromUi(){const name=window.prompt('Name this workspace (up to 48 characters):');if(!name?.trim())return;try{const id='workspace-'+crypto.randomUUID().replaceAll('-','');const next=createVirtualWorkspace({...virtualWorkspaceRegistry,activeWorkspaceId:virtualWorkspaceRegistry.activeWorkspaceId},id,name.trim());workspaceTabsRef.current.set(id,[{...emptyWorkspaceTab(crypto.randomUUID()),workspaceId:id}]);switchWorkspaceFromUi(id,next);}catch(error){setError(error instanceof Error?error.message:'Could not create workspace.');}}
  function createWorkspaceExampleFromUi(){if(navBlocked)return;try{const id='workspace-'+crypto.randomUUID().replaceAll('-','');const next=createWorkspaceExample(virtualWorkspaceRegistry,id,selectedWorkspaceExampleId);workspaceTabsRef.current.set(id,[{...emptyWorkspaceTab(crypto.randomUUID()),workspaceId:id}]);if(!switchWorkspaceFromUi(id,next)){workspaceTabsRef.current.delete(id);return;}setSavedNotice(`${workspaceExamples.find(item=>item.id===selectedWorkspaceExampleId)?.name||'Workspace'} example created with local panels. No project or Chat context was linked.`);}catch(error){setError(error instanceof Error?error.message:'Could not create workspace example.');}}
  function renameVirtualWorkspaceFromUi(){const name=window.prompt('Rename this workspace:',activeVirtualWorkspace.name);if(!name?.trim())return;try{persistVirtualWorkspaceRegistry(renameVirtualWorkspace(virtualWorkspaceRegistry,activeVirtualWorkspace.id,name.trim()));}catch(error){setError(error instanceof Error?error.message:'Could not rename workspace.');}}
  function linkVirtualWorkspaceToProjectFromUi(projectId:string){try{persistVirtualWorkspaceRegistry(linkVirtualWorkspaceProject(virtualWorkspaceRegistry,activeVirtualWorkspace.id,projectId||null));}catch(error){setError(error instanceof Error?error.message:'Could not update workspace project link.');}}
  function duplicateVirtualWorkspaceFromUi(){const name=window.prompt('Name the duplicated workspace layout:',activeVirtualWorkspace.name+' copy');if(!name?.trim())return;try{const id='workspace-'+crypto.randomUUID().replaceAll('-','');const next=duplicateWorkspaceLayout(virtualWorkspaceRegistry,activeVirtualWorkspace.id,id,name.trim());workspaceTabsRef.current.set(id,[{...emptyWorkspaceTab(crypto.randomUUID()),workspaceId:id}]);switchWorkspaceFromUi(id,next);}catch(error){setError(error instanceof Error?error.message:'Could not duplicate workspace.');}}
  function switchWorkspaceFromUi(id:string,baseRegistry:VirtualWorkspaceRegistry=virtualWorkspaceRegistry):boolean{
    if(id===virtualWorkspaceRegistry.activeWorkspaceId)return true;
    if(navigationBlocked||saveInFlight.current||busy.current||queuedRequestsRef.current.length||splitChatIds.length){setSavedNotice('Finish or close active recording, save, request, or split pane before switching workspaces. Current tab state is preserved.');return false;}
    if(supportWorkspacePanels.length&&!window.confirm('Switch workspace and close the current workspace’s open module panels? Their unsaved form fields may be lost.'))return false;
    saveCurrentTab();workspaceTabsRef.current.set(virtualWorkspaceRegistry.activeWorkspaceId,tabsRef.current);
    const tabGroupRefs=tabGroups.map(group=>({...group,tabIds:tabsRef.current.filter(tab=>!tab.temporary&&tab.groupId===group.id).map(tab=>tab.id)}));
    let sessionRegistry:VirtualWorkspaceRegistry;try{sessionRegistry=saveVirtualWorkspaceSession(baseRegistry,virtualWorkspaceRegistry.activeWorkspaceId,{layout:activeWorkspaceLayout,tabIds:tabsRef.current.map(tab=>tab.id),tabGroups:tabGroupRefs,detachedConversationIds:activeVirtualWorkspace.detachedConversationIds},new Set(tabsRef.current.filter(tab=>tab.temporary).map(tab=>tab.id)));}catch{sessionRegistry=baseRegistry;}
    const target=sessionRegistry.workspaces.find(item=>item.id===id)||baseRegistry.workspaces.find(item=>item.id===id);if(!target||target.archived)return false;
    let nextTabs=workspaceTabsRef.current.get(id)||[];if(!nextTabs.length)nextTabs=[{...emptyWorkspaceTab(crypto.randomUUID()),workspaceId:id}];
    const targetTab=nextTabs[0],availableConversationIds=new Set(nextTabs.flatMap(tab=>tab.chat?[tab.chat.id]:[]));
    const reconciledLayout=reconcileWorkspaceChatLayout(target.layout,targetTab.id,targetTab.chat?.id||'',availableConversationIds),restoredSplitIds=reconciledLayout.splitConversationIds,restoredLayout=reconciledLayout.layout;    workspaceTabsRef.current.set(id,nextTabs);tabsRef.current=nextTabs;setTabs(nextTabs);setSupportWorkspacePanels(supportPanelsFromLayout(reconciledLayout.modulePanels));const targetGroups=readWorkspaceTabGroups(target.tabGroups);setTabGroups(targetGroups);setSelectedTabGroupId(targetGroups[0]?.id||'');
    const registryForSwitch=baseRegistry.workspaces.some(item=>item.id===virtualWorkspaceRegistry.activeWorkspaceId)?{...baseRegistry,workspaces:baseRegistry.workspaces.map(item=>item.id===virtualWorkspaceRegistry.activeWorkspaceId?sessionRegistry.workspaces.find(saved=>saved.id===item.id)||item:item)}:sessionRegistry;
    const nextRegistry=registryForSwitch.activeWorkspaceId===id?registryForSwitch:switchVirtualWorkspace({...registryForSwitch,activeWorkspaceId:virtualWorkspaceRegistry.activeWorkspaceId},id);persistVirtualWorkspaceRegistry(nextRegistry);
    historyRequest.current++;activeTabIdRef.current=targetTab.id;setActiveTabId(targetTab.id);setActiveChat(targetTab.chat);setNewMeta(targetTab.meta);setTemporary(targetTab.temporary);setMessages(targetTab.messages);historySnapshot.current=[...targetTab.historySnapshot];setHistoryOffset(targetTab.historyOffset);setHistoryTotal(targetTab.historyTotal);setDraft(targetTab.draft);setUseContext(targetTab.useContext);setCollaborationSourceIds(targetTab.collaborationSourceIds||[]);setDetailTab(targetTab.detailTab);setPage(targetTab.page);setChatPanel(targetTab.chatPanel);setError(targetTab.error);setSavedNotice('Switched to '+target.name+'.');setPending(false);setHistoryLoading(false);setEditIndex(null);setSplitChatId(restoredSplitIds[0]||'');setExtraSplitChatIds(restoredSplitIds.slice(1,8));setWorkspaceLayoutOverride(restoredLayout);setWorkspacePanelOrder([]);setWorkspaceSplitRatios({});setSidebarOpen(false);return true;
  }
  function archiveVirtualWorkspaceFromUi(){if(virtualWorkspaceRegistry.workspaces.length<2){setError('Keep at least one workspace.');return;}if(!window.confirm(`Archive “${activeVirtualWorkspace.name}”? Its tabs and saved conversations remain available.`))return;try{const next=archiveVirtualWorkspace(virtualWorkspaceRegistry,activeVirtualWorkspace.id);const target=next.activeWorkspaceId;if(target!==activeVirtualWorkspace.id)switchWorkspaceFromUi(target,next);else persistVirtualWorkspaceRegistry(next);}catch(error){setError(error instanceof Error?error.message:'Could not archive workspace.');}}
  function restoreArchivedWorkspaceFromUi(){const id=selectedArchivedWorkspaceId||archivedVirtualWorkspaces[0]?.id;if(!id)return;try{persistVirtualWorkspaceRegistry(archiveVirtualWorkspace(virtualWorkspaceRegistry,id,false));setSelectedArchivedWorkspaceId('');}catch(error){setError(error instanceof Error?error.message:'Could not restore workspace.');}}
  function removeArchivedWorkspaceFromUi(){const id=selectedArchivedWorkspaceId||archivedVirtualWorkspaces[0]?.id;if(!id)return;const workspace=archivedVirtualWorkspaces.find(item=>item.id===id);if(!workspace)return;if(!window.confirm(`Remove archived workspace ${workspace.name}? This deletes only its layout and tab references. Saved conversations and project records stay in Vaikunth; any unsaved drafts saved in this workspace session will be discarded.`))return;try{const next=removeVirtualWorkspace(virtualWorkspaceRegistry,id);workspaceTabsRef.current.delete(id);persistVirtualWorkspaceRegistry(next);setSelectedArchivedWorkspaceId('');}catch(error){setError(error instanceof Error?error.message:'Could not remove archived workspace.');}}
  function removeVirtualWorkspaceFromUi(){if(virtualWorkspaceRegistry.workspaces.length<2){setError('Keep at least one workspace.');return;}if(navigationBlocked||saveInFlight.current||busy.current||queuedRequestsRef.current.length){setSavedNotice('Finish or cancel active work before removing this workspace.');return;}if(!window.confirm(`Remove workspace ${activeVirtualWorkspace.name}? This removes its layout and tab references; saved conversations and project records remain. Eligible detached Chats move to the surviving workspace for restoration. Unsaved drafts in its open tabs will be discarded.`))return;try{const removedId=activeVirtualWorkspace.id;const target=virtualWorkspaceRegistry.workspaces.find(workspace=>workspace.id!==removedId&&!workspace.archived)||virtualWorkspaceRegistry.workspaces.find(workspace=>workspace.id!==removedId);if(!target)throw new Error('Keep at least one workspace.');if(!switchWorkspaceFromUi(target.id))return;const next=removeVirtualWorkspace(virtualWorkspaceRegistry,removedId);workspaceTabsRef.current.delete(removedId);persistVirtualWorkspaceRegistry(next);}catch(error){setError(error instanceof Error?error.message:'Could not remove workspace.');}}
  function saveCurrentTab(){
    const previous=tabsRef.current.find(t=>t.id===activeTabId);
    const snapshot:WorkspaceTab={id:activeTabId,recoveryId:previous?.recoveryId||activeTabId,unread:!!previous?.unread,title:activeChat?.title||messages.find(m=>m.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,100)||'New conversation',chat:activeChat?{...activeChat,messages}:null,messages:[...messages],meta:{...currentMeta},temporary,pinned:!!previous?.pinned,groupId:previous?.groupId||'',draft,useContext,collaborationSourceIds:[...collaborationSourceIds],detailTab,page,chatPanel,historyOffset,historyTotal,historySnapshot:[...historySnapshot.current],error,savedNotice,contextPreview,contextCitations:contextSourceCitations,contextCount,scrollTop:scrollBox.current?.scrollTop||0,createKey:createIdempotencyKey.current,appendKey:appendIdempotency.current};
    replaceTabs(tabsRef.current.map(t=>t.id===activeTabId?snapshot:t));
  }
  useEffect(()=>{saveCurrentTab();},[activeTabId,activeChat,messages,newMeta,temporary,draft,useContext,collaborationSourceIds,detailTab,page,chatPanel,historyOffset,historyTotal,error,savedNotice,contextPreview,contextSourceCitations,contextCount]);
  function switchTab(id:string,bypassSplitGuard=false){
    if(id===activeTabId||navigationBlocked||saveInFlight.current)return;
    if(voice.speaking)voice.stopPlayback();
    const previous=tabsRef.current.find(t=>t.id===activeTabId)?.chat?.id,targetChatId=tabsRef.current.find(t=>t.id===id)?.chat?.id;
    if(!bypassSplitGuard&&targetChatId&&splitChatIds.includes(targetChatId)){const dirty=targetChatId===splitChatId?splitUnsavedState.current:splitUnsavedStates.current.get(targetChatId)?.current;if(dirty&&!window.confirm('Move this conversation into the primary pane? Unsaved split pane messages or drafts may be lost.'))return;const remaining=splitChatIds.filter(chatId=>chatId!==targetChatId&&chatId!==previous);setSplitChatId(previous||remaining.shift()||'');setExtraSplitChatIds(remaining);}
    saveCurrentTab();const target=tabsRef.current.find(t=>t.id===id);if(!target)return;if(target.unread)updateWorkspaceTab(id,{unread:false});
    historyRequest.current++;restoreScrollTop.current=target.scrollTop;activeTabIdRef.current=id;setActiveTabId(id);setActiveChat(target.chat);setNewMeta(target.meta);setTemporary(target.temporary);setMessages(target.messages);historySnapshot.current=[...target.historySnapshot];setHistoryOffset(target.historyOffset);setHistoryTotal(target.historyTotal);setDraft(target.draft);setUseContext(target.useContext);setCollaborationSourceIds(target.collaborationSourceIds||[]);setDetailTab(target.detailTab);setPage(target.page);setChatPanel(target.chatPanel);setError(target.error);setSavedNotice(target.savedNotice);setContextPreview(target.contextPreview);setContextSourceCitations(target.contextCitations||[]);setContextCount(target.contextCount);createIdempotencyKey.current=target.createKey;appendIdempotency.current=target.appendKey;setPending(busy.current&&runningTab.current===id);setHistoryLoading(false);setEditIndex(null);preserveScroll.current=null;preserveAnchor.current=null;jumpTarget.current='';setSidebarOpen(false);
  }
  function closeTab(id:string){
    const closeIndex=tabsRef.current.findIndex(t=>t.id===id);if(closeIndex<0)return;const item=tabsRef.current[closeIndex];
    if(id===activeTabId)saveCurrentTab();
    const live=tabsRef.current.find(t=>t.id===id)||item;
    const hasUnsaved=!live.temporary&&(live.messages.length&&!live.chat||live.chat&&JSON.stringify(live.messages)!==JSON.stringify(live.chat.messages)||live.draft.trim());
    const hasRequest=workspaceTabsHavePendingRequests([live],busy.current?runningTab.current:'',queuedRequestsRef.current.map(job=>job.tabId));
    const reasons=[live.pinned?'This tab is pinned.':'',hasUnsaved?'This tab has unsaved changes. Its eligible composer draft may remain recoverable.':'',hasRequest?'A request is running or queued and will be cancelled.':''].filter(Boolean);
    if((live.temporary||reasons.length)&&!window.confirm(`${reasons.join(' ')} Close this tab?`))return;
    cancelQueuedInference(id);cancelInferenceForTab(id,true);
    const closed=tabsRef.current.find(t=>t.id===id);const next=tabsRef.current.filter(t=>t.id!==id);if(!next.length)next.push(emptyWorkspaceTab(crypto.randomUUID()));replaceTabs(next);if(closed&&!closed.temporary)setClosedTabs(prev=>[closed,...prev].slice(0,5));
    let focusIndex=-1;
    if(id===activeTabId){focusIndex=workspaceTabAfterClose(closeIndex,next.length);switchTab(next[focusIndex]?.id||next[0].id);}
    else focusIndex=next.findIndex(tab=>tab.id===activeTabId);
    focusIndex=workspaceTabFocusIndex(focusIndex,next.length);
    if(focusIndex>=0)requestAnimationFrame(()=>document.querySelectorAll<HTMLButtonElement>('[data-workspace-tab]')[focusIndex]?.focus());
  }
  function closeOtherTabs(){saveCurrentTab();const {kept,closed:others}=closeOtherWorkspaceTabs(tabsRef.current,activeTabId);if(!kept.some(t=>t.id===activeTabId))return;const dirty=others.some(t=>!t.temporary&&(t.messages.length&&!t.chat||t.chat&&JSON.stringify(t.messages)!==JSON.stringify(t.chat.messages)||t.draft.trim()));const hasRequest=workspaceTabsHavePendingRequests(others,busy.current?runningTab.current:'',queuedRequestsRef.current.map(job=>job.tabId));if((dirty||hasRequest)&&!window.confirm('Close other unpinned tabs? Unsaved changes or eligible drafts may remain recoverable, and running or queued requests will be cancelled.'))return;for(const tab of others){cancelQueuedInference(tab.id);cancelInferenceForTab(tab.id,true);}setClosedTabs(prev=>[...others.filter(t=>!t.temporary),...prev].slice(0,5));replaceTabs(kept);}
  function closeUnpinnedTabs(){saveCurrentTab();const {kept,closed}=closeUnpinnedWorkspaceTabs(tabsRef.current);if(!closed.length)return;const dirty=closed.some(t=>!t.temporary&&(t.messages.length&&!t.chat||t.chat&&JSON.stringify(t.messages)!==JSON.stringify(t.chat.messages)||t.draft.trim()));const activeWillClose=closed.some(t=>t.id===activeTabId);const hasRequest=closed.some(t=>busy.current&&runningTab.current===t.id||queuedRequestsRef.current.some(job=>job.tabId===t.id));if((dirty||hasRequest)&&!window.confirm(`Close ${closed.length} unpinned tab(s)? Unsaved changes may be lost, eligible drafts may remain recoverable, and active requests will be cancelled.`))return;for(const tab of closed){cancelQueuedInference(tab.id);cancelInferenceForTab(tab.id,true);}const next=kept.length?kept:[emptyWorkspaceTab(crypto.randomUUID())];setClosedTabs(prev=>[...closed.filter(t=>!t.temporary),...prev].slice(0,5));replaceTabs(next);if(activeWillClose)switchTab(next[0].id,true);}
  function duplicateTabView(tabId:string){
    if(navigationBlocked||saveInFlight.current)return;
    if(tabId===activeTabId)saveCurrentTab();
    const source=tabsRef.current.find(tab=>tab.id===tabId);
    if(!source?.chat||source.temporary){setError('Only saved conversations can be opened in a duplicate view.');return;}
    if(busy.current&&runningTab.current===tabId||queuedRequestsRef.current.some(job=>job.tabId===tabId)){setError('Wait for this conversation’s request to finish before opening a duplicate view.');return;}
    if(splitChatIds.includes(source.chat.id)){setError('Close the split pane before opening this conversation in a duplicate tab.');return;}
    if(source.messages.length&&!source.chat.messages||JSON.stringify(source.messages)!==JSON.stringify(source.chat.messages)){setError('Save or discard message changes before opening a duplicate view.');return;}
    const id=crypto.randomUUID(),view=duplicateWorkspaceTabView(source,id);if(!view)return;
    const duplicate:WorkspaceTab={...view,chat:{...source.chat,messages:[...source.chat.messages]},messages:[...source.messages],meta:{...source.meta,bookmarks:[...source.meta.bookmarks],bookmark_ids:[...source.meta.bookmark_ids],linked_files:[...source.meta.linked_files],linked_memories:[...source.meta.linked_memories],provenance:{...source.meta.provenance}},historySnapshot:[...source.historySnapshot],contextCitations:[...source.contextCitations],createKey:'',appendKey:'',error:'',savedNotice:'Duplicate view opened; saved content remains shared.'};
    replaceTabs(orderWorkspaceTabs([...tabsRef.current,duplicate],tabGroups));switchTab(id,true);
  }
  async function lockPrivateFolder(folderId:string):Promise<boolean>{
    if(splitChatIds.length)throw Error('Close split view before locking a private folder.');
    saveCurrentTab();
    const tree=await chatApi<{folders:Array<{id:string;parent:string}>}>('/library');
    const affected=tabsRef.current.filter(tab=>!tab.temporary&&[
      tab.meta.folder,tab.chat?.meta.folder||'',
    ].some(id=>isFolderInSubtree(id,folderId,tree.folders)));
    const dirty=affected.some(tab=>tab.chat?hasConversationChanges(tab.messages,tab.historySnapshot,tab.meta,tab.chat.meta):tab.messages.length>0);
    if(dirty&&!window.confirm('Lock this folder and clear its open Chat views? Unsaved message edits and drafts without recovery enabled will be discarded. Opted-in composer drafts will be secured for recovery.'))return false;
    if(draftRecovery){
      for(const tab of affected){
        if(!tab.draft.trim())continue;
        const draftId=tab.chat?.id||tab.recoveryId;
        const draftFolderId=tab.chat?.meta.folder||tab.meta.folder||folderId;
        await saveRecoveredDraft(draftId,{content:tab.draft,revision:tab.chat?.revision||'',chat_id:tab.chat?.id||null,folder_id:draftFolderId,independent:!tab.chat&&draftId!=='new'});
      }
    }
    for(const tab of affected){cancelQueuedInference(tab.id);cancelInferenceForTab(tab.id,true);}
    await chatApi('/folders/'+encodeURIComponent(folderId)+'/lock','POST');
    announcePrivateFolderStateChange();
    for(const tab of affected){try{localStorage.removeItem('vaikunth.chat.draft.'+(tab.chat?.id||tab.recoveryId));}catch{}}
    const oldActiveIndex=tabsRef.current.findIndex(tab=>tab.id===activeTabId);
    const survivors=tabsRef.current.filter(tab=>!affected.some(privateTab=>privateTab.id===tab.id));
    const next=survivors.length?survivors:[emptyWorkspaceTab(crypto.randomUUID())];
    replaceTabs(next);
    setClosedTabs(old=>old.filter(tab=>!affected.some(privateTab=>privateTab.id===tab.id)));
    if(affected.some(tab=>tab.id===activeTabId)){
      const target=next[Math.min(Math.max(0,oldActiveIndex),next.length-1)];
      switchTab(target.id,true);
    }
    await new Promise<void>(resolve=>requestAnimationFrame(()=>resolve()));
    return true;
  }
  useEffect(()=>{
    let live=true;
    const unsubscribe=subscribePrivateFolderStateChange(()=>{
    void (async()=>{
      const currentTabs=[...new Map([...workspaceTabsRef.current.values()].flat().concat(tabsRef.current,closedTabsRef.current).map(tab=>[tab.id,tab])).values()].filter(tab=>!tab.temporary);
      const scoped=new Map<string,string>();
      for(const tab of currentTabs){const folderId=tab.chat?.meta.folder||tab.meta.folder||'';if(folderId)scoped.set(tab.id,folderId);}
      const splitIds=splitChatIdsRef.current;
      for(const chatId of splitIds){
        if(currentTabs.some(tab=>tab.chat?.id===chatId))continue;
        try{const chat=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(chatId)+'?include_messages=false');if(chat.meta.folder)scoped.set('split:'+chatId,chat.meta.folder);}
        catch{scoped.set('split:'+chatId,'!unverified');}
      }
      const lockedFolders=new Set<string>();
      for(const folderId of new Set(scoped.values())){
        if(folderId==='!unverified'){lockedFolders.add(folderId);continue;}
        try{
          const status=await chatApi<{key_protection_configured:boolean;protected?:boolean;protected_by_ancestor?:boolean;unlocked:boolean}>('/folders/'+encodeURIComponent(folderId)+'/key-protection');
          if((status.key_protection_configured||status.protected||status.protected_by_ancestor)&&!status.unlocked)lockedFolders.add(folderId);
        }catch{lockedFolders.add(folderId);}
      }
      if(!live||!lockedFolders.size)return;
      const lockedTabIds=lockedFolderTabIds(currentTabs,new Set([...lockedFolders].filter(id=>id!=='!unverified')));
      for(const tab of currentTabs){const folderId=scoped.get(tab.id);if(folderId&&lockedFolders.has(folderId))lockedTabIds.add(tab.id);}
      const lockedChatIds=new Set(currentTabs.filter(tab=>lockedTabIds.has(tab.id)).map(tab=>tab.chat?.id).filter((id):id is string=>!!id));
      for(const chatId of splitIds){const folderId=scoped.get('split:'+chatId);if(folderId&&lockedFolders.has(folderId))lockedChatIds.add(chatId);}
      for(const tab of currentTabs.filter(tab=>lockedTabIds.has(tab.id))){cancelQueuedInference(tab.id);cancelInferenceForTab(tab.id,true);for(const id of [tab.chat?.id,tab.recoveryId].filter((value):value is string=>!!value)){try{localStorage.removeItem('vaikunth.chat.draft.'+id);}catch{}clearSplitDraftRecoveryId(localStorage,id);}}
      workspaceTabsRef.current.forEach((workspaceTabs,workspaceId)=>workspaceTabsRef.current.set(workspaceId,workspaceTabs.filter(tab=>!lockedTabIds.has(tab.id))));
      const next=tabsRef.current.filter(tab=>!lockedTabIds.has(tab.id));
      if(!next.length)next.push(emptyWorkspaceTab(crypto.randomUUID()));
      replaceTabs(next);setClosedTabs(previous=>previous.filter(tab=>!lockedTabIds.has(tab.id)&&!lockedChatIds.has(tab.chat?.id||'')&&!lockedFolders.has(tab.chat?.meta.folder||tab.meta.folder||'')));
      const remaining=splitChatIdsRef.current.filter(id=>!lockedChatIds.has(id));
      if(remaining.length!==splitChatIdsRef.current.length){for(const id of lockedChatIds)clearSplitDraftRecoveryId(localStorage,id);setSplitChatId(remaining[0]||'');setExtraSplitChatIds(remaining.slice(1));setFocusedSplitChatId(current=>lockedChatIds.has(current)?'':current);setSplitFocus(false);for(const id of lockedChatIds)splitUnsavedStates.current.delete(id);if(!remaining.length)splitUnsavedState.current=false;}
      setFloatingSplitPanes(previous=>Object.fromEntries(Object.entries(previous).filter(([id])=>!lockedChatIds.has(id))));
      if(lockedTabIds.has(activeTabIdRef.current)){
        const target=next[0];historyRequest.current++;activeTabIdRef.current=target.id;setActiveTabId(target.id);setActiveChat(target.chat);setNewMeta(target.meta);setTemporary(target.temporary);setMessages(target.messages);historySnapshot.current=[...target.historySnapshot];setHistoryOffset(target.historyOffset);setHistoryTotal(target.historyTotal);setDraft(target.draft);setUseContext(target.useContext);setCollaborationSourceIds(target.collaborationSourceIds||[]);setDetailTab(target.detailTab);setPage(target.page);setChatPanel(target.chatPanel);setError(target.error);setSavedNotice('A protected Chat was cleared from this window after its folder was locked.');setContextPreview('');setContextSourceCitations([]);setContextCount(0);setPending(false);setHistoryLoading(false);setEditIndex(null);setRecoveryReadyFor('');setSidebarOpen(false);
      }
    })();
    });
    return()=>{live=false;unsubscribe();};
  },[]);
  function reopenClosedTab(){const item=closedTabs[0];if(!item)return;const restored=reconcileWorkspaceTabGroup(item,tabGroups);if(restored.chat){const existingIndex=existingConversationTabIndex(tabsRef.current,restored.chat.id);if(existingIndex>=0){const existing=tabsRef.current[existingIndex];switchTab(existing.id);setSavedNotice('That conversation is already open. Switched to its existing tab.');return;}}saveCurrentTab();replaceTabs(orderWorkspaceTabs([...tabsRef.current,restored],tabGroups));setClosedTabs(prev=>prev.slice(1));switchTab(restored.id);}
  function createWorkspaceTab(folder='',temp=false,preferredModel=''){
    if(navigationBlocked||saveInFlight.current)return;voice.stopPlayback();saveCurrentTab();const tab=emptyWorkspaceTab(crypto.randomUUID(),folder,temp,preferredModel);replaceTabs([...tabsRef.current,tab]);switchTab(tab.id);setPage('chat');setChatPanel(true);setSidebarOpen(false);settingsDialog.current?.close();requestAnimationFrame(()=>input.current?.focus());
  }
  function reorderWorkspaceTab(from:string,to:string){replaceTabs(orderWorkspaceTabs(reorderTabsByPin(tabsRef.current,from,to),tabGroups));}
  function moveWorkspaceTabByKeyboard(tabId:string,direction:-1|1){const target=adjacentWorkspaceTabId(tabsRef.current,tabId,direction);if(!target)return;reorderWorkspaceTab(tabId,target);const restoreDirection=direction===1?-1:1;requestAnimationFrame(()=>{const button=Array.from(document.querySelectorAll<HTMLButtonElement>('[data-workspace-tab-move]')).find(item=>item.dataset.workspaceTabMove===`${tabId}:${restoreDirection}`);button?.focus();});}
  function togglePinnedTab(id:string){replaceTabs(orderWorkspaceTabs(toggleWorkspaceTabPin(tabsRef.current,id),tabGroups));}
  function assignTabGroup(tabId:string,groupId:string){const target=tabsRef.current.find(tab=>tab.id===tabId);if(!target||target.temporary)return;replaceTabs(orderWorkspaceTabs(assignWorkspaceTabGroup(tabsRef.current,tabId,groupId),tabGroups));}
  function assignActiveTabGroup(groupId:string){assignTabGroup(activeTabId,groupId);}
  function createTabGroup(){if(tabGroups.length>=20){setError('A maximum of 20 tab groups is supported.');return;}const name=window.prompt('Name this Chat tab group (up to 48 characters):');if(!name?.trim())return;const group:WorkspaceTabGroup={id:crypto.randomUUID().replaceAll('-',''),name:name.trim().slice(0,48),color:'cyan',collapsed:false};const nextGroups=[...tabGroups,group];setTabGroups(nextGroups);setSelectedTabGroupId(group.id);if(!temporary)replaceTabs(orderWorkspaceTabs(assignWorkspaceTabGroup(tabsRef.current,activeTabId,group.id),nextGroups));}
  function renameTabGroup(groupId:string){const group=tabGroups.find(item=>item.id===groupId);if(!group)return;const name=window.prompt('Rename tab group:',group.name);if(!name?.trim())return;setTabGroups(tabGroups.map(item=>item.id===groupId?{...item,name:name.trim().slice(0,48)}:item));}
  function changeTabGroup(groupId:string,update:Partial<WorkspaceTabGroup>){setTabGroups(tabGroups.map(group=>group.id===groupId?{...group,...update}:group));}
  function shiftTabGroup(groupId:string,direction:-1|1){const next=moveWorkspaceTabGroup(tabGroups,groupId,direction);setTabGroups(next);replaceTabs(orderWorkspaceTabs(tabsRef.current,next));}
  function closeTabGroup(groupId:string){const group=tabGroups.find(item=>item.id===groupId);if(!group)return;saveCurrentTab();const {kept,closed}=closeWorkspaceTabGroup(tabsRef.current,groupId);const dirty=closed.some(tab=>!tab.temporary&&(tab.messages.length&&!tab.chat||tab.chat&&JSON.stringify(tab.messages)!==JSON.stringify(tab.chat.messages)||tab.draft.trim()));const hasRequest=workspaceTabsHavePendingRequests(closed,busy.current?runningTab.current:'',queuedRequestsRef.current.map(job=>job.tabId));if((dirty||hasRequest)&&!window.confirm(`Close the “${group.name}” group and its tabs? Unsaved changes or eligible drafts may remain recoverable, and running or queued requests will be cancelled.`))return;for(const tab of closed){cancelQueuedInference(tab.id);cancelInferenceForTab(tab.id,true);}const remainingGroups=tabGroups.filter(item=>item.id!==groupId);const next=kept.length?orderWorkspaceTabs(kept,remainingGroups):[emptyWorkspaceTab(crypto.randomUUID())];setClosedTabs(prev=>[...closed.filter(tab=>!tab.temporary),...prev].slice(0,5));setTabGroups(remainingGroups);setSelectedTabGroupId(remainingGroups[0]?.id||'');replaceTabs(next);if(closed.some(tab=>tab.id===activeTabId))switchTab(next[0].id,true);}
  useEffect(()=>{function onTabKey(event:globalThis.KeyboardEvent){const target=event.target;const editable=target instanceof HTMLElement&&(target.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));const shortcut=resolveWorkspaceShortcut(event,editable);if(shortcut!=='next-tab'&&shortcut!=='previous-tab')return;if(tabsRef.current.length<2||navigationBlocked){event.preventDefault();return;}event.preventDefault();const index=tabsRef.current.findIndex(t=>t.id===activeTabId);const direction=shortcut==='previous-tab'?-1:1;const next=(index+direction+tabsRef.current.length)%tabsRef.current.length;switchTab(tabsRef.current[next].id);}window.addEventListener('keydown',onTabKey);return()=>window.removeEventListener('keydown',onTabKey);},[activeTabId,navigationBlocked]);
  useEffect(()=>{function onGlobalShortcut(event:globalThis.KeyboardEvent){const target=event.target;const editable=target instanceof HTMLElement&&(target.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));const shortcut=resolveWorkspaceShortcut(event,editable);if(shortcut==='palette'){event.preventDefault();setCommandPaletteOpen(true);}else if(shortcut==='new-chat'){event.preventDefault();reset();}else if(shortcut==='toggle-focus-mode'){event.preventDefault();if(!splitChatIdsRef.current.length){setSavedNotice('Open a split Chat before entering Focus Mode.');return;}if(splitFocus){setSplitFocus(false);setFocusedSplitChatId('');}else{const focusId=splitChatIdsRef.current.includes(focusedSplitChatId)?focusedSplitChatId:splitChatIdsRef.current[0];setFocusedSplitChatId(focusId);setSplitFocus(true);}}}window.addEventListener('keydown',onGlobalShortcut);return()=>window.removeEventListener('keydown',onGlobalShortcut);},[navigationBlocked,voice.recording,voice.busy,savingChat,splitFocus,focusedSplitChatId]);
  useEffect(()=>{if(restoreScrollTop.current===null)return;const value=restoreScrollTop.current;restoreScrollTop.current=null;requestAnimationFrame(()=>{if(scrollBox.current)scrollBox.current.scrollTop=value;});},[activeTabId]);
  async function check() {
    setChecking(true);
    try {const response = await fetch('/api/health', {cache:'no-store'}); if(!response.ok) throw new Error(); setHealth(await response.json());}
    catch {setHealth({ready:false,model:'',detail:'Cannot reach the Vaikunth backend. Start it on port 8000.'});}
    finally {setChecking(false);}
  }
  async function refreshModels(){try{const r=await fetch('/api/ai/status');if(r.ok){const j=await r.json();setInstalledModels((j.installed||[]).filter((m:{capabilities?:unknown})=>!Array.isArray(m.capabilities)||m.capabilities.length===0||m.capabilities.some((x:unknown)=>['completion','tools','vision'].includes(String(x)))).map((m:{name?:string;model?:string})=>m.name||m.model).filter((m:unknown):m is string=>typeof m==='string'));}}catch{setInstalledModels([]);}}
  useEffect(()=>{void check();void refreshModels();void platformApi('/preferences').then(setPlatformPrefs).catch(()=>{});void chatApi<{auto_save:boolean;draft_recovery:boolean;restore_tabs:boolean}>('/preferences').then(async p=>{setAutosave(p.auto_save);setRestoreTabs(!!p.restore_tabs);let enabled=p.draft_recovery;try{if(!enabled&&localStorage.getItem('vaikunth.chat.draft_recovery')==='true'){await chatApi('/preferences','PUT',{auto_save:p.auto_save,draft_recovery:true,restore_tabs:!!p.restore_tabs});enabled=true;}}catch{}setDraftRecovery(enabled);setRestorePreferencesLoaded(true);}).catch(()=>setRestorePreferencesLoaded(true));},[]);
  function changeAutosave(v:boolean){setAutosave(v);void chatApi('/preferences','PUT',{auto_save:v,draft_recovery:draftRecovery,restore_tabs:restoreTabs}).catch(e=>{setAutosave(!v);setSavedNotice('Auto-save preference could not be saved: '+e.message);});}
  useEffect(()=>{const show=()=>{if(desktopRestoreNotice){setSavedNotice(desktopRestoreNotice);desktopRestoreNotice=null;}};show();window.addEventListener('vaikunth-detached-chat-restore-notice',show);return()=>window.removeEventListener('vaikunth-detached-chat-restore-notice',show);},[]);
  function queueDraftRecoveryOperation<T>(operation:()=>Promise<T>){return draftRecoveryQueue.current.run(operation);}
  function clearLegacyDraftCopy(id:string){try{localStorage.removeItem('vaikunth.chat.draft.'+id);}catch{}}
  function saveRecoveredDraft(id:string,payload:{content:string;revision:string;chat_id:string|null;folder_id:string;independent:boolean}){return queueDraftRecoveryOperation(async()=>{await chatApi('/drafts/'+encodeURIComponent(id),'PUT',payload);clearLegacyDraftCopy(id);});}
  useEffect(()=>{if(!canRecoverChatDraft(draftRecovery,temporary))return;const tab=tabsRef.current.find(t=>t.id===activeTabId);const ident=activeChat?.id||tab?.recoveryId||'new';if(recoveryReadyFor!==ident)return;const content=draft;const revision=activeChat?.revision||'';const timer=window.setTimeout(()=>{void saveRecoveredDraft(ident,{content,revision,chat_id:activeChat?.id||null,folder_id:currentMeta.folder,independent:!activeChat}).catch(e=>setSavedNotice('Durable draft recovery failed: '+e.message));},content?500:0);return()=>window.clearTimeout(timer);},[draft,draftRecovery,temporary,activeChat?.id,activeChat?.revision,recoveryReadyFor,activeTabId]);
  useEffect(()=>{if(!canRecoverChatDraft(draftRecovery,temporary))return;let current=true;const tab=tabsRef.current.find(t=>t.id===activeTabId);const ident=activeChat?.id||tab?.recoveryId||'new';const folderId=activeChat?.meta.folder||currentMeta.folder;setRecoveryReadyFor('');void (async()=>{let legacyAllowed=true,protectedFolder=false;try{if(folderId){const status=await chatApi<{key_protection_configured:boolean;unlocked:boolean}>('/folders/'+encodeURIComponent(folderId)+'/key-protection');protectedFolder=status.key_protection_configured;if(protectedFolder&&!status.unlocked){legacyAllowed=false;try{localStorage.removeItem('vaikunth.chat.draft.'+ident);}catch{}}}}catch{if(folderId){legacyAllowed=false;protectedFolder=true;}}try{const value=await chatApi<{content:string;conflict:boolean}>('/drafts/'+encodeURIComponent(ident));let content=value.content;if(!content&&legacyAllowed){const legacy=recoveredDraft(ident);if(legacy){await saveRecoveredDraft(ident,{content:legacy,revision:activeChat?.revision||'',chat_id:activeChat?.id||null,folder_id:folderId,independent:!activeChat&&ident!=='new'});content=legacy;}}if(!current)return;if(content)setDraft(currentDraft=>currentDraft.trim()?currentDraft:content);if(value.conflict)setSavedNotice('Recovered draft was written against an older conversation revision. Review it before saving.');setRecoveryReadyFor(ident);}catch{if(legacyAllowed&&!protectedFolder){try{const raw=localStorage.getItem('vaikunth.chat.draft.'+ident);if(raw){const value=JSON.parse(raw) as {text?:unknown};const legacyText=typeof value.text==='string'?value.text.slice(0,12000):'';if(current&&legacyText)setDraft(currentDraft=>currentDraft.trim()?currentDraft:legacyText);}}catch{}}if(current)setRecoveryReadyFor(ident);}})();return()=>{current=false;}},[activeChat?.id,draftRecovery,temporary,activeTabId,currentMeta.folder]);
  function changeDraftRecovery(value:boolean){setDraftRecovery(value);try{localStorage.setItem('vaikunth.chat.draft_recovery',String(value));}catch{}void chatApi('/preferences','PUT',{auto_save:autosave,draft_recovery:value,restore_tabs:restoreTabs}).then(()=>{window.dispatchEvent(new CustomEvent('vaikunth-draft-recovery-changed',{detail:value}));if(!value)for(let i=localStorage.length-1;i>=0;i--){const key=localStorage.key(i);if(key?.startsWith('vaikunth.chat.draft.'))localStorage.removeItem(key);}}).catch(e=>{setDraftRecovery(!value);setSavedNotice('Draft recovery preference could not be saved: '+e.message);});}
  function changeRestoreTabs(value:boolean){setRestoreTabs(value);if(!value){try{localStorage.removeItem('vaikunth.chat.tabs.v1');}catch{}clearSplitLayout(localStorage);}void chatApi('/preferences','PUT',{auto_save:autosave,draft_recovery:draftRecovery,restore_tabs:value}).catch(e=>{setRestoreTabs(!value);setSavedNotice('Tab restoration preference could not be saved: '+e.message);});}
  function recoveredDraft(id:string){if(!draftRecovery)return '';try{const raw=localStorage.getItem('vaikunth.chat.draft.'+id);if(!raw)return '';const value=JSON.parse(raw) as {text?:unknown};return typeof value.text==='string'?value.text.slice(0,12000):'';}catch{return '';}}
  async function loadRecoveredDraft(id:string,chatId:string|null=null,revision='',folderId=''){if(!draftRecovery)return '';let keyStatus:{key_protection_configured:boolean;unlocked:boolean}={key_protection_configured:false,unlocked:false};try{if(folderId)keyStatus=await chatApi<{key_protection_configured:boolean;unlocked:boolean}>('/folders/'+encodeURIComponent(folderId)+'/key-protection');}catch{if(folderId){try{localStorage.removeItem('vaikunth.chat.draft.'+id);}catch{}return '';}}if(keyStatus.key_protection_configured&&!keyStatus.unlocked){try{localStorage.removeItem('vaikunth.chat.draft.'+id);}catch{}return '';}return loadDraftContent(()=>chatApi<{content:string;conflict:boolean}>('/drafts/'+encodeURIComponent(id)),()=>recoveredDraft(id),keyStatus.key_protection_configured,keyStatus.unlocked,async content=>{await saveRecoveredDraft(id,{content,revision,chat_id:chatId,folder_id:folderId,independent:!chatId&&id!=='new'});});}
  async function isProtectedFolderForRestore(folderId:string,forceFresh=false){if(!folderId)return false;const cached=protectedFoldersForRestore.current.get(folderId);if(cached?.value)return true;if(!forceFresh&&cached&&Date.now()-cached.checkedAt<2000)return false;try{const status=await chatApi<{key_protection_configured:boolean}>('/folders/'+encodeURIComponent(folderId)+'/key-protection');if(protectedFoldersForRestore.current.get(folderId)?.value)return true;protectedFoldersForRestore.current.set(folderId,{value:status.key_protection_configured,checkedAt:Date.now()});return status.key_protection_configured;}catch{return true;}}
  useEffect(()=>{const changed=(event:Event)=>{const folderId=(event as CustomEvent<string>).detail;if(!folderId)return;protectedFoldersForRestore.current.set(folderId,{value:true,checkedAt:Date.now()});tabRestoreWriteGeneration.current++;try{const raw=localStorage.getItem('vaikunth.chat.tabs.v1');if(!raw)return;const value=JSON.parse(raw) as {active?:unknown;tabs?:unknown};if(!Array.isArray(value.tabs))return;for(const tab of value.tabs){if(tab&&typeof tab==='object'&&typeof tab.meta==='object'&&tab.meta?.folder===folderId)tab.meta=restorableChatMeta({folder:folderId},true);}localStorage.setItem('vaikunth.chat.tabs.v1',JSON.stringify(value));}catch{}};window.addEventListener('vaikunth-protected-folder-changed',changed);return()=>window.removeEventListener('vaikunth-protected-folder-changed',changed);},[]);

  useEffect(()=>{
    if(!restorePreferencesLoaded)return;
    if(!restoreTabs){clearSplitLayout(localStorage);setSplitRestoreReady(true);return;}
    if(restoreStarted.current)return;
    restoreStarted.current=true;
    let saved:RestorableTab[]=[];let active='';let savedGroups:WorkspaceTabGroup[]=[];const savedSplit=readSplitLayout(localStorage);const savedWorkspaceLayout=activeVirtualWorkspace.layout;
    try{const raw=localStorage.getItem('vaikunth.chat.tabs.v1');if(raw){const value=JSON.parse(raw) as {active?:unknown;tabs?:unknown;groups?:unknown};savedGroups=readWorkspaceTabGroups(value.groups);if(Array.isArray(value.tabs))saved=value.tabs.filter((t):t is RestorableTab=>!!t&&typeof t==='object'&&typeof (t as RestorableTab).id==='string'&&(!(t as RestorableTab).workspaceId||typeof (t as RestorableTab).workspaceId==='string')&&typeof (t as RestorableTab).recoveryId==='string'&&((t as RestorableTab).chatId===''||typeof (t as RestorableTab).chatId==='string')&&(!(t as RestorableTab).meta||typeof (t as RestorableTab).meta==='object')&&typeof (t as RestorableTab).useContext==='boolean'&&detailTabs.includes((t as RestorableTab).detailTab)&&typeof (t as RestorableTab).scrollTop==='number'&&typeof (t as RestorableTab).hasDraft==='boolean').slice(0,12);if(typeof value.active==='string')active=value.active;}}catch{}
    const groupsForWorkspace=(workspaceId:string)=>workspaceTabGroupsForRestore(virtualWorkspaceRegistry.workspaces,workspaceId,savedGroups,saved);
    setTabGroups(groupsForWorkspace(activeVirtualWorkspace.id));
    if(!saved.length){
      const emptyTab=tabsRef.current.find(tab=>tab.workspaceId===activeVirtualWorkspace.id)||tabsRef.current[0];
      const restoredWorkspaceLayout=reconcileWorkspaceChatLayout(savedWorkspaceLayout,emptyTab?.id||activeTabId,'',new Set());
      if(restoredWorkspaceLayout.layout){
        setSupportWorkspacePanels(supportPanelsFromLayout(restoredWorkspaceLayout.modulePanels));
        setWorkspaceLayoutOverride(restoredWorkspaceLayout.layout);
        setWorkspaceSplitRatios({});
        setSplitFocus(false);setFocusedSplitChatId('');setSplitChatId('');setExtraSplitChatIds([]);
      }else{setWorkspaceLayoutOverride(null);setWorkspaceSplitRatios({});}
      clearSplitLayout(localStorage);setSplitRestoreReady(true);return;
    }
    let cancelled=false;
    void (async()=>{
      const restored:WorkspaceTab[]=[];
      for(const item of saved){if(!virtualWorkspaceRegistry.workspaces.some(workspace=>workspace.id===item.workspaceId)||virtualWorkspaceRegistry.workspaces.find(workspace=>workspace.id===item.workspaceId)?.archived)item.workspaceId=activeVirtualWorkspace.id;const folderId=item.meta?.folder||'';if(folderId&&await isProtectedFolderForRestore(folderId))item.meta=restorableChatMeta({folder:folderId},true);}
    try{localStorage.setItem('vaikunth.chat.tabs.v1',JSON.stringify({active,tabs:saved}));}catch{}
      for(const item of saved){
          if(item.chatId){try{const chat=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(item.chatId)+'?include_messages=false');if(chat.meta.archived||chat.meta.deleted)continue;const total=chat.message_count||0,offset=Math.max(0,total-50),page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+encodeURIComponent(chat.id)+'/messages?offset='+offset+'&limit=50');const hydrated={...chat,revision:page.revision,messages:page.messages};const restoredDraft=draftRecovery?await loadRecoveredDraft(chat.id,chat.id,page.revision,chat.meta.folder):'';const workspaceId=item.workspaceId||activeVirtualWorkspace.id;restored.push({...emptyWorkspaceTab(item.id),workspaceId,recoveryId:item.recoveryId,title:chat.title,chat:hydrated,messages:page.messages,meta:{...chat.meta,...item.meta},temporary:false,pinned:!!item.pinned,groupId:groupsForWorkspace(workspaceId).some(group=>group.id===item.groupId)?item.groupId||'':'',draft:restoredDraft,useContext:item.useContext,detailTab:item.detailTab,page:'chat',chatPanel:true,historyOffset:page.offset,historyTotal:page.total,historySnapshot:page.messages,scrollTop:item.scrollTop});}catch{}}
          else if(item.hasDraft&&draftRecovery){const folderId=item.meta?.folder||'';const content=await loadRecoveredDraft(item.recoveryId,null,'',folderId);if(content){const workspaceId=item.workspaceId||activeVirtualWorkspace.id;restored.push({...emptyWorkspaceTab(item.id,folderId),workspaceId,recoveryId:item.recoveryId,pinned:!!item.pinned,groupId:groupsForWorkspace(workspaceId).some(group=>group.id===item.groupId)?item.groupId||'':'',draft:content,meta:{...emptyMeta,...item.meta},scrollTop:item.scrollTop});}}
      }
      if(cancelled)return;
      if(!restored.length){
        const fallback=tabsRef.current.find(tab=>tab.workspaceId===activeVirtualWorkspace.id)||tabsRef.current[0];
        if(fallback){
          const reconciled=reconcileWorkspaceChatLayout(savedWorkspaceLayout,fallback.id,'',new Set());
          if(reconciled.layout){setSupportWorkspacePanels(supportPanelsFromLayout(reconciled.modulePanels));setWorkspaceLayoutOverride(reconciled.layout);}
          else{setSupportWorkspacePanels([]);setWorkspaceLayoutOverride(createWorkspaceRestoreFallback(activeVirtualWorkspace.id,fallback.id));}
          setWorkspaceSplitRatios({});
        }else{setSupportWorkspacePanels([]);setWorkspaceLayoutOverride(null);setWorkspaceSplitRatios({});}
        setSplitFocus(false);setFocusedSplitChatId('');setSplitChatId('');setExtraSplitChatIds([]);setFloatingSplitPanes({});clearSplitLayout(localStorage);setSavedNotice('No saved Chat tabs remained eligible to restore. Open tabs were reset to a safe workspace layout.');setSplitRestoreReady(true);return;
      }
      const restoredByWorkspace=new Map<string,WorkspaceTab[]>();for(const tab of restored){const workspaceId=tab.workspaceId||activeVirtualWorkspace.id;const owned=restoredByWorkspace.get(workspaceId)||[];owned.push(tab);restoredByWorkspace.set(workspaceId,owned);}for(const [workspaceId,owned] of restoredByWorkspace){workspaceTabsRef.current.set(workspaceId,orderWorkspaceTabs(owned,groupsForWorkspace(workspaceId)));}
      const activeRestored=workspaceTabsRef.current.get(activeVirtualWorkspace.id)||[];const activeGroups=groupsForWorkspace(activeVirtualWorkspace.id);const groupedRestored=activeRestored.length?orderWorkspaceTabs(activeRestored,activeGroups):[{...emptyWorkspaceTab(crypto.randomUUID()),workspaceId:activeVirtualWorkspace.id}];const chosen=groupedRestored.find(t=>t.id===active)||groupedRestored[0];replaceTabs(groupedRestored);setSelectedTabGroupId(chosen.groupId||activeGroups[0]?.id||'');activeTabIdRef.current=chosen.id;setActiveTabId(chosen.id);setActiveChat(chosen.chat);setNewMeta(chosen.meta);setMessages(chosen.messages);historySnapshot.current=[...chosen.historySnapshot];setHistoryOffset(chosen.historyOffset);setHistoryTotal(chosen.historyTotal);setDraft(chosen.draft);setUseContext(chosen.useContext);setDetailTab(chosen.detailTab);setPage('chat');setChatPanel(true);restoreScrollTop.current=chosen.scrollTop;setSavedNotice(`Restored ${restored.length} eligible chat tab${restored.length===1?'s':''}.`);
      const restoredWorkspaceLayout=reconcileWorkspaceChatLayout(savedWorkspaceLayout,chosen.id,chosen.chat?.id||'',new Set(groupedRestored.map(tab=>tab.chat?.id).filter((id):id is string=>!!id)));
      const workspaceLayoutRestored=!!restoredWorkspaceLayout.layout;
      if(workspaceLayoutRestored&&!cancelled){setSupportWorkspacePanels(supportPanelsFromLayout(restoredWorkspaceLayout.modulePanels));setWorkspaceLayoutOverride(restoredWorkspaceLayout.layout);setWorkspaceSplitRatios({});setSplitFocus(false);setFocusedSplitChatId('');setSplitChatId(restoredWorkspaceLayout.splitConversationIds[0]||'');setExtraSplitChatIds(restoredWorkspaceLayout.splitConversationIds.slice(1,8));}
      if((!workspaceLayoutRestored||!restoredWorkspaceLayout.splitConversationIds.length)&&savedSplit&&shouldRestoreSplitLayout(savedSplit,chosen.chat?.id||'',chosen.temporary,restoreTabs)){
        try{
          const restoredSplit:ChatDocument[]=[];
          for(const chatId of splitLayoutIds(savedSplit)){
            const split=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(chatId)+'?include_messages=false');
            if(!canRestoreSplitConversation(split.meta))continue;
            const folderId=split.meta.folder;
            let protection:SplitRestoreProtectionState|undefined;
            if(folderId)protection=await chatApi<SplitRestoreProtectionState>('/folders/'+encodeURIComponent(folderId)+'/key-protection');
            if(!canRestoreSplitConversation(split.meta,protection))continue;
            restoredSplit.push(split);
          }
          if(!restoredSplit.length)throw Error('No eligible split conversations remain.');
          if(!cancelled){setSplitRatio(savedSplit.ratio);setSplitChatId(restoredSplit[0].id);setExtraSplitChatIds(restoredSplit.slice(1,8).map(chat=>chat.id));setFloatingSplitPanes(Object.fromEntries(restoredSplit.flatMap((chat,index)=>{const geometry=savedSplit.floatingPanes?.[chat.id];return geometry?[[chat.id,{...geometry,zIndex:101+index,minimized:false,maximized:false}]]:[];})));}
        }catch{clearSplitLayout(localStorage);}
      }else if(!workspaceLayoutRestored){setWorkspaceLayoutOverride(null);setWorkspaceSplitRatios({});clearSplitLayout(localStorage);}
      if(!cancelled)setSplitRestoreReady(true);
    })();
    return()=>{cancelled=true;};
  },[restorePreferencesLoaded,restoreTabs,draftRecovery]);
  useEffect(()=>{
    if(!restorePreferencesLoaded||!splitRestoreReady)return;
    if(!restoreTabs){clearSplitLayout(localStorage);return;}
    const primary=tabs.find(tab=>tab.id===activeTabId);
    const eligible=splitChatIds.filter(id=>id!==primary?.chat?.id);
    if(!primary||primary.temporary||!primary.chat||!eligible.length){clearSplitLayout(localStorage);return;}
    writeSplitLayout(localStorage,{primaryChatId:primary.chat.id,splitChatId:eligible[0],splitChatIds:eligible,ratio:splitRatio,floatingPanes:Object.fromEntries(Object.entries(floatingSplitPanes).map(([id,pane])=>[id,{x:pane.x,y:pane.y,width:pane.width,height:pane.height}]))});
  },[restorePreferencesLoaded,splitRestoreReady,restoreTabs,tabs,activeTabId,splitChatId,extraSplitChatIds,splitRatio,floatingSplitPanes]);
  useEffect(()=>{
    if(!restorePreferencesLoaded||!restoreTabs)return;
    const eligible=Array.from(workspaceTabsRef.current.values()).flat().filter(t=>canRestoreChatTab(restoreTabs,t.temporary,!!t.chat,draftRecovery,t.draft)).slice(0,12);
    const generation=++tabRestoreWriteGeneration.current;
    void Promise.all(eligible.map(async t=>({tab:t,privateFolder:await isProtectedFolderForRestore(t.meta.folder)}))).then(items=>{if(generation!==tabRestoreWriteGeneration.current)return;const protectedGroupIds=new Set(items.filter(item=>item.privateFolder&&item.tab.groupId).map(item=>item.tab.groupId));const persistableGroups=restorableWorkspaceTabGroups(virtualWorkspaceRegistry.workspaces,activeVirtualWorkspace.id,tabGroups,items.map(item=>item.tab),protectedGroupIds);const groupIds=new Set(persistableGroups.map(group=>group.id));const value=items.map(({tab,privateFolder})=>({id:tab.id,workspaceId:tab.workspaceId||activeVirtualWorkspace.id,chatId:tab.chat?.id||'',recoveryId:tab.recoveryId,pinned:tab.pinned,groupId:groupIds.has(tab.groupId)?tab.groupId:'',meta:restorableChatMeta({...tab.meta},privateFolder),useContext:tab.useContext,detailTab:tab.detailTab,scrollTop:tab.scrollTop,hasDraft:draftRecovery&&!!tab.draft.trim()}));if(generation!==tabRestoreWriteGeneration.current)return;try{localStorage.setItem('vaikunth.chat.tabs.v1',JSON.stringify({active:activeTabId,tabs:value,groups:persistableGroups}));}catch{}});
    return()=>{if(generation===tabRestoreWriteGeneration.current)tabRestoreWriteGeneration.current++;};
  },[tabs,tabGroups,activeTabId,restorePreferencesLoaded,restoreTabs,draftRecovery,virtualWorkspaceRegistry,activeVirtualWorkspace.id]);

  useEffect(()=>{
    if(!automaticWorkspaceSnapshots||!restorePreferencesLoaded||navBlocked||saveInFlight.current||busy.current||queuedRequestsRef.current.length)return;
    let cancelled=false;
    const timer=window.setTimeout(()=>void (async()=>{
      if(cancelled||navBlocked||saveInFlight.current||busy.current||queuedRequestsRef.current.length)return;
      try{
        const sourceTabs=tabs.filter(tab=>!tab.temporary),protectedIds=new Set<string>();
        for(const tab of sourceTabs){const folderId=tab.chat?.meta.folder||tab.meta.folder;if(folderId&&await isProtectedFolderForRestore(folderId))protectedIds.add(tab.id);}
        if(cancelled)return;
        const eligible=sourceTabs.filter(tab=>!protectedIds.has(tab.id));if(!eligible.length)return;
        const active=eligible.find(tab=>tab.id===activeTabId)||eligible[0];
        const protectedConversations=new Set(sourceTabs.filter(tab=>protectedIds.has(tab.id)).map(tab=>tab.chat?.id).filter((id):id is string=>!!id));
        const excludedPanels=new Set(workspacePanels.filter(panel=>panel.kind==='chat'&&(('temporary' in panel&&panel.temporary)||panel.conversationId&&protectedConversations.has(panel.conversationId))).map(panel=>panel.id));
        const snapshotTabs:WorkspaceSnapshotTabRef[]=eligible.map(tab=>({id:tab.id,conversationId:tab.chat?.id||null,recoveryId:tab.recoveryId,folderId:tab.chat?.meta.folder||tab.meta.folder||'',preferredModel:tab.meta.preferred_model||'',providerPreference:tab.meta.provider_preference||'default',useContext:tab.useContext,detailTab:tab.detailTab,scrollTop:tab.scrollTop,pinned:tab.pinned,groupId:tab.groupId}));
        const id=`auto-${activeVirtualWorkspace.id}`;
        if(id.length>128)return;
        const snapshot=createWorkspaceSnapshot({id,name:`Automatic · ${activeVirtualWorkspace.name}`.slice(0,48),createdAt:new Date().toISOString(),workspaceId:activeVirtualWorkspace.id,activeTabId:active.id,layout:activeWorkspaceLayout,tabIds:snapshotTabs.map(tab=>tab.id),tabs:snapshotTabs,tabGroups:tabGroups.map(group=>({id:group.id,name:group.name,color:group.color,collapsed:group.collapsed,tabIds:eligible.filter(tab=>tab.groupId===group.id).map(tab=>tab.id)})),floatingPanes:Object.fromEntries(splitChatIds.flatMap(id=>{const geometry=floatingSplitPanes[id],tab=eligible.find(item=>item.chat?.id===id);return geometry&&tab?[[id,{x:geometry.x,y:geometry.y,width:geometry.width,height:geometry.height}]]:[]}))},new Set(sourceTabs.filter(tab=>tab.temporary).map(tab=>tab.id)),excludedPanels);
        if(cancelled)return;
        persistWorkspaceSnapshots(upsertWorkspaceSnapshot(readWorkspaceSnapshots(localStorage),snapshot));
      }catch(error){if(!cancelled)setSavedNotice(error instanceof Error?`Automatic snapshot skipped: ${error.message}`:'Automatic snapshot could not be saved.');}
    })(),900);
    return()=>{cancelled=true;window.clearTimeout(timer);};
  },[automaticWorkspaceSnapshots,restorePreferencesLoaded,navBlocked,tabs,tabGroups,activeTabId,activeVirtualWorkspace.id,activeVirtualWorkspace.name,activeWorkspaceLayout,workspacePanels]);

  useEffect(()=>{let alive=true,busy=false;const ownerId=crypto.randomUUID();const refresh=async()=>{if(busy)return;busy=true;try{const due=await platformApi('/automation/due');if(!alive)return;setDueCount(due.records.length);const response=await fetch('/api/scheduler/reminders/claim',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({owner_id:ownerId,limit:20})});if(!response.ok)return;const body=await response.json() as {claims:Array<{event_id:string;kind:'reminder'|'timer'|'alarm'|'calendar_event'}>};for(const claim of body.claims){if(!alive)break;let delivered=false;try{delivered=await deliverReminderNotification(claim.kind);}catch{}try{await fetch('/api/scheduler/reminders/'+(delivered?'ack':'release'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({owner_id:ownerId,event_id:claim.event_id})});}catch{}}}catch{}finally{busy=false;}};void refresh();const id=window.setInterval(()=>void refresh(),60000);return ()=>{alive=false;window.clearInterval(id);};},[]);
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
  useEffect(()=>{
    const shouldFollow=lastFollowState.current.messages!==messages||lastFollowState.current.pending!==pending||lastFollowState.current.error!==error;
    lastFollowState.current={messages,pending,error};
    const box=scrollBox.current,list=virtualList.current;
    if(jumpTarget.current&&box&&list){
      const ident=jumpTarget.current,node=box.querySelector(`[data-message-id="${CSS.escape(ident)}"]`);
      if(node){jumpTarget.current='';node.scrollIntoView({block:'center'});return;}
      const ids=messages.map((message,index)=>message.id||`history-${historyOffset+index}`),targetTop=scrollTopForStableId(ids,ident,messageHeights.current,box.clientHeight,180,29);
      if(targetTop===null){jumpTarget.current='';return;}
      const listTop=virtualListOrigin(box,list);box.scrollTop=listTop+targetTop;
      const next=calculateVirtualWindow(ids,messageHeights.current,targetTop,box.clientHeight,180,420,29);setVirtualWindow(next);return;
    }
    if(preserveAnchor.current&&box&&list){
      const anchor=preserveAnchor.current,node=box.querySelector(`[data-message-id="${CSS.escape(anchor.id)}"]`);
      if(node){box.scrollTop=scrollTopForStableAnchor(box.scrollTop,anchor.top,node.getBoundingClientRect().top);preserveAnchor.current=null;preserveScroll.current=null;return;}
      const ids=messages.map((message,index)=>message.id||`history-${historyOffset+index}`),rowTop=offsetForStableId(ids,anchor.id,messageHeights.current,180,29);
      if(rowTop!==null){const listTop=virtualListOrigin(box,list),viewportOffset=anchor.top-box.getBoundingClientRect().top;const localScroll=Math.max(0,rowTop-viewportOffset);box.scrollTop=listTop+localScroll;setVirtualWindow(calculateVirtualWindow(ids,messageHeights.current,localScroll,box.clientHeight,180,420,29));return;}
      preserveAnchor.current=null;
    }
    if(preserveScroll.current!==null){if(shouldFollow&&box)box.scrollTop+=box.scrollHeight-preserveScroll.current;preserveScroll.current=null;return;}
    if(shouldFollow)bottom.current?.scrollIntoView({block:'end'});
  },[messages,pending,error,historyOffset,virtualWindow.start,virtualWindow.end,virtualLayoutVersion]);
  function updateWorkspaceTab(id:string,patch:Partial<WorkspaceTab>){const next=tabsRef.current.map(tab=>{if(tab.id!==id)return tab;const merged={...tab,...patch},cachedMessageCount=merged.chat?.messages?.length||0;const snapshot=appendBoundedHistory([],merged.historySnapshot,HISTORY_WINDOW),normalizedChat=merged.chat?{...merged.chat,messages:appendBoundedHistory([],merged.chat.messages||[],HISTORY_WINDOW).messages}:null;if(id===activeTabIdRef.current&&snapshot.dropped){historySnapshot.current=snapshot.messages;setHistoryOffset(merged.historyOffset+snapshot.dropped);}if(id===activeTabIdRef.current&&normalizedChat&&cachedMessageCount>HISTORY_WINDOW)setActiveChat(current=>current?.id===normalizedChat.id?{...current,messages:normalizedChat.messages}:current);return{...merged,historyOffset:merged.historyOffset+snapshot.dropped,historySnapshot:snapshot.messages,chat:normalizedChat};});tabsRef.current=next;setTabs(next);}
  async function maybeGenerateLocalTitle(saved:ChatDocument,tabId:string,model:string){
    // Protected-folder metadata updates are deliberately unsupported by the
    // auto-title endpoint. Detect that scope first so an optional title
    // request does not generate a predictable 409 after a successful save.
    if(saved.meta.folder&&await isProtectedFolderForRestore(saved.meta.folder))return;
    if(!canGenerateLocalTitle(saved.title,saved.messages))return;
    const expected=saved.messages.find(m=>m.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,160)||'Conversation';
    try{
      const titled=await chatApi<ChatDocument>('/chats/'+saved.id+'/auto-title','POST',{revision:saved.revision,expected_title:expected,model});
      const tab=tabsRef.current.find(item=>item.id===tabId);
      const currentTarget=tab?.chat?{chatId:tab.chat.id,revision:tab.chat.revision}:null;
      const canApply=!!tab&&canApplyAutoTitleToTab(currentTarget,saved.id,saved.revision);
      if(canApply&&tab){updateWorkspaceTab(tabId,{chat:{...(tab.chat||saved),...titled,messages:tab.chat?.messages||saved.messages},title:titled.title,savedNotice:'Conversation saved with an AI-generated title.'});}
      if(activeTabIdRef.current===tabId&&canApply){setActiveChat(current=>!current||current.id===saved.id&&current.revision===saved.revision?{...(current||saved),...titled,messages:current?.messages||saved.messages}:current);setSavedNotice('Conversation saved with an AI-generated title.');}
      setChatRefresh(x=>x+1);
    }catch{
      const notice='Conversation saved. Local title generation failed; select Save to retry.';
      const tab=tabsRef.current.find(item=>item.id===tabId);
      if(tab?.chat?.id===saved.id&&tab.chat.revision===saved.revision)updateWorkspaceTab(tabId,{savedNotice:notice});
      if(activeTabIdRef.current===tabId)setSavedNotice(notice);
    }
  }
  async function runQueuedInference(job:QueuedInference){
    const requestCollaborationSourceIds=collaborationSourcesForRequest(job.collaborationSourceIds,job.temporary,job.protectedChat);
    const controlStartedAt=Date.now();busy.current=true;runningTab.current=job.tabId;runningRequestId.current=job.requestId;const requestController=new AbortController();runningController.current=requestController;runningSnapshot.current={tabId:job.tabId,requestId:job.requestId,chatId:job.chat?.id||'',before:job.before,draft:job.text,model:job.model||job.meta.preferred_model||'Default model (runtime selection pending)',provider:job.localOnly||job.meta.provider_preference==='local'?'local':health?.provider||'Provider selection pending',startedAt:controlStartedAt};if(activeTabIdRef.current===job.tabId)setPending(true);
    updateWorkspaceTab(job.tabId,{savedNotice:'Request running.'});if(activeTabIdRef.current===job.tabId)setSavedNotice('Request running.');
    try{
      const response=await withInferenceSlot(()=>fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},signal:requestController.signal,body:JSON.stringify({messages:job.next.slice(-40).map(({role,content})=>({role,content})),user_message_id:job.next.at(-1)?.id||'',use_local_context:!job.temporary&&(job.useContext||requestCollaborationSourceIds.length>0),workspace_chat_id:job.chat?.id||'',workspace_folder_id:job.chat?'':job.folder,collaboration_chat_ids:requestCollaborationSourceIds,...chatInferencePolicy(job.meta,job.temporary,job.localOnly),local_model:job.model,request_id:job.requestId})}),requestController.signal);
      const result=await response.json();if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'The request was not accepted.');if(typeof result.reply!=='string'||!result.reply.trim())throw Error('The model returned an empty reply.');if(!job.temporary&&!job.protectedChat)recordControlRequest({requestId:job.requestId,tabId:job.tabId,conversationId:job.chat?.id||null,state:'completed',model:typeof result.model==='string'?result.model:job.model||'Unknown model',provider:typeof result.provider==='string'?result.provider:'Unknown provider',durationMs:Date.now()-controlStartedAt,updatedAt:Date.now(),context:controlCentreContextReceipt(result)});const autoModelNotice=result.auto_selected===true&&typeof result.model==='string'?` Automatically selected local model: ${result.model}.`:'';const responseNotice=autoModelNotice+(result.context_retrieval==='semantic'?'Response received using semantic local context.':result.context_retrieval==='lexical_fallback'?'Response received using keyword context because local embeddings were unavailable.':'Response received.')+(Array.isArray(result.context_citations)&&result.context_citations.length?' Sources: '+result.context_citations.map((x:{title?:string})=>x.title||'Linked reference').join('; '):'');
      const assistant:Message={id:crypto.randomUUID(),created:new Date().toISOString(),role:'assistant',content:result.reply,parent_id:job.next.at(-1)?.id||'',provider:typeof result.provider==='string'?result.provider:'',model:typeof result.model==='string'?result.model:''};
      const completed=[...job.next,assistant],index=queuedAssistantProvenanceIndex(job.historyTotal,!!job.chat,job.next.length),meta={...job.meta,provenance:{...job.meta.provenance,[String(index)]:{provider:result.provider||'unknown',model:result.model||job.model||'unknown'}}};
      const nextContextCount=Array.isArray(result.context_sources)?result.context_sources.length:0;const nextContextReceipt=formatContextReceipt(result,job.next.slice(-40).length),nextCitations=contextCitations(result.context_citations);
      updateWorkspaceTab(job.tabId,{messages:completed,meta,contextCount:nextContextCount,contextPreview:nextContextReceipt,contextCitations:nextCitations,error:'',savedNotice:responseNotice});
      if(activeTabIdRef.current===job.tabId){setMessages(completed);setNewMeta(meta);setContextCount(nextContextCount);setContextPreview(nextContextReceipt);setContextSourceCitations(nextCitations);setError('');setSavedNotice(responseNotice);}
      if(!job.temporary&&job.autoSave)try{
        if(job.chat){const suffix=completed.slice(job.next.length-1);if(suffix.length){const saved=await chatApi<{revision:string;message_count:number;messages:Message[];meta:Meta}>('/chats/'+job.chat.id+'/messages/append','POST',{revision:job.chat.revision,expected_count:job.historyTotal,messages:suffix,idempotency_key:job.requestId,meta});const persistedWindow=appendBoundedHistory(job.before,saved.messages,HISTORY_WINDOW).messages,offset=Math.max(0,saved.message_count-persistedWindow.length),savedChat={...job.chat,messages:persistedWindow,revision:saved.revision,message_count:saved.message_count,meta:saved.meta};updateWorkspaceTab(job.tabId,{chat:savedChat,meta:saved.meta,messages:persistedWindow,historySnapshot:persistedWindow,historyOffset:offset,historyTotal:saved.message_count,appendKey:'',savedNotice:'Conversation saved.'});if(activeTabIdRef.current===job.tabId){historySnapshot.current=persistedWindow;setActiveChat(savedChat);setNewMeta(saved.meta);setMessages(persistedWindow);setHistoryOffset(offset);setHistoryTotal(saved.message_count);setSavedNotice('Conversation saved.');}}}
        else if(autosave){const saved=await chatApi<ChatDocument>('/chats','POST',{title:completed.find(m=>m.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,160)||'Conversation',messages:completed,meta,idempotency_key:job.requestId});updateWorkspaceTab(job.tabId,{chat:saved,historySnapshot:saved.messages,historyTotal:saved.messages.length,savedNotice:'Conversation saved.'});if(result.provider==='local')void maybeGenerateLocalTitle(saved,job.tabId,typeof result.model==='string'?result.model:job.model);}
      }catch(e){updateWorkspaceTab(job.tabId,{savedNotice:'Response received, but autosave failed: '+(e instanceof Error?e.message:'save error')});if(activeTabIdRef.current===job.tabId)setSavedNotice('Response received, but autosave failed: '+(e instanceof Error?e.message:'save error'));}
    }catch(e){const cancelled=cancelledRequestIds.current.has(job.requestId);const message=cancelled?'Request cancelled.':e instanceof Error?e.message:'Unable to connect. Try again.';if(!job.temporary&&!job.protectedChat)recordControlRequest({requestId:job.requestId,tabId:job.tabId,conversationId:job.chat?.id||null,state:cancelled?'cancelled':'failed',model:job.model||job.meta.preferred_model||'Unknown model',provider:'Unknown provider',durationMs:Date.now()-controlStartedAt,updatedAt:Date.now(),context:controlCentreContextReceipt(null)});cancelledRequestIds.current.delete(job.requestId);updateWorkspaceTab(job.tabId,{messages:job.before,draft:job.text,error:message});if(activeTabIdRef.current===job.tabId){setMessages(job.before);setDraft(job.text);setError(message);}}
    finally{
      busy.current=false;runningTab.current='';runningRequestId.current='';runningController.current=null;if(runningSnapshot.current?.requestId===job.requestId)runningSnapshot.current=null;
      const [next,...rest]=queuedRequestsRef.current;queuedRequestsRef.current=rest;setQueuedRequests(rest);setPending(!!next&&next.tabId===activeTabIdRef.current);
      if(next)void runQueuedInference(next);
    }
  }
  function cancelQueuedInference(tabId:string){const index=queuedRequestsRef.current.findIndex(job=>job.tabId===tabId);if(index<0)return;const job=queuedRequestsRef.current[index],rest=queuedRequestsRef.current.filter((_,i)=>i!==index);queuedRequestsRef.current=rest;setQueuedRequests(rest);updateWorkspaceTab(tabId,{messages:job.before,draft:job.text,savedNotice:'Queued request cancelled.'});if(activeTabIdRef.current===tabId){setMessages(job.before);setDraft(job.text);setPending(false);setSavedNotice('Queued request cancelled.');}}
  function cancelInferenceForTab(tabId:string,forceAbort=false){
    const id=runningRequestId.current,requestController=runningController.current;
    if(!id||runningTab.current!==tabId)return false;
    const snapshot=runningSnapshot.current;
    const restoreCancelledRequest=()=>{
      if(snapshot?.tabId!==tabId||snapshot.requestId!==id)return;
      const patch={messages:snapshot.before,draft:snapshot.draft,error:'Request cancelled.',savedNotice:'Request cancelled.'};
      updateWorkspaceTab(tabId,patch);
      if(activeTabIdRef.current===tabId){setMessages(snapshot.before);setDraft(snapshot.draft);setError('Request cancelled.');setSavedNotice('Request cancelled.');}
    };
    const cancelUrl='/api/chat/requests/'+encodeURIComponent(id)+'/cancel'+(snapshot?.chatId?'?chat_id='+encodeURIComponent(snapshot.chatId):'');
    const abortNow=()=>{cancelledRequestIds.current.add(id);restoreCancelledRequest();requestController?.abort();};
    if(forceAbort){void fetch(cancelUrl,{method:'POST'}).catch(()=>{});abortNow();return true;}
    void fetch(cancelUrl,{method:'POST'}).then(async response=>{
      const result=await response.json().catch(()=>({status:'unknown'}));
      const state=typeof result.status==='string'?result.status:'unknown',disposition=chatCancellationDisposition(state);
      const sameRequest=runningRequestId.current===id&&runningTab.current===tabId;
      if(disposition==='abort'){
        if(sameRequest)abortNow();
        else if(!runningRequestId.current||runningTab.current!==tabId){
          // The inference fetch can fail and clear its active ID before this
          // authoritative cancel response arrives. Reconcile that late result
          // unless a newer request has already started in the same tab.
          cancelledRequestIds.current.add(id);restoreCancelledRequest();requestController?.abort();
          setControlRequestHistory(history=>history.map(item=>item.requestId===id?{...item,state:'cancelled'}:item));
        }
        if(activeTabIdRef.current===tabId)setSavedNotice('Request cancelled.');
      }else if(disposition==='keep-response'){
        cancelledRequestIds.current.delete(id);
        if(activeTabIdRef.current===tabId)setSavedNotice('The response completed before cancellation; keeping the response.');
      }else{
        cancelledRequestIds.current.delete(id);
        if(activeTabIdRef.current===tabId)setSavedNotice(`Request is ${state}; it was not cancelled.`);
      }
    }).catch(()=>{if(activeTabIdRef.current===tabId)setSavedNotice('Could not confirm cancellation. The request is still running.');});
    return true;
  }
  function cancelActiveInference(){cancelInferenceForTab(activeTabIdRef.current);}
  async function openCollaborationSourcePicker(){
    if(temporary||protectedChat)return;
    try{
      const query=new URLSearchParams(activeChat?{chat_id:activeChat.id}:{folder_id:currentMeta.folder,project_id:currentMeta.project,task_id:currentMeta.task});
      const result=await chatApi<{sources:Array<{id:string;title:string;updated:string;message_count:number}>}>('/collaboration/sources?'+query.toString());
      setCollaborationSources(result.sources);setSourcePickerOpen(true);
    }catch(error){setError(error instanceof Error?error.message:'Could not load eligible source conversations.');}
  }
  async function submit(event?: FormEvent,regenerate=false,continueEdited=false) {
    event?.preventDefault();
    const text = draft.trim();
    const requestCollaborationSourceIds=collaborationSourcesForRequest(collaborationSourceIds,temporary,protectedChat);
    if(requestCollaborationSourceIds.length&&!platformPrefs.context_enabled){setError('Enable local context in Setup Memory before using selected chat sources.');return;}
    if(airContextConflict(currentMeta,temporary,protectedChat,useContext,requestCollaborationSourceIds.length>0)){setError('Air AI cannot be used with Temporary/Local-only, Auto Local, or local-context settings. Adjust those settings or choose Local AI.');return;}
    if ((!regenerate&&!continueEdited&&!text)||savingChat||voice.recording||voice.busy||activeChat?.meta.deleted||activeChat?.meta.archived) return;
    if(continueEdited&&(!activeChat||messages.at(-1)?.role!=='user'))return;
    if(regenerate&&(messages.at(-1)?.role!=='assistant'||messages.at(-2)?.role!=='user'))return;
    if(activeChat&&!regenerate&&!continueEdited&&historyOffset+messages.length<historyTotal){await jumpToLatest();setSavedNotice('Latest messages loaded. Press send again to continue this conversation.');return;}
    voice.stopPlayback();const originTabId=activeTabId;setError('');if(!regenerate)setDraft('');
    const next:Message[]=continueEdited?messages:regenerate?messages.slice(0,-1):[...messages,{id:crypto.randomUUID(),created:new Date().toISOString(),role:'user',content:text}];
    setMessages(next);
    if(busy.current){if(regenerate||continueEdited){setMessages(messages);setError('Wait for the current response before regenerating or continuing an edited message.');return;}const job:QueuedInference={requestId:crypto.randomUUID(),tabId:originTabId,text,before:messages,next,meta:{...currentMeta},useContext,collaborationSourceIds:[...requestCollaborationSourceIds],chat:activeChat,folder:currentMeta.folder,localOnly:requiresLocalInference(currentMeta,temporary,protectedChat)||requestCollaborationSourceIds.length>0,protectedChat,model:currentMeta.preferred_model,provider:requiresLocalInference(currentMeta,temporary,protectedChat)||currentMeta.provider_preference==='local'?'local':health?.provider||'Provider selection pending',temporary,historyTotal,regenerate,continueEdited,autoSave:currentMeta.auto_save==='always'||(currentMeta.auto_save==='inherit'&&autosave),queuedAt:Date.now()};queuedRequestsRef.current=[...queuedRequestsRef.current,job];setQueuedRequests(queuedRequestsRef.current);setPending(true);setSavedNotice('Request queued. It will run when the current local inference finishes.');return;}
    const controlStartedAt=Date.now();busy.current=true;runningTab.current=originTabId;const requestId=crypto.randomUUID();runningRequestId.current=requestId;runningController.current=new AbortController();runningSnapshot.current={tabId:originTabId,requestId,chatId:activeChat?.id||'',before:messages,draft:regenerate||continueEdited?'':text,model:currentMeta.auto_model?'Auto-select local model (pending)':currentMeta.preferred_model||health?.model||'Default model (runtime selection pending)',provider:requiresLocalInference(currentMeta,temporary,protectedChat)||currentMeta.provider_preference==='local'?'local':health?.provider||'Provider selection pending',startedAt:controlStartedAt};if(activeChat)appendIdempotency.current=requestId;else createIdempotencyKey.current=requestId;setPending(true);
    const chatAutoSave=currentMeta.auto_save==='always'||(currentMeta.auto_save==='inherit'&&autosave);let recoveryChat=activeChat;
    try {
      if(shouldPersistFirstMessageBeforeInference(chatAutoSave,temporary,!!recoveryChat)){const saved=await persistChat(next,currentMeta);if(!saved)throw Error('The user message could not be saved, so the AI request was not started.');recoveryChat=saved;}
      const response=await withInferenceSlot(()=>fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},signal:runningController.current!.signal,body:JSON.stringify({messages:next.slice(-40).map(({role,content})=>({role,content})),user_message_id:next.at(-1)?.id||'',use_local_context:!temporary&&(useContext||requestCollaborationSourceIds.length>0),workspace_chat_id:recoveryChat?.id||'',workspace_folder_id:recoveryChat?'':currentMeta.folder,collaboration_chat_ids:requestCollaborationSourceIds,...chatInferencePolicy(currentMeta,temporary,protectedChat||requestCollaborationSourceIds.length>0),local_model:currentMeta.preferred_model,request_id:requestId})}),runningController.current!.signal);
      const result=await response.json();
      if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'The request was not accepted.');
      if(typeof result.reply!=='string'||!result.reply.trim())throw Error('The model returned an empty reply.');if(!temporary&&!protectedChat)recordControlRequest({requestId,tabId:originTabId,conversationId:recoveryChat?.id||activeChat?.id||null,state:'completed',model:typeof result.model==='string'?result.model:currentMeta.preferred_model||'Unknown model',provider:typeof result.provider==='string'?result.provider:'Unknown provider',durationMs:Date.now()-controlStartedAt,updatedAt:Date.now(),context:controlCentreContextReceipt(result)});const autoModelNotice=result.auto_selected===true&&typeof result.model==='string'?` Automatically selected local model: ${result.model}.`:'';const responseNotice=autoModelNotice+(result.context_retrieval==='semantic'?'Response received using semantic local context.':result.context_retrieval==='lexical_fallback'?'Response received using keyword context because local embeddings were unavailable.':'Response received.')+(Array.isArray(result.context_citations)&&result.context_citations.length?' Sources: '+result.context_citations.map((x:{title?:string})=>x.title||'Linked reference').join('; '):'');
      const assistant:Message={id:crypto.randomUUID(),created:new Date().toISOString(),role:'assistant',content:result.reply,parent_id:next.at(-1)?.id||'',provider:typeof result.provider==='string'?result.provider:'',model:typeof result.model==='string'?result.model:''};const completed:Message[]=[...next,assistant];
      const assistantIndex=activeChat?historyTotal+(next.length-historySnapshot.current.length):next.length;const provenance={...currentMeta.provenance};delete provenance[String(assistantIndex)];if(typeof result.model==='string')provenance[String(assistantIndex)]={model:result.model,provider:result.provider||'unknown'};
      const updated={...currentMeta,provenance,bookmarks:regenerate?currentMeta.bookmarks.filter(i=>i<next.length):currentMeta.bookmarks};
      const nextContextCount=Array.isArray(result.context_sources)?result.context_sources.length:0;
      const nextContextReceipt=formatContextReceipt(result,next.slice(-40).length),nextCitations=contextCitations(result.context_citations);
      if(originTabId===activeTabIdRef.current){setNewMeta(updated);setMessages(completed);setContextCount(nextContextCount);setContextPreview(nextContextReceipt);setContextSourceCitations(nextCitations);setSavedNotice(responseNotice);}
      else {const nextTabs=tabsRef.current.map(tab=>tab.id===originTabId?{...tab,messages:completed,meta:updated,contextCount:nextContextCount,contextPreview:nextContextReceipt,contextCitations:nextCitations,error:'',savedNotice:responseNotice,unread:originTabId!==activeTabIdRef.current}:tab);tabsRef.current=nextTabs;setTabs(nextTabs);}
      if(!temporary&&chatAutoSave){if(!activeChat&&recoveryChat){const persisted=await chatApi<{revision:string;message_count:number;messages:Message[];meta:Meta}>('/chats/'+recoveryChat.id+'/messages/append','POST',{revision:recoveryChat.revision,expected_count:recoveryChat.message_count||next.length,messages:[assistant],idempotency_key:requestId,meta:updated});const all=appendBoundedHistory([],[...(recoveryChat.messages||[]),...persisted.messages],HISTORY_WINDOW).messages;const saved={...recoveryChat,revision:persisted.revision,message_count:persisted.message_count,meta:persisted.meta,messages:all};historySnapshot.current=all;setActiveChat(saved);setNewMeta(persisted.meta);setMessages(all);setHistoryOffset(Math.max(0,persisted.message_count-all.length));setHistoryTotal(persisted.message_count);updateWorkspaceTab(originTabId,{chat:saved,messages:all,meta:persisted.meta,historySnapshot:all,historyOffset:Math.max(0,persisted.message_count-all.length),historyTotal:persisted.message_count,savedNotice:'Conversation saved.'});setChatRefresh(x=>x+1);if(result.provider==='local')void maybeGenerateLocalTitle(saved,originTabId,typeof result.model==='string'?result.model:currentMeta.preferred_model);}else if(originTabId===activeTabIdRef.current){const saved=await persistChat(completed,updated);if(!activeChat&&saved&&result.provider==='local')void maybeGenerateLocalTitle(saved,originTabId,typeof result.model==='string'?result.model:currentMeta.preferred_model);}else if(activeChat){const suffix=completed.slice(messages.length);if(suffix.length){const persisted=await chatApi<{revision:string;message_count:number;messages:Message[];meta:Meta}>('/chats/'+activeChat.id+'/messages/append','POST',{revision:activeChat.revision,expected_count:historyTotal,messages:suffix,idempotency_key:requestId,meta:updated});const currentTab=tabsRef.current.find(tab=>tab.id===originTabId);const nextTabs=tabsRef.current.map(tab=>tab.id===originTabId?{...tab,chat:{...activeChat,messages:[...(activeChat.messages||[]),...persisted.messages],revision:persisted.revision,message_count:persisted.message_count,meta:persisted.meta},meta:persisted.meta,historySnapshot:[...(currentTab?.historySnapshot||[]),...persisted.messages],historyTotal:persisted.message_count,appendKey:'',savedNotice:'Conversation saved.'}:tab);tabsRef.current=nextTabs;setTabs(nextTabs);setChatRefresh(x=>x+1);}}else if(shouldCreateInactiveOriginChat(!!activeChat,originTabId===activeTabIdRef.current)){const title=completed.find(message=>message.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,160)||'Conversation';try{const saved=await chatApi<ChatDocument>('/chats','POST',unsavedChatAutosavePayload(title,completed,updated,requestId));const tab=tabsRef.current.find(item=>item.id===originTabId);const nextTabs=tabsRef.current.map(item=>item.id===originTabId?{...item,chat:saved,title:saved.title,messages:saved.messages,meta:saved.meta,historySnapshot:saved.messages,historyOffset:0,historyTotal:saved.messages.length,createKey:'',savedNotice:'Conversation saved.'}:item);tabsRef.current=nextTabs;setTabs(nextTabs);setChatRefresh(x=>x+1);if(tab&&result.provider==='local')void maybeGenerateLocalTitle(saved,originTabId,typeof result.model==='string'?result.model:currentMeta.preferred_model);}catch(e){updateWorkspaceTab(originTabId,{savedNotice:'Response received, but autosave failed: '+(e instanceof Error?e.message:'save error')});}}}
      if(voice.prefs.auto_speak&&!protectedChat)void voice.speak(result.reply);
    } catch(e){const cancelled=cancelledRequestIds.current.has(requestId);const message=cancelled?'Request cancelled.':e instanceof Error?e.message:'Unable to connect. Try again.';if(!temporary&&!protectedChat)recordControlRequest({requestId,tabId:originTabId,conversationId:recoveryChat?.id||activeChat?.id||null,state:cancelled?'cancelled':'failed',model:currentMeta.preferred_model||health?.model||'Unknown model',provider:'Unknown provider',durationMs:Date.now()-controlStartedAt,updatedAt:Date.now(),context:controlCentreContextReceipt(null)});cancelledRequestIds.current.delete(requestId);const persistedFirstMessage=!!recoveryChat&&!activeChat;if(originTabId===activeTabIdRef.current){setMessages(persistedFirstMessage?next:messages);if(!regenerate&&!continueEdited)setDraft(persistedFirstMessage?'':text);setError(message);}else{const nextTabs=tabsRef.current.map(tab=>tab.id===originTabId?{...tab,messages:persistedFirstMessage?next:messages,draft:persistedFirstMessage?'':!regenerate&&!continueEdited?text:tab.draft,error:message}:tab);tabsRef.current=nextTabs;setTabs(nextTabs);}}
    finally{busy.current=false;runningTab.current='';runningRequestId.current='';runningController.current=null;if(runningSnapshot.current?.requestId===requestId)runningSnapshot.current=null;const [queued,...rest]=queuedRequestsRef.current;queuedRequestsRef.current=rest;setQueuedRequests(rest);setPending(!!queued&&queued.tabId===activeTabIdRef.current);if(originTabId===activeTabIdRef.current)input.current?.focus();if(queued)void runQueuedInference(queued);}
  }
  function onKey(e: KeyboardEvent<HTMLTextAreaElement>){if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void submit();}}
  function navigate(next:Page){if(navigationBlocked)return;if(voice.speaking)voice.stopPlayback();setWakeOpen(false);if(next==='conversations'){setPage('chat');setChatPanel(true);setSidebarOpen(true);return;}setPage(next);if(next!=='chat')setChatPanel(false);if(compact)setSidebarOpen(false);requestAnimationFrame(()=>{if(next==='chat')input.current?.focus();else document.getElementById('everyday-main')?.focus();});}
  function loadConversation(m:Message[],id?:string){if(id){void chatApi<ChatDocument>('/chats/'+encodeURIComponent(id)+'?include_messages=false').then(openDocument).catch(e=>setSavedNotice(String(e.message||e)));return;}if(navigationBlocked||busy.current)return;createWorkspaceTab();setMessages(m);setDraft('');setError('');setUseContext(false);setContextCount(0);setSavedNotice('');setDetailTab('Chat');navigate('chat');settingsDialog.current?.close();}
  async function applyDocument(c:ChatDocument,dockDraft=''){const request=++historyRequest.current;createIdempotencyKey.current='';appendIdempotency.current='';const transferredDraft=dockDraft.slice(0,12000)||(detachedChatDraft?.chatId===c.id?detachedChatDraft.content:'');setActiveChat({...c,messages:[]});setNewMeta(c.meta);setTemporary(false);setMessages([]);historySnapshot.current=[];setHistoryOffset(0);setHistoryTotal(c.message_count||0);setHistoryLoading(true);setDraft(transferredDraft);setError('');setUseContext(false);setContextPreview('');setContextSourceCitations([]);setContextCount(0);setSavedNotice('');setDetailTab('Chat');setEditIndex(null);setChatPanel(true);navigate('chat');settingsDialog.current?.close();try{const total=c.message_count||0,offset=Math.max(0,total-50);const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+c.id+'/messages?offset='+offset+'&limit=50');if(request!==historyRequest.current)return;setMessages(page.messages);historySnapshot.current=page.messages;setActiveChat({...c,revision:page.revision,messages:page.messages});setHistoryOffset(page.offset);setHistoryTotal(page.total);await acknowledgeDetachedChatDraft(c.id);}catch(e){if(request===historyRequest.current)setError(e instanceof Error?e.message:'Could not load conversation history.');}finally{if(request===historyRequest.current)setHistoryLoading(false);}}
  function openDocument(c:ChatDocument){if(navigationBlocked||saveInFlight.current||c.meta.archived||c.meta.deleted)return;const existing=tabsRef.current.find(t=>t.chat?.id===c.id);if(existing){switchTab(existing.id);return;}if(splitChatIds.includes(c.id)){const wasFirstPane=c.id===splitChatId,dirty=wasFirstPane?splitUnsavedState.current:splitUnsavedStates.current.get(c.id)?.current;if(dirty&&!window.confirm('Move this conversation into the primary pane? Unsaved split pane messages or drafts may be lost.'))return;const remaining=splitConversationsAfterPromotion(splitChatIds,c.id);setSplitChatId(remaining[0]||'');setExtraSplitChatIds(remaining.slice(1));setSplitFocus(false);setFocusedSplitChatId('');if(wasFirstPane)splitUnsavedState.current=false;splitUnsavedStates.current.delete(c.id);setFloatingSplitPanes(current=>{const next={...current};delete next[c.id];return next;});}createWorkspaceTab();void applyDocument(c);}
  async function focusDockedConversation(c:ChatDocument,transferredDraft=''){
    if(c.meta.archived||c.meta.deleted)return;
    const safeDraft=transferredDraft.slice(0,12000);
    const existing=tabsRef.current.find(tab=>tab.chat?.id===c.id);
    if(existing){
      try{
        const total=c.message_count||0,offset=Math.max(0,total-HISTORY_WINDOW);
        const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+encodeURIComponent(c.id)+'/messages?offset='+offset+'&limit='+HISTORY_WINDOW);
        const current=tabsRef.current.find(tab=>tab.id===existing.id);
        if(!current)return;
        const currentDraft=existing.id===activeTabIdRef.current?draft:current.draft;
        const separateDraftView=dockedDraftsConflict(currentDraft,safeDraft);
        if(navigationBlocked||saveInFlight.current){
          if(pendingDockedChats.current.size<8)pendingDockedChats.current.set(c.id,{chat:c,draft:safeDraft});
          setSavedNotice('The detached Chat is safe in its existing window until this workspace is ready.');
          return;
        }
        const chat={...c,meta:current.meta,revision:page.revision,messages:page.messages};
        updateWorkspaceTab(existing.id,{chat,messages:page.messages,meta:current.meta,historySnapshot:page.messages,historyOffset:page.offset,historyTotal:page.total,draft:currentDraft,createKey:'',appendKey:''});
        if(activeTabIdRef.current===existing.id){
          historyRequest.current++;historySnapshot.current=page.messages;setActiveChat(chat);setMessages(page.messages);setHistoryOffset(page.offset);setHistoryTotal(page.total);setNewMeta(current.meta);setDraft(currentDraft);
        }
        if(separateDraftView){
          const previous=activeTabIdRef.current;
          createWorkspaceTab();
          if(activeTabIdRef.current===previous){
            if(pendingDockedChats.current.size<8)pendingDockedChats.current.set(c.id,{chat,draft:safeDraft});
            setSavedNotice('The detached Chat draft is queued so neither unsaved draft is replaced.');
            return;
          }
          void applyDocument(chat,safeDraft);
          setSavedNotice('Opened another view of this Chat so both unsaved drafts are preserved.');
          return;
        }
        const draftToKeep=safeDraft||currentDraft;
        if(draftToKeep!==currentDraft){
          updateWorkspaceTab(existing.id,{draft:draftToKeep});
          if(activeTabIdRef.current===existing.id)setDraft(draftToKeep);
        }
        if(existing.id!==activeTabIdRef.current){
          switchTab(existing.id);
          if(activeTabIdRef.current!==existing.id){
            setSavedNotice('The detached Chat is safe in its existing tab; unsaved split-pane state prevented switching.');
            return;
          }
        }
        setPage('chat');setChatPanel(true);setDetailTab('Chat');
      }catch(error){
        setSavedNotice('The detached Chat draft was received, but its latest history could not be refreshed: '+(error instanceof Error?error.message:'history load failed'));
      }
      return;
    }
    if(navigationBlocked||saveInFlight.current){
      if(pendingDockedChats.current.size<8)pendingDockedChats.current.set(c.id,{chat:c,draft:safeDraft});
      setSavedNotice('The detached Chat was returned and is queued until this workspace is ready.');
      return;
    }
    const previous=activeTabIdRef.current;
    createWorkspaceTab();
    if(activeTabIdRef.current===previous){
      if(pendingDockedChats.current.size<8)pendingDockedChats.current.set(c.id,{chat:c,draft:safeDraft});
      setSavedNotice('The detached Chat is queued until the current workspace can open a new tab.');
      return;
    }
    void applyDocument(c,safeDraft);
  }
  dockedConversationHandler.current=focusDockedConversation;
  useEffect(()=>{if(navigationBlocked||savingChat||saveInFlight.current||!pendingDockedChats.current.size)return;const queued=[...pendingDockedChats.current.values()];pendingDockedChats.current.clear();for(const item of queued)focusDockedConversation(item.chat,item.draft);},[navigationBlocked,savingChat]);
  useEffect(()=>{const id=detachedChatId||new URLSearchParams(window.location.search).get('detachedChat');if(!desktopShell||!id||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)||!restorePreferencesLoaded||!splitRestoreReady||detachedChatRestoreStarted.current)return;detachedChatRestoreStarted.current=true;let active=true;void chatApi<ChatDocument>('/chats/'+encodeURIComponent(id)+'?include_messages=false').then(chat=>{if(!active)return;if(chat.meta.archived||chat.meta.deleted){setSavedNotice('Detached conversation is archived or deleted and cannot be opened.');return;}const existing=tabsRef.current.find(tab=>tab.chat?.id===id);if(existing){if(existing.id!==activeTabIdRef.current)switchTab(existing.id);else{const duplicatePane=splitChatIds.indexOf(id);if(duplicatePane>=0)closeSplitPane(duplicatePane);}setPage('chat');setChatPanel(true);setDetailTab('Chat');return;}if(navigationBlocked||saveInFlight.current){detachedChatRestoreStarted.current=false;return;}createWorkspaceTab();void applyDocument(chat);}).catch(error=>{detachedChatRestoreStarted.current=false;if(active)setSavedNotice('Detached conversation could not be opened: '+(error instanceof Error?error.message:'invalid conversation'));});return()=>{active=false;}},[restorePreferencesLoaded,splitRestoreReady,navigationBlocked]);
  useEffect(()=>{if(!desktopShell||detachedChatId)return;const onDock=(event:Event)=>{const payload=(event as CustomEvent<unknown>).detail;if(!payload||typeof payload!=='object')return;const value=payload as {chat_id?:unknown;draft?:unknown};const id=value.chat_id,draft=typeof value.draft==='string'?value.draft.slice(0,12000):'';if(typeof id!=='string'||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id))return;try{persistVirtualWorkspaceRegistry(setWorkspaceDetachedConversation(virtualWorkspaceRegistry,virtualWorkspaceRegistry.activeWorkspaceId,id,false));}catch(error){setSavedNotice(error instanceof Error?error.message:'Detached workspace reference could not be cleared.');}void chatApi<ChatDocument>('/chats/'+encodeURIComponent(id)+'?include_messages=false').then(chat=>dockedConversationHandler.current(chat,draft)).catch(error=>setSavedNotice('Docked conversation could not be opened: '+(error instanceof Error?error.message:'invalid conversation')));};window.addEventListener('vaikunth-desktop-dock-chat',onDock);return()=>window.removeEventListener('vaikunth-desktop-dock-chat',onDock);},[virtualWorkspaceRegistry]);
    async function detachSplitConversation(id:string,draft:string):Promise<boolean>{try{const workspaceId=activeVirtualWorkspace.id;const {invoke}=await import('@tauri-apps/api/core');await invoke('desktop_open_chat_window',{chatId:id,draft});persistVirtualWorkspaceRegistry(setWorkspaceDetachedConversation(virtualWorkspaceRegistry,workspaceId,id,true));return true;}catch(error){setSavedNotice('Native Chat window could not be opened: '+(error instanceof Error?error.message:'desktop capability unavailable'));return false;}}
  async function dockDetachedConversation(){const chatId=detachedChatId;if(!chatId)return;const eligible=detachedChatDockEligible({detachedChatId:chatId,activeChatId:activeChat?.id||null,recoveryEnabled:draftRecovery,recoveryReadyFor,hasEdit:editIndex!==null,saving:savingChat,requestActive:busy.current,queuedRequests:queuedRequestsRef.current.length,messagesUnchanged:!!activeChat&&JSON.stringify(messages)===JSON.stringify(activeChat.messages)});if(!eligible){if(!activeChat||activeChat.id!==chatId||draftRecovery&&recoveryReadyFor!==chatId)setSavedNotice('Wait for this saved conversation and its recovery state to finish loading before docking.');else setSavedNotice('Save or discard pending edits and requests before docking this window.');return;}try{await draftRecoveryQueue.current.drain();const {invoke}=await import('@tauri-apps/api/core');await invoke('desktop_dock_chat_window',{chatId,draft:draft.slice(0,12000)});}catch(error){setSavedNotice('Conversation could not be docked: '+(error instanceof Error?error.message:'draft transfer failed'));}}
  async function openMiniVaikunth(){try{const {invoke}=await import('@tauri-apps/api/core');await invoke('desktop_open_mini_window');}catch(error){setSavedNotice('Mini Vaikunth could not be opened: '+(error instanceof Error?error.message:'desktop capability unavailable'));}}
  function splitDirtyState(chatId:string){
    if(chatId===splitChatId){splitUnsavedStates.current.set(chatId,splitUnsavedState);return splitUnsavedState;}
    let state=splitUnsavedStates.current.get(chatId);if(!state){state={current:false};splitUnsavedStates.current.set(chatId,state);}return state;
  }
  function setVisiblePaneCount(count:number):boolean{
    const dropped=splitChatIds.slice(Math.max(0,count-1));
    const droppedDirty=dropped.some(id=>(id===splitChatId?splitUnsavedState.current:splitUnsavedStates.current.get(id)?.current)===true);
    if(droppedDirty&&!window.confirm('This layout change closes panes with unsaved messages or drafts. Continue?'))return false;
    for(const id of dropped){const state=splitUnsavedStates.current.get(id);if(state)state.current=false;splitUnsavedStates.current.delete(id);}
    if(count<=1){setSplitChatId('');setExtraSplitChatIds([]);setSplitFocus(false);setFocusedSplitChatId('');splitUnsavedState.current=false;for(const id of dropped)splitUnsavedStates.current.delete(id);return true;}
    const primaryId=activeChat?.id||'';
    const candidates=eligibleOpenSplitChatIds(tabsRef.current,primaryId);
    const selected=selectWorkspaceChatIds(candidates,splitChatIds,count);
    if(selected.length<count-1)setSavedNotice(`Only ${selected.length+1} eligible saved conversations are open. Open more saved chats in tabs to fill this layout.`);
    if(!selected.length)return false;
    setSplitChatId(selected[0]);setExtraSplitChatIds(selected.slice(1));setSplitFocus(false);setFocusedSplitChatId('');
    return selected.length===count-1;
  }
  function applyQuickWorkspaceLayout(id:string){
    const preset=workspaceQuickLayouts.find(layout=>layout.id===id);if(!preset)return;
    if(preset.paneCount>workspacePaneCapacity){setSavedNotice(`Open ${preset.paneCount} eligible saved Chats in tabs before using this layout.`);return;}
    if(!setVisiblePaneCount(preset.paneCount))return;
    setWorkspaceLayoutOverride(null);setWorkspaceArrangement(preset.arrangement);setWorkspaceSplitRatios({});setSelectedWorkspacePresetId('');
  }
  function selectSplitPane(index:number,chatId:string){
    if(!chatId||chatId===activeChat?.id)return;
    const ids=splitChatIds,previousId=ids[index];if(ids.includes(chatId)&&previousId!==chatId)return;ids[index]=chatId;const unique=[...new Set(ids)].slice(0,8);setSplitChatId(unique[0]||'');setExtraSplitChatIds(unique.slice(1));
    const previousState=splitUnsavedStates.current.get(previousId);if(previousState)previousState.current=false;splitUnsavedStates.current.delete(previousId);
    if(index===0)splitUnsavedState.current=false;
    if(splitFocus)setFocusedSplitChatId(chatId);
  }
  function closeSplitPane(index:number){
    const ids=splitChatIds;if(index<0||index>=ids.length)return;
    const removed=ids[index];const remaining=ids.filter((_,i)=>i!==index);
    if(index===0)splitUnsavedState.current=false;
    splitUnsavedStates.current.delete(removed);
    setSplitChatId(remaining[0]||'');setExtraSplitChatIds(remaining.slice(1));setSplitFocus(false);setFocusedSplitChatId('');
  }
  async function moveFloatingPaneToTab(index:number,state:SplitPaneTabTransfer){
    const conversationId=state.chat.id;
    if(!floatingSplitPanes[conversationId]||splitChatIds[index]!==conversationId)return;
    if(navigationBlocked||saveInFlight.current||state.pending||state.saving||state.paging){setSavedNotice('Wait for the current Chat operation to finish before moving this pane.');return;}
    if(!showChatForFloatingAction())return;
    let existing=tabsRef.current.find(tab=>tab.chat?.id===conversationId);
    const incomingMessages=mergeSplitPaneTransferMessages(state.messages,state.unsaved);
    let disposition=splitPaneTabTransferDisposition(existing?{hasUnsaved:!!existing.draft.trim()||JSON.stringify(existing.messages)!==JSON.stringify(existing.chat?.messages||[]),draft:existing.draft,messages:existing.messages}:null,{hasUnsaved:state.unsaved.length>0||!!state.draft.trim(),draft:state.draft,messages:incomingMessages});
    if(disposition==='conflict'){setSavedNotice('This conversation already has different unsaved work in another tab. Save or resolve that tab before moving the floating pane.');return;}
    if(state.recoveryId){
      try{
        // Promote the durable split draft to the canonical saved-chat key before
        // preparing the destination. Keep the split-only record until the
        // destination is ready and all conflict checks have passed.
        if(state.draft.trim())await chatApi('/drafts/'+encodeURIComponent(conversationId),'PUT',{content:state.draft,revision:state.chat.revision,chat_id:conversationId,folder_id:state.chat.meta.folder,independent:false});
      }catch{setSavedNotice('The split draft recovery record could not be transferred safely. The floating pane is still open.');return;}
    }
    if(splitChatIdsRef.current[index]!==conversationId){setSavedNotice('The split layout changed while the pane was moving. The pane remains open.');return;}
    existing=tabsRef.current.find(tab=>tab.chat?.id===conversationId);
    disposition=splitPaneTabTransferDisposition(existing?{hasUnsaved:!!existing.draft.trim()||JSON.stringify(existing.messages)!==JSON.stringify(existing.chat?.messages||[]),draft:existing.draft,messages:existing.messages}:null,{hasUnsaved:state.unsaved.length>0||!!state.draft.trim(),draft:state.draft,messages:incomingMessages});
    if(disposition==='conflict'){setSavedNotice('This conversation acquired different unsaved work during the move. The floating pane remains open.');return;}
    let targetId:string;
    if(existing){
      targetId=existing.id;
      if(disposition==='use-floating-pane'){
        const meta={...state.chat.meta,provider_preference:state.providerPreference,preferred_model:state.model===AUTO_LOCAL_MODEL_CHOICE?state.chat.meta.preferred_model:state.model,auto_model:state.model===AUTO_LOCAL_MODEL_CHOICE};
        updateWorkspaceTab(existing.id,{title:state.chat.title,chat:{...state.chat,messages:[...state.chat.messages]},messages:incomingMessages,meta,draft:state.draft,useContext:state.useContext,collaborationSourceIds:[...state.collaborationSourceIds],detailTab:state.detailTab,historyOffset:state.offset,historyTotal:state.total,historySnapshot:[...state.chat.messages],scrollTop:state.scrollTop});
      }
    }else{
      const id=crypto.randomUUID(),groupId=tabGroups.some(group=>group.id===selectedTabGroupId)?selectedTabGroupId:'';
      const meta={...state.chat.meta,provider_preference:state.providerPreference,preferred_model:state.model===AUTO_LOCAL_MODEL_CHOICE?state.chat.meta.preferred_model:state.model,auto_model:state.model===AUTO_LOCAL_MODEL_CHOICE};
      const tab:WorkspaceTab={...emptyWorkspaceTab(id,state.chat.meta.folder),workspaceId:virtualWorkspaceRegistry.activeWorkspaceId,title:state.chat.title,chat:{...state.chat,messages:[...state.chat.messages]},messages:incomingMessages,meta,temporary:false,pinned:false,groupId,draft:state.draft,useContext:state.useContext,collaborationSourceIds:[...state.collaborationSourceIds],detailTab:state.detailTab,page:'chat',chatPanel:true,historyOffset:state.offset,historyTotal:state.total,historySnapshot:[...state.chat.messages],scrollTop:state.scrollTop};
      replaceTabs(orderWorkspaceTabs([...tabsRef.current,tab],tabGroups));targetId=id;
    }
    if(state.recoveryId){
      try{await chatApi('/drafts/'+encodeURIComponent(state.recoveryId),'DELETE');}
      catch{setSavedNotice('The destination is ready, but split draft cleanup failed. The floating pane remains open with its recovery copy. Retry the move after checking draft recovery.');return;}
    }
    clearSplitDraftRecoveryId(localStorage,conversationId);
    setFloatingSplitPanes(current=>{const next={...current};delete next[conversationId];return next;});
    closeSplitPane(index);switchTab(targetId,true);setSavedNotice('Floating Chat moved into its existing conversation tab. Its canonical conversation and unsaved state were kept.');
  }
  function swapSplitPane(index:number){
    if(index===0){swapSplitConversations();return;}
    const ids=splitChatIds;if(index>=ids.length)return;[ids[0],ids[index]]=[ids[index],ids[0]];setSplitChatId(ids[0]);setExtraSplitChatIds(ids.slice(1));
  }
  function openConversationBeside(chatId:string){
    if(!canOpenSplitConversation(activeChat?.id||'',chatId,navigationBlocked)||saveInFlight.current)return;
    const replacedDirty=splitChatIds.filter(id=>id!==chatId).some(id=>(id===splitChatId?splitUnsavedState.current:splitUnsavedStates.current.get(id)?.current)===true);
    if(replacedDirty&&!window.confirm('Replace the split layout? One or more panes have unsaved messages or drafts.'))return;
    setPage('chat');setChatPanel(true);setSidebarOpen(false);setSplitFocus(false);setFocusedSplitChatId('');splitUnsavedState.current=false;setSplitChatId(chatId);setExtraSplitChatIds([]);settingsDialog.current?.close();requestAnimationFrame(()=>input.current?.focus());
  }
  function swapSplitConversations(){
    const primaryId=activeChat?.id,targetId=splitChatId;if(!primaryId||!targetId||primaryId===targetId)return;
    const existing=tabsRef.current.find(tab=>tab.chat?.id===targetId);
    splitUnsavedState.current=false;splitUnsavedStates.current.delete(targetId);setSplitChatId(primaryId);
    if(existing){switchTab(existing.id,true);return;}
    void chatApi<ChatDocument>('/chats/'+encodeURIComponent(targetId)+'?include_messages=false').then(document=>{
      const opened=tabsRef.current.find(tab=>tab.chat?.id===targetId);if(opened){switchTab(opened.id,true);return;}
      if(navigationBlocked||saveInFlight.current){setSavedNotice('Pane swap could not finish while this conversation is saving or running.');return;}
      createWorkspaceTab();void applyDocument(document);
    }).catch(error=>setSavedNotice(error instanceof Error?error.message:'Could not swap these conversations.'));
  }
  function captureHistoryAnchor(preferredIndex?:number){const box=scrollBox.current;if(!box)return;const preferred=preferredIndex===undefined?null:messages[preferredIndex],preferredNode=preferred?.id?box.querySelector<HTMLElement>(`[data-message-id="${CSS.escape(preferred.id)}"]`):null;const bounds=box.getBoundingClientRect();const node=preferredNode||[...box.querySelectorAll<HTMLElement>('[data-message-id]')].find(item=>{const rect=item.getBoundingClientRect();return rect.bottom>bounds.top&&rect.top<bounds.bottom;});const id=node?.dataset.messageId;if(id)preserveAnchor.current={id,top:node!.getBoundingClientRect().top};}
  async function loadOlder(){
    if(!activeChat||historyLoading||historyOffset<=0)return;
    const request=historyRequest.current,revision=activeChat.revision,offset=Math.max(0,historyOffset-50),box=scrollBox.current;
    captureHistoryAnchor();preserveScroll.current=box?.scrollHeight??null;setHistoryLoading(true);
    try{
      const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages?offset='+offset+'&limit=50');
      if(request!==historyRequest.current)return;
      if(page.revision!==revision){preserveScroll.current=null;preserveAnchor.current=null;setSavedNotice('This conversation changed elsewhere. Reopen it to load the latest revision.');return;}
      const seen=new Set(messages.map(m=>m.id).filter(Boolean));
      const unique=page.messages.filter(m=>{if(m.id&&seen.has(m.id))return false;if(m.id)seen.add(m.id);return true;});
      const windowed=[...unique,...messages].slice(0,HISTORY_WINDOW);
      historySnapshot.current=windowed;setMessages(windowed);setHistoryOffset(page.offset);setHistoryTotal(page.total);
    }catch(e){preserveScroll.current=null;preserveAnchor.current=null;setError(e instanceof Error?e.message:'Could not load older messages.');}
    finally{if(request===historyRequest.current)setHistoryLoading(false);}
  }
  async function loadNewer(){
    if(!activeChat||historyLoading||historyOffset+messages.length>=historyTotal)return;
    const request=historyRequest.current,revision=activeChat.revision,offset=historyOffset+messages.length,box=scrollBox.current;
    captureHistoryAnchor(messages.length===HISTORY_WINDOW?50:0);preserveScroll.current=box?.scrollHeight??null;setHistoryLoading(true);
    try{
      const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages?offset='+offset+'&limit=50');
      if(request!==historyRequest.current)return;
      if(page.revision!==revision){preserveScroll.current=null;preserveAnchor.current=null;setSavedNotice('This conversation changed elsewhere. Reopen it to load the latest revision.');return;}
      const seen=new Set(messages.map(m=>m.id).filter(Boolean));
      const unique=page.messages.filter(m=>{if(m.id&&seen.has(m.id))return false;if(m.id)seen.add(m.id);return true;});
      const combined=[...messages,...unique],dropped=Math.max(0,combined.length-HISTORY_WINDOW),windowed=combined.slice(dropped);
      historySnapshot.current=windowed;setMessages(windowed);setHistoryOffset(historyOffset+dropped);setHistoryTotal(page.total);
    }catch(e){preserveScroll.current=null;preserveAnchor.current=null;setError(e instanceof Error?e.message:'Could not load newer messages.');}
    finally{if(request===historyRequest.current)setHistoryLoading(false);}
  }
  async function jumpToLatest(){
    if(!activeChat){bottom.current?.scrollIntoView({block:'end',behavior:'smooth'});return;}
    if(historyLoading)return;
    const request=++historyRequest.current,revision=activeChat.revision;setHistoryLoading(true);
    try{
      const state=await chatApi<{message_count:number;revision:string}>('/chats/'+activeChat.id+'?include_messages=false');
      if(request!==historyRequest.current)return;
      if(state.revision!==revision){setSavedNotice('This conversation changed elsewhere. Reopen it before jumping to the latest message.');return;}
      const total=state.message_count||0,offset=Math.max(0,total-50);
      const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages?offset='+offset+'&limit=50');
      if(request!==historyRequest.current)return;
      if(page.revision!==revision){setSavedNotice('This conversation changed elsewhere. Reopen it before jumping to the latest message.');return;}
      historySnapshot.current=page.messages;setHistoryOffset(page.offset);setHistoryTotal(page.total);setMessages(page.messages);
    }catch(e){if(request===historyRequest.current)setError(e instanceof Error?e.message:'Could not load the latest messages.');}
    finally{if(request===historyRequest.current)setHistoryLoading(false);}
  }
  async function jumpToMessage(ident:string){if(!activeChat||historyLoading)return;const request=++historyRequest.current;setHistoryLoading(true);try{const target=await chatApi<{ordinal:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages/'+encodeURIComponent(ident));if(request!==historyRequest.current)return;if(target.revision!==activeChat.revision){setSavedNotice('This conversation changed elsewhere. Reopen it before jumping to a bookmark.');return;}const offset=Math.floor(target.ordinal/50)*50;const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+activeChat.id+'/messages?offset='+offset+'&limit=50');if(request!==historyRequest.current)return;if(!searchTargetPageMatches(ident,target.revision,page.revision,page.messages.map(message=>message.id||''),activeChat.revision)){setSavedNotice('This conversation changed elsewhere. Reopen it before jumping to a bookmark.');return;}historySnapshot.current=page.messages;setHistoryOffset(page.offset);setHistoryTotal(page.total);jumpTarget.current=ident;setMessages(page.messages);}catch(e){if(request===historyRequest.current)setError(e instanceof Error?e.message:'Could not open bookmarked message.');}finally{if(request===historyRequest.current)setHistoryLoading(false);}}
  async function openContextSource(citation:ContextCitation){const target=relatedMessageTarget(citation);if(!target||navigationBlocked||saveInFlight.current)return;const existing=tabsRef.current.find(tab=>tab.chat?.id===target.chatId);if(existing){if(existing.id===activeTabId){void jumpToMessage(target.messageId);return;}pendingContextJump.current={chatId:target.chatId,messageId:target.messageId};switchTab(existing.id);if(activeTabIdRef.current!==existing.id)pendingContextJump.current=null;return;}try{const chat=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(target.chatId)+'?include_messages=false');if(chat.meta.archived||chat.meta.deleted)throw Error('This source conversation is archived or deleted.');saveCurrentTab();const tab=emptyWorkspaceTab(crypto.randomUUID(),chat.meta.folder,false,chat.meta.preferred_model);tab.title=chat.title;tab.chat={...chat,messages:[]};tab.historyTotal=chat.message_count||0;replaceTabs([...tabsRef.current,tab]);pendingContextJump.current={chatId:target.chatId,messageId:target.messageId};switchTab(tab.id);setChatPanel(true);setPage('chat');}catch(e){setError(e instanceof Error?e.message:'Could not open the related source message.');}}
  useEffect(()=>{const target=pendingContextJump.current;if(!target||!activeChat||activeChat.id!==target.chatId||historyLoading)return;pendingContextJump.current=null;void jumpToMessage(target.messageId);},[activeChat?.id,historyLoading]);
  async function openBookmarkedMessage(chat:ChatInfo,ident:string){if(navBlocked||busy.current||saveInFlight.current)return;const existing=existingBookmarkTargetTab(tabsRef.current,chat.id,activeTabId);if(existing){if(existing.alreadyActive){void jumpToMessage(ident);return;}pendingContextJump.current={chatId:chat.id,messageId:ident};switchTab(existing.tabId);if(activeTabIdRef.current!==existing.tabId)pendingContextJump.current=null;return;}if(unsaved&&!window.confirm('Replace current session? Save unsaved changes first.'))return;const request=++historyRequest.current;setHistoryLoading(true);try{const target=await chatApi<{ordinal:number;total:number;revision:string}>('/chats/'+chat.id+'/messages/'+encodeURIComponent(ident));if(request!==historyRequest.current)return;const offset=Math.floor(target.ordinal/50)*50;const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+chat.id+'/messages?offset='+offset+'&limit=50');if(request!==historyRequest.current)return;if(!searchTargetPageMatches(ident,target.revision,page.revision,page.messages.map(message=>message.id||''))){throw Error('Conversation changed during message navigation. Search again and retry.');}const full=await chatApi<ChatDocument>('/chats/'+chat.id+'?include_messages=false');if(request!==historyRequest.current)return;if(full.revision!==page.revision){throw Error('Conversation changed during message navigation. Search again and retry.');}setActiveChat({...full,revision:page.revision,messages:page.messages});setNewMeta(full.meta);setTemporary(false);historySnapshot.current=page.messages;setHistoryOffset(page.offset);setHistoryTotal(page.total);setMessages(page.messages);setDraft('');setError('');setNewMeta(full.meta);setDetailTab('Chat');setChatPanel(true);jumpTarget.current=ident;setPage('chat');settingsDialog.current?.close();}catch(e){if(request===historyRequest.current)setError(e instanceof Error?e.message:'Could not open bookmarked message.');}finally{if(request===historyRequest.current)setHistoryLoading(false);}}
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
  function addVision(question:string,reply:string,scope:string,provider:string){if(busy.current||protectedChat&&!['local','local-ocr'].includes(provider)){setSavedNotice('Protected chats can add results only from local Vision. The image itself is not saved.');return;}const now=new Date().toISOString();const next:Message[]=[...messages,{id:crypto.randomUUID(),created:now,role:'user',content:`[Visual input: ${scope}] ${question}`},{id:crypto.randomUUID(),created:now,role:'assistant',content:reply}];setMessages(next);if(autosave&&!temporary)void persistChat(next);if(!protectedChat&&voice.prefs.auto_speak)visionSpeakAfterClose.current=reply;settingsDialog.current?.close();}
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
  function reset(folder='',temp=false,preferredModel=''){setWakeOpen(false);if(voice.recording||voice.busy||savingChat||saveInFlight.current)return;createWorkspaceTab(folder,temp,preferredModel);}
  const desktopAction=useRef<(action:string)=>void>(()=>{});
  desktopAction.current=(action)=>{if(action==='new-chat')reset();else if(action==='search')navigate('search');else if(action==='today')navigate('today');else if(action==='settings')settingsButton.current?.click();else if(action==='open'||action==='toggle'){if(compact)setSidebarOpen(true);}else if(action==='stop-capture'){stopMediaSessions(voice,name=>window.dispatchEvent(new Event(name)));setWakeOpen(false);}};
  useEffect(()=>{const listener=(event:Event)=>desktopAction.current((event as CustomEvent<string>).detail);window.addEventListener('vaikunth-desktop-action',listener);return()=>window.removeEventListener('vaikunth-desktop-action',listener);},[]);
  async function persistChat(m:Message[],meta:Meta=currentMeta){if(temporary||!m.length||saveInFlight.current)return;const snapshot=historySnapshot.current;const sameLoaded=!!activeChat&&m.length===snapshot.length&&snapshot.every((x,i)=>x.id===m[i]?.id&&x.content===m[i]?.content&&x.role===m[i]?.role);const appending=!!activeChat&&m.length>snapshot.length&&snapshot.every((x,i)=>x.id===m[i]?.id&&x.content===m[i]?.content&&x.role===m[i]?.role);if(activeChat&&sameLoaded){if(JSON.stringify(meta)===JSON.stringify(activeChat.meta)){setSavedNotice('No changes to save.');return;}saveInFlight.current=true;setSavingChat(true);try{const updated=await chatApi<ChatDocument>('/chats/'+activeChat.id+'/organize?include_messages=false','PUT',{title:activeChat.title,tags:activeChat.tags,revision:activeChat.revision,meta});setActiveChat({...updated,messages:snapshot});setNewMeta(updated.meta);setSavedNotice('Conversation details saved.');setChatRefresh(x=>x+1);}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save conversation details.');}finally{saveInFlight.current=false;setSavingChat(false);}return;}if(activeChat&&(historyOffset>0||m.length!==historyTotal)&&!appending){setSavedNotice('This conversation is only partially loaded. Message edits are protected from overwriting saved history.');return;}if(appending){if(!appendIdempotency.current)appendIdempotency.current=crypto.randomUUID();}else if(!activeChat&&!createIdempotencyKey.current)createIdempotencyKey.current=crypto.randomUUID();saveInFlight.current=true;setSavingChat(true);try{if(appending&&activeChat){const suffix=m.slice(snapshot.length);const result=await chatApi<{revision:string;message_count:number;messages:Message[];meta:Meta}>('/chats/'+activeChat.id+'/messages/append','POST',{revision:activeChat.revision,expected_count:historyTotal,messages:suffix,idempotency_key:appendIdempotency.current,meta});const persisted=appendBoundedHistory(snapshot,result.messages,HISTORY_WINDOW).messages;appendIdempotency.current='';historySnapshot.current=persisted;setActiveChat({...activeChat,revision:result.revision,message_count:result.message_count,meta:result.meta,messages:persisted});setNewMeta(result.meta);setMessages(persisted);setHistoryOffset(Math.max(0,result.message_count-persisted.length));setHistoryTotal(result.message_count);setSavedNotice('Conversation saved.');setChatRefresh(x=>x+1);return;}const title=activeChat?.title||m.find(x=>x.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,160)||'Conversation';const c=await chatApi<ChatDocument>('/chats'+(activeChat?'/'+activeChat.id:''),activeChat?'PUT':'POST',{title,messages:m,revision:activeChat?.revision||'',tags:activeChat?.tags||'',meta,idempotency_key:activeChat?'':createIdempotencyKey.current});if(!activeChat)createIdempotencyKey.current='';const persisted=appendBoundedHistory([],c.messages,HISTORY_WINDOW).messages;const saved={...c,messages:persisted};historySnapshot.current=persisted;setActiveChat(saved);setNewMeta(saved.meta);setMessages(persisted);setHistoryOffset(Math.max(0,(c.message_count||c.messages.length)-persisted.length));setHistoryTotal(c.message_count||c.messages.length);setSavedNotice('Conversation saved.');setChatRefresh(x=>x+1);return saved;}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save conversation.');}finally{saveInFlight.current=false;setSavingChat(false);}}
  async function saveAssistantResponseAsFile(message:Message){
    const saved=activeChat,originTabId=activeTabIdRef.current;
    if(!canSaveGeneratedResponse({savedConversation:!!saved,temporary,role:message.role,content:message.content})||!saved||generatedFileBusy.current||savingChat||busy.current)return;
    generatedFileBusy.current=true;setGeneratedFileMessageId(message.id||'assistant-response');
    const file=new File([message.content],generatedResponseFilename(message.id||crypto.randomUUID()),{type:'text/markdown'});
    const form=new FormData();form.append('file',file);
    const parse=async(response:Response)=>{const payload=await response.json().catch(()=>({}));if(!response.ok)throw Error(typeof payload.detail==='string'?payload.detail:'Could not save the generated file.');return payload;};
    try{
      let attachmentScope:'managed'|'private'='managed';
      if(saved.meta.folder){const status=await chatApi('/folders/'+encodeURIComponent(saved.meta.folder)+'/key-protection');attachmentScope=generatedAttachmentScope(status);}
      if(attachmentScope==='private'){
        await parse(await fetch('/api/setup/chat-private/chats/'+encodeURIComponent(saved.id)+'/files',{method:'POST',body:form,cache:'no-store'}));
        updateWorkspaceTab(originTabId,{savedNotice:'Assistant response saved as an encrypted private attachment.'});
        if(activeTabIdRef.current===originTabId&&activeChat?.id===saved.id)setSavedNotice('Assistant response saved as an encrypted private attachment.');
        return;
      }
      if(saved.meta.linked_files.length>=20)throw Error('This chat already has 20 linked files. Remove a link before saving another response.');
      const uploaded=await parse(await fetch('/api/setup/files',{method:'POST',body:form,cache:'no-store'})) as {record_id?:unknown};
      if(typeof uploaded.record_id!=='string')throw Error('The managed file was uploaded without a linkable Knowledge record.');
      try{
        const meta={...saved.meta,linked_files:[...saved.meta.linked_files,uploaded.record_id]};
        const linked=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(saved.id)+'/organize?include_messages=false','PUT',{title:saved.title,tags:saved.tags,revision:saved.revision,meta});
        const tab=tabsRef.current.find(item=>item.id===originTabId);
        const priorMessages=tab?.chat?.id===saved.id?tab.chat.messages:saved.messages;
        const nextChat={...saved,...linked,messages:priorMessages};
        updateWorkspaceTab(originTabId,{chat:nextChat,meta:linked.meta,savedNotice:'Assistant response saved as an encrypted managed file and linked to this chat.'});
        if(activeTabIdRef.current===originTabId&&activeChat?.id===saved.id){setActiveChat(nextChat);setNewMeta(linked.meta);setChatRefresh(value=>value+1);setSavedNotice('Assistant response saved as an encrypted managed file and linked to this chat.');}
      }catch(error){
        let removed=false;
        try{const cleanup=await fetch('/api/setup/records/'+encodeURIComponent(uploaded.record_id),{method:'DELETE',cache:'no-store'});removed=cleanup.ok;}
        catch{}
        if(!removed)throw Error('The response file was uploaded but the chat link conflicted; the file remains in My Files for recovery.');
        throw error;
      }
    }catch(error){setSavedNotice(error instanceof Error?error.message:'Could not save the generated file.');}
    finally{generatedFileBusy.current=false;setGeneratedFileMessageId('');}
  }
  async function saveChat(){if(savingChat||busy.current||temporary||!messages.length)return;const saved=await persistChat(messages);const current=saved||activeChat;if(current&&canGenerateLocalTitle(current.title,current.messages))void maybeGenerateLocalTitle(current,activeTabId,currentMeta.preferred_model);}
  function saveDetails(m:Meta){if(navBlocked||temporary||!messages.length)return;void persistChat(messages,m);setUseContext(false);setContextPreview('');}
  async function bookmark(absoluteIndex:number){if(navBlocked||temporary)return;const localIndex=absoluteIndex-historyOffset;const message=messages[localIndex];if(!message)return;const ident=message.id||crypto.randomUUID();const bookmark_ids=currentMeta.bookmark_ids.includes(ident)?currentMeta.bookmark_ids.filter(x=>x!==ident):[...currentMeta.bookmark_ids,ident];const next={...currentMeta,bookmark_ids};if(activeChat){try{const updated=await chatApi<ChatDocument>('/chats/'+activeChat.id+'/organize?include_messages=false','PUT',{title:activeChat.title,tags:activeChat.tags,revision:activeChat.revision,meta:next});setNewMeta(updated.meta);setActiveChat({...activeChat,...updated,messages});setChatRefresh(x=>x+1);setSavedNotice('Bookmark saved.');}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save bookmark.');}return;}const updatedMessages=messages.map((m,i)=>i===localIndex?{...m,id:ident}:m);setMessages(updatedMessages);void persistChat(updatedMessages,next);}
  async function editMessage(i:number){if(navBlocked||!editText.trim())return;const message=messages[i];if(!message||message.role!=='user')return;if(activeChat&&!temporary&&message.id){if(!window.confirm('Save this edit as a new active branch? The original response branch will remain available in conversation versions.'))return;try{const content=editText.trim(),prior=editRequest.current,key=prior?.messageId===message.id&&prior.content===content?prior.key:crypto.randomUUID();editRequest.current={messageId:message.id,content,key};setHistoryLoading(true);const result=await chatApi<{revision:string;message_count:number;offset:number;messages:Message[];meta:Meta}>(`/chats/${activeChat.id}/messages/${encodeURIComponent(message.id)}`,'PATCH',{revision:activeChat.revision,content,idempotency_key:key});editRequest.current=null;historySnapshot.current=result.messages;setMessages(result.messages);setHistoryOffset(result.offset);setHistoryTotal(result.message_count);setActiveChat({...activeChat,revision:result.revision,message_count:result.message_count,meta:result.meta,messages:result.messages});setNewMeta(result.meta);setDraft('');setEditIndex(null);setChatRefresh(x=>x+1);setSavedNotice('Edit saved. Generate a response to continue this branch; the prior response is preserved in Versions.');}catch(e){setSavedNotice(e instanceof Error?e.message:'Could not save message edit.');}finally{setHistoryLoading(false);}return;}if(!window.confirm('Use this edited question as a draft and remove following messages from the active view?'))return;setMessages(messages.slice(0,i));setDraft(editText.trim());setNewMeta({...currentMeta,bookmarks:currentMeta.bookmarks.filter(n=>n<historyOffset+i),provenance:Object.fromEntries(Object.entries(currentMeta.provenance).filter(([n])=>Number(n)<historyOffset+i))});setEditIndex(null);input.current?.focus();}
  function branchFrom(i:number){if(!activeChat||activeDirty||navBlocked)return;void chatApi<ChatDocument>('/chats/'+activeChat.id+'/fork?include_messages=false','POST',{title:(activeChat.title+' (branch)').slice(0,160),through:i+1}).then(c=>{setChatRefresh(x=>x+1);openDocument(c);}).catch(e=>setSavedNotice(e.message));}
  const chatTitle=activeChat?.title||messages.find(m=>m.role==='user')?.content.replace(/\s+/g,' ').trim()||'New conversation';
  const dockDetachedEligible=detachedChatDockEligible({detachedChatId,activeChatId:activeChat?.id||null,recoveryEnabled:draftRecovery,recoveryReadyFor,hasEdit:editIndex!==null,saving:savingChat,requestActive:busy.current,queuedRequests:queuedRequests.length,messagesUnchanged:!!activeChat&&JSON.stringify(messages)===JSON.stringify(activeChat.messages)});
  const detachActiveEligible=desktopShell&&!detachedChatId&&canDetachSavedChat({chatId:activeChat?.id||null,temporary,folderId:currentMeta.folder,projectId:currentMeta.project,taskId:currentMeta.task,archived:!!activeChat?.meta.archived,deleted:!!activeChat?.meta.deleted,editing:editIndex!==null,hasUnsavedChanges:activeDirty,saving:savingChat,requestActive:busy.current,queuedRequests:queuedRequests.length});
  const workspaceCommands:WorkspaceCommand[]=[
    {id:'new-chat',title:'New Chat',description:'Open a fresh conversation tab',keywords:['conversation','tab'],shortcut:'Ctrl+N',disabled:navigationBlocked||voice.recording||voice.busy||savingChat,run:()=>reset()},
    {id:'universal-action-desk',title:'Open Vaikunth Actions',description:'Create a local task, project, note, reminder, or timer with review and approval',keywords:['task','project','note','reminder','timer','action','voice'],disabled:voice.recording||voice.busy,run:openGlobalActionDesk},
    {id:'search-chats',title:'Search Chats',description:'Open indexed conversation search',keywords:['find','messages'],disabled:navigationBlocked,run:()=>navigate('search')},
    {id:'browse-conversations',title:'Open conversations',description:'Browse saved Chat history',keywords:['history'],disabled:navigationBlocked,run:()=>navigate('conversations')},
    {id:'create-tab-group',title:'Create tab group',description:'Name and create a group for the active tab',keywords:['organize'],disabled:navigationBlocked||tabGroups.length>=20||temporary,run:createTabGroup},
    {id:'open-split',title:'Open split pane',description:'Place another already-open saved Chat beside this one',keywords:['layout','pane'],disabled:navigationBlocked||temporary||!activeChat||tabs.filter(tab=>tab.chat&&!tab.chat.meta.archived&&!tab.chat.meta.deleted&&tab.chat.id!==activeChat.id).length===0,run:()=>setVisiblePaneCount(2)},
    ...(['balanced','primary-stack','columns','rows','grid'] as const).map(arrangement=>({id:'layout-'+arrangement,title:'Change layout: '+arrangement.replace('-',' '),description:'Arrange the currently visible workspace panels',keywords:['workspace','split','layout'],run:()=>{setWorkspaceArrangement(arrangement);setWorkspaceLayoutOverride(null);}})),
    ...tabs.map((tab,index)=>({id:'tab-'+tab.id,title:'Switch tab: '+(tab.chat?.title||tab.title||'New conversation'),description:`Open Chat tab ${index+1}${tab.draft.trim()?' · has draft':''}`,keywords:['conversation','switch'],run:()=>switchTab(tab.id)})),
    ...virtualWorkspaceRegistry.workspaces.filter(workspace=>!workspace.archived).map(workspace=>({id:'workspace-'+workspace.id,title:'Switch workspace: '+workspace.name,description:'Switch to this virtual workspace',keywords:['project','workspace'],run:()=>{switchWorkspaceFromUi(workspace.id);}})),
    ...workspaceSnapshots.map(snapshot=>({id:'snapshot-'+snapshot.id,title:'Restore snapshot: '+snapshot.name,description:'Restore eligible tabs and layout references',keywords:['recover','layout'],run:()=>{setSelectedWorkspaceSnapshotId(snapshot.id);requestAnimationFrame(()=>void restoreWorkspaceSnapshotFromUi());}})),
    ...navigation.map(([id,label])=>({id:'module-'+id,title:'Open '+label,description:'Open the '+label+' module',keywords:['module','navigate'],run:()=>navigate(id)})),
    {id:'control-centre',title:'Open Control Centre',description:'Show workspace, resource, and request status',keywords:['monitor','runtime'],run:()=>addWorkspaceModulePanel('control-centre')},
    {id:'cancel-request',title:'Cancel active request',description:'Stop the current Chat inference request',keywords:['stop','inference'],disabled:!runningRequestId.current,run:()=>{if(runningTab.current)cancelInferenceForTab(runningTab.current);}},
    ...(splitChatIds.map(id=>({id:'float-'+id,title:'Open floating window: '+(tabs.find(tab=>tab.chat?.id===id)?.chat?.title||id.slice(0,8)),description:'Float this split Chat inside the Vaikunth window',keywords:['move','floating'],run:()=>floatSplitPane(id)}))),
    ...Object.keys(floatingSplitPanes).map(id=>({id:'dock-'+id,title:'Dock floating Chat: '+id.slice(0,8),description:'Return this floating Chat to the split layout',keywords:['move','dock'],run:()=>dockSplitPane(id)})),
    ...(detachedChatId?[{id:'dock-detached-chat',title:'Dock detached Chat to main window',description:'Return this saved Chat to the main Vaikunth window',keywords:['native','window','dock'],disabled:!dockDetachedEligible,run:()=>void dockDetachedConversation()}]:[]),
    ...(desktopShell?[
      ...(detachActiveEligible&&activeChat?[{id:'detach-active-chat',title:'Detach active Chat: '+activeChat.title,description:'Open this saved Chat in a separate Windows window and transfer its composer draft',keywords:['native','window','detach'],run:()=>void detachSplitConversation(activeChat.id,draft)}]:[]),
      {id:'mini-vaikunth',title:'Open Mini Vaikunth',description:'Open the native compact assistant window',keywords:['mini','window'],run:()=>void openMiniVaikunth()},
      ...splitChatIds.map(id=>({id:'detach-'+id,title:'Detach native window: '+(tabs.find(tab=>tab.chat?.id===id)?.chat?.title||id.slice(0,8)),description:'Open this saved Chat in a separate Windows window',keywords:['native','window'],run:()=>void detachSplitConversation(id,'')})),
    ]:[]),
    {id:'focus-split',title:splitFocus?'Exit Focus Mode':'Enter Focus Mode',description:'Temporarily expand the focused split Chat',keywords:['focus','pane'],shortcut:'Ctrl+Alt+Shift+F',disabled:!splitChatId,run:()=>{if(splitFocus){setSplitFocus(false);setFocusedSplitChatId('');}else{setSplitFocus(true);setFocusedSplitChatId(splitChatIds.includes(focusedSplitChatId)?focusedSplitChatId:splitChatId);}}},
    {id:'restore-layout',title:'Restore default layout',description:'Reset panel order and arrangement while keeping open Chats',keywords:['reset','workspace'],run:()=>{setWorkspaceArrangement('balanced');setWorkspaceLayoutOverride(null);setWorkspacePanelOrder([]);setWorkspaceSplitRatios({});}},
    {id:'shortcut-help',title:'Keyboard shortcuts',description:'Ctrl+Shift+P commands · Ctrl+Alt+Shift+F Focus Mode · Ctrl+N new Chat · Ctrl+Tab switch tabs',keywords:['help','keys'],shortcut:'Ctrl+Shift+P',run:()=>setSavedNotice('Shortcuts: Ctrl+Shift+P opens commands; Ctrl+Alt+Shift+F toggles split Focus Mode; Ctrl+N opens a Chat outside text fields; Ctrl+Tab and Ctrl+Shift+Tab switch tabs.')},
  ];
  const activeTabGroupId=tabs.find(tab=>tab.id===activeTabId)?.groupId||'';
  const selectedTabGroup=tabGroups.find(group=>group.id===selectedTabGroupId);
  const groupControls=activeChat&&!temporary?<details className="chat-workspace-group-menu"><summary>Tab groups</summary><div className="chat-workspace-group-controls"><label>Manage group<select aria-label="Manage tab group" value={selectedTabGroupId} onChange={event=>setSelectedTabGroupId(event.target.value)}><option value="">No group selected</option>{tabGroups.map(group=><option key={group.id} value={group.id}>{group.name}</option>)}</select></label><button type="button" disabled={navigationBlocked||tabGroups.length>=20} onClick={createTabGroup}>New group</button><button type="button" disabled={navigationBlocked||(!selectedTabGroup&&!activeTabGroupId)} onClick={()=>assignActiveTabGroup(selectedTabGroupId)}>{selectedTabGroupId?'Move active tab here':'Remove active tab from group'}</button>{selectedTabGroup&&<><button type="button" disabled={navigationBlocked} onClick={()=>renameTabGroup(selectedTabGroup.id)}>Rename group</button><label>Color<select aria-label="Tab group color" value={selectedTabGroup.color} onChange={event=>changeTabGroup(selectedTabGroup.id,{color:event.target.value as WorkspaceTabGroup['color']})}>{(['cyan','blue','violet','amber','green'] as const).map(color=><option key={color} value={color}>{color[0].toUpperCase()+color.slice(1)}</option>)}</select></label><button type="button" disabled={navigationBlocked} aria-pressed={selectedTabGroup.collapsed} onClick={()=>changeTabGroup(selectedTabGroup.id,{collapsed:!selectedTabGroup.collapsed})}>{selectedTabGroup.collapsed?'Expand group':'Collapse group'}</button><button type="button" aria-label="Move group earlier" disabled={navigationBlocked||tabGroups[0]?.id===selectedTabGroup.id} onClick={()=>shiftTabGroup(selectedTabGroup.id,-1)}>↑ Group</button><button type="button" aria-label="Move group later" disabled={navigationBlocked||tabGroups[tabGroups.length-1]?.id===selectedTabGroup.id} onClick={()=>shiftTabGroup(selectedTabGroup.id,1)}>↓ Group</button><button type="button" disabled={navigationBlocked} onClick={()=>closeTabGroup(selectedTabGroup.id)}>Close group</button></>}</div></details>:null;
  async function refreshPersistedConversation(id:string){
    try{
      const doc=await chatApi<ChatDocument>('/chats/'+encodeURIComponent(id)+'?include_messages=false');
      const total=doc.message_count||0,offset=Math.max(0,total-50);
      const page=await chatApi<{messages:Message[];offset:number;total:number;revision:string}>('/chats/'+encodeURIComponent(id)+'/messages?offset='+offset+'&limit=50');
      const hydrated={...doc,revision:page.revision,messages:page.messages};
      replaceTabs(tabsRef.current.map(tab=>tab.chat?.id===id?{...tab,title:doc.title,chat:hydrated,messages:page.messages,meta:{...doc.meta},historyOffset:page.offset,historyTotal:page.total,historySnapshot:[...page.messages]}:tab));
      if(activeChat?.id===id){historySnapshot.current=[...page.messages];setActiveChat(hydrated);setNewMeta({...doc.meta});setMessages(page.messages);setHistoryOffset(page.offset);setHistoryTotal(page.total);}
    }catch(e){setSavedNotice(e instanceof Error?`Split conversation saved, but the open tab could not refresh: ${e.message}`:'Split conversation saved, but the open tab could not refresh.');}
  }
  return <div className="app">
    <header className="topbar"><div className="brand-group"><button ref={menuButton} className={'menu-toggle'+(sidebarOpen?' active':'')} type="button" aria-label={sidebarOpen?'Close sidebar':'Open sidebar'} aria-expanded={sidebarOpen} aria-controls="chat-sidebar" title={sidebarOpen?'Close sidebar':'Open sidebar'} onClick={()=>setSidebarOpen(open=>!open)}><MenuIcon/></button><div className="brand"><Mark small/><div><strong>Vaikunth<span className="brand-dot">.</span></strong><div className="subtitle">PERSONAL AI</div></div></div></div><div className="top-actions"><button type="button" className="status workspace-command-trigger" aria-label="Open commands (Ctrl+Shift+P)" aria-keyshortcuts="Control+Shift+P Meta+Shift+P" onClick={()=>setCommandPaletteOpen(true)}>Commands <kbd>Ctrl+Shift+P</kbd></button><button type="button" className="status" aria-label="Open Vaikunth Actions" onClick={openGlobalActionDesk} disabled={voice.recording||voice.busy}>Actions</button>{desktopShell&&<button type="button" className="status" onClick={()=>void openMiniVaikunth()}>Mini Vaikunth</button>}{detachedChatId&&<button type="button" className="status" disabled={!dockDetachedEligible} onClick={()=>void dockDetachedConversation()}>Dock to main</button>}<button className="status" aria-label={checking?'Checking AI connection':health?.ready?(health.provider==='local'?'Local AI connected':'Cloud key configured'):health?'AI offline':'Connecting to AI'} onClick={()=>void check()} disabled={checking} title={health?.detail ?? 'Checking connection'}><span className={'indicator '+(health?.ready?'online':'')}/>{checking?'Checking…':health?.ready?(health.provider==='local'?'Local AI connected':'Cloud key configured'):health?'AI offline':'Connecting to AI'}</button></div></header>
    <div className={'workspace'+(sidebarOpen?' sidebar-open':'')}>
      <aside id="chat-sidebar" className="sidebar" aria-label="Chat sidebar" inert={!sidebarOpen} aria-hidden={!sidebarOpen}>
        <div className="sidebar-inner">
          <div className="sidebar-scroll">{chatPanel?<ChatSidebar disabled={navBlocked||savingChat} navigationDisabled={navigationBlocked} active={activeChat} refreshKey={chatRefresh} onBack={()=>setChatPanel(false)} onNew={reset} onOpen={openDocument} onOpenBeside={openConversationBeside} onJumpMessage={openBookmarkedMessage} onSave={()=>void saveChat()} canSave={!!messages.length} temporary={temporary} autosave={autosave} setAutosave={changeAutosave} draftRecovery={draftRecovery} setDraftRecovery={changeDraftRecovery} restoreTabs={restoreTabs} setRestoreTabs={changeRestoreTabs} onOrganized={organized} activeDirty={activeDirty||!!draft.trim()} onLockPrivateFolder={lockPrivateFolder} splitChatOpen={!!splitChatId}/>:<MainNavigation page={page} disabled={navigationBlocked} dueCount={dueCount} onNavigate={navigate} onChat={()=>{if(!navigationBlocked){setWakeOpen(false);setChatPanel(true);setPage('chat');setDetailTab('Chat');}}}/>}</div>
          <div className="sidebar-footer">{savedNotice&&<p className="sidebar-note" role="status">{savedNotice}</p>}<p className="sidebar-note">Chat history and folders are inside Chat.</p><button ref={settingsButton} type="button" className="sidebar-settings" disabled={navBlocked} aria-haspopup="dialog" aria-controls="vaikunth-settings" onClick={openSettings}><SettingsIcon/><span>Settings</span></button><button type="button" className={'sidebar-link profile-link'+(page==='profile'?' active':'')} aria-current={page==='profile'?'page':undefined} disabled={navBlocked} onClick={()=>navigate('profile')}><NavIcon name="profile"/><span>My Profile{platformPrefs.owner_name&&<small>{platformPrefs.owner_name}</small>}</span></button></div>
        </div>
      </aside>
      {sidebarOpen&&compact&&<button type="button" className="sidebar-backdrop" aria-label="Dismiss sidebar" tabIndex={-1} onClick={closeSidebar}/>}
    <div className={"chat-workspace-layout"+(workspacePanels.length>1&&!compact?" chat-workspace-recursive":"")+(page!=='chat'?" workspace-floating-only":"")} data-pane-count={workspacePanels.length} style={workspacePanels.length>1&&!compact?{display:"grid",gridTemplateColumns:workspaceGrid.columns,gridTemplateRows:workspaceGrid.rows,gap:1,background:"#253142",overflow:"auto"}:{'--workspace-columns':String(workspacePanels.length<=2?2:workspacePanels.length<=4?2:3)} as import('react').CSSProperties} hidden={page!=='chat'&&(compact||!splitChatIds.some(id=>!!floatingSplitPanes[id]))}>
    <main className="main" style={workspacePanels.length>1&&!compact?workspaceGrid.placements[primaryWorkspacePanelId]:splitChatId?{width:`calc(${splitRatio}% - 9px)`,flexBasis:`calc(${splitRatio}% - 9px)`}:undefined} aria-label="Chat conversation" data-workspace-panel-id={primaryWorkspacePanelId} data-dock-preview={workspaceDropPreview?.panelId===primaryWorkspacePanelId?workspaceDropPreview.direction:undefined} onDragOver={event=>workspacePanelDragOver(event,primaryWorkspacePanelId)} onDrop={event=>workspacePanelDrop(event,primaryWorkspacePanelId)} onDragEnd={workspacePanelDragEnd} onKeyDown={workspacePanelDragKeyDown} hidden={page!=='chat'||compact&&sidebarOpen||splitFocus} inert={page!=='chat'||(compact&&sidebarOpen)||splitFocus}><nav className="chat-workspace-tabs" aria-label="Conversation workspace"><div className="chat-virtual-workspace-controls"><label>Workspace <select aria-label="Virtual workspace" value={activeVirtualWorkspace.id} onChange={event=>switchWorkspaceFromUi(event.target.value)}>{virtualWorkspaceRegistry.workspaces.filter(workspace=>!workspace.archived).map(workspace=><option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}</select></label><label>Icon <select aria-label="Workspace icon" value={activeVirtualWorkspace.icon} disabled={navBlocked} onChange={event=>{try{persistVirtualWorkspaceRegistry(setVirtualWorkspaceAppearance(virtualWorkspaceRegistry,activeVirtualWorkspace.id,event.target.value,activeVirtualWorkspace.color));}catch(error){setError(error instanceof Error?error.message:'Could not update workspace icon.');}}}>{(['home','code','search','briefcase','folder','sparkles','book','chat'] as const).map(icon=><option key={icon} value={icon}>{icon[0].toUpperCase()+icon.slice(1)}</option>)}</select></label><label>Color <select aria-label="Workspace color" value={activeVirtualWorkspace.color} disabled={navBlocked} onChange={event=>{try{persistVirtualWorkspaceRegistry(setVirtualWorkspaceAppearance(virtualWorkspaceRegistry,activeVirtualWorkspace.id,activeVirtualWorkspace.icon,event.target.value));}catch(error){setError(error instanceof Error?error.message:'Could not update workspace color.');}}}>{(['cyan','blue','violet','amber','green','rose','slate'] as const).map(color=><option key={color} value={color}>{color[0].toUpperCase()+color.slice(1)}</option>)}</select></label><label title="Linking a project does not automatically include project information in Chat context.">Project link <select aria-label="Workspace project link" value={activeVirtualWorkspace.projectId||''} disabled={navBlocked||workspaceProjectLoadFailed} onChange={event=>linkVirtualWorkspaceToProjectFromUi(event.target.value)}><option value="">No project</option>{activeVirtualWorkspace.projectId&&!workspaceProjectOptions.some(project=>project.id===activeVirtualWorkspace.projectId)&&<option value={activeVirtualWorkspace.projectId}>Unavailable project</option>}{workspaceProjectOptions.map(project=><option key={project.id} value={project.id}>{project.title}</option>)}</select></label>{workspaceProjectLoadFailed&&<span role="status">Project links unavailable.</span>}<button type="button" onClick={createVirtualWorkspaceFromUi}>New workspace</button><label>Example <select aria-label="Workspace example" value={selectedWorkspaceExampleId} disabled={navBlocked} onChange={event=>setSelectedWorkspaceExampleId(event.target.value as WorkspaceExample['id'])}>{workspaceExamples.map(example=><option key={example.id} value={example.id}>{example.name}</option>)}</select></label><button type="button" disabled={navBlocked} onClick={createWorkspaceExampleFromUi}>Create example</button><button type="button" onClick={renameVirtualWorkspaceFromUi}>Rename</button><button type="button" onClick={duplicateVirtualWorkspaceFromUi}>Duplicate workspace</button>{virtualWorkspaceRegistry.workspaces.length>1&&<button type="button" onClick={archiveVirtualWorkspaceFromUi}>Archive</button>}{virtualWorkspaceRegistry.workspaces.length>1&&<button type="button" disabled={navBlocked} onClick={removeVirtualWorkspaceFromUi}>Remove workspace</button>}{archivedVirtualWorkspaces.length>0&&<div className="workspace-archive-controls"><label>Archived workspace <select aria-label="Archived workspace" value={archivedVirtualWorkspaces.some(item=>item.id===selectedArchivedWorkspaceId)?selectedArchivedWorkspaceId:archivedVirtualWorkspaces[0].id} onChange={event=>setSelectedArchivedWorkspaceId(event.target.value)}>{archivedVirtualWorkspaces.map(workspace=><option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}</select></label><button type="button" disabled={navBlocked} onClick={restoreArchivedWorkspaceFromUi}>Restore archived</button><button type="button" disabled={navBlocked} onClick={removeArchivedWorkspaceFromUi}>Remove archived</button></div>}<div className="workspace-snapshot-controls" aria-label="Workspace snapshots"><label title="Automatically save a debounced, reference-only snapshot for this workspace."><input type="checkbox" aria-label="Automatic workspace snapshots" checked={automaticWorkspaceSnapshots} onChange={event=>setAutomaticWorkspaceSnapshotPreference(event.target.checked)}/> Auto</label><button type="button" disabled={navBlocked||workspaceSnapshots.length>=20} onClick={()=>void saveWorkspaceSnapshotFromUi()}>Save snapshot</button><select aria-label="Workspace snapshot" value={selectedWorkspaceSnapshotId} onChange={event=>setSelectedWorkspaceSnapshotId(event.target.value)}><option value="">Choose snapshot</option>{workspaceSnapshots.map(item=><option key={item.id} value={item.id}>{item.name} · {virtualWorkspaceRegistry.workspaces.find(workspace=>workspace.id===item.workspaceId)?.name||"Unavailable workspace"}</option>)}</select><button type="button" disabled={!selectedWorkspaceSnapshotId||navBlocked} onClick={restoreWorkspaceSnapshotFromUi}>Restore snapshot</button><button type="button" disabled={!selectedWorkspaceSnapshotId} onClick={deleteWorkspaceSnapshotFromUi}>Delete snapshot</button></div></div><div className="chat-workspace-tablist" role="tablist" aria-label="Open conversations">{tabs.map(t=>{const title=(t.id===activeTabId?chatTitle:t.title).slice(0,48),groupName=tabGroups.find(group=>group.id===t.groupId)?.name,hasDraft=(t.id===activeTabId?draft:t.draft||'').trim().length>0,requestActive=busy.current&&runningTab.current===t.id||queuedRequestsRef.current.some(job=>job.tabId===t.id),isUnread=!!t.unread,tabAccessibleName=[groupName,title,hasDraft?'unsaved draft':null,requestActive?'request running':null,isUnread?'new response':null].filter(Boolean).join(', ');return <div key={t.id} role="presentation" draggable={!savingChat&&!voice.recording&&!voice.busy} className={'chat-workspace-tab'+(t.id===activeTabId?' active':'')} data-tab-group={t.groupId||undefined} hidden={!!t.groupId&&tabGroups.find(group=>group.id===t.groupId)?.collapsed&&t.id!==activeTabId} style={t.groupId?{borderTop:`2px solid ${{cyan:'#45bfd5',blue:'#68a3ff',violet:'#b89cff',amber:'#f0bd61',green:'#76d7ae'}[tabGroups.find(group=>group.id===t.groupId)?.color||'cyan']}`}:undefined} onDragStart={()=>{draggedTab.current=t.id;}} onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();reorderWorkspaceTab(draggedTab.current,t.id);draggedTab.current='';}}><button type="button" role="tab" aria-selected={t.id===activeTabId} aria-label={tabAccessibleName} tabIndex={workspaceTabTabIndex(t.id===activeTabId)} data-workspace-tab={t.id} onKeyDown={event=>{const key=event.key;if(key!=='ArrowLeft'&&key!=='ArrowRight'&&key!=='Home'&&key!=='End')return;event.preventDefault();const targetIndex=workspaceTabIndex(tabsRef.current.findIndex(item=>item.id===t.id),tabsRef.current.length,key);const target=tabsRef.current[targetIndex];if(!target)return;switchTab(target.id);requestAnimationFrame(()=>document.querySelectorAll<HTMLButtonElement>('[data-workspace-tab]')[targetIndex]?.focus());}} disabled={savingChat||voice.recording||voice.busy} title={tabAccessibleName} onClick={()=>switchTab(t.id)}>{groupName?groupName+' \u00b7 ':''}{title}{hasDraft&&<span className="workspace-tab-state workspace-tab-state-draft" aria-hidden="true">Draft</span>}{requestActive&&<span className="workspace-tab-state workspace-tab-state-running" aria-hidden="true">Working</span>}{isUnread&&<span className="workspace-tab-state workspace-tab-state-unread" aria-hidden="true">New</span>}</button><button type="button" aria-label={'Close '+title} disabled={savingChat||voice.recording||voice.busy} onClick={()=>closeTab(t.id)}>×</button><details className="workspace-tab-menu"><summary aria-label={"Actions for "+title}>⋯</summary><div><button type="button" data-workspace-tab-move={t.id+":-1"} aria-label={"Move "+title+" earlier"} disabled={navigationBlocked||!adjacentWorkspaceTabId(tabs,t.id,-1)} onClick={()=>moveWorkspaceTabByKeyboard(t.id,-1)}>Move earlier</button><button type="button" data-workspace-tab-move={t.id+":1"} aria-label={"Move "+title+" later"} disabled={navigationBlocked||!adjacentWorkspaceTabId(tabs,t.id,1)} onClick={()=>moveWorkspaceTabByKeyboard(t.id,1)}>Move later</button><button type="button" onClick={()=>togglePinnedTab(t.id)} disabled={t.temporary}>{t.pinned?"Unpin tab":"Pin tab"}</button>{!t.temporary&&tabGroups.length>0&&<label>Group<select aria-label={"Group for "+title} value={t.groupId} onChange={event=>assignTabGroup(t.id,event.target.value)}><option value="">No group</option>{tabGroups.map(group=><option key={group.id} value={group.id}>{group.name}</option>)}</select></label>}{t.chat&&!t.temporary&&<button type="button" onClick={()=>duplicateTabView(t.id)}>Duplicate view</button>}<button type="button" onClick={()=>closeTab(t.id)}>Close tab</button></div></details></div>;})}</div><button type="button" className="chat-workspace-new" disabled={navigationBlocked} onClick={()=>createWorkspaceTab()}>＋ New tab</button>{activeChat&&!temporary&&<><button type="button" className="chat-workspace-utility" aria-label="Add split pane" disabled={navigationBlocked||splitChatIds.length>=8||!eligibleOpenSplitChatIds(tabs,activeChat.id).some(id=>!splitChatIds.includes(id))} onClick={()=>setVisiblePaneCount(splitChatIds.length+2)}>Add pane ({splitChatIds.length}/8)</button><button type="button" className="chat-workspace-utility" aria-label="Remove split pane" disabled={navigationBlocked||splitChatIds.length===0} onClick={()=>setVisiblePaneCount(splitChatIds.length)}>Remove pane</button></>} {(['files' ,'tasks','memory','knowledge','notes','activity','control-centre'] as const).map(kind=><button key={kind} type="button" className="chat-workspace-utility" disabled={navigationBlocked} onClick={()=>addWorkspaceModulePanel(kind)}>+ {kind==='control-centre'?'Control Centre':kind[0].toUpperCase()+kind.slice(1)} panel</button>)}{activeChat&&!temporary&&<button type="button" className="chat-workspace-utility" aria-pressed={!!tabs.find(t=>t.id===activeTabId)?.pinned} disabled={navigationBlocked} onClick={()=>togglePinnedTab(activeTabId)}>{tabs.find(t=>t.id===activeTabId)?.pinned?"Unpin tab":"Pin tab"}</button>}{groupControls}{splitChatId?null:activeChat&&tabs.some(t=>t.chat&&t.chat.id!==activeChat.id)?<button type="button" className="chat-workspace-utility" disabled={navigationBlocked} onClick={()=>{const other=tabs.find(t=>t.chat&&t.chat.id!==activeChat.id);if(other?.chat){setSplitChatId(other.chat.id);setSplitFocus(false);}}}>Split view</button>:null}{activeChat&&workspacePaneCapacity>1&&<> <label className="chat-workspace-utility">Panes <select aria-label="Visible Chat panes" value={splitChatId?splitChatIds.length+1:1} onChange={e=>setVisiblePaneCount(Number(e.target.value))}>{Array.from({length:workspacePaneCapacity},(_,i)=>i+1).map(count=><option key={count} value={count}>{count} pane{count===1?"":"s"}</option>)}</select></label><label className="chat-workspace-utility">Layout <select aria-label="Chat layout preset" value="" onChange={event=>applyQuickWorkspaceLayout(event.currentTarget.value)}><option value="">Choose preset</option>{workspaceQuickLayouts.map(layout=><option key={layout.id} value={layout.id} disabled={layout.paneCount>workspacePaneCapacity}>{layout.label}</option>)}</select></label></>}{splitChatId&&!compact&&<details className="workspace-layout-controls"><summary>Arrange</summary><div><label>Arrangement<select aria-label="Workspace arrangement" value={workspaceArrangement} onChange={event=>{setWorkspaceLayoutOverride(null);setWorkspaceArrangement(event.target.value as ChatArrangement)}}><option value="balanced">Balanced nested</option><option value="grid">Grid</option><option value="primary-stack">Primary with stacked panes</option><option value="columns">Side-by-side columns</option><option value="rows">Top-to-bottom rows</option></select></label><label>Saved layout<select aria-label="Saved workspace layout" value={selectedWorkspacePresetId} onChange={event=>setSelectedWorkspacePresetId(event.target.value)}><option value="">Choose saved</option>{workspacePresets.map(preset=><option key={preset.id} value={preset.id}>{preset.name}</option>)}</select></label><button type="button" disabled={!selectedWorkspacePresetId} onClick={()=>applyWorkspacePreset(selectedWorkspacePresetId)}>Apply</button><button type="button" disabled={workspacePresets.length>=20} onClick={saveWorkspacePreset}>Save layout</button><button type="button" disabled={!selectedWorkspacePresetId} onClick={renameWorkspacePreset}>Rename</button><button type="button" disabled={!selectedWorkspacePresetId} onClick={deleteWorkspacePreset}>Delete</button>{activeWorkspaceSplits.map((split,index)=><label key={split.id}>{`Divider ${index+1}`}<input type="range" aria-label={`Workspace divider ${index+1}`} min="15" max="85" step="1" value={Math.round(split.ratio*100)} onChange={event=>setWorkspaceSplitRatios(current=>({...current,[split.id]:Number(event.target.value)/100}))}/></label>)}</div></details>}{splitChatId&&compact&&<button type="button" className="chat-workspace-utility" onClick={()=>{setFocusedSplitChatId(splitChatId);setSplitFocus(true);}}>Show split pane</button>}{closedTabs.length>0&&<button type="button" className="chat-workspace-utility" disabled={navigationBlocked} onClick={reopenClosedTab}>Reopen closed</button>}{tabs.length>1&&<button type="button" className="chat-workspace-utility" disabled={navigationBlocked} onClick={closeOtherTabs}>Close others</button>}{tabs.some(t=>t.pinned)&&tabs.some(t=>!t.pinned)&&<button type="button" className="chat-workspace-utility" disabled={navigationBlocked} onClick={closeUnpinnedTabs}>Close unpinned</button>}</nav><div className="chat-session-bar"><strong>{chatTitle.slice(0,100)}</strong><span>{temporary?'Temporary · Not saved':protectedChat?'Local-only chat':autosave?'Auto-save on':'Manual save'}</span>{messages.length>0&&!temporary&&<button disabled={navBlocked||savingChat} onClick={()=>void saveChat()}>{savingChat?'Saving…':'Save'}</button>}{(activeChat||currentMeta.folder)&&platformPrefs.context_enabled&&scoped&&!temporary&&<button disabled={navBlocked} onClick={()=>void chatApi<{references:{title:string;kind:string;content:string}[];retrieval?:string}>(activeChat?'/chats/'+activeChat.id+'/context'+(draft.trim()?'?query='+encodeURIComponent(draft.trim()):''):'/folders/'+currentMeta.folder+'/context'+(draft.trim()?'?query='+encodeURIComponent(draft.trim()):'')).then(x=>{setContextSourceCitations([]);setContextPreview((x.retrieval==='lexical'?'Keyword matches: ':'Linked references: ')+x.references.map(r=>r.kind+': '+r.title+'\n'+r.content).join('\n\n')||'No linked references.');}).catch(e=>{setContextSourceCitations([]);setContextPreview(String(e.message||e));})}>Preview linked context</button>}<label>Save <select aria-label="Per-chat autosave" disabled={navBlocked||temporary} value={currentMeta.auto_save} onChange={e=>setNewMeta({...currentMeta,auto_save:e.target.value as Meta['auto_save']})}><option value="inherit">Inherit global</option><option value="always">Always autosave</option><option value="manual">Manual save</option></select></label><label>Type <select aria-label="Conversation type" disabled={navBlocked||temporary} value={currentMeta.mode} onChange={e=>setNewMeta({...currentMeta,mode:e.target.value,local_only:e.target.value==='agent'||currentMeta.local_only})}>{['general','personal','project','task','research','coding','learning','planning','creative','live','agent'].map(m=><option key={m}>{m}</option>)}</select></label><label>Model <select aria-label="Chat model" disabled={navBlocked} value={modelPickerValue(currentMeta)} onChange={e=>{setNewMeta(applyModelPickerChoice(currentMeta,e.target.value));setUseContext(false);}}><option value="">Default ({health?.model||'AI'})</option><option value={AUTO_LOCAL_MODEL_CHOICE} disabled={temporary}>Auto (available local)</option>{[...new Set([...installedModels,...(currentMeta.preferred_model?[currentMeta.preferred_model]:[])])].map(m=><option key={m} value={m}>{m}</option>)}</select></label><button disabled={navBlocked} onClick={()=>void refreshModels()}>Refresh models</button><small className="model-picker-help">Auto uses your selected installed local model when it fits memory; otherwise it chooses an installed model that fits. Choose a model to pin it manually.</small>{!temporary&&<label className="chat-check"><input type="checkbox" checked={currentMeta.local_only||scoped} disabled={scoped||navBlocked||currentMeta.mode==='agent'||currentMeta.auto_model} onChange={e=>{setNewMeta({...currentMeta,local_only:e.target.checked});setUseContext(false);}}/> Local only</label>}{protectedChat&&<span>Live voice and wake word stay disabled here. Protected dictation requires an installed local speech model; image, camera, and screen analysis requires a local Vision model, and only reviewed result text can be added.</span>}{activeDirty&&<span>Unsaved changes</span>}{savedNotice&&detailTab!=='Chat'&&<span role="status">{savedNotice}</span>}{contextPreview&&<pre className="chat-context-preview">{contextPreview}</pre>}{contextSourceCitations.some(citation=>relatedMessageTarget(citation))&&<nav className="chat-context-sources" aria-label="Related conversation sources">{contextSourceCitations.map(citation=>{const target=relatedMessageTarget(citation);return target?<button type="button" key={citation.id} disabled={navigationBlocked||historyLoading} title={target.title} onClick={()=>void openContextSource(citation)}>Open source · Message {target.messageNumber??'?'}</button>:null;})}</nav>}</div><nav className="voice-tabs chat-detail-tabs" aria-label="Conversation tabs">{detailTabs.map(t=><button type="button" key={t} disabled={navBlocked} className={detailTab===t?'active':''} onClick={()=>{setWakeOpen(false);setDetailTab(t);}}>{t}</button>)}</nav>{detailTab!=='Chat'?<ConversationDetails key={detailTab} tab={detailTab} active={activeChat} meta={currentMeta} protectedChat={protectedChat} disabled={navBlocked||temporary||(activeDirty||!!draft.trim())&&detailTab==='Activity'} onSave={saveDetails} onRestored={c=>{applyDocument(c);setChatRefresh(x=>x+1);}}/>:<><div className="scroll" ref={scrollBox} role="log" aria-live="polite" aria-relevant="additions text"><div className="content">
      {activeChat&&historyTotal>0&&<div className="history-controls" role="group" aria-label="Conversation history"><span>{activeDirty?`${messages.length} loaded; ${historyTotal} saved; unsaved changes`:`${messages.length} of ${historyTotal} messages loaded`}</span>{historyOffset>0&&<button type="button" disabled={historyLoading} onClick={()=>void loadOlder()}>Load older messages</button>}{historyOffset+messages.length<historyTotal&&<button type="button" disabled={historyLoading} onClick={()=>void loadNewer()}>Load newer messages</button>}<button type="button" disabled={historyLoading} onClick={()=>void jumpToLatest()}>Jump to latest</button>{currentMeta.bookmark_ids.length>0&&<select aria-label="Jump to bookmarked message" defaultValue="" onChange={e=>{if(e.target.value)void jumpToMessage(e.target.value);e.target.value="";}}><option value="">Jump to bookmark…</option>{currentMeta.bookmark_ids.map((id,i)=><option key={id} value={id}>Bookmarked message {i+1}</option>)}</select>}</div>}{historyLoading&&messages.length===0?<p className="voice-muted">Loading conversation…</p>:messages.length===0 ? <section className="welcome"><div className="glow"><Mark/></div><div className="eyebrow">YOUR PERSONAL AI</div><h1>How can I help you today?</h1><p>A space for your thoughts, questions and ideas.</p></section> : <div className="conversation" ref={virtualList} role="list" aria-label="Conversation messages">{virtualWindow.start>0&&<div className="virtual-window-spacer" aria-hidden="true" style={{height:Math.max(0,virtualWindow.top-29)}}/>}{sliceVirtualWindow(messages,virtualWindow).map((m,j)=>{const i=virtualWindow.start+j,rowId=m.id||`history-${historyOffset+i}`;return <MeasuredVirtualRow key={rowId} id={rowId} onMeasure={recordMessageHeight}><article key={m.id||i} role="listitem" data-message-id={m.id||undefined} aria-posinset={historyOffset+i+1} aria-setsize={historyTotal} className={'turn '+m.role+((currentMeta.bookmark_ids.includes(m.id||'')||currentMeta.bookmarks.includes(historyOffset+i))?' bookmarked-turn':'')}>{m.role==='assistant'&&<div className="avatar"><Mark small/></div>}<div className="turn-body"><div className="author">{m.role==='assistant'?'Vaikunth':'You'}</div><div className="bubble">{m.content}</div>{currentMeta.provenance[String(historyOffset+i)]&&<small className="voice-muted">{currentMeta.provenance[String(historyOffset+i)].provider} · {currentMeta.provenance[String(historyOffset+i)].model}</small>}{m.role==='assistant'&&!protectedChat&&<button type="button" className="voice-inline" disabled={voice.recording||voice.busy} onClick={()=>void voice.speak(m.content)}>Read aloud</button>}<div className="chat-message-actions">{m.role==='user'&&<button disabled={navBlocked} onClick={()=>{setEditIndex(i);setEditText(m.content);}}>Edit</button>}{m.role==='assistant'&&i===messages.length-1&&messages[i-1]?.role==='user'&&<button disabled={navBlocked} onClick={()=>void submit(undefined,true)}>{activeChat?'Regenerate & save version':'Regenerate'}</button>}{activeChat&&!temporary&&m.role==='user'&&i===messages.length-1&&<button disabled={navBlocked} onClick={()=>void submit(undefined,false,true)}>Generate response</button>}{!temporary&&<button disabled={navBlocked} onClick={()=>bookmark(historyOffset+i)}>{currentMeta.bookmark_ids.includes(m.id||'')||currentMeta.bookmarks.includes(historyOffset+i)?'Remove bookmark':'Bookmark & save'}</button>}{activeChat&&!temporary&&<button disabled={navBlocked||activeDirty} onClick={()=>branchFrom(historyOffset+i)}>Branch here</button>}{activeChat&&!temporary&&canSaveGeneratedResponse({savedConversation:!!activeChat,temporary,role:m.role,content:m.content})&&<button type="button" disabled={navBlocked||savingChat||generatedFileBusy.current} onClick={()=>void saveAssistantResponseAsFile(m)}>{generatedFileMessageId===(m.id||'assistant-response')?'Saving file?':'Save as file'}</button>}{activeChat&&!temporary&&m.id&&<details className="chat-message-export"><summary>Export message</summary>{(["json","md","txt","pdf"] as const).map(format=><button key={format} type="button" disabled={navBlocked} onClick={()=>{if(!activeChat||!m.id)return;void exportSavedMessage(activeChat.id,m.id,format).catch(e=>setError(e instanceof Error?e.message:"Message export failed."));}}>{format.toUpperCase()}</button>)}</details>}</div>{editIndex===i&&<div className="chat-editor"><textarea value={editText} maxLength={12000} rows={3} onChange={e=>setEditText(e.target.value)}/><button disabled={navBlocked||!editText.trim()} onClick={()=>editMessage(i)}>{activeChat?'Save edit and branch':'Use edited question as draft'}</button><button onClick={()=>setEditIndex(null)}>Cancel</button></div>}</div></article></MeasuredVirtualRow>})}{virtualWindow.end<messages.length&&<div className="virtual-window-spacer" aria-hidden="true" style={{height:Math.max(0,virtualWindow.bottom-29)}}/>}{pending&&<article className="turn assistant"><div className="avatar"><Mark small/></div><div className="turn-body"><div className="author">Vaikunth</div><div className="thinking"><span/><span/><span/><span className="sr-only">Thinking</span></div></div></article>}</div>}
      <div ref={bottom}/></div></div>
      <div className="composer-wrap"><div className="composer-inner"><button type="button" className="voice-inline" disabled={!actionDeskAvailable||pending} title={!actionDeskAvailable?"Actions are unavailable in Temporary or scoped Chat":"Open the local Action Engine; it uses only the instruction you enter, not Chat history"} onClick={()=>openActionDeskForMeta(currentMeta,temporary)}>Actions</button>{dueCount>0&&<p className="voice-message">{dueCount} due reminder(s) <button className="voice-inline" type="button" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>{setWakeOpen(false);setSetupModule('automation');setSettingsPage('platform');settingsDialog.current?.showModal();}}>Open reminders</button><button className="voice-inline" type="button" onClick={()=>void requestReminderNotificationPermission().then(granted=>setSavedNotice(granted?'Reminder notifications are enabled.':'Notification permission was not granted or is unavailable.')).catch(error=>setSavedNotice(error instanceof Error?error.message:'Could not enable notifications.'))}>Enable notifications</button></p>}{savedNotice&&<p className="voice-message" role="status">{savedNotice}</p>}{!temporary&&!protectedChat&&<button type="button" className="voice-inline" disabled={pending||navBlocked} onClick={()=>void openCollaborationSourcePicker()}>Choose chat sources{collaborationSourceIds.length?` (${collaborationSourceIds.length})`:''}</button>}{platformPrefs.context_enabled&&!temporary&&(health?.provider==='local'||!!currentMeta.preferred_model)&&<label className="platform-context"><input type="checkbox" checked={useContext} disabled={pending} onChange={e=>setUseContext(e.target.checked)}/> {scoped?'Include linked folder/project/task context':'Include local memory and knowledge in this chat'} {contextCount>0&&`· ${contextCount} references used last reply`}</label>}{wakeOpen&&<div className="voice-message"><WakeVoice initialPhrase={voice.prefs.wake_phrase} trained={voice.prefs.wake_engine==='onnx'} available={voice.prefs.wake_engine==='onnx'?!!voice.status?.engines.wake_onnx:!!voice.status?.engines.whisper&&!!voice.status?.models.some(m=>m.id===voice.prefs.stt&&m.installed)} blocked={pending||voice.recording||voice.busy||voice.speaking} mic={voice.mic} noise={voice.prefs.noise} echo={voice.prefs.echo} onActivate={()=>{setWakeOpen(false);void voice.capture(t=>setDraft(old=>(old+' '+t).trim().slice(0,12000)),'transcribe',true);}}/></div>}{health&&!health.ready&&<div className="notice" role="status">{health.detail} <button type="button" onClick={()=>void check()}>Check again</button></div>}{error&&<div className="error" role="alert">{error}</div>}{sourcePickerOpen&&<div className="workspace-source-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget)setSourcePickerOpen(false);}}><section ref={sourceDialog} tabIndex={-1} className="workspace-source-dialog" role="dialog" aria-modal="true" aria-labelledby="collaboration-source-title"><header><h2 id="collaboration-source-title">Select source conversations</h2><button type="button" onClick={()=>setSourcePickerOpen(false)}>Close</button></header><p>Choose up to three saved chats in the same folder, project, and task scope. Only bounded relevant excerpts are sent to the selected local model. No other chats are included.</p>{!platformPrefs.context_enabled&&<p role="status">Enable local context in Vaikunth preferences before these sources can be used.</p>}<ul className="control-request-list">{collaborationSources.map(source=><li key={source.id}><label><input type="checkbox" checked={collaborationSourceIds.includes(source.id)} disabled={!collaborationSourceIds.includes(source.id)&&collaborationSourceIds.length>=3} onChange={event=>setCollaborationSourceIds(current=>event.target.checked?[...current,source.id].slice(0,3):current.filter(id=>id!==source.id))}/><span><strong>{source.title}</strong><small>{source.message_count} saved messages</small></span></label></li>)}</ul>{collaborationSources.length===0&&<p>No eligible saved conversations share this scope.</p>}<button type="button" onClick={()=>setSourcePickerOpen(false)}>Done ({collaborationSourceIds.length}/3 selected)</button></section></div>}<form className="composer" onSubmit={submit}><textarea ref={input} value={draft} onChange={e=>setDraft(e.target.value)} onKeyDown={onKey} placeholder="Message Vaikunth…" aria-label="Message Vaikunth" maxLength={12000} rows={2} disabled={pending}/><div className="composer-bottom">{!protectedChat&&<label className="voice-inline">Chat AI<select aria-label="Chat AI source" value={currentMeta.provider_preference||'default'} disabled={pending||navBlocked} onChange={e=>setNewMeta({...currentMeta,provider_preference:e.target.value as Meta['provider_preference']})}><option value="default">Configured default</option><option value="air">Air AI (Gemini)</option><option value="local">Local AI</option></select></label>}{protectedChat&&<span className="voice-inline" title="Protected chats always use local AI">Local AI</span>}<span className="model"><span className="model-icon">✧</span> {currentMeta.preferred_model||health?.model||'Local AI'}</span><div className="voice-composer">{queuedRequests.some(job=>job.tabId===activeTabId)&&<button type="button" className="voice-inline" onClick={()=>cancelQueuedInference(activeTabId)}>Cancel queued</button>}{busy.current&&runningTab.current===activeTabId&&<button type="button" className="voice-inline" onClick={cancelActiveInference}>Cancel request</button>}{!protectedChat&&<><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('image')}>＋ Image</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('screen')}>Screen</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('camera')}>Camera</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={openLiveVoice}>Live voice</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>setWakeOpen(x=>!x)}>{wakeOpen?'Close wake':'Wake word'}</button><button type="button" className="voice-inline" disabled={pending} aria-label={voice.busy&&!voice.recording?'Cancel voice request':voice.recording?'Stop recording':'Voice dictation'} onClick={()=>voice.busy&&!voice.recording?voice.cancelCapture():voice.recording?voice.stop():void voice.capture(t=>setDraft(old=>(old+' '+t).trim().slice(0,12000)))}>{voice.busy&&!voice.recording?'Cancel dictation':voice.recording?'■ Stop':'🎙 Dictate'}</button>{voice.speaking&&<button type="button" className="voice-inline" onClick={voice.stopPlayback}>Stop audio</button>}</>}{protectedChat&&<><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('image')}>Image (local)</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('screen')}>Screen (local)</button><button type="button" className="voice-inline" disabled={pending||voice.busy||voice.recording||voice.speaking} onClick={()=>openVision('camera')}>Camera (local)</button></>}{protectedChat&&localProtectedDictation&&<button type="button" className="voice-inline" disabled={pending} aria-label={voice.busy&&!voice.recording?"Cancel voice request":voice.recording?"Stop local recording":"Local voice dictation"} onClick={()=>voice.busy&&!voice.recording?voice.cancelCapture():voice.recording?voice.stop():void voice.capture(t=>setDraft(old=>(old+" "+t).trim().slice(0,12000)),"transcribe",false,true)}>{voice.busy&&!voice.recording?"Cancel dictation":voice.recording?"Stop":"Dictate locally"}</button>}<button className="send" aria-label="Send message" disabled={pending||voice.recording||voice.busy||!draft.trim()} type="submit"><Arrow/></button></div></div></form>{voice.notice&&<p className="voice-muted" role="status">{voice.notice}</p>}<div className="foot">Enter to send · Shift + Enter for a new line <span>Vaikunth can make mistakes.</span></div></div></div></>}
    </main>{splitChatIds.map((paneId,index)=><div key={paneId} className="workspace-split-item" data-workspace-panel-id={`split-${paneId}`} data-dock-preview={workspaceDropPreview?.panelId===`split-${paneId}`?workspaceDropPreview.direction:undefined} onDragOver={event=>workspacePanelDragOver(event,`split-${paneId}`)} onDrop={event=>workspacePanelDrop(event,`split-${paneId}`)} onDragEnd={workspacePanelDragEnd} onKeyDown={workspacePanelDragKeyDown}>{index===0&&splitChatIds.length===1&&<div className="split-divider"><input type="range" aria-label="Primary pane width" min="30" max="70" value={splitRatio} onChange={e=>setSplitRatio(Number(e.target.value))}/></div>}<SplitChatPane paneIndex={index} conversationId={paneId} installedModels={installedModels} otherChats={tabs.filter(t=>t.chat&&t.chat.id!==activeChat?.id&&!splitChatIds.some((id,i)=>i!==index&&id===t.chat?.id)).map(t=>t.chat!)} ratio={splitRatio} dockTargets={[{id:primaryWorkspacePanelId,label:activeChat?.title||chatTitle||'Current Chat'},...splitChatIds.filter(otherId=>otherId!==paneId).map(otherId=>({id:`split-${otherId}`,label:tabs.find(tab=>tab.chat?.id===otherId)?.chat?.title||'Chat'}))]} floating={floatingSplitPanes[paneId]} allowFloating={!compact} allowDetach={desktopShell&&!tabs.find(t=>t.chat?.id===paneId)?.meta.folder} onDetach={draft=>detachSplitConversation(paneId,draft)} onMoveToTab={state=>void moveFloatingPaneToTab(index,state)} onFloat={()=>floatSplitPane(paneId)} onDock={()=>dockSplitPane(paneId)} onDockBeside={(targetId,direction)=>dockSplitPaneBeside(paneId,targetId,direction)} onMove={(x,y)=>moveFloatingSplitPane(paneId,x,y)} onResize={(width,height)=>resizeFloatingSplitPane(paneId,width,height)} onMinimize={()=>minimizeFloatingSplitPane(paneId)} onMaximize={()=>maximizeFloatingSplitPane(paneId)} onRaise={()=>raiseFloatingSplitPane(paneId)} focused={splitFocus&&focusedSplitChatId===paneId} focusMode={page==='chat'&&splitFocus} compact={compact} layoutStyle={compact?undefined:splitFocus&&focusedSplitChatId===paneId?{gridColumn:"1 / -1",gridRow:"1 / -1"}:workspaceGrid.placements[`split-${paneId}`]} unsavedState={splitDirtyState(paneId)} onSelect={id=>selectFloatingSplitConversation(paneId,index,id)} onFocus={value=>{if(!showChatForFloatingAction())return;setSplitFocus(value);setFocusedSplitChatId(value?paneId:'');}} onClose={()=>closeSplitPane(index)} onSwap={()=>{if(showChatForFloatingAction())swapSplitPane(index);}} onPersisted={id=>void refreshPersistedConversation(id)} onOpenSource={citation=>{if(showChatForFloatingAction())void openContextSource(citation);}} onOpenActions={()=>openActionDeskForSplit(paneId)}/></div>)}{supportWorkspacePanels.map(panel=><section key={panel.id} className="workspace-module-panel" style={!compact?workspaceGrid.placements[panel.id]:undefined} aria-label={panel.kind+" workspace panel"} data-workspace-panel-id={panel.id} data-dock-preview={workspaceDropPreview?.panelId===panel.id?workspaceDropPreview.direction:undefined} onDragOver={event=>workspacePanelDragOver(event,panel.id)} onDrop={event=>workspacePanelDrop(event,panel.id)} onDragEnd={workspacePanelDragEnd} onKeyDown={workspacePanelDragKeyDown}><header><button type="button" className="workspace-panel-drag-handle" draggable aria-label={"Drag "+panel.kind+" panel to dock beside another panel"} title="Drag to a panel edge to dock; touch and hold, then move" onDragStart={event=>workspacePanelDragStart(event,panel.id)} onPointerDown={event=>workspacePanelPointerDown(event,panel.id)} onPointerMove={workspacePanelPointerMove} onPointerUp={workspacePanelPointerUp} onPointerCancel={workspacePanelPointerCancel}><span aria-hidden="true">Move</span></button><strong>{panel.kind==='control-centre'?'Control Centre':panel.kind[0].toUpperCase()+panel.kind.slice(1)}</strong><WorkspacePanelDockControls panelId={panel.id} label={panel.kind} targets={workspacePanels.map((target,index)=>({id:target.id,label:target.kind==='chat'?'Chat '+(index+1):target.kind==='control-centre'?'Control Centre':target.kind[0].toUpperCase()+target.kind.slice(1)}))} onDock={dockWorkspacePanelBeside}/><button type="button" aria-label={"Close "+panel.kind+" panel"} onClick={()=>closeWorkspaceModulePanel(panel.id)}>Close panel</button></header>{panel.kind==='activity'?<ConversationDetails key={panel.id} tab="Activity" active={activeChat} meta={currentMeta} protectedChat={protectedChat} disabled={navBlocked||!activeChat||temporary} onSave={setNewMeta} onRestored={conversation=>{applyDocument(conversation);setChatRefresh(value=>value+1);}}/>:panel.kind==='notes'?<PlatformSetup key={panel.id} module="workspace" recordKind="note" prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={value=>{if(protectedChat){setSavedNotice("Start a general chat before using a global record as a draft.");return;}setDraft(value);navigate("chat");}} onConversation={loadConversation} onExisting={openExisting}/>:panel.kind==='control-centre'?<section className="workspace-control-centre" aria-label="Live Control Centre"><p>Live local application status. Request prompts and conversation content are not shown here.</p><div className="platform-record"><h3>AI connection</h3><p>{health?.ready?'Connected':'Unavailable'}{health?.provider?' ? '+health.provider:''}{health?.model?' ? '+health.model:''}</p><button type="button" disabled={checking} onClick={()=>void check()}>{checking?'Checking?':'Refresh connection'}</button><button type="button" onClick={()=>openExisting('ai')}>Open AI setup</button></div><div className="platform-record"><h3>Local resources</h3>{controlRuntime.loading&&!controlRuntime.snapshot?<p>Reading device and runtime status?</p>:controlRuntime.snapshot?<><p>{controlRuntime.snapshot.ai.hardware?.cpu_threads??'Not reported'} CPU threads ? {formatRuntimeGiB(controlRuntime.snapshot.ai.hardware?.ram_bytes)} physical RAM ? {formatRuntimeGiB(controlRuntime.snapshot.ai.hardware?.available_ram_bytes)} currently available RAM</p><p>{controlRuntime.snapshot.ai.ollama_online?'Ollama connected':'Ollama unavailable'} ? {controlRuntime.snapshot.ai.selected?.provider||'No provider selected'} / {controlRuntime.snapshot.ai.selected?.model||'No model selected'} ? {controlRuntime.snapshot.ai.installed?.length??0} installed local models</p><p>{controlRuntime.snapshot.setup.hardware?.gpu_utility_available?'NVIDIA utility detected; VRAM is not measured.':'NVIDIA utility not detected; GPU VRAM is not measured.'} Home-volume free space: {formatRuntimeGiB(controlRuntime.snapshot.ai.hardware?.free_bytes)}.</p><p>Shared local inference: {controlRuntime.snapshot.ai.scheduler?.active??0} active ? {controlRuntime.snapshot.ai.scheduler?.queued??0} queued ? limit {controlRuntime.snapshot.ai.scheduler?.limit??1}; one Ollama completion at a time across Vaikunth windows.</p>{controlResourceWarnings.length>0&&<ul className="control-resource-warnings" aria-label="Runtime resource warnings" role="status">{controlResourceWarnings.map(warning=><li key={warning}>{warning}</li>)}</ul>}</>:<p>Device status has not been read.</p>}{controlRuntime.error&&<p role="status">{controlRuntime.error}</p>}<button type="button" disabled={controlRuntime.loading} onClick={()=>{void check();void refreshControlRuntime();}}>Refresh device and runtime</button></div><div className="platform-record"><h3>Inference requests</h3>{controlRequests.length===0?<p>No running or queued requests.</p>:<ul className="control-request-list">{controlRequests.map(request=><li key={request.requestId}><div><strong>{request.state==='running'?'Running':'Queued'} ? {request.title}</strong><small>{request.conversationId?'Conversation '+request.conversationId:'Unsaved conversation'} ? {request.model} ? {request.provider} ? {request.state==='running'?'Elapsed':'Waiting'} {Math.floor(request.durationMs/1000)} s ? Request {request.requestId.slice(0,8)}</small></div><button type="button" onClick={()=>request.state==='running'?cancelInferenceForTab(request.tabId):cancelQueuedInference(request.tabId)}>{request.state==='running'?'Cancel request':'Remove from queue'}</button></li>)}</ul>}<p>Only request identity, origin and model are shown. Prompt and response content stay in their conversation.</p></div><div className="platform-record"><h3>Recent requests (this session)</h3>{controlRequestHistory.length?<ul className="control-request-list">{[...controlRequestHistory].reverse().map(request=><li key={request.requestId}><div><strong>{request.state} ? {request.model}</strong><small>{request.conversationId?'Conversation '+request.conversationId.slice(0,8):'Unsaved conversation'} ? {request.provider} ? {(request.durationMs/1000).toFixed(1)} s ? {new Date(request.updatedAt).toLocaleTimeString()}</small><small>Retry eligibility: {request.retryEligibility||'not applicable'}</small></div><button type="button" onClick={()=>focusControlRequest(request)}>Focus Chat</button>{(request.state==='failed'||request.state==='cancelled')&&request.conversationId&&<button type="button" onClick={()=>focusControlRequest(request,true)}>Open request recovery</button>}<details><summary>Inspect context receipt</summary><p>Retrieval: {request.context.retrieval} ? {request.context.windowMessages??'unknown'} conversation messages{request.context.profileIncluded?' ? local profile included':''}</p>{request.context.citations.length?<ul>{request.context.citations.map((source,index)=><li key={index}>{source.kind} ? {source.title}{source.id?' ? '+source.id:''}</li>)}</ul>:<p>No additional cited context sources.</p>}</details></li>)}</ul>:<p>No completed or failed requests in this session.</p>}<p>Session-only metadata; prompts and responses are not retained. Temporary and protected chats are excluded.</p></div><div className="platform-record"><h3>Workspace</h3><p>{desktopShell?'Native Windows':'Web'} ? {tabs.length} open Chat tabs ? {workspacePanels.length} visible panels ? {tabGroups.length} tab groups</p><p>{floatingSplitCount} floating panes ? {desktopShell?detachedChatCount:0} detached windows ? {workspaceArrangement} layout</p><label>Workspace arrangement <select aria-label="Control Centre workspace arrangement" disabled={navBlocked} value={workspaceArrangement} onChange={event=>{setWorkspaceLayoutOverride(null);setWorkspaceArrangement(event.target.value as ChatArrangement);setWorkspaceSplitRatios({});setSelectedWorkspacePresetId('');}}>{(['balanced','primary-stack','columns','rows','grid'] as const).map(arrangement=><option key={arrangement} value={arrangement}>{arrangement.replace('-',' ')}</option>)}</select></label><p>{temporary?'Temporary Chat is active; its content is not saved.':protectedChat?'Protected Chat is active; local-only policy remains enabled.':'Current Chat save policy: '+(autosave?'autosave':'manual save')}</p></div></section>:panel.page?<EverydayPage key={panel.id} page={panel.page} prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={value=>{if(protectedChat){setSavedNotice("Start a general chat before using a global record as a draft.");return;}setDraft(value);navigate("chat");}} onConversation={loadConversation} onExisting={openExisting} onNavigate={navigate} onNew={()=>reset()}/>:null}</section>)}</div>{page!=='chat'&&<main id="everyday-main" className="main everyday-main" aria-label="Vaikunth workspace" tabIndex={-1} inert={compact&&sidebarOpen}><EverydayPage key={page} page={page} prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={s=>{if(protectedChat){setSavedNotice('Start a general chat before using a global record as a draft.');return;}setDraft(s);navigate('chat');}} onConversation={loadConversation} onExisting={openExisting} onNavigate={navigate} onNew={()=>reset()}/></main>}</div>
    <dialog ref={settingsDialog} id="vaikunth-settings" className={'settings-dialog'+(settingsPage==='voice'||settingsPage==='ai'||settingsPage==='vision'||settingsPage==='platform'||settingsPage==='setup'?' wide-dialog':'')} aria-labelledby="settings-title" onClose={()=>{stopMediaSessions(voice,name=>window.dispatchEvent(new Event(name)));restoreSettingsFocus();}} onClick={e=>{if(e.target===e.currentTarget)e.currentTarget.close();}}>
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
          {desktopShell&&<><h3>Desktop</h3><div className="settings-row"><span>Native runtime</span><strong>Connected</strong></div><div className="settings-row"><span>Window shortcut</span><strong>Ctrl+Alt+Shift+V</strong></div><label className="platform-context"><input type="checkbox" checked={keepRemindersInTray} onChange={event=>{const enabled=event.currentTarget.checked;void saveKeepRemindersInTray(enabled).then(()=>{setKeepRemindersInTray(enabled);setSavedNotice(enabled?'Vaikunth will stay in the tray when its main window closes.':'Tray background reminders are off.');}).catch(error=>setSavedNotice(error instanceof Error?error.message:'Could not save the desktop preference.'));}}/><span>Keep reminders active in the tray after closing the main window</span></label><p className="settings-detail">This keeps Vaikunth running in the tray only while the app is open. Choose Exit Vaikunth from the tray to stop it. It does not start when Windows signs in and cannot deliver reminders while the PC is off.</p><button type="button" className="settings-refresh" onClick={()=>void sendDesktopTestNotification().then(()=>setSavedNotice('Windows notification sent.')).catch(e=>setSavedNotice(e instanceof Error?e.message:'Notification failed.'))}>Test Windows notification</button></>}
          <h3>About</h3><div className="settings-row"><span>Application</span><strong>Vaikunth</strong></div><div className="settings-row"><span>Version</span><strong>0.7.0</strong></div>
          </>:settingsPage==='setup'?<>
          <button ref={setupBack} type="button" className="setup-back" onClick={backToSettings}>← Back to Settings</button>
          <p className="setup-intro">Configure your personal AI. Advanced integrations are labeled with their actual limitations.</p>
          <button type="button" className="setup-entry" onClick={()=>setSettingsPage('ai')}><span className="setup-number">01</span><span className="setup-entry-text"><strong>Setup AI</strong><small>Local LLM and Air LLM</small></span><span className="setup-chevron">›</span></button>
          <button type="button" className="setup-entry voice-entry" onClick={()=>setSettingsPage('voice')}><span className="setup-number">02</span><span className="setup-entry-text"><strong>Setup Voice</strong><small>Listening, speaking, voice library and audio devices</small></span><span className="setup-chevron">›</span></button>
          <button type="button" className="setup-entry voice-entry" onClick={()=>{setVisionStartTab('local');setSettingsPage('vision');}}><span className="setup-number">03</span><span className="setup-entry-text"><strong>Setup Vision</strong><small>Local and cloud vision, camera, screen and OCR</small></span><span className="setup-chevron">›</span></button>
          <label className="platform-search">Find more setup modules<input value={setupSearch} onChange={e=>setSetupSearch(e.target.value)} placeholder="Search setup modules"/></label>
          {modules.map((m,i)=>({m,i})).filter(({m})=>m.join(' ').toLowerCase().includes(setupSearch.toLowerCase())).map(({m,i})=><button key={m[0]} type="button" className="setup-entry voice-entry" onClick={()=>{setSetupModule(m[0]);setSettingsPage('platform');}}><span className="setup-number">{String(i+4).padStart(2,'0')}</span><span className="setup-entry-text"><strong>Setup {m[1]}</strong><small>{m[2]}</small></span><span className="setup-chevron">›</span></button>)}
          </>:settingsPage==='platform'?<><button type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button><PlatformSetup key={setupModule} module={setupModule} prefs={platformPrefs} onPreferences={setPlatformPrefs} onDraft={s=>{if(protectedChat){setSavedNotice('Start a general chat before using a global record as a draft.');return;}setDraft(s);settingsDialog.current?.close();}} onConversation={loadConversation} onExisting={p=>setSettingsPage(p)}/></>:settingsPage==='vision'?<><button type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button><VisionSetup key={visionSessionScopeKey(activeTabId,activeChat?.id||'',temporary,protectedChat)} initialTab={visionStartTab} onChat={addVision} onSpeak={text=>void voice.speak(text)} onAI={()=>setSettingsPage('ai')} voice={voice} protectedChat={protectedChat}/></>:settingsPage==='voice'?<><button type="button" className="setup-back" onClick={()=>{stopMediaSessions(voice,name=>window.dispatchEvent(new Event(name)));setSettingsPage('setup');}}>← Back to Setup Vaikunth</button><VoiceSetup v={voice} initialTab={voiceStartTab}/></>:<>
          <button ref={setupBack} type="button" className="setup-back" onClick={()=>setSettingsPage('setup')}>← Back to Setup Vaikunth</button>
          <AISetup onSelect={()=>void check()}/>
          </>}
        </div>
      </div>
    </dialog><WorkspaceCommandPalette open={commandPaletteOpen} commands={workspaceCommands} onClose={()=>setCommandPaletteOpen(false)}/><UniversalActionDesk open={actionDeskOpen&&actionDeskEligible} onClose={()=>setActionDeskOpen(false)} onDictate={onText=>void voice.capture(onText,'transcribe',true,true)} dictationReady={voice.localDictationReady} dictationUnavailableReason={voice.localDictationUnavailableReason||undefined} voiceRecording={voice.recording} voiceBusy={voice.busy} voiceNotice={voice.notice} onStopVoice={voice.stop} onCancelVoice={voice.cancelCapture}/></div>;
}
const root=createRoot(document.getElementById('root')!);
const miniVaikunthWindow=new URLSearchParams(window.location.search).get('miniVaikunth')==='1'||('__TAURI_INTERNALS__' in window&&getCurrentWindow().label==='mini-vaikunth');
root.render(<StrictMode>{miniVaikunthWindow?<MiniVaikunth/>:<App/>}</StrictMode>);
// Clean up this entry's tree before Vite replaces the module during development.
if(import.meta.hot)import.meta.hot.dispose(()=>root.unmount());
