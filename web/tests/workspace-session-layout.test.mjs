import test from 'node:test';
import assert from 'node:assert/strict';
import {createWorkspaceRestoreFallback,reconcileWorkspaceChatLayout,splitConversationsAfterPromotion} from '../src/workspace-session-layout.ts';
import {createChatWorkspaceLayout,workspaceGridForLayout} from '../src/workspace-grid.ts';

const layout={version:1,workspaceId:'workspace-old',root:{type:'split',id:'split-root',axis:'horizontal',ratio:.58,first:{type:'group',id:'group-primary',activePanelId:'primary-old',panels:[{id:'primary-old',kind:'chat',conversationId:'conversation-primary'},{id:'files-panel',kind:'files',projectId:'project-old'}]},second:{type:'group',id:'group-secondary',activePanelId:'split-conversation-two',panels:[{id:'split-conversation-two',kind:'chat',conversationId:'conversation-two'},{id:'split-conversation-missing',kind:'chat',conversationId:'conversation-missing'}]}}};

test('promoting a split conversation to the primary tab removes only that pane',()=>{
  assert.deepEqual(splitConversationsAfterPromotion(['conversation-two','conversation-three','conversation-four'],'conversation-three'),['conversation-two','conversation-four']);
  assert.deepEqual(splitConversationsAfterPromotion(['conversation-two'],'conversation-missing'),['conversation-two']);
});

test('workspace restoration rebinds the primary tab and retains only available chat panes',()=>{
  const result=reconcileWorkspaceChatLayout(layout,'tab-current','conversation-primary',new Set(['conversation-primary','conversation-two']));
  assert.deepEqual(result.splitConversationIds,['conversation-two']);
  assert.equal(result.layout.root.type,'split');
  assert.equal(result.layout.root.first.panels[0].id,'primary-tab-current');
  assert.equal(result.layout.root.second.panels.length,1);
  assert.equal(result.layout.root.second.panels[0].conversationId,'conversation-two');
  assert.deepEqual(result.modulePanels,[]);
  assert.equal(JSON.stringify(result.layout).includes('files-panel'),false);
  assert.equal(JSON.stringify(result.layout).includes('conversation-missing'),false);
});

test('workspace restoration safely drops unavailable splits and unsupported module panels',()=>{
  const result=reconcileWorkspaceChatLayout(layout,'tab-current','',new Set());
  assert.deepEqual(result.splitConversationIds,[]);
  assert.equal(result.layout.root.type,'group');
  assert.deepEqual(result.layout.root.panels,[{id:'primary-tab-current',kind:'chat'}]);
});

test('invalid and absent layouts restore to the generated default workspace',()=>{
  assert.deepEqual(reconcileWorkspaceChatLayout(null,'tab-current','',new Set()),{layout:null,splitConversationIds:[],modulePanels:[]});
  assert.deepEqual(reconcileWorkspaceChatLayout({...layout,root:{type:'unknown'}},'tab-current','',new Set()),{layout:null,splitConversationIds:[],modulePanels:[]});
});

test('failed tab restoration can reset to a valid single-Chat layout without stale references',()=>{
  const fallback=createWorkspaceRestoreFallback('workspace-research','tab-fresh');
  assert.equal(fallback.workspaceId,'workspace-research');
  assert.deepEqual(fallback.root.panels,[{id:'primary-tab-fresh',kind:'chat'}]);
  assert.equal(JSON.stringify(fallback).includes('conversation-'),false);
});

