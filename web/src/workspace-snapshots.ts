import {parseWorkspaceLayout,serializeWorkspaceLayout,validateWorkspaceLayout} from './workspace-layout.ts';
import type {WorkspaceLayout} from './workspace-layout.ts';
import type {WorkspaceTabGroupRef} from './virtual-workspaces.ts';

export const WORKSPACE_SNAPSHOT_VERSION=1 as const;
export const MAX_WORKSPACE_SNAPSHOTS=20;
const STORAGE_KEY='vaikunth.workspace-snapshots.v1';
const stableId=/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
export type WorkspaceSnapshot={id:string;name:string;createdAt:string;workspaceId:string;activeTabId:string;layout:WorkspaceLayout|null;tabIds:string[];tabGroups:WorkspaceTabGroupRef[]};
export type WorkspaceSnapshotStore={version:typeof WORKSPACE_SNAPSHOT_VERSION;snapshots:WorkspaceSnapshot[]};

export class WorkspaceSnapshotError extends Error{constructor(message:string){super(message);this.name='WorkspaceSnapshotError';}}
const validId=(value:unknown):value is string=>typeof value==='string'&&stableId.test(value);
function validateSnapshot(value:unknown):WorkspaceSnapshot{
 if(!value||typeof value!=='object'||Array.isArray(value))throw new WorkspaceSnapshotError('Snapshot must be an object.');
 const item=value as Record<string,unknown>,allowed=['id','name','createdAt','workspaceId','activeTabId','layout','tabIds','tabGroups'];
 if(Object.keys(item).some(key=>!allowed.includes(key)))throw new WorkspaceSnapshotError('Snapshot contains unsupported fields.');
 if(!validId(item.id)||!validId(item.workspaceId)||!validId(item.activeTabId))throw new WorkspaceSnapshotError('Snapshot identity is invalid.');
 if(typeof item.name!=='string'||!item.name.trim()||item.name.trim().length>48)throw new WorkspaceSnapshotError('Snapshot name must contain 1 to 48 characters.');
 if(typeof item.createdAt!=='string'||!Number.isFinite(Date.parse(item.createdAt)))throw new WorkspaceSnapshotError('Snapshot timestamp is invalid.');
 if(!Array.isArray(item.tabIds)||item.tabIds.length<1||item.tabIds.length>128||item.tabIds.some(id=>!validId(id))||new Set(item.tabIds).size!==item.tabIds.length)throw new WorkspaceSnapshotError('Snapshot tab references are invalid.');
 const tabIds=item.tabIds as string[];
 if(!tabIds.includes(item.activeTabId))throw new WorkspaceSnapshotError('Snapshot tab references are invalid.');
 if(!Array.isArray(item.tabGroups)||item.tabGroups.length>32)throw new WorkspaceSnapshotError('Snapshot tab groups are invalid.');
 const groupIds=new Set<string>(),assignedTabs=new Set<string>();
 const tabGroups=item.tabGroups.map(group=>{
  if(!group||typeof group!=='object'||Array.isArray(group))throw new WorkspaceSnapshotError('Snapshot tab group is invalid.');
  const ref=group as Record<string,unknown>;
  if(Object.keys(ref).some(key=>!['id','name','color','collapsed','tabIds'].includes(key))||!validId(ref.id)||groupIds.has(ref.id))throw new WorkspaceSnapshotError('Snapshot tab group identity is invalid.');
  if(typeof ref.name!=='string'||!ref.name.trim()||ref.name.trim().length>32||typeof ref.color!=='string'||!['cyan','blue','violet','amber','green'].includes(ref.color)||typeof ref.collapsed!=='boolean')throw new WorkspaceSnapshotError('Snapshot tab group metadata is invalid.');
  if(!Array.isArray(ref.tabIds)||ref.tabIds.some(id=>!validId(id)||!tabIds.includes(id)||assignedTabs.has(id)))throw new WorkspaceSnapshotError('Snapshot group references are invalid.');
  groupIds.add(ref.id);ref.tabIds.forEach(id=>assignedTabs.add(id));
  return {id:ref.id,name:ref.name.trim(),color:ref.color,collapsed:ref.collapsed,tabIds:[...ref.tabIds] as string[]};
 });
 const layout=item.layout===null?null:validateWorkspaceLayout(item.layout);
 return {id:item.id,name:item.name.trim(),createdAt:item.createdAt,workspaceId:item.workspaceId,activeTabId:item.activeTabId,layout,tabIds:[...tabIds],tabGroups};
}
export function validateWorkspaceSnapshotStore(value:unknown):WorkspaceSnapshotStore{
 if(!value||typeof value!=='object'||Array.isArray(value))throw new WorkspaceSnapshotError('Snapshot store is invalid.');
 const store=value as Record<string,unknown>;
 if(Object.keys(store).some(key=>!['version','snapshots'].includes(key))||store.version!==WORKSPACE_SNAPSHOT_VERSION||!Array.isArray(store.snapshots)||store.snapshots.length>MAX_WORKSPACE_SNAPSHOTS)throw new WorkspaceSnapshotError('Snapshot store version or size is invalid.');
 const snapshots=store.snapshots.map(validateSnapshot),ids=new Set(snapshots.map(snapshot=>snapshot.id));
 if(ids.size!==snapshots.length)throw new WorkspaceSnapshotError('Snapshot IDs must be unique.');
 return {version:WORKSPACE_SNAPSHOT_VERSION,snapshots};
}
export function parseWorkspaceSnapshotStore(raw:string):WorkspaceSnapshotStore{
 if(typeof raw!=='string'||raw.length>1_000_000)throw new WorkspaceSnapshotError('Snapshot store is too large.');
 return validateWorkspaceSnapshotStore(JSON.parse(raw));
}
export function readWorkspaceSnapshots(storage:Pick<Storage,'getItem'>):WorkspaceSnapshot[]{
 try{const raw=storage.getItem(STORAGE_KEY);return raw?parseWorkspaceSnapshotStore(raw).snapshots:[];}catch{return [];}
}
export function writeWorkspaceSnapshots(storage:Pick<Storage,'setItem'>,snapshots:readonly WorkspaceSnapshot[]):boolean{
 try{storage.setItem(STORAGE_KEY,JSON.stringify(validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots})));return true;}catch{return false;}
}
export function createWorkspaceSnapshot(input:WorkspaceSnapshot,temporaryTabIds:ReadonlySet<string>=new Set(),temporaryPanelIds:ReadonlySet<string>=new Set()):WorkspaceSnapshot{
 const tabIds=input.tabIds.filter(id=>!temporaryTabIds.has(id));
 if(!tabIds.includes(input.activeTabId))throw new WorkspaceSnapshotError('The active tab is temporary or unavailable.');
 let layout:WorkspaceLayout|null=null;
 if(input.layout){const serialized=serializeWorkspaceLayout(input.layout,temporaryPanelIds);layout=serialized?parseWorkspaceLayout(serialized):null;}
 return validateSnapshot({...input,layout,tabIds,tabGroups:input.tabGroups.map(group=>({...group,tabIds:group.tabIds.filter(id=>tabIds.includes(id))}))});
}
export function addWorkspaceSnapshot(snapshots:readonly WorkspaceSnapshot[],snapshot:WorkspaceSnapshot):WorkspaceSnapshot[]{
 const current=validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots}).snapshots;
 if(current.length>=MAX_WORKSPACE_SNAPSHOTS)throw new WorkspaceSnapshotError('The workspace snapshot limit has been reached.');
 return validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots:[...current,snapshot]}).snapshots;
}
export function deleteWorkspaceSnapshot(snapshots:readonly WorkspaceSnapshot[],id:string):WorkspaceSnapshot[]{
 const current=validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots}).snapshots;
 return current.filter(snapshot=>snapshot.id!==id);
}
export function findWorkspaceSnapshot(snapshots:readonly WorkspaceSnapshot[],id:string):WorkspaceSnapshot|undefined{
 return validateWorkspaceSnapshotStore({version:WORKSPACE_SNAPSHOT_VERSION,snapshots}).snapshots.find(snapshot=>snapshot.id===id);
}
export const workspaceSnapshotStorageKey=STORAGE_KEY;
