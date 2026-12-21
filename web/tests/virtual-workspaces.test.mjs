import test from 'node:test';
import assert from 'node:assert/strict';
import {createWorkspaceLayout,splitPanelGroup} from '../src/workspace-layout.ts';
import {
  archiveVirtualWorkspace,createDefaultVirtualWorkspaceRegistry,createVirtualWorkspace,
  duplicateWorkspaceLayout,linkVirtualWorkspaceProject,parseVirtualWorkspaceRegistry,
  readVirtualWorkspaceRegistry,removeVirtualWorkspace,renameVirtualWorkspace,
  setVirtualWorkspaceAppearance,switchVirtualWorkspace,validateVirtualWorkspaceRegistry,
  virtualWorkspaceStorageKey,VirtualWorkspaceError,writeVirtualWorkspaceRegistry,saveVirtualWorkspaceSession,
  setWorkspaceDetachedConversation,pruneWorkspaceDetachedConversations,
} from '../src/virtual-workspaces.ts';

function memoryStorage(seed={}){const values=new Map(Object.entries(seed));return {getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),values};}
const chat=(id,conversationId)=>({id,kind:'chat',conversationId});

test('workspace CRUD bounds metadata, switches safely, archives and confirms removal through explicit caller flow',()=>{
  const personal=createDefaultVirtualWorkspaceRegistry();
  const created=createVirtualWorkspace(personal,'workspace-dev','Development');
  assert.equal(created.activeWorkspaceId,'workspace-dev');
  const renamed=renameVirtualWorkspace(created,'workspace-dev','Vaikunth development');
  const styled=setVirtualWorkspaceAppearance(renamed,'workspace-dev','code','blue');
  const linked=linkVirtualWorkspaceProject(styled,'workspace-dev','project-vaikunth');
  assert.equal(linked.workspaces[1].projectId,'project-vaikunth');
  assert.equal(switchVirtualWorkspace(linked,'workspace-personal').activeWorkspaceId,'workspace-personal');
  const archived=archiveVirtualWorkspace(linked,'workspace-dev');
  assert.equal(archived.activeWorkspaceId,'workspace-personal');
  assert.throws(()=>switchVirtualWorkspace(archived,'workspace-dev'),VirtualWorkspaceError);
  assert.throws(()=>archiveVirtualWorkspace(archived,'workspace-personal'),VirtualWorkspaceError);
  assert.equal(removeVirtualWorkspace(archived,'workspace-dev').workspaces.length,1);
  assert.throws(()=>removeVirtualWorkspace(personal,'workspace-personal'),VirtualWorkspaceError);
  assert.throws(()=>createVirtualWorkspace(personal,'invalid',' '.repeat(3)),VirtualWorkspaceError);
});

test('removing a workspace transfers detached restoration references to a survivor',()=>{
  let registry=createVirtualWorkspace(createDefaultVirtualWorkspaceRegistry(),'workspace-research','Research');
  registry=setWorkspaceDetachedConversation(registry,'workspace-research','chat-canonical-a',true);
  const removed=removeVirtualWorkspace(registry,'workspace-research');
  assert.equal(removed.activeWorkspaceId,'workspace-personal');
  assert.deepEqual(removed.workspaces[0].detachedConversationIds,['chat-canonical-a']);
});

test('workspace project links stay isolated across workspaces and persist as canonical references only',()=>{
  const storage=memoryStorage();
  let registry=createDefaultVirtualWorkspaceRegistry();
  registry=createVirtualWorkspace(registry,'workspace-alpha','Alpha');
  registry=createVirtualWorkspace(registry,'workspace-beta','Beta');
  registry=linkVirtualWorkspaceProject(registry,'workspace-alpha','project-alpha');
  registry=linkVirtualWorkspaceProject(registry,'workspace-beta','project-beta');

  registry=switchVirtualWorkspace(registry,'workspace-alpha');
  registry=linkVirtualWorkspaceProject(registry,'workspace-alpha',null);
  assert.equal(registry.workspaces.find(workspace=>workspace.id==='workspace-alpha').projectId,null);
  assert.equal(registry.workspaces.find(workspace=>workspace.id==='workspace-beta').projectId,'project-beta');

  assert.equal(writeVirtualWorkspaceRegistry(storage,registry),true);
  const serialized=storage.values.get(virtualWorkspaceStorageKey);
  assert.equal(serialized.includes('project-beta'),true);
  assert.equal(serialized.includes('project-alpha'),false);
  assert.equal(serialized.includes('Synthetic project body'),false);
  assert.deepEqual(readVirtualWorkspaceRegistry(storage),registry);
});

