import test from 'node:test';
import assert from 'node:assert/strict';
import {loadFolderScopedDraft,loadRecoveredDraft} from '../src/chat-recovery.ts';
import {requestHistoryMatchesChat} from '../src/chat-request-history.ts';

test('durable draft content takes precedence over the legacy browser copy',async()=>{
  const value=await loadRecoveredDraft(async()=>({content:'sqlite draft'}),()=> 'old browser draft');
  assert.equal(value,'sqlite draft');
});

test('a legacy browser draft migrates into an available empty durable store',async()=>{
  const migrated=[];
  const value=await loadRecoveredDraft(async()=>({content:''}),()=> 'legacy browser draft',async content=>migrated.push(content));
  assert.equal(value,'legacy browser draft');
  assert.deepEqual(migrated,['legacy browser draft']);
});

test('a successful empty durable result does not revive a cleared copy unless migration is requested',async()=>{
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

test('a locked protected folder never falls back to plaintext browser draft',async()=>{
  let legacyRead=false;
  const value=await loadFolderScopedDraft(async()=>{throw new Error('locked');},()=>{legacyRead=true;return 'plaintext private draft';},true,false);
  assert.equal(value,'');
  assert.equal(legacyRead,false);
});

test('an unlocked protected folder migrates a legacy browser draft into durable storage',async()=>{
  const migrated=[];
  const value=await loadFolderScopedDraft(async()=>({content:''}),()=>'legacy private draft',true,true,async content=>migrated.push(content));
  assert.equal(value,'legacy private draft');
  assert.deepEqual(migrated,['legacy private draft']);
});

test('a protected draft read failure never restores legacy plaintext',async()=>{
  let legacyRead=false;
  const value=await loadFolderScopedDraft(async()=>{throw new Error('backend unavailable');},()=>{legacyRead=true;return 'plaintext private draft';},true,true);
  assert.equal(value,'');
  assert.equal(legacyRead,false);
});

test('saved request history is visible only in its owning saved conversation',()=>{
  assert.equal(requestHistoryMatchesChat('chat-a','chat-a'),true);
  assert.equal(requestHistoryMatchesChat('chat-a','chat-b'),false);
  assert.equal(requestHistoryMatchesChat('chat-a',''),false);
  assert.equal(requestHistoryMatchesChat('','chat-a'),false);
});
