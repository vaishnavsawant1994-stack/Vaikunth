import test from 'node:test';
import assert from 'node:assert/strict';
import {canRecoverChatDraft,canRestoreChatTab,restorableChatMeta} from '../src/chat-persistence.ts';

test('Temporary Chat never qualifies for browser draft recovery even when enabled',()=>{
  assert.equal(canRecoverChatDraft(true,true),false);
  assert.equal(canRecoverChatDraft(false,false),false);
  assert.equal(canRecoverChatDraft(true,false),true);
});

test('restorable tabs require the opt-in and exclude Temporary Chat',()=>{
  assert.equal(canRestoreChatTab(false,false,true,true,''),false);
  assert.equal(canRestoreChatTab(true,true,true,true,'synthetic draft'),false);
  assert.equal(canRestoreChatTab(true,false,true,false,''),true);
});

test('unsaved tabs restore only when draft recovery is enabled and content is nonblank',()=>{
  assert.equal(canRestoreChatTab(true,false,false,false,'synthetic draft'),false);
  assert.equal(canRestoreChatTab(true,false,false,true,'   '),false);
  assert.equal(canRestoreChatTab(true,false,false,true,' synthetic draft '),true);
});

test('private folder tab restoration stores only the folder routing link',()=>{
  const meta={folder:'private-folder-id',notes:'secret note',summary:'secret summary',preferred_model:'private-model',linked_files:['private-record']};
  assert.deepEqual(restorableChatMeta(meta,true),{folder:'private-folder-id'});
  assert.deepEqual(restorableChatMeta(meta,false),meta);
});
