import test from 'node:test';
import assert from 'node:assert/strict';
import {loadRecoveredDraft} from '../src/chat-recovery.ts';

test('durable draft content takes precedence over the legacy browser copy',async()=>{
  const value=await loadRecoveredDraft(async()=>({content:'sqlite draft'}),()=> 'old browser draft');
  assert.equal(value,'sqlite draft');
});

test('a successful empty durable result never revives a cleared browser draft',async()=>{
  const value=await loadRecoveredDraft(async()=>({content:''}),()=> 'stale browser draft');
  assert.equal(value,'');
});

test('legacy browser draft is used only when the durable endpoint fails',async()=>{
  const value=await loadRecoveredDraft(async()=>{throw new Error('offline');},()=> 'legacy draft');
  assert.equal(value,'legacy draft');
});

test('drafts from both stores are bounded to the composer limit',async()=>{
  assert.equal(await loadRecoveredDraft(async()=>({content:'x'.repeat(12005)}),()=>''),'x'.repeat(12000));
  assert.equal(await loadRecoveredDraft(async()=>{throw new Error('offline');},()=>'y'.repeat(12005)),'y'.repeat(12000));
});
