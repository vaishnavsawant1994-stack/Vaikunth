import test from 'node:test';
import assert from 'node:assert/strict';
import {eligibleOpenSplitChatIds} from '../src/workspace-split-selection.ts';

test('split pane candidates exclude primary, transient, archived, deleted, and duplicate chats',()=>{
  const tabs=[
    {chat:{id:'primary',meta:{}}},
    {chat:null},
    {chat:{id:'one',meta:{}}},
    {chat:{id:'archived',meta:{archived:true}}},
    {chat:{id:'deleted',meta:{deleted:true}}},
    {chat:{id:'one',meta:{}}},
    {chat:{id:'two',meta:{}}},
  ];
  assert.deepEqual(eligibleOpenSplitChatIds(tabs,'primary'),['one','two']);
});

test('an absent primary or empty workspace returns no eligible split candidates',()=>{
  assert.deepEqual(eligibleOpenSplitChatIds([],''),[]);
  assert.deepEqual(eligibleOpenSplitChatIds([{chat:{id:'new',meta:{}}}],'new'),[]);
});
