import test from 'node:test';
import assert from 'node:assert/strict';
import {selectWorkspaceChatIds,workspaceQuickLayouts} from '../src/workspace-quick-layouts.ts';

test('quick layout menu covers required one-to-nine pane arrangements',()=>{
 assert.deepEqual(workspaceQuickLayouts.map(layout=>layout.id),[
  'one-pane','two-columns','two-rows','three-columns','three-primary-stack','four-grid',
  '5-pane','6-pane','7-pane','8-pane','9-pane',
 ]);
 assert.deepEqual(workspaceQuickLayouts.filter(layout=>layout.paneCount===3).map(layout=>layout.arrangement),['columns','primary-stack']);
 assert.equal(workspaceQuickLayouts.find(layout=>layout.id==='four-grid')?.arrangement,'grid');
 assert.ok(workspaceQuickLayouts.filter(layout=>layout.paneCount>=4).every(layout=>layout.arrangement==='grid'));
 assert.equal(workspaceQuickLayouts.find(layout=>layout.id==='9-pane')?.paneCount,9);
});

test('pane count changes retain existing pane order before filling from open conversations',()=>{
 assert.deepEqual(selectWorkspaceChatIds(['a','b','c','d'],['c','a'],4),['c','a','b']);
 assert.deepEqual(selectWorkspaceChatIds(['a','b'],['removed','a','a'],4),['a','b']);
 assert.deepEqual(selectWorkspaceChatIds(Array.from({length:12},(_,i)=>String(i)),[],9),['0','1','2','3','4','5','6','7']);
 assert.deepEqual(selectWorkspaceChatIds(['a'],['a'],1),[]);
});
