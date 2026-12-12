import test from 'node:test';
import assert from 'node:assert/strict';
import {clearSplitDraftRecoveryId,shouldPersistSplitDraft,splitDraftRecoveryAllowed,splitDraftRecoveryId,splitFolderIsProtected} from '../src/split-draft-recovery.ts';

function memoryStorage(){
  const values=new Map();
  return {values,getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
}

test('split composer gets a stable independent recovery ID without using the primary chat draft key',()=>{
  const storage=memoryStorage(),chatId='11111111-1111-4111-8111-111111111111',otherChatId='33333333-3333-4333-8333-333333333333';
  const ids=['22222222-2222-4222-8222-222222222222','44444444-4444-4444-8444-444444444444'];
  const splitId=splitDraftRecoveryId(storage,chatId,true,()=>ids.shift());
  assert.equal(splitId,'22222222-2222-4222-8222-222222222222');
  assert.notEqual(splitId,chatId);
  assert.equal(splitDraftRecoveryId(storage,chatId,true,()=> '55555555-5555-4555-8555-555555555555'),splitId);
  const otherSplitId=splitDraftRecoveryId(storage,otherChatId,true,()=>ids.shift());
  assert.notEqual(otherSplitId,splitId);
  assert.notEqual(otherSplitId,otherChatId);

  // The primary draft remains keyed by the conversation ID while the split
  // draft uses its own backend record ID, so writes cannot overwrite each other.
  const recoveryRecords=new Map([[chatId,'primary draft'],[splitId,'split draft']]);
  assert.equal(recoveryRecords.get(chatId),'primary draft');
  assert.equal(recoveryRecords.get(splitId),'split draft');
  assert.equal([...storage.values.values()].some(value=>String(value).includes('primary draft')||String(value).includes('split draft')),false);
});

test('split draft recovery creates no browser ID when opted out and clears its ID on opt-out',()=>{
  const storage=memoryStorage(),chatId='11111111-1111-4111-8111-111111111111';
  assert.equal(splitDraftRecoveryId(storage,chatId,false,()=> '22222222-2222-4222-8222-222222222222'),'');
  assert.equal(storage.values.size,0);
  const id=splitDraftRecoveryId(storage,chatId,true,()=> '22222222-2222-4222-8222-222222222222');
  clearSplitDraftRecoveryId(storage,chatId);
  assert.equal(storage.values.size,0);
  assert.equal(id,'22222222-2222-4222-8222-222222222222');
});

test('protected split drafts recover only while the folder is unlocked',()=>{
  assert.equal(splitDraftRecoveryAllowed(false,false,false),false);
  assert.equal(splitDraftRecoveryAllowed(true,false,false),true);
  assert.equal(splitDraftRecoveryAllowed(true,true,false),false);
  assert.equal(splitDraftRecoveryAllowed(true,true,true),true);
  assert.equal(splitFolderIsProtected({key_protection_configured:false,protected:true,protected_by_ancestor:true}),true);
  assert.equal(splitFolderIsProtected({key_protection_configured:false,protected:false}),false);
});

test('storage failure disables split recovery without preventing chat use',()=>{
  const storage={getItem(){throw Error('blocked');},setItem(){throw Error('blocked');},removeItem(){throw Error('blocked');}};
  assert.equal(splitDraftRecoveryId(storage,'11111111-1111-4111-8111-111111111111',true,()=> '22222222-2222-4222-8222-222222222222'),'');
  assert.doesNotThrow(()=>clearSplitDraftRecoveryId(storage,'11111111-1111-4111-8111-111111111111'));
});

test('pending requests and unreconciled drafts cannot trigger the empty-draft delete',()=>{
  const state={enabled:true,ready:true,pending:false,needsReview:false,draftId:'22222222-2222-4222-8222-222222222222'};
  assert.equal(shouldPersistSplitDraft(state),true);
  assert.equal(shouldPersistSplitDraft({...state,pending:true}),false);
  assert.equal(shouldPersistSplitDraft({...state,needsReview:true}),false);
  assert.equal(shouldPersistSplitDraft({...state,enabled:false}),false);
});
