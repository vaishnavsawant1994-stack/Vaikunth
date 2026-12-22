import test from 'node:test';
import assert from 'node:assert/strict';
import {isActivePrivateChat,isActivePrivateFileRequest,privateOcrSupported,privatePdfPageValid,privatePreviewKind,privateTranscriptionSupported} from '../src/private-file-preview.ts';

test('protected attachment refresh cannot update a different active chat',()=>{
  assert.equal(isActivePrivateChat('chat-a','chat-a'),true);
  assert.equal(isActivePrivateChat('chat-a','chat-b'),false);
  assert.equal(isActivePrivateChat('chat-a',undefined),false);
});

test('protected preview supports safe browser image, audio, video, PDF and text viewers',()=>{
  for(const [mime,kind] of [
    ['image/png','image'],['audio/wav','audio'],['video/mp4','video'],
    ['application/pdf','document'],['text/plain; charset=utf-8','document'],
  ])assert.equal(privatePreviewKind(mime),kind,mime);
});

test('protected preview declines unknown and active application formats',()=>{
  for(const mime of ['application/octet-stream','application/javascript','application/x-msdownload',''])
    assert.equal(privatePreviewKind(mime),null,mime);
});

test('protected transcription is offered only for locally supported audio and local-only MP4 video',()=>{
  for(const mime of ['audio/wav','audio/x-wav','audio/mpeg','audio/ogg','audio/webm','audio/mp4','audio/wav; codecs=pcm','video/mp4'])
    assert.equal(privateTranscriptionSupported(mime),true,mime);
  for(const mime of ['video/webm','image/png','application/pdf','application/octet-stream',''])
    assert.equal(privateTranscriptionSupported(mime),false,mime);
});

test('protected local OCR is offered only for raster images',()=>{
  for(const mime of ['image/png','image/jpeg','image/webp','image/gif','application/pdf'])assert.equal(privateOcrSupported(mime),true,mime);
  for(const mime of ['audio/wav','video/mp4','application/octet-stream',''])assert.equal(privateOcrSupported(mime),false,mime);
});

test('protected PDF OCR page selection is bounded to integral pages 1 through 1000',()=>{
  for(const page of [1,2,1000])assert.equal(privatePdfPageValid(page),true,String(page));
  for(const page of [0,-1,1.5,1001,Number.NaN,Number.POSITIVE_INFINITY])assert.equal(privatePdfPageValid(page),false,String(page));
});

test('protected file results are discarded after switching chats or cancelling access',()=>{
  const controller=new AbortController();
  assert.equal(isActivePrivateFileRequest('chat-a','chat-a',controller.signal),true);
  assert.equal(isActivePrivateFileRequest('chat-a','chat-b',controller.signal),false);
  controller.abort();
  assert.equal(isActivePrivateFileRequest('chat-a','chat-a',controller.signal),false);
});
