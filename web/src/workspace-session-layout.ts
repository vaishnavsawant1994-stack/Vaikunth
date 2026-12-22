import {createWorkspaceLayout,validateWorkspaceLayout} from './workspace-layout.ts';
import type {WorkspaceLayout,WorkspaceLayoutNode,WorkspacePanelRef} from './workspace-layout.ts';

export type ReconciledWorkspaceChatLayout={layout:WorkspaceLayout|null;splitConversationIds:string[];modulePanels:WorkspacePanelRef[]};

/** A deterministic clean layout for restart recovery when no saved Chat tab remains eligible. */
export function createWorkspaceRestoreFallback(workspaceId:string,primaryTabId:string):WorkspaceLayout{
  return createWorkspaceLayout(workspaceId,{id:`primary-${primaryTabId}`,kind:'chat'},'restore-default');
}

/** Removes a conversation from split panes when navigation promotes it to the primary tab. */
export function splitConversationsAfterPromotion(splitConversationIds:readonly string[],conversationId:string):string[]{
  return splitConversationIds.filter(id=>id!==conversationId).slice(0,8);
}

/** Rebinds saved Chat panel references to a workspace's current tab IDs and drops panels
 * whose conversations are unavailable. Unscoped module panels are layout references only;
 * panels carrying project/task context are dropped until that scope is freshly authorized. */
export function reconcileWorkspaceChatLayout(
  source:WorkspaceLayout|null,
  primaryTabId:string,
  primaryConversationId:string,
  availableConversationIds:ReadonlySet<string>,
):ReconciledWorkspaceChatLayout{
  if(!source)return {layout:null,splitConversationIds:[],modulePanels:[]};
  let checked:WorkspaceLayout;try{checked=validateWorkspaceLayout(source);}catch{return {layout:null,splitConversationIds:[],modulePanels:[]};}
  const splitConversationIds:string[]=[];
  const modulePanels:WorkspacePanelRef[]=[];
  const hasPrimaryPanel=(node:WorkspaceLayoutNode):boolean=>node.type==='group'?node.panels.some(panel=>panel.kind==='chat'&&panel.id.startsWith('primary-')):hasPrimaryPanel(node.first)||hasPrimaryPanel(node.second);
  const primaryIsNamed=hasPrimaryPanel(checked.root);
  let primaryMapped=false;
  const rewrite=(node:WorkspaceLayoutNode):WorkspaceLayoutNode|null=>{
    if(node.type==='split'){
      const first=rewrite(node.first),second=rewrite(node.second);
      if(!first)return second;if(!second)return first;
      return {...node,first,second};
    }
    const panels:WorkspacePanelRef[]=[];
    for(const panel of node.panels){
      if(panel.kind!=='chat'){
        if(!panel.temporary&&!panel.projectId&&!panel.taskId&&!modulePanels.some(item=>item.id===panel.id)){
          panels.push(panel);modulePanels.push(panel);
        }
        continue;
      }
      if(!primaryMapped&&(panel.id.startsWith('primary-')||!primaryIsNamed)){
        primaryMapped=true;
        const {conversationId:_,...rest}=panel;
        panels.push({...rest,id:`primary-${primaryTabId}`,...(primaryConversationId?{conversationId:primaryConversationId}:{})});
        continue;
      }
      const id=panel.conversationId;
      if(!id||id===primaryConversationId||!availableConversationIds.has(id))continue;
      const panelId=`split-${id}`;
      if(panels.some(existing=>existing.id===panelId)||splitConversationIds.includes(id))continue;
      panels.push({...panel,id:panelId});splitConversationIds.push(id);
    }
    if(!panels.length)return null;
    return {...node,panels,activePanelId:panels.some(panel=>panel.id===node.activePanelId)?node.activePanelId:panels[0].id};
  };
  const root=rewrite(checked.root);
  if(!root||!primaryMapped)return {layout:null,splitConversationIds:[],modulePanels:[]};
  try{return {layout:validateWorkspaceLayout({...checked,root}),splitConversationIds,modulePanels};}
  catch{return {layout:null,splitConversationIds:[],modulePanels:[]};}
}
