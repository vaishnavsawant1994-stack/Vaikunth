import {parseWorkspaceLayout,serializeWorkspaceLayout,validateWorkspaceLayout} from './workspace-layout.ts';
import type {WorkspaceLayout} from './workspace-layout.ts';
import type {DetailTab} from './chat-workspace.tsx';
import type {WorkspaceTabGroupRef} from './virtual-workspaces.ts';

export const WORKSPACE_SNAPSHOT_VERSION=2 as const;
export const MAX_WORKSPACE_SNAPSHOTS=20;
const STORAGE_KEY='vaikunth.workspace-snapshots.v2';
const BACKUP_STORAGE_KEY='vaikunth.workspace-snapshots.backup.v1';
const LEGACY_STORAGE_KEY='vaikunth.workspace-snapshots.v1';
const AUTO_SNAPSHOT_PREFERENCE_KEY='vaikunth.workspace-snapshots.auto.v1';
const stableId=/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const validDetailTabs:readonly DetailTab[]=['Chat','Files','Tasks','Memory','Notes','Summary','Activity'];
export type WorkspaceSnapshotTabRef={id:string;conversationId:string|null;recoveryId:string;folderId:string;preferredModel:string;providerPreference:'default'|'local'|'air';useContext:boolean;detailTab:DetailTab;scrollTop:number;pinned:boolean;groupId:string};
export type WorkspaceSnapshot={id:string;name:string;createdAt:string;workspaceId:string;activeTabId:string;layout:WorkspaceLayout|null;tabIds:string[];tabs:WorkspaceSnapshotTabRef[];tabGroups:WorkspaceTabGroupRef[]};
export type WorkspaceSnapshotStore={version:typeof WORKSPACE_SNAPSHOT_VERSION;snapshots:WorkspaceSnapshot[]};

