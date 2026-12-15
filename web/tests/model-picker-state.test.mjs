import test from 'node:test';
import assert from 'node:assert/strict';
import {AUTO_LOCAL_MODEL_CHOICE,applyModelPickerChoice,modelPickerValue,splitModelRequest} from '../src/model-picker-state.ts';

const base={auto_model:false,preferred_model:'',local_only:false,mode:'general'};

test('Auto is a single model-picker choice and enforces local-only inference',()=>{
 const selected=applyModelPickerChoice(base,AUTO_LOCAL_MODEL_CHOICE);
 assert.equal(modelPickerValue(selected),AUTO_LOCAL_MODEL_CHOICE);
 assert.equal(selected.auto_model,true);
 assert.equal(selected.preferred_model,'');
 assert.equal(selected.local_only,true);
 assert.equal(selected.mode,'general');
});

test('choosing an installed model pins it and disables Auto',()=>{
 const selected=applyModelPickerChoice({...base,auto_model:true,local_only:true},'qwen2.5:0.5b-instruct');
 assert.equal(modelPickerValue(selected),'qwen2.5:0.5b-instruct');
 assert.equal(selected.auto_model,false);
 assert.equal(selected.preferred_model,'qwen2.5:0.5b-instruct');
 assert.equal(selected.local_only,true);
});

test('Default clears the pinned model and preserves an explicit local-only preference',()=>{
 const selected=applyModelPickerChoice({...base,auto_model:true,local_only:true},'');
 assert.equal(modelPickerValue(selected),'');
 assert.equal(selected.auto_model,false);
 assert.equal(selected.preferred_model,'');
 assert.equal(selected.local_only,true);
});

test('split Auto sends one local auto-selection request without a model override',()=>{
 assert.deepEqual(splitModelRequest(AUTO_LOCAL_MODEL_CHOICE,{auto_select_local_model:false,local_only:false},false),{
  auto_select_local_model:true,local_model:'',local_only:true,
 });
});

test('split manual model selection uses only that installed local model',()=>{
 assert.deepEqual(splitModelRequest('qwen2.5:0.5b-instruct',{auto_select_local_model:false,local_only:false},false),{
  auto_select_local_model:false,local_model:'qwen2.5:0.5b-instruct',local_only:true,
 });
});
