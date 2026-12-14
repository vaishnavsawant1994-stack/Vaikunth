/** Serializable VUWE layout model. Conversation content never belongs in this tree. */
export const WORKSPACE_LAYOUT_VERSION=1 as const;
export const MAX_WORKSPACE_PANES=9;
export const MAX_WORKSPACE_NODES=64;
export const MAX_WORKSPACE_DEPTH=12;
export const MAX_GROUP_TABS=32;
export const MAX_LAYOUT_JSON_CHARS=100_000;
export const MIN_SPLIT_RATIO=0.15;
export const MAX_SPLIT_RATIO=0.85;

export type PanelKind='chat'|'files'|'tasks'|'memory'|'knowledge'|'notes'|'activity'|'control-centre';
export type SplitAxis='horizontal'|'vertical';
export type PanelPresentation='tab'|'split'|'grid'|'floating'|'detached';

export type WorkspacePanelRef={
 id:string;
 kind:PanelKind;
 conversationId?:string;
 projectId?:string;
 taskId?:string;
 temporary?:boolean;
};

export type PanelGroupNode={
 type:'group';
 id:string;
 activePanelId:string;
 panels:WorkspacePanelRef[];
};

export type SplitNode={
 type:'split';
 id:string;
 axis:SplitAxis;
 ratio:number;
 first:WorkspaceLayoutNode;
 second:WorkspaceLayoutNode;
};

export type WorkspaceLayoutNode=PanelGroupNode|SplitNode;
export type WorkspaceLayout={version:typeof WORKSPACE_LAYOUT_VERSION;workspaceId:string;root:WorkspaceLayoutNode};

export type PanelDefinition={
 kind:PanelKind;
 title:string;
 minWidth:number;
 minHeight:number;
 presentations:readonly PanelPresentation[];
 permission:'conversation'|'project'|'workspace';
};

const panelDefinitions:readonly PanelDefinition[]=[
 {kind:'chat',title:'Chat',minWidth:320,minHeight:280,presentations:['tab','split','grid','floating','detached'],permission:'conversation'},
 {kind:'files',title:'Files',minWidth:280,minHeight:220,presentations:['tab','split','grid','floating'],permission:'project'},
 {kind:'tasks',title:'Tasks',minWidth:280,minHeight:220,presentations:['tab','split','grid','floating'],permission:'project'},
 {kind:'memory',title:'Memory',minWidth:280,minHeight:220,presentations:['tab','split','grid'],permission:'workspace'},
 {kind:'knowledge',title:'Knowledge',minWidth:280,minHeight:220,presentations:['tab','split','grid'],permission:'project'},
 {kind:'notes',title:'Notes',minWidth:280,minHeight:220,presentations:['tab','split','grid','floating'],permission:'project'},
 {kind:'activity',title:'Activity',minWidth:300,minHeight:220,presentations:['tab','split','grid'],permission:'workspace'},
 {kind:'control-centre',title:'Control Centre',minWidth:360,minHeight:260,presentations:['tab','split','grid','floating'],permission:'workspace'},
];

export function getPanelDefinition(kind:PanelKind):PanelDefinition|undefined{
 return panelDefinitions.find(item=>item.kind===kind);
}

export function listPanelDefinitions():readonly PanelDefinition[]{return panelDefinitions;}

export class WorkspaceLayoutError extends Error{
 constructor(message:string){super(message);this.name='WorkspaceLayoutError';}
}

const stableId=/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const panelKinds=new Set<PanelKind>(panelDefinitions.map(item=>item.kind));
const own=(value:Record<string,unknown>,key:string)=>Object.prototype.hasOwnProperty.call(value,key);
function record(value:unknown):value is Record<string,unknown>{return !!value&&typeof value==='object'&&!Array.isArray(value);}
function assertKeys(value:Record<string,unknown>,allowed:readonly string[],label:string){
 for(const key of Object.keys(value))if(!allowed.includes(key))throw new WorkspaceLayoutError(`${label} contains an unsupported field: ${key}.`);
}
function assertId(value:unknown,label:string):asserts value is string{
 if(typeof value!=='string'||!stableId.test(value))throw new WorkspaceLayoutError(`${label} must be a stable identifier.`);
}

export function createWorkspaceLayout(workspaceId:string,panel:WorkspacePanelRef,groupId:string):WorkspaceLayout{
 const layout:WorkspaceLayout={version:WORKSPACE_LAYOUT_VERSION,workspaceId,root:{type:'group',id:groupId,activePanelId:panel.id,panels:[{...panel}]}};
 validateWorkspaceLayout(layout);
 return layout;
}

