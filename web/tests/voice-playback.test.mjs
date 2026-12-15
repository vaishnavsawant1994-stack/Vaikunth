import assert from 'node:assert/strict';
import test from 'node:test';
import {withVoicePlaybackCleanup} from '../src/voice-playback.ts';

test('a current playback failure releases its audio resources and preserves the error',async()=>{
  let released=0;
  const error=new Error('speaker unavailable');
  await assert.rejects(
    withVoicePlaybackCleanup(async()=>{throw error;},()=>true,()=>released++),
    error,
  );
  assert.equal(released,1);
});

test('a late playback failure does not release a newer playback request',async()=>{
  let released=0;
  await assert.rejects(
    withVoicePlaybackCleanup(async()=>{throw new Error('old playback failed');},()=>false,()=>released++),
    /old playback failed/,
  );
  assert.equal(released,0);
});

test('successful playback does not run failure cleanup',async()=>{
  let released=0;
  assert.equal(await withVoicePlaybackCleanup(async()=>'played',()=>true,()=>released++),'played');
  assert.equal(released,0);
});
