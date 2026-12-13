import test from 'node:test';
import assert from 'node:assert/strict';
import {comparisonResultDisclosure,comparisonResultKey,cloudComparisonConsentIsCurrent,cloudComparisonConsentTarget,cloudComparisonCostDisclosure,cloudComparisonPricingUrl,defaultCloudComparisonModel,localComparisonCostDisclosure,localComparisonQualityDisclosure} from '../src/comparison-state.ts';

test('cloud-send consent is bound to the exact provider, model, and prompt',()=>{
  const target=cloudComparisonConsentTarget('google','gemini-test','Synthetic prompt.');
  assert.equal(cloudComparisonConsentIsCurrent(target,'google','gemini-test','Synthetic prompt.'),true);
  assert.equal(cloudComparisonConsentIsCurrent(target,'openai','gemini-test','Synthetic prompt.'),false);
  assert.equal(cloudComparisonConsentIsCurrent(target,'google','different-model','Synthetic prompt.'),false);
  assert.equal(cloudComparisonConsentIsCurrent(target,'google','gemini-test','Synthetic prompt changed.'),false);
  assert.notEqual(cloudComparisonConsentTarget('google','x|y','z'),cloudComparisonConsentTarget('google','x','y|z'));
});

test('cloud comparison pricing links cover every supported provider and avoid stale numeric estimates',()=>{
  for(const provider of ['openai','openrouter','deepseek','groq','xai','anthropic','google'])
    assert.match(cloudComparisonPricingUrl(provider)||'',/^https:\/\//);
  assert.equal(cloudComparisonPricingUrl('unknown'),undefined);
  assert.match(cloudComparisonCostDisclosure(),/does not estimate or guarantee the charge/);
});

test('comparison result keys distinguish the same model ID from different providers',()=>{
  assert.equal(comparisonResultKey({provider:'local',model:'same-model'}),'local:same-model');
  assert.equal(comparisonResultKey({provider:'google',model:'same-model'}),'google:same-model');
});

test('cloud model discovery defaults Gemini to the live-verified chat model and preserves a valid choice',()=>{
  const models=['antigravity-preview-05-2026','gemini-2.5-flash','gemini-3.5-flash-lite'];
  assert.equal(defaultCloudComparisonModel('google',models),'gemini-3.5-flash-lite');
  assert.equal(defaultCloudComparisonModel('google',models,'gemini-2.5-flash'),'gemini-2.5-flash');
  assert.equal(defaultCloudComparisonModel('openai',['first-model','second-model']),'first-model');
  assert.equal(defaultCloudComparisonModel('google',[]),'');
});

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
