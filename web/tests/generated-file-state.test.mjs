import test from 'node:test';
import assert from 'node:assert/strict';
import {canSaveGeneratedResponse,generatedResponseFilename} from '../src/generated-file-state.ts';

test('generated responses are saveable only from a saved non-temporary assistant chat',()=>{
  assert.equal(canSaveGeneratedResponse({savedConversation:true,temporary:false,role:'assistant',content:'answer'}),true);
  assert.equal(canSaveGeneratedResponse({savedConversation:false,temporary:false,role:'assistant',content:'answer'}),false);
  assert.equal(canSaveGeneratedResponse({savedConversation:true,temporary:true,role:'assistant',content:'answer'}),false);
  assert.equal(canSaveGeneratedResponse({savedConversation:true,temporary:false,role:'user',content:'prompt'}),false);
  assert.equal(canSaveGeneratedResponse({savedConversation:true,temporary:false,role:'assistant',content:'  '}),false);
});

test('generated response filenames are stable and cannot inject path components',()=>{
  assert.equal(generatedResponseFilename('../../unsafe/message-id'), 'vaikunth-response-______unsafe_message-id.md');
  assert.equal(generatedResponseFilename('a'.repeat(80)), 'vaikunth-response-'+'a'.repeat(32)+'.md');
});
