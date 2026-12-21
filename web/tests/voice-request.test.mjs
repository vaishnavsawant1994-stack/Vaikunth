import assert from 'node:assert/strict';
import {test} from 'node:test';
import {applyIfCurrentVoiceRequest,canStartVoiceCapture,discardFailedVoiceRecording,discardVoiceRecording,hasVoiceActivity,isCurrentVoiceRequest,localEmptyTranscriptionNotice,voiceCaptureConstraints,VOICE_ACTIVITY_RMS_THRESHOLD} from '../src/voice-request.ts';

test('local-only dictation is blocked before microphone capture unless its local model is ready',()=>{
 assert.equal(canStartVoiceCapture('transcribe',true,false),false);
 assert.equal(canStartVoiceCapture('transcribe',true,true),true);
 assert.equal(canStartVoiceCapture('transcribe',false,false),true);
 assert.equal(canStartVoiceCapture('test',true,false),true);
});

test('microphone capture requests automatic gain control while preserving selected device and user processing preferences',()=>{
 assert.deepEqual(voiceCaptureConstraints('realtek-mic',false,true),{audio:{deviceId:{exact:'realtek-mic'},autoGainControl:true,noiseSuppression:false,echoCancellation:true}});
 assert.deepEqual(voiceCaptureConstraints('',true,false),{audio:{autoGainControl:true,noiseSuppression:true,echoCancellation:false}});
});

test('local auto-stop detects quieter laptop microphone speech without treating silence as speech',()=>{
 assert.equal(VOICE_ACTIVITY_RMS_THRESHOLD,0.006);
 assert.equal(hasVoiceActivity(new Float32Array(1024)),false);
 assert.equal(hasVoiceActivity(new Float32Array(0)),false);
 assert.equal(hasVoiceActivity(new Float32Array(1024).fill(0.004)),false);
 assert.equal(hasVoiceActivity(new Float32Array(1024).fill(0.007)),true);
});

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

test('a failed microphone recorder discards trailing stop/data events and releases its tracks',()=>{
 const recorder={onstop:()=>{},ondataavailable:()=>{}};
 let stops=0;
 discardFailedVoiceRecording(recorder,{getTracks:()=>[{stop:()=>stops++},{stop:()=>stops++}]});
 assert.equal(recorder.onstop,null);
 assert.equal(recorder.ondataavailable,null);
 assert.equal(stops,2);
});

test('cancelling after recorder stop still discards the queued stop event and releases tracks',()=>{
 let stopCalls=0,trackStops=0;
 const recorder={state:'inactive',onstop:()=>{},ondataavailable:()=>{},stop(){stopCalls++;}};
 discardVoiceRecording(recorder,{getTracks:()=>[{stop:()=>trackStops++}]});
 assert.equal(recorder.onstop,null);
 assert.equal(recorder.ondataavailable,null);
 assert.equal(stopCalls,0);
 assert.equal(trackStops,1);
});

test('empty local transcription distinguishes detected input from a quiet microphone',()=>{
 assert.match(localEmptyTranscriptionNotice(true),/speech meter/);
 assert.match(localEmptyTranscriptionNotice(false),/did not detect speech-level audio/);
 assert.equal(localEmptyTranscriptionNotice(null),'No speech recognized.');
});
