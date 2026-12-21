import test from 'node:test';
import assert from 'node:assert/strict';
import {adjacentWorkspaceTabId,assignWorkspaceTabGroup,closeOtherWorkspaceTabs,closeUnpinnedWorkspaceTabs,closeWorkspaceTabGroup,duplicateWorkspaceTabView,moveWorkspaceTabGroup,orderWorkspaceTabs,readWorkspaceTabGroups,reconcileWorkspaceTabGroup,reorderWorkspaceTab,restorableWorkspaceTabGroups,toggleWorkspaceTabPin,workspaceTabGroupsForRestore,workspaceTabsHavePendingRequests} from '../src/workspace-tabs.ts';

const tabs=[
  {id:'a',pinned:false},
  {id:'b',pinned:false},
  {id:'c',pinned:false},
];

test('restart persistence retains eligible tab groups from inactive workspaces',()=>{
  const workspaces=[
    {id:'workspace-alpha',tabGroups:[{id:'alpha-group',name:'Alpha',color:'cyan',collapsed:false,tabIds:['alpha-tab']}]},
    {id:'workspace-beta',tabGroups:[{id:'beta-group',name:'stale beta name',color:'blue',collapsed:false,tabIds:['beta-tab']}]},
  ];
  const tabs=[{id:'alpha-tab',workspaceId:'workspace-alpha',groupId:'alpha-group'},{id:'beta-tab',workspaceId:'workspace-beta',groupId:'beta-group'}];
  const activeGroups=readWorkspaceTabGroups([{id:'beta-group',name:'Beta',color:'violet',collapsed:true}]);
  const persisted=restorableWorkspaceTabGroups(workspaces,'workspace-beta',activeGroups,tabs,new Set());
  assert.deepEqual(persisted.map(group=>[group.id,group.name,group.collapsed]),[['alpha-group','Alpha',false],['beta-group','Beta',true]]);
  const protectedOnly=restorableWorkspaceTabGroups(workspaces,'workspace-beta',activeGroups,tabs,new Set(['alpha-group']));
  assert.deepEqual(protectedOnly.map(group=>group.id),['beta-group']);
});

test('restart restores a tab group from the eligible session snapshot when its workspace registry is empty',()=>{
  const workspaces=[
    {id:'workspace-alpha',tabGroups:[{id:'alpha-group',name:'Alpha',color:'cyan',collapsed:false,tabIds:['alpha-tab']}]},
    {id:'workspace-beta',tabGroups:[]},
  ];
  const savedGroups=[
    {id:'alpha-group',name:'Alpha session',color:'blue',collapsed:false},
    {id:'beta-group',name:'Beta',color:'violet',collapsed:true},
  ];
  const savedTabs=[
    {id:'alpha-tab',workspaceId:'workspace-alpha',groupId:'alpha-group'},
    {id:'beta-tab',workspaceId:'workspace-beta',groupId:'beta-group'},
  ];
  assert.deepEqual(workspaceTabGroupsForRestore(workspaces,'workspace-beta',savedGroups,savedTabs),[
    {id:'beta-group',name:'Beta',color:'violet',collapsed:true},
  ]);
  assert.deepEqual(workspaceTabGroupsForRestore(workspaces,'workspace-alpha',savedGroups,savedTabs),[
    {id:'alpha-group',name:'Alpha',color:'cyan',collapsed:false},
  ]);
});

test('pinning moves a saved tab into the pinned group and unpinning returns it to the regular group',()=>{
  const pinned=toggleWorkspaceTabPin(tabs,'b');
  assert.deepEqual(pinned.map(tab=>[tab.id,tab.pinned]),[['b',true],['a',false],['c',false]]);
  const unpinned=toggleWorkspaceTabPin(pinned,'b');
  assert.deepEqual(unpinned.map(tab=>[tab.id,tab.pinned]),[['b',false],['a',false],['c',false]]);
});

test('Temporary Chat cannot be pinned',()=>{
  const temporary=[{id:'temp',pinned:false,temporary:true}];
  assert.deepEqual(toggleWorkspaceTabPin(temporary,'temp'),temporary);
});

test('reordering is allowed within a group and rejected across pinned boundary',()=>{
  const grouped=[{id:'p1',pinned:true},{id:'p2',pinned:true},{id:'a',pinned:false},{id:'b',pinned:false}];
  assert.deepEqual(reorderWorkspaceTab(grouped,'p2','p1').map(tab=>tab.id),['p2','p1','a','b']);
  assert.deepEqual(reorderWorkspaceTab(grouped,'a','p1').map(tab=>tab.id),grouped.map(tab=>tab.id));
});

test('keyboard reorder targets stay within the same pin and group section',()=>{
  const grouped=[
    {id:'pin-a',pinned:true,groupId:''},{id:'pin-b',pinned:true,groupId:''},
    {id:'research-a',pinned:false,groupId:'research'},{id:'research-b',pinned:false,groupId:'research'},
    {id:'ungrouped',pinned:false,groupId:''},
  ];
  assert.equal(adjacentWorkspaceTabId(grouped,'pin-a',-1),null);
  assert.equal(adjacentWorkspaceTabId(grouped,'pin-a',1),'pin-b');
  assert.equal(adjacentWorkspaceTabId(grouped,'research-a',1),'research-b');
  assert.equal(adjacentWorkspaceTabId(grouped,'research-a',-1),null);
  assert.equal(adjacentWorkspaceTabId(grouped,'ungrouped',-1),null);
  assert.equal(adjacentWorkspaceTabId(grouped,'missing',1),null);
});