export function validateWorkspaceLayout(input:unknown):WorkspaceLayout{
 if(!record(input))throw new WorkspaceLayoutError('Workspace layout must be an object.');
 assertKeys(input,['version','workspaceId','root'],'Workspace layout');
 if(input.version!==WORKSPACE_LAYOUT_VERSION)throw new WorkspaceLayoutError('Unsupported workspace layout version.');
 assertId(input.workspaceId,'Workspace ID');
 const nodeIds=new Set<string>(),panelIds=new Set<string>(),conversationIds=new Set<string>();
 let nodeCount=0,paneCount=0,panelCount=0;
 const visit=(candidate:unknown,depth:number):WorkspaceLayoutNode=>{
  if(depth>MAX_WORKSPACE_DEPTH)throw new WorkspaceLayoutError('Workspace layout nesting is too deep.');
  if(!record(candidate))throw new WorkspaceLayoutError('Layout nodes must be objects.');
  nodeCount++;if(nodeCount>MAX_WORKSPACE_NODES)throw new WorkspaceLayoutError('Workspace layout contains too many nodes.');
  assertId(candidate.id,'Layout node ID');
  if(nodeIds.has(candidate.id))throw new WorkspaceLayoutError('Layout node IDs must be unique.');
  nodeIds.add(candidate.id);
  if(candidate.type==='group'){
   assertKeys(candidate,['type','id','activePanelId','panels'],'Panel group');
   if(!Array.isArray(candidate.panels)||candidate.panels.length<1||candidate.panels.length>MAX_GROUP_TABS)throw new WorkspaceLayoutError('Each panel group must contain 1 to 32 panels.');
   paneCount++;panelCount+=candidate.panels.length;
   if(panelCount>MAX_WORKSPACE_NODES)throw new WorkspaceLayoutError('Workspace layout contains too many panels.');
   const panels:WorkspacePanelRef[]=candidate.panels.map(raw=>{
    if(!record(raw))throw new WorkspaceLayoutError('Panel references must be objects.');
    assertKeys(raw,['id','kind','conversationId','projectId','taskId','temporary'],'Panel reference');
    assertId(raw.id,'Panel ID');
    if(panelIds.has(raw.id))throw new WorkspaceLayoutError('Panel IDs must be unique within a workspace.');
    panelIds.add(raw.id);
    if(typeof raw.kind!=='string'||!panelKinds.has(raw.kind as PanelKind))throw new WorkspaceLayoutError('Panel type is not registered.');
    const panel:WorkspacePanelRef={id:raw.id,kind:raw.kind as PanelKind};
    if(own(raw,'temporary')){
     if(raw.temporary!==true||panel.kind!=='chat')throw new WorkspaceLayoutError('Only a Temporary Chat panel can carry the temporary marker.');
     panel.temporary=true;
    }
    for(const field of ['conversationId','projectId','taskId'] as const){
     if(own(raw,field)){assertId(raw[field],`${field} reference`);panel[field]=raw[field] as string;}
    }
    if(panel.kind==='chat'&&panel.conversationId){
     if(conversationIds.has(panel.conversationId))throw new WorkspaceLayoutError('A conversation can appear only once in an editable workspace layout.');
     conversationIds.add(panel.conversationId);
    }
    return panel;
   });
   assertId(candidate.activePanelId,'Active panel ID');
   if(!panels.some(panel=>panel.id===candidate.activePanelId))throw new WorkspaceLayoutError('The active panel must belong to its group.');
   return {type:'group',id:candidate.id,activePanelId:candidate.activePanelId,panels};
  }
  if(candidate.type==='split'){
   assertKeys(candidate,['type','id','axis','ratio','first','second'],'Split node');
   if(candidate.axis!=='horizontal'&&candidate.axis!=='vertical')throw new WorkspaceLayoutError('Split axis must be horizontal or vertical.');
   if(typeof candidate.ratio!=='number'||!Number.isFinite(candidate.ratio)||candidate.ratio<MIN_SPLIT_RATIO||candidate.ratio>MAX_SPLIT_RATIO)throw new WorkspaceLayoutError('Split ratio is outside the usable range.');
   const first=visit(candidate.first,depth+1),second=visit(candidate.second,depth+1);
   return {type:'split',id:candidate.id,axis:candidate.axis,ratio:candidate.ratio,first,second};
  }
  throw new WorkspaceLayoutError('Unknown workspace layout node type.');
 };
 const root=visit(input.root,0);
 if(paneCount>MAX_WORKSPACE_PANES)throw new WorkspaceLayoutError(`A workspace can display at most ${MAX_WORKSPACE_PANES} panes at once.`);
 return {version:WORKSPACE_LAYOUT_VERSION,workspaceId:input.workspaceId,root};
}

