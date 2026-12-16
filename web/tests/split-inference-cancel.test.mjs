import test from 'node:test';
import assert from 'node:assert/strict';
import {cancelSplitInference,requestSplitInferenceCancellation} from '../src/split-inference-cancel.ts';

test('manual split cancellation returns the server lifecycle state before aborting',async()=>{
  const calls=[];
  const state=await requestSplitInferenceCancellation('request-a',async(url,init)=>{calls.push({url,init});return {ok:true,json:async()=>({status:'completed'})};},'chat-a');
  assert.equal(state,'completed');
  assert.deepEqual(calls,[{url:'/api/chat/requests/request-a/cancel?chat_id=chat-a',init:{method:'POST'}}]);
});

test('split inference cancellation notifies the backend before aborting its fetch',()=>{
  const controller=new AbortController();
  const calls=[];
  const send=(url,init)=>{calls.push({url,init,aborted:controller.signal.aborted});return Promise.resolve({ok:true});};
  assert.equal(cancelSplitInference('request/with space',controller,send,'chat/id'),true);
  assert.deepEqual(calls,[{url:'/api/chat/requests/request%2Fwith%20space/cancel?chat_id=chat%2Fid',init:{method:'POST'},aborted:false}]);
  assert.equal(controller.signal.aborted,true);
});

test('split pane cleanup can abort a queued request with no backend request ID',()=>{
  const controller=new AbortController();
  let calls=0;
  assert.equal(cancelSplitInference('',controller,()=>{calls++;return Promise.resolve({ok:true});}),true);
  assert.equal(controller.signal.aborted,true);
  assert.equal(calls,0);
});

test('split inference cancellation tolerates an unavailable backend bridge',()=>{
  const controller=new AbortController();
  assert.doesNotThrow(()=>cancelSplitInference('request-a',controller,()=>{throw Error('offline');}));
  assert.equal(controller.signal.aborted,true);
});
