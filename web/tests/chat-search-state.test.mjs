import test from 'node:test';
import assert from 'node:assert/strict';
import {chatSearchCriteriaKey,searchPageMatchesCriteria,shouldResetSearchOffset,chatSearchResultKey,searchTargetPageMatches} from '../src/chat-search-state.ts';

test('search result pages are hidden as soon as query or filters change',()=>{
  const original=chatSearchCriteriaKey(['selenium',0,'folder-a','','','','','','','','','all',1]);
  assert.equal(searchPageMatchesCriteria(original,original),true);
  assert.equal(searchPageMatchesCriteria(original,chatSearchCriteriaKey(['migration',0,'folder-a','','','','','','','','','all',1])),false);
  assert.equal(searchPageMatchesCriteria(original,chatSearchCriteriaKey(['selenium',0,'folder-b','','','','','','','','','all',1])),false);
  assert.equal(searchPageMatchesCriteria(original,chatSearchCriteriaKey(['selenium',0,'folder-a','','','','','','','','','all',2])),false);
  assert.equal(searchPageMatchesCriteria(original,''),false);
});

test('changing search query or filters returns pagination to the first page',()=>{
  const prior=chatSearchCriteriaKey(['migration','folder-a','', 'all']);
  const same=chatSearchCriteriaKey(['migration','folder-a','', 'all']);
  const queryChanged=chatSearchCriteriaKey(['bookmark','folder-a','', 'all']);
  const filterChanged=chatSearchCriteriaKey(['migration','folder-b','', 'all']);
  assert.equal(shouldResetSearchOffset(prior,same,30),false);
  assert.equal(shouldResetSearchOffset(prior,queryChanged,30),true);
  assert.equal(shouldResetSearchOffset(prior,filterChanged,60),true);
  assert.equal(shouldResetSearchOffset(prior,filterChanged,0),false);
});

test('same-chat attachment results with identical excerpts receive distinct row keys',()=>{
  const first={chat_id:'chat-a',kind:'attachment',excerpt:'[report] synthetic marker'};
  const second={chat_id:'chat-a',kind:'attachment',excerpt:'[report] synthetic marker'};
  assert.notEqual(chatSearchResultKey(first,0),chatSearchResultKey(second,1));
  assert.equal(chatSearchResultKey({...first,message_id:'message-7'},0),'chat-a:message:message-7');
  assert.equal(chatSearchResultKey({...first,folder_id:'folder-2'},0),'folder:folder-2');
});

test('exact message navigation requires matching revisions and the stable ID on the fetched page',()=>{
  assert.equal(searchTargetPageMatches('message-8','rev-1','rev-1',['message-7','message-8'],'rev-1'),true);
  assert.equal(searchTargetPageMatches('message-8','rev-1','rev-2',['message-8'],'rev-1'),false);
  assert.equal(searchTargetPageMatches('message-8','rev-1','rev-1',['message-7'],'rev-1'),false);
  assert.equal(searchTargetPageMatches('message-8','rev-1','rev-1',['message-8'],'rev-2'),false);
});