test('workspace restoration retains workspace-scoped modules and drops project-scoped modules without fresh scope',()=>{
  const scoped={version:1,workspaceId:'workspace-scoped',root:{type:'group',id:'group-scoped',activePanelId:'primary-old',panels:[
    {id:'primary-old',kind:'chat'},
    {id:'memory-panel',kind:'memory'},
    {id:'activity-panel',kind:'activity'},
    {id:'control-panel',kind:'control-centre'},
    {id:'unscoped-tasks-panel',kind:'tasks'},
    {id:'unscoped-files-panel',kind:'files'},
    {id:'files-panel',kind:'files',projectId:'project-private'},
    {id:'notes-panel',kind:'notes',projectId:'project-private'},
  ]}};
  const result=reconcileWorkspaceChatLayout(scoped,'tab-current','',new Set());
  assert.deepEqual(result.modulePanels.map(panel=>panel.id),['memory-panel','activity-panel','control-panel','unscoped-tasks-panel','unscoped-files-panel']);
  assert.deepEqual(result.layout.root.panels.map(panel=>panel.id),['primary-tab-current','memory-panel','activity-panel','control-panel','unscoped-tasks-panel','unscoped-files-panel']);
});

test('single-chat workspace layouts with authorized unscoped module panels are restorable',()=>{
  const source={version:1,workspaceId:'workspace-beta',root:{type:'split',id:'split-beta',axis:'horizontal',ratio:.5,first:{type:'group',id:'tasks-group',activePanelId:'tasks-panel',panels:[{id:'tasks-panel',kind:'tasks'}]},second:{type:'group',id:'chat-group',activePanelId:'primary-old',panels:[{id:'primary-old',kind:'chat',conversationId:'conversation-one'}]}}};
  const restored=reconcileWorkspaceChatLayout(source,'restored-tab','conversation-one',new Set(['conversation-one']));
  assert.ok(restored.layout);
  assert.deepEqual(restored.splitConversationIds,[]);
  assert.deepEqual(restored.modulePanels.map(panel=>panel.id),['tasks-panel']);
  assert.equal(restored.layout.root.type,'split');
});

test('workspace restart without eligible saved conversations restores unscoped module panels into a fresh chat tab',()=>{
  const source={version:1,workspaceId:'workspace-beta',root:{type:'split',id:'split-beta',axis:'horizontal',ratio:.5,first:{type:'group',id:'tasks-group',activePanelId:'tasks-panel',panels:[{id:'tasks-panel',kind:'tasks'}]},second:{type:'group',id:'chat-group',activePanelId:'primary-old',panels:[{id:'primary-old',kind:'chat',conversationId:'conversation-no-longer-eligible'}]}}};
  const restored=reconcileWorkspaceChatLayout(source,'fresh-tab','',new Set());
  assert.ok(restored.layout);
  assert.deepEqual(restored.splitConversationIds,[]);
  assert.deepEqual(restored.modulePanels.map(panel=>panel.id),['tasks-panel']);
  assert.equal(restored.layout.root.type,'split');
  const panels=(node)=>node.type==='group'?node.panels:[...panels(node.first),...panels(node.second)];
  assert.deepEqual(panels(restored.layout.root).map(panel=>panel.id).sort(),['primary-fresh-tab','tasks-panel']);
  assert.equal(JSON.stringify(restored.layout).includes('conversation-no-longer-eligible'),false);
});

test('workspace restart reconciliation preserves the 3x3 grid for nine eligible chats',()=>{
  const panels=Array.from({length:9},(_,index)=>({id:index?'split-chat-'+index:'primary-previous-tab',kind:'chat',conversationId:'conversation-'+index}));
  const source=createChatWorkspaceLayout(panels,'grid','workspace-personal');
  const available=new Set(panels.map(panel=>panel.conversationId));
  const restored=reconcileWorkspaceChatLayout(source,'restored-tab','conversation-0',available);
  assert.equal(restored.splitConversationIds.length,8);
  assert.equal(restored.layout.root.type,'split');
  const restoredPanels=(node)=>node.type==='group'?node.panels:[...restoredPanels(node.first),...restoredPanels(node.second)];
  assert.ok(restoredPanels(restored.layout.root).some(panel=>panel.id==='primary-restored-tab'));
  const grid=workspaceGridForLayout(restored.layout);
  assert.equal(grid.columns.trim().split(/\s+/).length,3);
  assert.equal(grid.rows.trim().split(/\s+/).length,3);
  assert.equal(Object.keys(grid.placements).length,9);
});
