import test from 'node:test';
import assert from 'node:assert/strict';
import {DEFAULT_AIR_PROVIDER,preferredCloudModel} from '../src/ai-setup-state.ts';

test('Air AI setup starts with Gemini selected',()=>{
  assert.equal(DEFAULT_AIR_PROVIDER,'google');
});

test('Gemini auto choice uses the preferred current stable model from the discovered catalog',()=>{
  assert.equal(preferredCloudModel('google',['gemini-2.5-flash','gemini-flash-latest','gemini-3.8-flash','gemini-4-hydrogen']),'gemini-4-hydrogen');
  assert.equal(preferredCloudModel('google',['gemini-2.5-flash','gemini-flash-latest','gemini-3.8-flash']),'gemini-3.8-flash');
});

test('Gemini fallback prefers newest stable text Flash and excludes preview/media variants',()=>{
  assert.equal(preferredCloudModel('google',['gemini-2.5-flash','gemini-3.8-flash-tts','gemini-3.8-flash','gemini-3.1-flash-preview']),'gemini-3.8-flash');
});

test('Other providers keep catalog order and an empty catalog remains unselected',()=>{
  assert.equal(preferredCloudModel('openai',['first','second']),'first');
  assert.equal(preferredCloudModel('google',[]),'');
});
