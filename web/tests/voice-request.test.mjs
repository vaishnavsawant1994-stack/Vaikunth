import assert from 'node:assert/strict';
import {test} from 'node:test';
import {applyIfCurrentVoiceRequest,isCurrentVoiceRequest} from '../src/voice-request.ts';

test('a cancelled voice request cannot apply its delayed result or unlock a newer request',()=>{
 const firstRequest=4;
 const afterCancel=5;
 const newerRequest=6;
 assert.equal(isCurrentVoiceRequest(firstRequest,afterCancel),false);
 assert.equal(isCurrentVoiceRequest(firstRequest,newerRequest),false);
 assert.equal(isCurrentVoiceRequest(newerRequest,newerRequest),true);
 let released=false;
 assert.equal(applyIfCurrentVoiceRequest(firstRequest,newerRequest,()=>{released=true;}),false);
 assert.equal(released,false);
 assert.equal(applyIfCurrentVoiceRequest(newerRequest,newerRequest,()=>{released=true;}),true);
 assert.equal(released,true);
});
