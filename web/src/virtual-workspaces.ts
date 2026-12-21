import {parseWorkspaceLayout,serializeWorkspaceLayout,validateWorkspaceLayout} from './workspace-layout.ts';
import type {WorkspaceLayout,WorkspaceLayoutNode,WorkspacePanelRef} from './workspace-layout.ts';

export const VIRTUAL_WORKSPACES_VERSION=1 as const;
export const MAX_VIRTUAL_WORKSPACES=50;
const KEY='vaikunth.virtual-workspaces.v1';
const stableId=/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const icons=new Set(['home','code','search','briefcase','folder','sparkles','book','chat']);
const colors=new Set(['cyan','blue','violet','amber','green','rose','slate']);
const groupColors=new Set(['cyan','blue','violet','amber','green']);

export type WorkspaceTabGroupRef={id:string;name:string;color:string;collapsed:boolean;tabIds:string[]};
export type VirtualWorkspace={
 id:string;name:string;icon:string;color:string;projectId:string|null;archived:boolean;
 layout:WorkspaceLayout|null;tabIds:string[];tabGroups:WorkspaceTabGroupRef[];detachedConversationIds:string[];
};
export type VirtualWorkspaceRegistry={version:typeof VIRTUAL_WORKSPACES_VERSION;activeWorkspaceId:string;workspaces:VirtualWorkspace[]};

export class VirtualWorkspaceError extends Error{constructor(message:string){super(message);this.name='VirtualWorkspaceError';}}
const isRecord=(value:unknown):value is Record<string,unknown>=>!!value&&typeof value==='object'&&!Array.isArray(value);
const validId=(value:unknown):value is string=>typeof value==='string'&&stableId.test(value);
const defaultWorkspace=(id='workspace-personal'):VirtualWorkspace=>({id,name:'Personal',icon:'home',color:'cyan',projectId:null,archived:false,layout:null,tabIds:[],tabGroups:[],detachedConversationIds:[]});
export const createDefaultVirtualWorkspaceRegistry=():VirtualWorkspaceRegistry=>({version:VIRTUAL_WORKSPACES_VERSION,activeWorkspaceId:'workspace-personal',workspaces:[defaultWorkspace()]});

function validateWorkspace(raw:unknown):VirtualWorkspace{
 if(!isRecord(raw))throw new VirtualWorkspaceError('Workspace entry must be an object.');
 const allowed=['id','name','icon','color','projectId','archived','layout','tabIds','tabGroups','detachedConversationIds'];
 if(Object.keys(raw).some(key=>!allowed.includes(key)))throw new VirtualWorkspaceError('Workspace entry contains unsupported data.');
 if(!validId(raw.id))throw new VirtualWorkspaceError('Workspace ID is invalid.');
 if(typeof raw.name!=='string'||!raw.name.trim()||raw.name.trim().length>48)throw new VirtualWorkspaceError('Workspace name must contain 1 to 48 characters.');
 if(typeof raw.icon!=='string'||!icons.has(raw.icon))throw new VirtualWorkspaceError('Workspace icon is unavailable.');
 if(typeof raw.color!=='string'||!colors.has(raw.color))throw new VirtualWorkspaceError('Workspace color is unavailable.');
 if(raw.projectId!==null&&!validId(raw.projectId))throw new VirtualWorkspaceError('Linked project ID is invalid.');
 if(typeof raw.archived!=='boolean')throw new VirtualWorkspaceError('Workspace archive state is invalid.');
 const layout=raw.layout===null?null:validateWorkspaceLayout(raw.layout);
 const tabIds=raw.tabIds;
 if(!Array.isArray(tabIds)||tabIds.length>128||tabIds.some(id=>!validId(id))||new Set(tabIds).size!==tabIds.length)throw new VirtualWorkspaceError('Workspace tab references are invalid.');
 const rawGroups=raw.tabGroups;
 if(!Array.isArray(rawGroups)||rawGroups.length>32)throw new VirtualWorkspaceError('Workspace tab groups are invalid.');
 const seenGroups=new Set<string>(),assignedTabs=new Set<string>();
 const tabGroups=rawGroups.map(group=>{
  if(!isRecord(group)||Object.keys(group).some(key=>!['id','name','color','collapsed','tabIds'].includes(key)))throw new VirtualWorkspaceError('Workspace tab group is invalid.');
  if(!validId(group.id)||seenGroups.has(group.id))throw new VirtualWorkspaceError('Workspace tab group ID is invalid or duplicated.');seenGroups.add(group.id);
  if(typeof group.name!=='string'||!group.name.trim()||group.name.trim().length>32)throw new VirtualWorkspaceError('Workspace tab group name is invalid.');
  if(typeof group.color!=='string'||!groupColors.has(group.color)||typeof group.collapsed!=='boolean')throw new VirtualWorkspaceError('Workspace tab group appearance is invalid.');
  if(!Array.isArray(group.tabIds)||group.tabIds.length>128||group.tabIds.some(id=>!validId(id)||!tabIds.includes(id)||assignedTabs.has(id)))throw new VirtualWorkspaceError('Workspace tab group references are invalid.');
  group.tabIds.forEach(id=>assignedTabs.add(id));
  return {id:group.id,name:group.name.trim(),color:group.color,collapsed:group.collapsed,tabIds:[...group.tabIds]};
 });
 const detached=raw.detachedConversationIds;
 if(!Array.isArray(detached)||detached.length>8||detached.some(id=>!validId(id))||new Set(detached).size!==detached.length)throw new VirtualWorkspaceError('Detached conversation references are invalid.');
 return {id:raw.id,name:raw.name.trim(),icon:raw.icon,color:raw.color,projectId:raw.projectId,archived:raw.archived,layout,tabIds:[...tabIds],tabGroups,detachedConversationIds:[...detached]};
}

