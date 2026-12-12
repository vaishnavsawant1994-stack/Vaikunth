import test from 'node:test';
import assert from 'node:assert/strict';
import {canApplyAutoTitleToTab} from '../src/chat-title-state.ts';

test('auto-title result applies only to its source chat revision',()=>{
  assert.equal(canApplyAutoTitleToTab({chatId:'chat-a',revision:'rev-1'},'chat-a','rev-1'),true);
  assert.equal(canApplyAutoTitleToTab({chatId:'chat-a',revision:'rev-2'},'chat-a','rev-1'),false);
  assert.equal(canApplyAutoTitleToTab({chatId:'chat-b',revision:'rev-1'},'chat-a','rev-1'),false);
  assert.equal(canApplyAutoTitleToTab(null,'chat-a','rev-1'),true);
});
