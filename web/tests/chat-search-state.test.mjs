import test from 'node:test';
import assert from 'node:assert/strict';
import {chatSearchCriteriaKey,searchPageMatchesCriteria,shouldResetSearchOffset} from '../src/chat-search-state.ts';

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
