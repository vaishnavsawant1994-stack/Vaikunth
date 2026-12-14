import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createWorkspaceLayout,
  dockWorkspacePanel,
  moveWorkspacePanel,
  parseWorkspaceLayout,
  removeWorkspacePanel,
  serializeWorkspaceLayout,
  setSplitRatio,
  splitPanelGroup,
  validateWorkspaceLayout,
  WorkspaceLayoutError,
} from '../src/workspace-layout.ts';
import {clearWorkspaceLayout,readWorkspaceLayout,workspaceLayoutStorageKey,writeWorkspaceLayout} from '../src/workspace-layout-storage.ts';

const chat=(id,conversationId)=>({id,kind:'chat',conversationId});

test('workspace layout creates validated canonical panel references',()=>{
  const layout=createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a');
  assert.equal(layout.root.type,'group');
  assert.equal(layout.root.panels[0].conversationId,'conversation-a');
});

test('workspace groups split, move and collapse while keeping panel identities',()=>{
  const initial=createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a');
  const split=splitPanelGroup(initial,'group-a','split-a','group-b','vertical','after',chat('chat-b','conversation-b'));
  assert.equal(split.root.type,'split');
  assert.equal(split.root.second.type,'group');
  const moved=moveWorkspacePanel(split,'chat-b','group-a');
  assert.equal(moved.root.type,'group');
  assert.deepEqual(moved.root.panels.map(panel=>panel.id),['chat-a','chat-b']);
  const collapsed=removeWorkspacePanel(moved,'chat-a');
  assert.equal(collapsed.root.type,'group');
  assert.deepEqual(collapsed.root.panels.map(panel=>panel.conversationId),['conversation-b']);
});

