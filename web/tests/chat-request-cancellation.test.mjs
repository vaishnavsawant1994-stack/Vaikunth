import test from 'node:test';
import assert from 'node:assert/strict';
import {chatCancellationDisposition} from '../src/chat-request-cancellation.ts';

test('only active cancellation states abort the originating Chat fetch',()=>{
  assert.equal(chatCancellationDisposition('cancelling'),'abort');
  assert.equal(chatCancellationDisposition('cancelled'),'abort');
});

test('a completed request keeps its response instead of rolling Chat back',()=>{
  assert.equal(chatCancellationDisposition('completed'),'keep-response');
});

test('unknown and failed request states do not claim cancellation',()=>{
  assert.equal(chatCancellationDisposition('running'),'pending');
  assert.equal(chatCancellationDisposition('failed'),'pending');
  assert.equal(chatCancellationDisposition('unknown'),'pending');
});
