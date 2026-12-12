import test from 'node:test';
import assert from 'node:assert/strict';
import {fetchManagedFile} from '../src/managed-file-access.ts';

test('managed file access uses fetch for native-authenticated preview and download requests',async()=>{
  const calls=[];
  const fakeFetch=async(path,options)=>{
    calls.push([path,options]);
    return new Response('synthetic attachment bytes',{status:200,headers:{'content-type':'text/plain'}});
  };
  const preview=await fetchManagedFile('file/id','content',fakeFetch);
  assert.equal(await preview.blob.text(),'synthetic attachment bytes');
  assert.equal(preview.mediaType,'text/plain');
  await fetchManagedFile('file/id','download',fakeFetch);
  assert.deepEqual(calls.map(([path])=>path),[
    '/api/setup/files/file%2Fid/content',
    '/api/setup/files/file%2Fid/download',
  ]);
  assert.ok(calls.every(([,options])=>options.cache==='no-store'));
});

test('managed file access reports backend errors without exposing raw response bodies',async()=>{
  const fakeFetch=async()=>new Response(JSON.stringify({detail:'Attachment integrity validation failed.'}),{
    status:409,headers:{'content-type':'application/json'},
  });
  await assert.rejects(fetchManagedFile('broken','content',fakeFetch),/Attachment integrity validation failed/);
});
