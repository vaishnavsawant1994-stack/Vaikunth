import test from 'node:test';
import assert from 'node:assert/strict';
import {comparisonResultDisclosure} from '../src/comparison-state.ts';

test('truncated successful model output is disclosed as incomplete',()=>{
  assert.equal(comparisonResultDisclosure({ok:true,truncated:true}),
    'Response shortened at 12,000 characters; this answer may be incomplete.');
});

test('complete successful model output has no failure or truncation disclosure',()=>{
  assert.equal(comparisonResultDisclosure({ok:true,truncated:false}), '');
});

test('comparison failures preserve a useful model error or fallback message',()=>{
  assert.equal(comparisonResultDisclosure({ok:false,error:'Model timed out.'}), 'Model timed out.');
  assert.equal(comparisonResultDisclosure({ok:false,error:'  '}), 'This model did not return a response.');
});
