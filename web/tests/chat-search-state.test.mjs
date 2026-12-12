import test from 'node:test';
import assert from 'node:assert/strict';
import {chatSearchCriteriaKey,searchPageMatchesCriteria} from '../src/chat-search-state.ts';

test('search result pages are hidden as soon as query or filters change',()=>{
  const original=chatSearchCriteriaKey(['selenium',0,'folder-a','','','','','','','','','all',1]);
  assert.equal(searchPageMatchesCriteria(original,original),true);
  assert.equal(searchPageMatchesCriteria(original,chatSearchCriteriaKey(['migration',0,'folder-a','','','','','','','','','all',1])),false);
  assert.equal(searchPageMatchesCriteria(original,chatSearchCriteriaKey(['selenium',0,'folder-b','','','','','','','','','all',1])),false);
  assert.equal(searchPageMatchesCriteria(original,chatSearchCriteriaKey(['selenium',0,'folder-a','','','','','','','','','all',2])),false);
  assert.equal(searchPageMatchesCriteria(original,''),false);
});
