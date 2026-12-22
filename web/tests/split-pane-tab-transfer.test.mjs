import test from 'node:test';
import assert from 'node:assert/strict';
import {floatingPaneCanDetach,floatingPaneCanMoveToTab,floatingPaneTabMoveAction,mergeSplitPaneTransferMessages,splitPaneTabTransferDisposition} from '../src/split-pane-tab-transfer.ts';

test('a floating pane cannot move to a tab while inference, saving, or paging is active',()=>{
  for(const blocked of [
    {requestActive:true,saving:false,paging:false},
    {requestActive:false,saving:true,paging:false},
    {requestActive:false,saving:false,paging:true},
  ])assert.equal(floatingPaneCanMoveToTab(blocked),false);
  assert.equal(floatingPaneCanMoveToTab({requestActive:false,saving:false,paging:false}),true);
});

test('an in-flight floating request can queue or cancel a move, then transfer after settling',()=>{
  assert.equal(floatingPaneTabMoveAction({requestActive:true,saving:false,paging:false,queued:false}),'queue');
  assert.equal(floatingPaneTabMoveAction({requestActive:true,saving:false,paging:false,queued:true}),'cancel-queued');
  assert.equal(floatingPaneTabMoveAction({requestActive:false,saving:true,paging:false,queued:false}),'blocked');
  assert.equal(floatingPaneTabMoveAction({requestActive:false,saving:false,paging:false,queued:true}),'move');
  assert.equal(floatingPaneTabMoveAction({requestActive:false,saving:false,paging:false,queued:true,failed:true}),'cancel-queued');
});

test('pane transfer merges unsaved rows by stable message ID without duplicate rendered keys',()=>{
  const loaded=[{id:'m1',content:'saved'},{id:'m2',content:'old'}];
  const unsaved=[{id:'m2',content:'edited'},{id:'m3',content:'new'}];
  assert.deepEqual(mergeSplitPaneTransferMessages(loaded,unsaved),[
    {id:'m1',content:'saved'},{id:'m2',content:'edited'},{id:'m3',content:'new'},
  ]);
});

test('native detach additionally waits for unsaved message rows',()=>{
  const idle={requestActive:false,saving:false,paging:false,hasUnsentMessages:false};
  assert.equal(floatingPaneCanDetach(idle),true);
  assert.equal(floatingPaneCanDetach({...idle,hasUnsentMessages:true}),false);
  assert.equal(floatingPaneCanDetach({...idle,requestActive:true}),false);
});

test('moving a floating conversation without an open tab creates one canonical tab view',()=>{
  assert.equal(splitPaneTabTransferDisposition(null,{hasUnsaved:true,draft:'new draft',messages:[]}), 'create-tab');
});

test('a clean open tab takes the floating pane draft and preferences',()=>{
  assert.equal(splitPaneTabTransferDisposition({hasUnsaved:false,draft:'',messages:[{id:'m1'}]},{hasUnsaved:true,draft:'keep me',messages:[{id:'m1'}]}), 'use-floating-pane');
});

test('an existing dirty tab is kept when the floating pane is clean',()=>{
  assert.equal(splitPaneTabTransferDisposition({hasUnsaved:true,draft:'existing',messages:[{id:'m1'}]},{hasUnsaved:false,draft:'',messages:[{id:'m1'}]}), 'keep-existing-tab');
});

test('two divergent unsaved views cannot overwrite each other',()=>{
  assert.equal(splitPaneTabTransferDisposition({hasUnsaved:true,draft:'existing',messages:[{id:'m1'}]},{hasUnsaved:true,draft:'floating',messages:[{id:'m1'},{id:'m2'}]}), 'conflict');
});

test('identical unsaved views may converge on the existing canonical tab',()=>{
  const state={hasUnsaved:true,draft:'same',messages:[{id:'m1'},{id:'m2'}]};
  assert.equal(splitPaneTabTransferDisposition(state,state), 'keep-existing-tab');
});
