import test from 'node:test';
import assert from 'node:assert/strict';
import {canOpenActionDesk,normalizeActionDictation} from '../src/action-desk-state.ts';

test('local-only unscoped chats can open the deterministic Action Desk',()=>{
  assert.equal(canOpenActionDesk({temporary:false}),true);
});

test('Temporary and explicitly scoped chats cannot open the Action Desk',()=>{
  assert.equal(canOpenActionDesk({temporary:true}),false);
  assert.equal(canOpenActionDesk({temporary:false,folder:'folder-a'}),false);
  assert.equal(canOpenActionDesk({temporary:false,project:'project-a'}),false);
  assert.equal(canOpenActionDesk({temporary:false,task:'task-a'}),false);
  assert.equal(canOpenActionDesk({temporary:false,linked_files:['file-a']}),false);
  assert.equal(canOpenActionDesk({temporary:false,linked_memories:['memory-a']}),false);
});

test('empty local dictation is rejected without replacing an existing instruction',()=>{
  const existing='create note: release checklist';
  const dictated=normalizeActionDictation('  \n ');
  assert.equal(dictated,null);
  assert.equal(dictated??existing,existing);
});

test('local dictation is trimmed and bounded to the Action Desk instruction limit',()=>{
  assert.equal(normalizeActionDictation('  create task: QA  '),'create task: QA');
  assert.equal(normalizeActionDictation('x'.repeat(1005)),'x'.repeat(1000));
});
