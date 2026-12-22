import test from 'node:test';
import assert from 'node:assert/strict';
import {createAuthenticatedDesktopFetch} from '../src/desktop-fetch.ts';

test('desktop API requests attach the launch token as a header, not in the URL',async()=>{
  const calls=[];
  const original=async(input,init)=>{calls.push({input,init});return new Response('{}');};
  const request=createAuthenticatedDesktopFetch('http://127.0.0.1:49321','synthetic-launch-token',original);
  await request('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  assert.equal(calls.length,1);
  assert.equal(calls[0].input,'http://127.0.0.1:49321/api/chat');
  assert.equal(calls[0].input.includes('synthetic-launch-token'),false);
  assert.equal(new Headers(calls[0].init.headers).get('X-Vaikunth-Token'),'synthetic-launch-token');
  assert.equal(calls[0].init.method,'POST');
  assert.equal(calls[0].init.body,'{}');
});

test('non-API requests keep their original target and receive no desktop credential',async()=>{
  const calls=[];
  const original=async(input,init)=>{calls.push({input,init});return new Response('{}');};
  const request=createAuthenticatedDesktopFetch('http://127.0.0.1:49321','synthetic-launch-token',original);
  await request('https://static.example.test/asset.js',{method:'GET'});
  assert.equal(calls.length,1);
  assert.equal(calls[0].input,'https://static.example.test/asset.js');
  assert.equal(new Headers(calls[0].init.headers).has('X-Vaikunth-Token'),false);
});
