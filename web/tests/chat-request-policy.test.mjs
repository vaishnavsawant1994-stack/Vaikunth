import test from 'node:test';
import assert from 'node:assert/strict';
import {chatInferencePolicy,requiresLocalInference} from '../src/chat-request-policy.ts';

test('temporary and protected chats always require local inference',()=>{
  assert.equal(requiresLocalInference({local_only:false,auto_model:false},true,false),true);
  assert.equal(requiresLocalInference({local_only:false,auto_model:false},false,true),true);
});

test('per-chat local-only and automatic routing both forbid cloud inference',()=>{
  assert.equal(requiresLocalInference({local_only:true,auto_model:false},false,false),true);
  assert.equal(requiresLocalInference({local_only:false,auto_model:true},false,false),true);
  assert.equal(requiresLocalInference({local_only:false,auto_model:false},false,false),false);
});

test('automatic local routing is sent by split composers without weakening local-only policy',()=>{
  assert.deepEqual(chatInferencePolicy({local_only:true,auto_model:true},false,true),{
    local_only:true,
    auto_select_local_model:true,
    provider_preference:'default',
  });
  assert.deepEqual(chatInferencePolicy({local_only:false,auto_model:false},true,false),{
    local_only:true,
    auto_select_local_model:false,
    provider_preference:'default',
  });
});

test('per-chat Local choice is carried without changing the configured default',()=>{
  assert.deepEqual(chatInferencePolicy({local_only:false,auto_model:false,provider_preference:'local'},false,false),{
    local_only:false,
    auto_select_local_model:false,
    provider_preference:'local',
  });
});
