import test from 'node:test';
import assert from 'node:assert/strict';
import {DEFAULT_AIR_PROVIDER} from '../src/ai-setup-state.ts';

test('Air AI setup starts with Gemini selected',()=>{
  assert.equal(DEFAULT_AIR_PROVIDER,'google');
});
