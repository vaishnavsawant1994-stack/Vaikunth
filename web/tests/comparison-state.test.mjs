import test from 'node:test';
import assert from 'node:assert/strict';
import {comparisonResultDisclosure,localComparisonCostDisclosure,localComparisonQualityDisclosure} from '../src/comparison-state.ts';

test('local comparison states provider billing is zero and excludes hardware costs',()=>{
  assert.equal(localComparisonCostDisclosure(),
    'Provider API charge: none — inference runs on installed local models. Electricity and hardware costs are not estimated.');
});

test('local comparison does not present model output as verified or ranked',()=>{
  assert.equal(localComparisonQualityDisclosure(),
    'Responses are not fact-checked or quality-ranked; an optional model review can still miss errors. Verify important claims before accepting.');
});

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