test('Close others keeps pinned tabs while closing unpinned tabs',()=>{
  const grouped=[{id:'pin',pinned:true},{id:'active',pinned:false},{id:'other',pinned:false}];
  const result=closeOtherWorkspaceTabs(grouped,'active');
  assert.deepEqual(result.kept.map(tab=>tab.id),['pin','active']);
  assert.deepEqual(result.closed.map(tab=>tab.id),['other']);
});

test('Close unpinned preserves every pinned tab and returns unpinned tabs for guarded closure',()=>{
  const result=closeUnpinnedWorkspaceTabs([
    {id:'pin-a',pinned:true},{id:'regular',pinned:false},{id:'pin-b',pinned:true},{id:'temporary',pinned:false,temporary:true},
  ]);
  assert.deepEqual(result.kept.map(tab=>tab.id),['pin-a','pin-b']);
  assert.deepEqual(result.closed.map(tab=>tab.id),['regular','temporary']);
});

test('duplicate view gets a new tab and recovery identity without changing the canonical conversation',()=>{
  const source={id:'tab-a',recoveryId:'recovery-a',chat:{id:'conversation-1'},pinned:true,groupId:'group-a',draft:'draft text'};
  const duplicate=duplicateWorkspaceTabView(source,'tab-b');
  assert.deepEqual(duplicate,{id:'tab-b',recoveryId:'tab-b',chat:source.chat,pinned:false,groupId:'',draft:''});
  assert.equal(duplicate.chat.id,source.chat.id);
  assert.equal(source.id,'tab-a');
  assert.equal(source.draft,'draft text');
  assert.equal(duplicateWorkspaceTabView({...source,temporary:true},'tab-c'),null);
  assert.equal(duplicateWorkspaceTabView(source,'tab-a'),null);
});

test('group metadata parsing bounds values and rejects duplicate or malformed groups',()=>{
  assert.deepEqual(readWorkspaceTabGroups([
    {id:'g1',name:'  Research  ',color:'violet',collapsed:true},
    {id:'g1',name:'duplicate',color:'blue'},
    {id:'bad id',name:'malformed'},
    {id:'g2',name:'  ',color:'cyan'},
    {id:'g3',name:'x'.repeat(60),color:'invalid'},
  ]),[
    {id:'g1',name:'Research',color:'violet',collapsed:true},
    {id:'g3',name:'x'.repeat(48),color:'cyan',collapsed:false},
  ]);
});

test('tabs can be assigned, ordered by group and ungrouped without changing identity',()=>{
  const groups=[{id:'g2',name:'Build',color:'blue',collapsed:false},{id:'g1',name:'Research',color:'violet',collapsed:false}];
  const assigned=assignWorkspaceTabGroup(tabs,'a','g1');
  const mixed=assignWorkspaceTabGroup(assignWorkspaceTabGroup(assigned,'c','g2'),'b','g1');
  assert.deepEqual(orderWorkspaceTabs(mixed,groups).map(tab=>[tab.id,tab.groupId]),[['c','g2'],['a','g1'],['b','g1']]);
  assert.deepEqual(assignWorkspaceTabGroup(mixed,'a','').map(tab=>tab.id),['a','b','c']);
});

test('groups reorder and close as a unit while keeping the closed tab records available',()=>{
  const groups=[{id:'g1',name:'One',color:'cyan',collapsed:false},{id:'g2',name:'Two',color:'blue',collapsed:true}];
  assert.deepEqual(moveWorkspaceTabGroup(groups,'g2',-1).map(group=>group.id),['g2','g1']);
  const grouped=[{id:'a',groupId:'g1'},{id:'b',groupId:'g1'},{id:'c',groupId:'g2'}];
  const result=closeWorkspaceTabGroup(grouped,'g1');
  assert.deepEqual(result.kept.map(tab=>tab.id),['c']);
  assert.deepEqual(result.closed.map(tab=>tab.id),['a','b']);
});

test('reopening a tab clears a deleted group reference but preserves a live group assignment',()=>{
  const groups=[{id:'live',name:'Live',color:'cyan',collapsed:false}];
  const closed={id:'closed',groupId:'deleted',pinned:false};
  const live={id:'live-tab',groupId:'live',pinned:false};
  assert.equal(reconcileWorkspaceTabGroup(closed,groups).groupId,'');
  assert.equal(reconcileWorkspaceTabGroup(live,groups),live);
});

test('close guards detect running and queued requests only on tabs being closed',()=>{
  const tabs=[{id:'active'},{id:'running'},{id:'queued'}];
  assert.equal(workspaceTabsHavePendingRequests(tabs,'running',['queued']),true);
  assert.equal(workspaceTabsHavePendingRequests([tabs[0]],'running',['queued']),false);
  assert.equal(workspaceTabsHavePendingRequests([tabs[0]],'',[]),false);
});
