import {createChatWorkspaceLayout} from './workspace-grid.ts';
import {createVirtualWorkspace,validateVirtualWorkspaceRegistry} from './virtual-workspaces.ts';
import type {VirtualWorkspaceRegistry} from './virtual-workspaces.ts';
import type {PanelKind} from './workspace-layout.ts';

export type WorkspaceExample={id:'personal'|'development'|'research'|'business'|'project';name:string;icon:string;color:string;panels:readonly PanelKind[]};

export const workspaceExamples:readonly WorkspaceExample[]=[
 {id:'personal',name:'Personal',icon:'home',color:'cyan',panels:['chat','notes','tasks']},
 {id:'development',name:'Development',icon:'code',color:'blue',panels:['chat','tasks','files','knowledge','control-centre']},
 {id:'research',name:'Research',icon:'search',color:'violet',panels:['chat','knowledge','files','notes']},
 {id:'business',name:'Business',icon:'briefcase',color:'amber',panels:['chat','tasks','knowledge','activity']},
 {id:'project',name:'Project',icon:'folder',color:'green',panels:['chat','notes','tasks','files','knowledge']},
];

export function createWorkspaceExample(registry:VirtualWorkspaceRegistry,newId:string,exampleId:WorkspaceExample['id']):VirtualWorkspaceRegistry{
 const example=workspaceExamples.find(item=>item.id===exampleId);
 if(!example)throw new Error('Choose a supported workspace example.');
 const names=new Set(registry.workspaces.map(workspace=>workspace.name.toLocaleLowerCase()));
 let name=example.name;
 let suffix=2;
 while(names.has(name.toLocaleLowerCase())){
  const ending=` (${suffix++})`;
  name=example.name.slice(0,48-ending.length)+ending;
 }
 const created=createVirtualWorkspace(registry,newId,name);
 const panels=example.panels.map(kind=>({id:`${newId}-panel-${kind}`,kind}));
 const layout=createChatWorkspaceLayout(panels,'balanced',`example-${newId}`);
 return validateVirtualWorkspaceRegistry({
  ...created,
  workspaces:created.workspaces.map(workspace=>workspace.id===newId?{
   ...workspace,
   icon:example.icon,
   color:example.color,
   layout,
  }:workspace),
 });
}
