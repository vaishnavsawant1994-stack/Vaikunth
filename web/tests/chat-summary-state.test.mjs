import test from 'node:test';
import assert from 'node:assert/strict';
import {isCurrentSummaryRequest} from '../src/chat-summary-state.ts';

test('a summary result belongs only to the selected conversation and generation',()=>{
  const request={chatId:'chat-a',generation:3};
  assert.equal(isCurrentSummaryRequest(request,'chat-a',3),true);
  assert.equal(isCurrentSummaryRequest(request,'chat-b',3),false);
  assert.equal(isCurrentSummaryRequest(request,'chat-a',4),false);
  assert.equal(isCurrentSummaryRequest(request,undefined,3),false);
});