test('workspace layout duplication retains layout topology but strips canonical chat, project, and task identities',()=>{
  const personal=createDefaultVirtualWorkspaceRegistry();
  let registry=createVirtualWorkspace(personal,'workspace-source','Research');
  const layout=splitPanelGroup(createWorkspaceLayout('workspace-source',{id:'chat-a',kind:'chat',conversationId:'canonical-chat-a',projectId:'project-private'},'group-a'),'group-a','split-a','group-b','horizontal','after',{id:'files-a',kind:'files',projectId:'project-private',taskId:'task-private'});
  registry=validateVirtualWorkspaceRegistry({...registry,workspaces:registry.workspaces.map(item=>item.id==='workspace-source'?{...item,layout,tabIds:['tab-secret'],tabGroups:[{id:'group-secret',name:'Private',color:'cyan',collapsed:false,tabIds:['tab-secret']}],detachedConversationIds:['canonical-chat-a']}:item)});
  const duplicated=duplicateWorkspaceLayout(registry,'workspace-source','workspace-copy','Research copy');
  const copy=duplicated.workspaces.find(item=>item.id==='workspace-copy');
  assert.equal(copy.layout.workspaceId,'workspace-copy');
  assert.deepEqual(copy.layout.root.type,'split');
  assert.deepEqual(copy.tabIds,[]);assert.deepEqual(copy.tabGroups,[]);assert.deepEqual(copy.detachedConversationIds,[]);
  const serialized=JSON.stringify(copy);
  for(const secret of ['canonical-chat-a','project-private','task-private','tab-secret','group-secret'])assert.equal(serialized.includes(secret),false);
  const collect=(node)=>node.type==='group'?node.panels: [...collect(node.first),...collect(node.second)];
  const panels=collect(copy.layout.root);assert.equal(new Set(panels.map(panel=>panel.id)).size,2);
  assert.notEqual(copy.layout.root.id,layout.root.id);
  assert.deepEqual(panels.map(panel=>panel.kind).sort(),['chat','files']);
});

test('workspace session saves eligible layout and tab references while excluding Temporary Chat',()=>{
  const registry=createDefaultVirtualWorkspaceRegistry();
  const layout=splitPanelGroup(createWorkspaceLayout('workspace-personal',{id:'chat-saved',kind:'chat',conversationId:'canonical-chat'},'group-a'),'group-a','split-a','group-b','horizontal','after',{id:'chat-temp',kind:'chat',conversationId:'temporary-chat',temporary:true});
  const next=saveVirtualWorkspaceSession(registry,'workspace-personal',{layout,tabIds:['tab-saved','tab-temp'],tabGroups:[{id:'group-mixed',name:'Mixed',color:'cyan',collapsed:false,tabIds:['tab-saved','tab-temp']}],detachedConversationIds:['canonical-chat','temporary-chat']},new Set(['tab-temp']));
  const serialized=JSON.stringify(next.workspaces[0]);
  assert.equal(serialized.includes('temporary-chat'),false);
  assert.equal(serialized.includes('chat-temp'),false);
  assert.equal(serialized.includes('canonical-chat'),true);
  assert.deepEqual(next.workspaces[0].tabIds,['tab-saved']);
  assert.deepEqual(next.workspaces[0].tabGroups[0].tabIds,['tab-saved']);
  assert.deepEqual(next.workspaces[0].detachedConversationIds,['canonical-chat']);
});