export function validateVirtualWorkspaceRegistry(input:unknown):VirtualWorkspaceRegistry{
 if(!isRecord(input)||Object.keys(input).some(key=>!['version','activeWorkspaceId','workspaces'].includes(key)))throw new VirtualWorkspaceError('Workspace registry is invalid.');
 if(input.version!==VIRTUAL_WORKSPACES_VERSION||!validId(input.activeWorkspaceId)||!Array.isArray(input.workspaces)||input.workspaces.length<1||input.workspaces.length>MAX_VIRTUAL_WORKSPACES)throw new VirtualWorkspaceError('Workspace registry version or size is invalid.');
 const workspaces=input.workspaces.map(validateWorkspace),ids=new Set(workspaces.map(workspace=>workspace.id));
 if(ids.size!==workspaces.length)throw new VirtualWorkspaceError('Workspace IDs must be unique.');
 const active=workspaces.find(workspace=>workspace.id===input.activeWorkspaceId);
 if(!active||active.archived)throw new VirtualWorkspaceError('The active workspace must exist and be available.');
 return {version:VIRTUAL_WORKSPACES_VERSION,activeWorkspaceId:input.activeWorkspaceId,workspaces};
}

export function parseVirtualWorkspaceRegistry(serialized:string):VirtualWorkspaceRegistry{
 if(typeof serialized!=='string'||serialized.length>500_000)throw new VirtualWorkspaceError('Workspace registry is too large.');
 return validateVirtualWorkspaceRegistry(JSON.parse(serialized));
}
export function readVirtualWorkspaceRegistry(storage:Pick<Storage,'getItem'>):VirtualWorkspaceRegistry{
 try{const value=storage.getItem(KEY);return value?parseVirtualWorkspaceRegistry(value):createDefaultVirtualWorkspaceRegistry();}catch{return createDefaultVirtualWorkspaceRegistry();}
}
export function writeVirtualWorkspaceRegistry(storage:Pick<Storage,'setItem'>,registry:VirtualWorkspaceRegistry):boolean{
 try{storage.setItem(KEY,JSON.stringify(validateVirtualWorkspaceRegistry(registry)));return true;}catch{return false;}
}
export const virtualWorkspaceStorageKey=KEY;