export function setSplitRatio(layout:WorkspaceLayout,splitId:string,ratio:number):WorkspaceLayout{
 if(!Number.isFinite(ratio))throw new WorkspaceLayoutError('Split ratio must be finite.');
 let found=false;
 const visit=(node:WorkspaceLayoutNode):WorkspaceLayoutNode=>{
  if(node.type==='group')return node;
  if(node.id===splitId){found=true;return {...node,ratio:Math.min(MAX_SPLIT_RATIO,Math.max(MIN_SPLIT_RATIO,ratio))};}
  return {...node,first:visit(node.first),second:visit(node.second)};
 };
 const root=visit(layout.root);if(!found)throw new WorkspaceLayoutError('Split node was not found.');
 return validateWorkspaceLayout({...layout,root});
}

export function splitPanelGroup(layout:WorkspaceLayout,groupId:string,splitId:string,newGroupId:string,axis:SplitAxis,placement:'before'|'after',panel:WorkspacePanelRef):WorkspaceLayout{
 const checked=validateWorkspaceLayout(layout);
 if(checked.root.type==='group'&&checked.root.id===groupId){
  const added:PanelGroupNode={type:'group',id:newGroupId,activePanelId:panel.id,panels:[panel]};
  const pair:SplitNode={type:'split',id:splitId,axis,ratio:0.5,first:placement==='before'?added:checked.root,second:placement==='before'?checked.root:added};
  return validateWorkspaceLayout({...checked,root:pair});
 }
 let found=false;
 const visit=(node:WorkspaceLayoutNode):WorkspaceLayoutNode=>{
  if(node.type==='group'){
   if(node.id!==groupId)return node;
   found=true;
   const added:PanelGroupNode={type:'group',id:newGroupId,activePanelId:panel.id,panels:[panel]};
   return {type:'split',id:splitId,axis,ratio:0.5,first:placement==='before'?added:node,second:placement==='before'?node:added};
  }
  return {...node,first:visit(node.first),second:visit(node.second)};
 };
 const root=visit(checked.root);if(!found)throw new WorkspaceLayoutError('Panel group was not found.');
 return validateWorkspaceLayout({...checked,root});
}

export function removeWorkspacePanel(layout:WorkspaceLayout,panelId:string):WorkspaceLayout|null{
 const checked=validateWorkspaceLayout(layout);let found=false;
 const visit=(node:WorkspaceLayoutNode):WorkspaceLayoutNode|null=>{
  if(node.type==='group'){
   const panels=node.panels.filter(panel=>panel.id!==panelId);if(panels.length===node.panels.length)return node;
   found=true;if(!panels.length)return null;
   return {...node,panels,activePanelId:panels.some(panel=>panel.id===node.activePanelId)?node.activePanelId:panels[0].id};
  }
  const first=visit(node.first),second=visit(node.second);
  if(!first)return second;if(!second)return first;
  return {...node,first,second};
 };
 const root=visit(checked.root);if(!found)throw new WorkspaceLayoutError('Panel was not found.');
 return root?validateWorkspaceLayout({...checked,root}):null;
}

export function moveWorkspacePanel(layout:WorkspaceLayout,panelId:string,targetGroupId:string):WorkspaceLayout{
 const checked=validateWorkspaceLayout(layout);let moving:WorkspacePanelRef|undefined;
 const stripped=removeWorkspacePanelInternal(checked,panelId,value=>{moving=value;});
 if(!moving)throw new WorkspaceLayoutError('Panel was not found.');
 if(!stripped)throw new WorkspaceLayoutError('The final panel cannot be moved out of its workspace.');
 let found=false;
 const visit=(node:WorkspaceLayoutNode):WorkspaceLayoutNode=>{
  if(node.type==='group'){
   if(node.id!==targetGroupId)return node;found=true;
   if(node.panels.length>=MAX_GROUP_TABS)throw new WorkspaceLayoutError('The destination tab group is full.');
   return {...node,panels:[...node.panels,moving!],activePanelId:moving!.id};
  }
  return {...node,first:visit(node.first),second:visit(node.second)};
 };
 const root=visit(stripped.root);if(!found)throw new WorkspaceLayoutError('Destination panel group was not found.');
 return validateWorkspaceLayout({...stripped,root});
}

