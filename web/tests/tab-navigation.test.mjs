import test from 'node:test';
import assert from 'node:assert/strict';
import {existingConversationTabIndex,workspaceTabAfterClose,workspaceTabFocusIndex,workspaceTabIndex,workspaceTabTabIndex} from '../src/tab-navigation.ts';

test('only the selected conversation tab participates in sequential keyboard navigation',()=>{
  assert.equal(workspaceTabTabIndex(true),0);
  assert.equal(workspaceTabTabIndex(false),-1);
});

test('conversation tab arrows wrap and Home/End select boundaries',()=>{
  assert.equal(workspaceTabIndex(0,3,'ArrowLeft'),2);
  assert.equal(workspaceTabIndex(2,3,'ArrowRight'),0);
  assert.equal(workspaceTabIndex(1,3,'ArrowRight'),2);
  assert.equal(workspaceTabIndex(2,3,'ArrowLeft'),1);
  assert.equal(workspaceTabIndex(2,3,'Home'),0);
  assert.equal(workspaceTabIndex(0,3,'End'),2);
});

test('conversation tab navigation handles empty and invalid counts',()=>{
  assert.equal(workspaceTabIndex(0,0,'ArrowRight'),-1);
  assert.equal(workspaceTabIndex(0,-1,'Home'),-1);
  assert.equal(workspaceTabIndex(0,2.5,'End'),-1);
});

test('closing a tab selects the previous neighbor, or the first remaining tab',()=>{
  assert.equal(workspaceTabAfterClose(0,2),0);
  assert.equal(workspaceTabAfterClose(1,2),0);
  assert.equal(workspaceTabAfterClose(3,4),2);
  assert.equal(workspaceTabAfterClose(2,0),-1);
  assert.equal(workspaceTabAfterClose(-1,2),-1);
});

test('closing a tab returns keyboard focus to the selected remaining tab',()=>{
  assert.equal(workspaceTabFocusIndex(workspaceTabAfterClose(0,2),2),0);
  assert.equal(workspaceTabFocusIndex(workspaceTabAfterClose(2,3),3),1);
  assert.equal(workspaceTabFocusIndex(2,3),2,'closing an inactive tab preserves focus on the selected tab');
  assert.equal(workspaceTabFocusIndex(0,0),-1);
  assert.equal(workspaceTabFocusIndex(3,3),-1);
});

test('reopening a recently closed conversation resolves to its already-open tab',()=>{
  const tabs=[{chat:{id:'chat-a'}},{chat:null},{chat:{id:'chat-b'}}];
  assert.equal(existingConversationTabIndex(tabs,'chat-a'),0);
  assert.equal(existingConversationTabIndex(tabs,'chat-b'),2);
  assert.equal(existingConversationTabIndex(tabs,'chat-c'),-1);
  assert.equal(existingConversationTabIndex(tabs,''),-1);
});
