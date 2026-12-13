import test from 'node:test';
import assert from 'node:assert/strict';
import {privatePreviewKind} from '../src/private-file-preview.ts';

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
