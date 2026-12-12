import test from 'node:test';
import assert from 'node:assert/strict';
import {visionSessionScopeKey} from '../src/vision-session-scope.ts';

test('transient Vision session identity changes with tab, conversation, temporary, or protected scope',()=>{
  const original=visionSessionScopeKey('tab-a','chat-a',false,false);
  assert.equal(visionSessionScopeKey('tab-a','chat-a',false,false),original);
  assert.notEqual(visionSessionScopeKey('tab-b','chat-a',false,false),original);
  assert.notEqual(visionSessionScopeKey('tab-a','chat-b',false,false),original);
  assert.notEqual(visionSessionScopeKey('tab-a','chat-a',true,true),original);
  assert.notEqual(visionSessionScopeKey('tab-a','chat-a',false,true),original);
});
