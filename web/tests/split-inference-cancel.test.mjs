import test from 'node:test';
import assert from 'node:assert/strict';
import {cancelSplitInference} from '../src/split-inference-cancel.ts';

test('split inference cancellation notifies the backend before aborting its fetch',()=>{
  const controller=new AbortController();
  const calls=[];
  const send=(url,init)=>{calls.push({url,init,aborted:controller.signal.aborted});return Promise.resolve({ok:true});};
  assert.equal(cancelSplitInference('request/with space',controller,send),true);
  assert.deepEqual(calls,[{url:'/api/chat/requests/request%2Fwith%20space/cancel',init:{method:'POST'},aborted:false}]);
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
