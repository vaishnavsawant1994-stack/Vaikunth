import test from 'node:test';
import assert from 'node:assert/strict';
import {splitPaneTabTransferDisposition} from '../src/split-pane-tab-transfer.ts';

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
