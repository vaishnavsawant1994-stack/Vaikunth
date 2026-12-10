import assert from 'node:assert/strict';
import {test} from 'node:test';
import {canDictateInChat} from '../src/scoped-voice.ts';

const models=[{id:'whisper-tiny',kind:'stt',installed:true},{id:'whisper-base',kind:'stt',installed:false},{id:'piper-en',kind:'tts',installed:true}];

test('ordinary chat retains configured voice choices',()=>{
 assert.equal(canDictateInChat(false,'openai',models),true);
});

test('protected chat permits only the selected installed local listening model',()=>{
 assert.equal(canDictateInChat(true,'whisper-tiny',models),true);
 assert.equal(canDictateInChat(true,'openai',models),false);
 assert.equal(canDictateInChat(true,'whisper-base',models),false);
 assert.equal(canDictateInChat(true,'piper-en',models),false);
});
