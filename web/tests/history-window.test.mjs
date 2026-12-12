import test from 'node:test';
import assert from 'node:assert/strict';
import {appendBoundedHistory} from '../src/history-window.ts';

test('saved history append retains only the newest bounded page window',()=>{
  const original=Array.from({length:200},(_,i)=>({id:`m${i}`}));
  const added=[{id:'m200'},{id:'m201'}];
  const result=appendBoundedHistory(original,added,200);
  assert.equal(result.messages.length,200);
  assert.equal(result.dropped,2);
  assert.equal(result.messages[0].id,'m2');
  assert.equal(result.messages.at(-1).id,'m201');
});

test('history window keeps short histories intact and validates the capacity',()=>{
  const short=[{id:'a'},{id:'b'}];
  assert.deepEqual(appendBoundedHistory(short,[],200),{messages:short,dropped:0});
  assert.deepEqual(appendBoundedHistory(short,[{id:'c'}],0),{messages:[{id:'c'}],dropped:2});
});