export function createVirtualWorkspace(registry:VirtualWorkspaceRegistry,id:string,name:string):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);if(checked.workspaces.length>=MAX_VIRTUAL_WORKSPACES)throw new VirtualWorkspaceError('The workspace limit has been reached.');
 const workspace=defaultWorkspace(id);workspace.name=name.trim();
 return validateVirtualWorkspaceRegistry({...checked,activeWorkspaceId:id,workspaces:[...checked.workspaces,workspace]});
}
export function renameVirtualWorkspace(registry:VirtualWorkspaceRegistry,id:string,name:string):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);return validateVirtualWorkspaceRegistry({...checked,workspaces:checked.workspaces.map(workspace=>workspace.id===id?{...workspace,name}:workspace)});
}
export function setVirtualWorkspaceAppearance(registry:VirtualWorkspaceRegistry,id:string,icon:string,color:string):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);return validateVirtualWorkspaceRegistry({...checked,workspaces:checked.workspaces.map(workspace=>workspace.id===id?{...workspace,icon,color}:workspace)});
}
export function linkVirtualWorkspaceProject(registry:VirtualWorkspaceRegistry,id:string,projectId:string|null):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);return validateVirtualWorkspaceRegistry({...checked,workspaces:checked.workspaces.map(workspace=>workspace.id===id?{...workspace,projectId}:workspace)});
}
export function switchVirtualWorkspace(registry:VirtualWorkspaceRegistry,id:string):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);const target=checked.workspaces.find(workspace=>workspace.id===id);
 if(!target||target.archived)throw new VirtualWorkspaceError('Choose an existing, unarchived workspace.');
 return {...checked,activeWorkspaceId:id};
}
export function archiveVirtualWorkspace(registry:VirtualWorkspaceRegistry,id:string,archived=true):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry),target=checked.workspaces.find(workspace=>workspace.id===id);
 if(!target)throw new VirtualWorkspaceError('Workspace does not exist.');
 if(archived&&checked.workspaces.filter(workspace=>!workspace.archived&&workspace.id!==id).length===0)throw new VirtualWorkspaceError('Keep at least one available workspace.');
 const workspaces=checked.workspaces.map(workspace=>workspace.id===id?{...workspace,archived}:workspace);
 const activeWorkspaceId=archived&&checked.activeWorkspaceId===id?workspaces.find(workspace=>!workspace.archived)!.id:checked.activeWorkspaceId;
 return validateVirtualWorkspaceRegistry({...checked,activeWorkspaceId,workspaces});
}
export function removeVirtualWorkspace(registry:VirtualWorkspaceRegistry,id:string):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);if(checked.workspaces.length===1)throw new VirtualWorkspaceError('Keep at least one workspace.');
 const removed=checked.workspaces.find(workspace=>workspace.id===id);if(!removed)throw new VirtualWorkspaceError('Workspace does not exist.');
 const workspaces=checked.workspaces.filter(workspace=>workspace.id!==id);
 const activeWorkspaceId=checked.activeWorkspaceId===id?(workspaces.find(workspace=>!workspace.archived)||workspaces[0]).id:checked.activeWorkspaceId;
 const remaining=workspaces.find(workspace=>workspace.id===activeWorkspaceId)!;
 const detachedConversationIds=[...new Set([...remaining.detachedConversationIds,...removed.detachedConversationIds])];
 if(detachedConversationIds.length>8)throw new VirtualWorkspaceError('Close some detached Chats before removing this workspace so their workspace restoration can be kept safely.');
 return validateVirtualWorkspaceRegistry({...checked,activeWorkspaceId,workspaces:workspaces.map(workspace=>workspace.id===activeWorkspaceId?{...workspace,detachedConversationIds}:workspace)});
}
export function duplicateWorkspaceLayout(registry:VirtualWorkspaceRegistry,sourceId:string,newId:string,name:string):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry),source=checked.workspaces.find(workspace=>workspace.id===sourceId);
 if(!source||source.archived)throw new VirtualWorkspaceError('Choose an available source workspace.');
 let panelCounter=0,nodeCounter=0;
 const cloneNode=(node:WorkspaceLayoutNode):WorkspaceLayoutNode=>node.type==='split'?{...node,id:`${newId}-split-${++nodeCounter}`,first:cloneNode(node.first),second:cloneNode(node.second)}:(()=>{const panels=node.panels.map(panel=>({id:`${newId}-panel-${++panelCounter}`,kind:panel.kind}) as WorkspacePanelRef);return {...node,id:`${newId}-group-${++nodeCounter}`,panels,activePanelId:panels[Math.max(0,node.panels.findIndex(panel=>panel.id===node.activePanelId))]?.id||panels[0].id};})();
 const layout=source.layout?validateWorkspaceLayout({...source.layout,workspaceId:newId,root:cloneNode(source.layout.root)}):null;
 const created=createVirtualWorkspace({...checked,activeWorkspaceId:sourceId},newId,name).workspaces;
 const duplicate=created.find(workspace=>workspace.id===newId)!;
 const copied={...duplicate,icon:source.icon,color:source.color,layout,tabIds:[],tabGroups:[],detachedConversationIds:[]};
 return validateVirtualWorkspaceRegistry({version:VIRTUAL_WORKSPACES_VERSION,activeWorkspaceId:newId,workspaces:created.map(workspace=>workspace.id===newId?copied:workspace)});
}

