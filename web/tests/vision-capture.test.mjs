import test from 'node:test';
import assert from 'node:assert/strict';
import {canAcceptVisionSourceStream,canStartVisionSourceRequest,finishVisionSourceRequest,invalidateVisionSourceRequest} from '../src/vision-capture.ts';

test('camera and screen permission prompts are serialized with other capture work',()=>{
 assert.equal(canStartVisionSourceRequest(false,false,false),true);
 assert.equal(canStartVisionSourceRequest(true,false,false),false);
 assert.equal(canStartVisionSourceRequest(false,true,false),false);
 assert.equal(canStartVisionSourceRequest(false,false,true),false);
});

test('stopping a pending source request keeps it serialized until its stale result is released',()=>{
 const token=4;
 const stopped=invalidateVisionSourceRequest(token,token);
 const invalidatedGeneration=stopped.generation;
 assert.equal(stopped.pendingGeneration,token);
 assert.equal(canStartVisionSourceRequest(true,false,false),false);
 assert.equal(canAcceptVisionSourceStream(true,invalidatedGeneration,token),false);
 assert.equal(finishVisionSourceRequest(token,token),null);
});

test('stopping with no outstanding source request does not create a pending lock',()=>{
 const stopped=invalidateVisionSourceRequest(8,null);
 assert.deepEqual(stopped,{generation:9,pendingGeneration:null});
 assert.equal(canStartVisionSourceRequest(false,false,false),true);
});

test('unmounting before permission resolves rejects the stream',()=>{
 assert.equal(canAcceptVisionSourceStream(false,4,4),false);
 assert.equal(canAcceptVisionSourceStream(true,4,4),true);
});
