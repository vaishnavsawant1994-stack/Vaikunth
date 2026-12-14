import test from 'node:test';
import assert from 'node:assert/strict';
import {closeOtherWorkspaceTabs,reorderWorkspaceTab,toggleWorkspaceTabPin} from '../src/workspace-tabs.ts';

const tabs=[
  {id:'a',pinned:false},
  {id:'b',pinned:false},
  {id:'c',pinned:false},
];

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

test('Close others keeps pinned tabs while closing unpinned tabs',()=>{
  const grouped=[{id:'pin',pinned:true},{id:'active',pinned:false},{id:'other',pinned:false}];
  const result=closeOtherWorkspaceTabs(grouped,'active');
  assert.deepEqual(result.kept.map(tab=>tab.id),['pin','active']);
  assert.deepEqual(result.closed.map(tab=>tab.id),['other']);
});