export class WorkspaceSnapshotError extends Error{constructor(message:string){super(message);this.name='WorkspaceSnapshotError';}}
const validId=(value:unknown):value is string=>typeof value==='string'&&stableId.test(value);
const record=(value:unknown):value is Record<string,unknown>=>!!value&&typeof value==='object'&&!Array.isArray(value);
function validateTab(value:unknown):WorkspaceSnapshotTabRef{
 if(!record(value)||Object.keys(value).some(key=>!['id','conversationId','recoveryId','folderId','preferredModel','providerPreference','useContext','detailTab','scrollTop','pinned','groupId'].includes(key)))throw new WorkspaceSnapshotError('Snapshot tab reference is invalid.');
 if(!validId(value.id)||value.conversationId!==null&&!validId(value.conversationId)||!validId(value.recoveryId)||value.folderId!==''&&!validId(value.folderId)||typeof value.preferredModel!=='string'||value.preferredModel.length>160||typeof value.useContext!=='boolean'||typeof value.detailTab!=='string'||!validDetailTabs.includes(value.detailTab as DetailTab)||typeof value.scrollTop!=='number'||!Number.isFinite(value.scrollTop)||value.scrollTop<0||value.scrollTop>10_000_000||typeof value.pinned!=='boolean'||value.groupId!==''&&!validId(value.groupId))throw new WorkspaceSnapshotError('Snapshot tab reference fields are invalid.');
 const providerPreference=value.providerPreference===undefined?'default':value.providerPreference;
 if(providerPreference!=='default'&&providerPreference!=='local'&&providerPreference!=='air')throw new WorkspaceSnapshotError('Snapshot provider preference is invalid.');
 return {id:value.id,conversationId:value.conversationId as string|null,recoveryId:value.recoveryId,folderId:value.folderId as string,preferredModel:value.preferredModel,providerPreference,useContext:value.useContext,detailTab:value.detailTab as DetailTab,scrollTop:value.scrollTop,pinned:value.pinned,groupId:value.groupId as string};
}
function migrateLegacySnapshot(value:unknown):unknown{
 if(!record(value)||!Array.isArray(value.tabIds))return value;
 const groups=Array.isArray(value.tabGroups)?value.tabGroups:[];
 return {...value,tabs:value.tabIds.filter(validId).map(id=>({id,conversationId:null,recoveryId:id,folderId:'',preferredModel:'',providerPreference:'default',useContext:false,detailTab:'Chat',scrollTop:0,pinned:false,groupId:(groups.find(group=>record(group)&&Array.isArray(group.tabIds)&&group.tabIds.includes(id)) as Record<string,unknown>|undefined)?.id||''}))};
}
function validateSnapshot(value:unknown):WorkspaceSnapshot{
 if(!record(value))throw new WorkspaceSnapshotError('Snapshot must be an object.');
 const item=value,allowed=['id','name','createdAt','workspaceId','activeTabId','layout','tabIds','tabs','tabGroups'];
 if(Object.keys(item).some(key=>!allowed.includes(key)))throw new WorkspaceSnapshotError('Snapshot contains unsupported fields.');
 if(!validId(item.id)||!validId(item.workspaceId)||!validId(item.activeTabId))throw new WorkspaceSnapshotError('Snapshot identity is invalid.');
 if(typeof item.name!=='string'||!item.name.trim()||item.name.trim().length>48)throw new WorkspaceSnapshotError('Snapshot name must contain 1 to 48 characters.');
 if(typeof item.createdAt!=='string'||!Number.isFinite(Date.parse(item.createdAt)))throw new WorkspaceSnapshotError('Snapshot timestamp is invalid.');
 if(!Array.isArray(item.tabIds)||item.tabIds.length<1||item.tabIds.length>128||item.tabIds.some(id=>!validId(id))||new Set(item.tabIds).size!==item.tabIds.length)throw new WorkspaceSnapshotError('Snapshot tab references are invalid.');
 const tabIds=item.tabIds as string[];
 if(!tabIds.includes(item.activeTabId)||!Array.isArray(item.tabs)||item.tabs.length!==tabIds.length)throw new WorkspaceSnapshotError('Snapshot tab references are invalid.');
 const tabs=item.tabs.map(validateTab),tabsById=new Map(tabs.map(tab=>[tab.id,tab]));
 if(tabsById.size!==tabIds.length||tabIds.some((id,index)=>tabs[index]?.id!==id))throw new WorkspaceSnapshotError('Snapshot tab references must be unique and ordered.');
 if(!Array.isArray(item.tabGroups)||item.tabGroups.length>32)throw new WorkspaceSnapshotError('Snapshot tab groups are invalid.');
 const groupIds=new Set<string>(),assignedTabs=new Set<string>();
 const tabGroups=item.tabGroups.map(group=>{
  if(!record(group)||Object.keys(group).some(key=>!['id','name','color','collapsed','tabIds'].includes(key))||!validId(group.id)||groupIds.has(group.id))throw new WorkspaceSnapshotError('Snapshot tab group identity is invalid.');
  if(typeof group.name!=='string'||!group.name.trim()||group.name.trim().length>32||typeof group.color!=='string'||!['cyan','blue','violet','amber','green'].includes(group.color)||typeof group.collapsed!=='boolean')throw new WorkspaceSnapshotError('Snapshot tab group metadata is invalid.');
  if(!Array.isArray(group.tabIds)||group.tabIds.some(id=>!validId(id)||!tabIds.includes(id)||assignedTabs.has(id)||tabsById.get(id)?.groupId!==group.id))throw new WorkspaceSnapshotError('Snapshot group references are invalid.');
  groupIds.add(group.id);group.tabIds.forEach(id=>assignedTabs.add(id));
  return {id:group.id,name:group.name.trim(),color:group.color,collapsed:group.collapsed,tabIds:[...group.tabIds] as string[]};
 });
 if(tabs.some(tab=>tab.groupId&&!groupIds.has(tab.groupId))||tabs.some(tab=>tab.groupId&&!assignedTabs.has(tab.id)))throw new WorkspaceSnapshotError('Snapshot tab group association is invalid.');
 const layout=item.layout===null?null:validateWorkspaceLayout(item.layout);
 return {id:item.id,name:item.name.trim(),createdAt:item.createdAt,workspaceId:item.workspaceId,activeTabId:item.activeTabId,layout,tabIds:[...tabIds],tabs,tabGroups};
}
export function validateWorkspaceSnapshotStore(value:unknown):WorkspaceSnapshotStore{
 if(!record(value)||Object.keys(value).some(key=>!['version','snapshots'].includes(key))||![1,WORKSPACE_SNAPSHOT_VERSION].includes(value.version as number)||!Array.isArray(value.snapshots)||value.snapshots.length>MAX_WORKSPACE_SNAPSHOTS)throw new WorkspaceSnapshotError('Snapshot store version or size is invalid.');
 const input=value.version===1?value.snapshots.map(migrateLegacySnapshot):value.snapshots;
 const snapshots=input.map(validateSnapshot),ids=new Set(snapshots.map(snapshot=>snapshot.id));
 if(ids.size!==snapshots.length)throw new WorkspaceSnapshotError('Snapshot IDs must be unique.');
 return {version:WORKSPACE_SNAPSHOT_VERSION,snapshots};
}
export function parseWorkspaceSnapshotStore(raw:string):WorkspaceSnapshotStore{
 if(typeof raw!=='string'||raw.length>1_000_000)throw new WorkspaceSnapshotError('Snapshot store is too large.');
 return validateWorkspaceSnapshotStore(JSON.parse(raw));
}
export function readWorkspaceSnapshots(storage:Pick<Storage,'getItem'>):WorkspaceSnapshot[]{
 for(const key of [STORAGE_KEY,BACKUP_STORAGE_KEY,LEGACY_STORAGE_KEY]){
  try{const raw=storage.getItem(key);if(raw)return parseWorkspaceSnapshotStore(raw).snapshots;}catch{}
 }
 return [];
}
export function writeWorkspaceSnapshots(storage:Pick<Storage,'getItem'|'setItem'>,snapshots:readonly WorkspaceSnapshot[]):boolean{
 try{
  const current=storage.getItem(STORAGE_KEY)||storage.getItem(LEGACY_STORAGE_KEY);
  if(current){try{parseWorkspaceSnapshotStore(current);storage.setItem(BACKUP_STORAGE_KEY,current);}catch{}}
  storage.setItem(STORAGE_KEY,JSON.stringify(validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots})));return true;
 }catch{return false;}
}
export function createWorkspaceSnapshot(input:WorkspaceSnapshot,temporaryTabIds:ReadonlySet<string>=new Set(),temporaryPanelIds:ReadonlySet<string>=new Set()):WorkspaceSnapshot{
 const tabs=input.tabs.filter(tab=>!temporaryTabIds.has(tab.id)),tabIds=tabs.map(tab=>tab.id);
 if(!tabIds.includes(input.activeTabId))throw new WorkspaceSnapshotError('The active tab is temporary or unavailable.');
 let layout:WorkspaceLayout|null=null;
 if(input.layout){const serialized=serializeWorkspaceLayout(input.layout,temporaryPanelIds);layout=serialized?parseWorkspaceLayout(serialized):null;}
 return validateSnapshot({...input,layout,tabIds,tabs,tabGroups:input.tabGroups.map(group=>({...group,tabIds:group.tabIds.filter(id=>tabIds.includes(id))}))});
}
export function addWorkspaceSnapshot(snapshots:readonly WorkspaceSnapshot[],snapshot:WorkspaceSnapshot):WorkspaceSnapshot[]{
 const current=validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots}).snapshots;
 if(current.length>=MAX_WORKSPACE_SNAPSHOTS)throw new WorkspaceSnapshotError('The workspace snapshot limit has been reached.');
 return validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots:[...current,snapshot]}).snapshots;
}
export function upsertWorkspaceSnapshot(snapshots:readonly WorkspaceSnapshot[],snapshot:WorkspaceSnapshot):WorkspaceSnapshot[]{
 const current=validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots}).snapshots;
 const index=current.findIndex(item=>item.id===snapshot.id);
 if(index<0)return addWorkspaceSnapshot(current,snapshot);
 const next=[...current];next[index]=snapshot;
 return validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots:next}).snapshots;
}
export function readAutomaticWorkspaceSnapshots(storage:Pick<Storage,'getItem'>):boolean{
 try{return storage.getItem(AUTO_SNAPSHOT_PREFERENCE_KEY)==='enabled';}catch{return false;}
}
export function writeAutomaticWorkspaceSnapshots(storage:Pick<Storage,'setItem'|'removeItem'>,enabled:boolean):boolean{
 try{if(enabled)storage.setItem(AUTO_SNAPSHOT_PREFERENCE_KEY,'enabled');else storage.removeItem(AUTO_SNAPSHOT_PREFERENCE_KEY);return true;}catch{return false;}
}
export function deleteWorkspaceSnapshot(snapshots:readonly WorkspaceSnapshot[],id:string):WorkspaceSnapshot[]{
 const current=validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots}).snapshots;
 return current.filter(snapshot=>snapshot.id!==id);
}
export function findWorkspaceSnapshot(snapshots:readonly WorkspaceSnapshot[],id:string):WorkspaceSnapshot|undefined{
 return validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots}).snapshots.find(snapshot=>snapshot.id===id);
}
export const workspaceSnapshotStorageKey=STORAGE_KEY;
export const workspaceSnapshotBackupStorageKey=BACKUP_STORAGE_KEY;
export const automaticWorkspaceSnapshotPreferenceKey=AUTO_SNAPSHOT_PREFERENCE_KEY;
