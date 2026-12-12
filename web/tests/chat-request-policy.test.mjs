import test from 'node:test';
import assert from 'node:assert/strict';
import {requiresLocalInference} from '../src/chat-request-policy.ts';

test('temporary and protected chats always require local inference',()=>{
  assert.equal(requiresLocalInference({local_only:false,auto_model:false},true,false),true);
  assert.equal(requiresLocalInference({local_only:false,auto_model:false},false,true),true);
});

test('per-chat local-only and automatic routing both forbid cloud inference',()=>{
  assert.equal(requiresLocalInference({local_only:true,auto_model:false},false,false),true);
  assert.equal(requiresLocalInference({local_only:false,auto_model:true},false,false),true);
  assert.equal(requiresLocalInference({local_only:false,auto_model:false},false,false),false);
});