test('workspace session round trips the active layout through local registry persistence',()=>{
  const storage=memoryStorage(),registry=createDefaultVirtualWorkspaceRegistry();
  const layout=splitPanelGroup(createWorkspaceLayout('workspace-personal',{id:'main-chat',kind:'chat',conversationId:'conversation-main'},'main-group'),'main-group','split-layout','split-group','vertical','after',{id:'side-chat',kind:'chat',conversationId:'conversation-side'});
  const session=saveVirtualWorkspaceSession(registry,'workspace-personal',{layout,tabIds:['tab-main','tab-side'],tabGroups:[],detachedConversationIds:[]});
  assert.equal(writeVirtualWorkspaceRegistry(storage,session),true);
  const restored=readVirtualWorkspaceRegistry(storage);
  assert.deepEqual(restored.workspaces[0].layout,layout);
  assert.deepEqual(restored.workspaces[0].tabIds,['tab-main','tab-side']);
});

test('detached conversations belong to one workspace and close removes stale references',()=>{
  let registry=createVirtualWorkspace(createDefaultVirtualWorkspaceRegistry(),'workspace-research','Research');
  registry=setWorkspaceDetachedConversation(registry,'workspace-personal','chat-canonical-a',true);
  assert.deepEqual(registry.workspaces.find(item=>item.id==='workspace-personal')?.detachedConversationIds,['chat-canonical-a']);
  registry=setWorkspaceDetachedConversation(registry,'workspace-research','chat-canonical-a',true);
  assert.deepEqual(registry.workspaces.find(item=>item.id==='workspace-personal')?.detachedConversationIds,[],'moving a detached view transfers its workspace ownership');
  assert.deepEqual(registry.workspaces.find(item=>item.id==='workspace-research')?.detachedConversationIds,['chat-canonical-a']);
  registry=pruneWorkspaceDetachedConversations(registry,new Set());
  assert.deepEqual(registry.workspaces.find(item=>item.id==='workspace-research')?.detachedConversationIds,[],'closed native windows are pruned');
});

test('detached conversation assignment rejects missing workspace and invalid reference',()=>{
  const registry=createDefaultVirtualWorkspaceRegistry();
  assert.throws(()=>setWorkspaceDetachedConversation(registry,'missing','chat-canonical-a',true),/Workspace does not exist/);
  assert.throws(()=>setWorkspaceDetachedConversation(registry,'workspace-personal','contains text',true),/ID is invalid/);
});

test('workspace registry persistence stores references only and rejects malformed or oversized records',()=>{
  const storage=memoryStorage(),registry=createVirtualWorkspaceRegistryWithLayout();
  assert.equal(writeVirtualWorkspaceRegistry(storage,registry),true);
  const text=storage.values.get(virtualWorkspaceStorageKey);
  assert.equal(text.includes('private-message-body'),false);
  assert.deepEqual(readVirtualWorkspaceRegistry(storage),registry);
  assert.equal(readVirtualWorkspaceRegistry({getItem:()=>'{broken'}).workspaces.length,1);
  assert.equal(writeVirtualWorkspaceRegistry({setItem:()=>{throw Error('blocked');}},registry),false);
  assert.throws(()=>parseVirtualWorkspaceRegistry('x'.repeat(500_001)),VirtualWorkspaceError);
  assert.throws(()=>validateVirtualWorkspaceRegistry({...registry,activeWorkspaceId:'missing'}),VirtualWorkspaceError);
});

function createVirtualWorkspaceRegistryWithLayout(){
  const registry=createVirtualWorkspaceRegistryForTest();
  const layout=createWorkspaceLayout('workspace-personal',{id:'chat-ref',kind:'chat',conversationId:'canonical-chat',projectId:'project-x'},'group-personal');
  return validateVirtualWorkspaceRegistry({...registry,workspaces:registry.workspaces.map(item=>({...item,layout}))});
}
function createVirtualWorkspaceRegistryForTest(){return createDefaultVirtualWorkspaceRegistry();}
