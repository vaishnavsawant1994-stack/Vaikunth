import assert from 'node:assert/strict';
import {test} from 'node:test';
import {cancelVisionRequest} from '../src/vision-cancel.ts';

test('one-shot Vision cancellation aborts the request and reports that retry is available',()=>{
 const controller=new AbortController();
 const notices=[];
 assert.equal(cancelVisionRequest(controller,message=>notices.push(message)),true);
 assert.equal(controller.signal.aborted,true);
 assert.deepEqual(notices,['Analysis cancelled. You can retry.']);
 assert.equal(cancelVisionRequest(controller,message=>notices.push(message)),false);
 assert.equal(notices.length,1);
});

test('Vision cancellation without an active request is a no-op',()=>{
 const notices=[];
 assert.equal(cancelVisionRequest(null,message=>notices.push(message)),false);
 assert.deepEqual(notices,[]);
});
