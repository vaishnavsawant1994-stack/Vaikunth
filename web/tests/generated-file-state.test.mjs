import test from 'node:test';
import assert from 'node:assert/strict';
import {canSaveGeneratedResponse,generatedAttachmentScope,generatedResponseFilename} from '../src/generated-file-state.ts';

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

test('generated attachments use the encrypted store for protected folders inherited from a parent',()=>{
  assert.equal(generatedAttachmentScope({key_protection_configured:false,protected:true,protected_by_ancestor:true,unlocked:true}),'private');
  assert.equal(generatedAttachmentScope({key_protection_configured:true,protected:true,protected_by_ancestor:false,unlocked:true}),'private');
  assert.equal(generatedAttachmentScope({key_protection_configured:false,protected:false,protected_by_ancestor:false,unlocked:false}),'managed');
});

test('generated attachments fail closed for locked or malformed folder protection state',()=>{
  assert.throws(()=>generatedAttachmentScope({key_protection_configured:false,protected:true,protected_by_ancestor:true,unlocked:false}),/Unlock this protected folder/);
  assert.throws(()=>generatedAttachmentScope({key_protection_configured:false,unlocked:true}),/Could not verify this folder/);
  assert.throws(()=>generatedAttachmentScope(null),/Could not verify this folder/);
});
