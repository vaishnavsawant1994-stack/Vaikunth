import test from 'node:test';
import assert from 'node:assert/strict';
import {isCurrentAgentRequest,requiresProtectedTaskExportConfirmation} from '../src/chat-agent-state.ts';

test('agent responses apply only to their originating chat and generation',()=>{
  const token={chatId:'chat-alpha',generation:3};
  assert.equal(isCurrentAgentRequest(token,'chat-alpha',3),true);
  assert.equal(isCurrentAgentRequest(token,'chat-beta',3),false);
  assert.equal(isCurrentAgentRequest(token,'chat-alpha',4),false);
  assert.equal(isCurrentAgentRequest(token,undefined,3),false);
});

test('extra Agent export confirmation follows actual folder key protection',()=>{
  assert.equal(requiresProtectedTaskExportConfirmation({key_protection_configured:false}),false);
  assert.equal(requiresProtectedTaskExportConfirmation({key_protection_configured:true}),true);
  assert.equal(requiresProtectedTaskExportConfirmation({key_protection_configured:false,protected:true,protected_by_ancestor:true}),true);
});