test('docking a panel into a tab group preserves its identity and does not mutate the source layout',()=>{
  const base=splitPanelGroup(createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a'),'group-a','split-a','group-b','vertical','after',chat('chat-b','conversation-b'));
  const before=structuredClone(base);
  const docked=dockWorkspacePanel(base,'chat-b',{kind:'tab',groupId:'group-a'});
  assert.deepEqual(base,before);
  assert.equal(docked.root.type,'group');
  assert.deepEqual(docked.root.panels,[chat('chat-a','conversation-a'),chat('chat-b','conversation-b')]);
});

test('docking a panel beside a selected group supports left right top and bottom while preserving panel identity',()=>{
  const base=splitPanelGroup(createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a'),'group-a','split-a','group-b','horizontal','after',chat('chat-b','conversation-b'));
  const before=structuredClone(base);
  for(const [axis,placement,expectedAxis,expectedFirst] of [
    ['horizontal','before','horizontal','chat-b'],
    ['horizontal','after','horizontal','chat-a'],
    ['vertical','before','vertical','chat-b'],
    ['vertical','after','vertical','chat-a'],
  ]){
    const moved=dockWorkspacePanel(base,'chat-b',{kind:'split',groupId:'group-a',splitId:`dock-${axis}-${placement}`,newGroupId:`dock-group-${axis}-${placement}`,axis,placement});
    const locate=(node,id)=>node.type==='group'?node.panels.find(panel=>panel.id===id):locate(node.first,id)||locate(node.second,id);
    const moving=locate(moved.root,'chat-b'),target=locate(moved.root,'chat-a');
    assert.deepEqual(moving,chat('chat-b','conversation-b'));
    assert.deepEqual(target,chat('chat-a','conversation-a'));
    const findPair=(node)=>node.type==='group'?null:(node.first.type==='group'&&node.second.type==='group'&&[node.first.panels[0].id,node.second.panels[0].id].includes('chat-b')?[node.axis,node.first.panels[0].id]:findPair(node.first)||findPair(node.second));
    const pair=findPair(moved.root);
    assert.deepEqual(pair,[expectedAxis,expectedFirst]);
  }
  assert.deepEqual(base,before);
});

test('failed docking leaves original workspace recoverable',()=>{
  const base=splitPanelGroup(createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a'),'group-a','split-a','group-b','horizontal','after',chat('chat-b','conversation-b'));
  const before=structuredClone(base);
  assert.throws(()=>dockWorkspacePanel(base,'chat-b',{kind:'tab',groupId:'missing-group'}),WorkspaceLayoutError);
  assert.throws(()=>dockWorkspacePanel(base,'chat-b',{kind:'split',groupId:'group-a',splitId:'split-a',newGroupId:'group-a',axis:'vertical',placement:'before'}),WorkspaceLayoutError);
  assert.deepEqual(base,before);
  assert.equal(validateWorkspaceLayout(base).root.type,'split');
});

test('layout limits split ratios and rejects duplicate canonical conversations',()=>{
  const base=createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a');
  const split=splitPanelGroup(base,'group-a','split-a','group-b','horizontal','after',chat('chat-b','conversation-b'));
  const adjusted=setSplitRatio(split,'split-a',0.99);
  assert.equal(adjusted.root.ratio,0.85);
  assert.throws(()=>splitPanelGroup(base,'group-a','split-a','group-b','horizontal','after',chat('chat-b','conversation-a')),WorkspaceLayoutError);
});

test('serialized layout excludes temporary panels and validates restored data',()=>{
  const base=createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a');
  const split=splitPanelGroup(base,'group-a','split-a','group-b','horizontal','after',chat('chat-temp','conversation-temp'));
  const serialized=serializeWorkspaceLayout(split,new Set(['chat-temp']));
  const restored=parseWorkspaceLayout(serialized);
  assert.equal(restored.root.type,'group');
  assert.deepEqual(restored.root.panels.map(panel=>panel.id),['chat-a']);
});

test('untrusted layouts reject extra content, duplicate IDs and excess panes',()=>{
  const base=createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a');
  assert.throws(()=>validateWorkspaceLayout({...base,conversationText:'private text'}),WorkspaceLayoutError);
  const duplicate={...base,root:{...base.root,panels:[...base.root.panels,chat('chat-a','conversation-b')]}};
  assert.throws(()=>validateWorkspaceLayout(duplicate),WorkspaceLayoutError);
  let many=base;
  for(let i=0;i<8;i++){
    const leaf={id:`chat-${i+1}`,kind:'chat'};
    many=splitPanelGroup(many,'group-a',`split-${i}`,`group-${i}`, 'horizontal','after',leaf);
  }
  assert.equal(validateWorkspaceLayout(many).root.type,'split');
  assert.throws(()=>splitPanelGroup(many,'group-a','split-overflow','group-overflow','horizontal','after',{id:'chat-overflow',kind:'chat'}),WorkspaceLayoutError);
});

test('workspace restoration is opt-in, reference-only, and excludes Temporary Chat',()=>{
  const values=new Map();
  const storage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
  const layout=splitPanelGroup(createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a'),'group-a','split-a','group-b','vertical','after',{...chat('chat-temp','conversation-temp'),temporary:true});
  assert.equal(writeWorkspaceLayout(storage,layout,false),false);
  assert.equal(readWorkspaceLayout(storage,true),null);
  assert.equal(writeWorkspaceLayout(storage,layout,true,new Set(['chat-temp'])),true);
  const persisted=values.get(workspaceLayoutStorageKey);
  assert.equal(persisted.includes('chat-temp'),false);
  assert.equal(persisted.includes('conversation-temp'),false);
  assert.equal(readWorkspaceLayout(storage,true).root.type,'group');
  assert.equal(readWorkspaceLayout(storage,false),null);
  clearWorkspaceLayout(storage);
  assert.equal(values.has(workspaceLayoutStorageKey),false);
  const illegalPersisted=JSON.stringify(layout);
  assert.throws(()=>parseWorkspaceLayout(illegalPersisted),WorkspaceLayoutError);
});

test('restricted workspace storage remains non-fatal',()=>{
  const denied={getItem(){throw new Error('denied');},setItem(){throw new Error('denied');},removeItem(){throw new Error('denied');}};
  const layout=createWorkspaceLayout('workspace-main',chat('chat-a','conversation-a'),'group-a');
  assert.equal(readWorkspaceLayout(denied,true),null);
  assert.equal(writeWorkspaceLayout(denied,layout,true),false);
  assert.doesNotThrow(()=>clearWorkspaceLayout(denied));
});