/** Persist eligible workspace references and layout metadata without message text or Temporary Chat. */
export function saveVirtualWorkspaceSession(registry:VirtualWorkspaceRegistry,id:string,session:Pick<VirtualWorkspace,'layout'|'tabIds'|'tabGroups'|'detachedConversationIds'>,temporaryTabIds:ReadonlySet<string>=new Set()):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry),target=checked.workspaces.find(workspace=>workspace.id===id);
 if(!target)throw new VirtualWorkspaceError('Workspace does not exist.');
 let layout:WorkspaceLayout|null=null;const temporaryConversationIds=new Set<string>();
 if(session.layout){
  const temporaryIds=new Set<string>();
  const visit=(node:WorkspaceLayoutNode)=>{if(node.type==='group'){node.panels.forEach(panel=>{if(panel.temporary){temporaryIds.add(panel.id);if(panel.conversationId)temporaryConversationIds.add(panel.conversationId);}});return;}visit(node.first);visit(node.second);};
  visit(validateWorkspaceLayout(session.layout).root);
  const serialized=serializeWorkspaceLayout(session.layout,temporaryIds);
  layout=serialized?parseWorkspaceLayout(serialized):null;
 }
 const tabIds=session.tabIds.filter(tabId=>!temporaryTabIds.has(tabId));
 const tabGroups=session.tabGroups.map(group=>({...group,tabIds:group.tabIds.filter(tabId=>!temporaryTabIds.has(tabId))}));
 const detachedConversationIds=session.detachedConversationIds.filter(conversationId=>!temporaryConversationIds.has(conversationId));
 const workspaces=checked.workspaces.map(workspace=>workspace.id===id?{...workspace,layout,tabIds,tabGroups,detachedConversationIds}:workspace);
 return validateVirtualWorkspaceRegistry({...checked,workspaces});
}

/** Assign an eligible detached canonical conversation to one workspace, or remove stale/closed references. */
export function setWorkspaceDetachedConversation(registry:VirtualWorkspaceRegistry,workspaceId:string,conversationId:string,detached:boolean):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);
 if(!validId(conversationId))throw new VirtualWorkspaceError('Detached conversation ID is invalid.');
 if(detached&&!checked.workspaces.some(workspace=>workspace.id===workspaceId))throw new VirtualWorkspaceError('Workspace does not exist.');
 const existing=checked.workspaces.find(workspace=>workspace.id===workspaceId);
 if(detached&&existing&&!existing.detachedConversationIds.includes(conversationId)&&existing.detachedConversationIds.length>=8)throw new VirtualWorkspaceError('A workspace can restore at most eight detached conversations.');
 return validateVirtualWorkspaceRegistry({...checked,workspaces:checked.workspaces.map(workspace=>{
  const detachedConversationIds=workspace.detachedConversationIds.filter(id=>id!==conversationId);
  if(detached&&workspace.id===workspaceId)detachedConversationIds.push(conversationId);
  return detachedConversationIds.length===workspace.detachedConversationIds.length&&detachedConversationIds.every((id,index)=>id===workspace.detachedConversationIds[index])?workspace:{...workspace,detachedConversationIds};
 })});
}

/** Remove references to native detached windows that no longer exist. */
export function pruneWorkspaceDetachedConversations(registry:VirtualWorkspaceRegistry,liveConversationIds:ReadonlySet<string>):VirtualWorkspaceRegistry{
 const checked=validateVirtualWorkspaceRegistry(registry);
 return validateVirtualWorkspaceRegistry({...checked,workspaces:checked.workspaces.map(workspace=>{
  const detachedConversationIds=workspace.detachedConversationIds.filter(id=>liveConversationIds.has(id));
  return detachedConversationIds.length===workspace.detachedConversationIds.length?workspace:{...workspace,detachedConversationIds};
 })});
}
