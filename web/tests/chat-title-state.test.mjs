import test from 'node:test';
import assert from 'node:assert/strict';
import {canApplyAutoTitleToTab,canGenerateLocalTitle} from '../src/chat-title-state.ts';

test('auto-title result applies only to its source chat revision',()=>{
  assert.equal(canApplyAutoTitleToTab({chatId:'chat-a',revision:'rev-1'},'chat-a','rev-1'),true);
  assert.equal(canApplyAutoTitleToTab({chatId:'chat-a',revision:'rev-2'},'chat-a','rev-1'),false);
  assert.equal(canApplyAutoTitleToTab({chatId:'chat-b',revision:'rev-1'},'chat-a','rev-1'),false);
  assert.equal(canApplyAutoTitleToTab(null,'chat-a','rev-1'),true);
});

test('local title retry is limited to the still-generic title and a local reply',()=>{
  const messages=[{role:'user',content:'  Plan   my week  '},{role:'assistant',content:'Plan created',provider:'local'}];
  assert.equal(canGenerateLocalTitle('Plan my week',messages),true);
  assert.equal(canGenerateLocalTitle('A generated title',messages),false);
  assert.equal(canGenerateLocalTitle('Plan my week',[messages[0],{...messages[1],provider:'gemini'}]),false);
  assert.equal(canGenerateLocalTitle('Plan my week',[messages[1]]),false);
});
