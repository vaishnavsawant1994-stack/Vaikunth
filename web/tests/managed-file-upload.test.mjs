import test from 'node:test';
import assert from 'node:assert/strict';
import {MAX_MANAGED_FILES_PER_BATCH,uploadManagedFileBatch} from '../src/managed-file-upload.ts';

test('managed file batches upload sequentially and report each failed file',async()=>{
  const events=[];
  const result=await uploadManagedFileBatch(['one.txt','bad.exe','three.pdf'],async file=>{
    events.push(`start:${file}`);
    if(file==='bad.exe')throw Error('Unsupported filename or media type.');
    events.push(`done:${file}`);
  },file=>file,(index,total,file)=>events.push(`progress:${index}/${total}:${file}`));

  assert.deepEqual(result,{total:3,uploaded:2,failures:[{name:'bad.exe',message:'Unsupported filename or media type.'}]});
  assert.deepEqual(events,[
    'progress:1/3:one.txt','start:one.txt','done:one.txt',
    'progress:2/3:bad.exe','start:bad.exe',
    'progress:3/3:three.pdf','start:three.pdf','done:three.pdf',
  ]);
});

test('managed file batches reject more than the bounded selection before uploading',async()=>{
  let calls=0;
  await assert.rejects(
    uploadManagedFileBatch(Array.from({length:MAX_MANAGED_FILES_PER_BATCH+1},(_,i)=>i),async()=>{calls++;},String),
    /Select up to 20 files/,
  );
  assert.equal(calls,0);
});

test('empty managed file batches are harmless',async()=>{
  let calls=0;
  assert.deepEqual(await uploadManagedFileBatch([],async()=>{calls++;},String),{total:0,uploaded:0,failures:[]});
  assert.equal(calls,0);
});