export type WorkspaceDockTarget=
 | {kind:'tab';groupId:string}
 | {kind:'split';groupId:string;splitId:string;newGroupId:string;axis:SplitAxis;placement:'before'|'after'};

/**
 * Transactionally move an existing panel into a tab group or beside a group.
 * Horizontal before/after means left/right; vertical before/after means top/bottom.
 * All edits are made to validated copies, so a rejected transfer leaves the caller's
 * original layout intact and usable.
 */
export function dockWorkspacePanel(layout:WorkspaceLayout,panelId:string,target:WorkspaceDockTarget):WorkspaceLayout{
 const checked=validateWorkspaceLayout(layout);
 let moving:WorkspacePanelRef|undefined,sourceGroupId='';
 const find=(node:WorkspaceLayoutNode):void=>{
  if(node.type==='group'){
   const panel=node.panels.find(item=>item.id===panelId);
   if(panel){moving=panel;sourceGroupId=node.id;}
   return;
  }
  find(node.first);find(node.second);
 };
 find(checked.root);
 if(!moving)throw new WorkspaceLayoutError('Panel was not found.');
 const groupExists=(node:WorkspaceLayoutNode):boolean=>node.type==='group'?node.id===target.groupId:groupExists(node.first)||groupExists(node.second);
 if(!groupExists(checked.root))throw new WorkspaceLayoutError('Destination panel group was not found.');
 if(target.kind==='tab'){
  if(sourceGroupId===target.groupId)return checked;
  return moveWorkspacePanel(checked,panelId,target.groupId);
 }
 const stripped=removeWorkspacePanel(checked,panelId);
 if(!stripped)throw new WorkspaceLayoutError('The final panel cannot be moved out of its workspace.');
 return splitPanelGroup(stripped,target.groupId,target.splitId,target.newGroupId,target.axis,target.placement,moving);
}

function removeWorkspacePanelInternal(layout:WorkspaceLayout,panelId:string,onRemove:(panel:WorkspacePanelRef)=>void):WorkspaceLayout|null{
 let removed=false;
 const visit=(node:WorkspaceLayoutNode):WorkspaceLayoutNode|null=>{
  if(node.type==='group'){
   const target=node.panels.find(panel=>panel.id===panelId);if(!target)return node;
   onRemove(target);removed=true;const panels=node.panels.filter(panel=>panel.id!==panelId);if(!panels.length)return null;
   return {...node,panels,activePanelId:node.activePanelId===panelId?panels[0].id:node.activePanelId};
  }
  const first=visit(node.first),second=visit(node.second);if(!first)return second;if(!second)return first;return {...node,first,second};
 };
 const root=visit(layout.root);return removed&&root?{...layout,root}:root?layout:null;
}

export function serializeWorkspaceLayout(layout:WorkspaceLayout,temporaryPanelIds:ReadonlySet<string>=new Set()):string|null{
 const checked=validateWorkspaceLayout(layout);
 const withoutTemporary=(node:WorkspaceLayoutNode):WorkspaceLayoutNode|null=>{
  if(node.type==='group'){
   const panels=node.panels.filter(panel=>!panel.temporary&&!temporaryPanelIds.has(panel.id));if(!panels.length)return null;
   return {...node,panels,activePanelId:panels.some(panel=>panel.id===node.activePanelId)?node.activePanelId:panels[0].id};
  }
  const first=withoutTemporary(node.first),second=withoutTemporary(node.second);
  if(!first)return second;if(!second)return first;return {...node,first,second};
 };
 const root=withoutTemporary(checked.root);if(!root)return null;
 return JSON.stringify(validateWorkspaceLayout({...checked,root}));
}

export function parseWorkspaceLayout(serialized:string):WorkspaceLayout{
 if(typeof serialized!=='string'||serialized.length>MAX_LAYOUT_JSON_CHARS)throw new WorkspaceLayoutError('Workspace layout data exceeds the size limit.');
 let value:unknown;try{value=JSON.parse(serialized);}catch{throw new WorkspaceLayoutError('Workspace layout data is not valid JSON.');}
 const layout=validateWorkspaceLayout(value);
 const containsTemporary=(node:WorkspaceLayoutNode):boolean=>node.type==='group'?node.panels.some(panel=>panel.temporary===true):containsTemporary(node.first)||containsTemporary(node.second);
 if(containsTemporary(layout.root))throw new WorkspaceLayoutError('Temporary Chat panels cannot be restored from persistent workspace state.');
 return layout;
}
