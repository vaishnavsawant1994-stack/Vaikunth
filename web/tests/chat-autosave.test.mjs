import test from 'node:test';
import assert from 'node:assert/strict';
import {shouldCreateInactiveOriginChat,shouldPersistFirstMessageBeforeInference,unsavedChatAutosavePayload} from '../src/chat-autosave.ts';

test('inactive autosave creates only an unsaved origin conversation',()=>{
  assert.equal(shouldCreateInactiveOriginChat(false,false),true);
  assert.equal(shouldCreateInactiveOriginChat(true,false),false);
  assert.equal(shouldCreateInactiveOriginChat(false,true),false);
});

test('eligible first messages are persisted before inference for crash recovery',()=>{
  assert.equal(shouldPersistFirstMessageBeforeInference(true,false,false),true);
  assert.equal(shouldPersistFirstMessageBeforeInference(false,false,false),false);
  assert.equal(shouldPersistFirstMessageBeforeInference(true,true,false),false);
  assert.equal(shouldPersistFirstMessageBeforeInference(true,false,true),false);
});

test('unsaved origin creation reuses the inference request ID for safe retries',()=>{
  const requestId='request-123';
  const messages=[{id:'message-user'},{id:'message-assistant'}];
  const meta={auto_save:'always'};
  const first=unsavedChatAutosavePayload('Question',messages,meta,requestId);
  const retry=unsavedChatAutosavePayload('Question',messages,meta,requestId);
  assert.deepEqual(first,retry);
  assert.equal(first.idempotency_key,requestId);
  assert.equal(first.messages,messages);
  assert.equal(first.meta,meta);
});
