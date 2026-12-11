import assert from 'node:assert/strict';
import {test} from 'node:test';
import {STOP_MEDIA_SESSIONS_EVENT,stopMediaSessions} from '../src/media-session.ts';

test('leaving a settings media session cancels capture, playback, and live capture listeners',()=>{
 const calls=[];
 stopMediaSessions({
  cancelCapture:()=>calls.push('capture'),
  stopPlayback:()=>calls.push('playback'),
 },name=>calls.push(name));
 assert.deepEqual(calls,['capture','playback',STOP_MEDIA_SESSIONS_EVENT]);
});
