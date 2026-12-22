import test from 'node:test';
import assert from 'node:assert/strict';
import {airContextConflict,chatInferencePolicy,requiresLocalInference} from '../src/chat-request-policy.ts';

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
    provider_preference:'local',
  });
  assert.deepEqual(chatInferencePolicy({local_only:false,auto_model:false},true,false),{
    local_only:true,
    auto_select_local_model:false,
    provider_preference:'local',
  });
});

test('explicit local-only, protected, and Temporary chats select Ollama rather than a configured cloud default',()=>{
  assert.equal(chatInferencePolicy({local_only:true,auto_model:false,provider_preference:'default'},false,false).provider_preference,'local');
  assert.equal(chatInferencePolicy({local_only:false,auto_model:false,provider_preference:'default'},false,true).provider_preference,'local');
  assert.equal(chatInferencePolicy({local_only:false,auto_model:false,provider_preference:'default'},true,false).provider_preference,'local');
});

test('per-chat Local choice is carried without changing the configured default',()=>{
  assert.deepEqual(chatInferencePolicy({local_only:false,auto_model:false,provider_preference:'local'},false,false),{
    local_only:false,
    auto_select_local_model:false,
    provider_preference:'local',
  });
});

test('per-chat Air choice is explicit and remains subject to local-only policy',()=>{
  assert.equal(chatInferencePolicy({local_only:false,auto_model:false,provider_preference:'air'},false,false).provider_preference,'air');
  assert.deepEqual(chatInferencePolicy({local_only:true,auto_model:false,provider_preference:'air'},false,false),{
    local_only:true,
    auto_select_local_model:false,
    provider_preference:'local',
  });
});

test('Air AI refuses local context rather than silently switching providers',()=>{
  assert.equal(airContextConflict({local_only:false,auto_model:false,provider_preference:'air'},false,false,true,false),true);
  assert.equal(airContextConflict({local_only:false,auto_model:false,provider_preference:'air'},false,false,false,true),true);
  assert.equal(airContextConflict({local_only:false,auto_model:false,provider_preference:'air'},false,false,false,false),false);
  assert.equal(airContextConflict({local_only:false,auto_model:true,provider_preference:'air'},false,false,false,false),true);
  assert.equal(airContextConflict({local_only:true,auto_model:false,provider_preference:'air'},false,false,false,false),true);
  assert.equal(airContextConflict({local_only:false,auto_model:false,provider_preference:'air'},true,false,false,false),true);
});

test('selected collaboration sources require local inference and reject Air AI',()=>{
  const selectedChatIds=['synthetic-source-chat'];
  assert.deepEqual(chatInferencePolicy({local_only:false,auto_model:false,provider_preference:'default'},false,selectedChatIds.length>0),{
    local_only:true,
    auto_select_local_model:false,
    provider_preference:'local',
  });
  assert.equal(airContextConflict({local_only:false,auto_model:false,provider_preference:'air'},false,false,false,selectedChatIds.length>0),true);
});
