import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {canDetachSavedChat,detachedChatDockEligible,dockedDraftsConflict,restoreDetachedChats} from '../src/detached-chat-restore.ts';

test('active native detaching is limited to saved unscoped conversations with settled state',()=>{
  const ready={chatId:randomUUID(),temporary:false,folderId:'',projectId:'',taskId:'',archived:false,deleted:false,editing:false,hasUnsavedChanges:false,saving:false,requestActive:false,queuedRequests:0};
  assert.equal(canDetachSavedChat(ready),true);
  for(const change of [
    {chatId:null},
    {temporary:true},
    {folderId:'folder-1'},
    {projectId:'project-1'},
    {taskId:'task-1'},
    {archived:true},
    {deleted:true},
    {editing:true},
    {hasUnsavedChanges:true},
    {saving:true},
    {requestActive:true},
    {queuedRequests:1},
  ])assert.equal(canDetachSavedChat({...ready,...change}),false);
});

test('different unsaved composers require separate views of the same canonical Chat',()=>{
  assert.equal(dockedDraftsConflict('main draft','detached draft'),true);
  assert.equal(dockedDraftsConflict('same draft','same draft'),false);
  assert.equal(dockedDraftsConflict('   ','detached draft'),false);
  assert.equal(dockedDraftsConflict('main draft',''),false);
});

test('detached docking requires the exact restored chat and clean saved state while transferring drafts',()=>{
  const ready={detachedChatId:'d176eb95-c992-4d03-8189-c51c150c91c1',activeChatId:'d176eb95-c992-4d03-8189-c51c150c91c1',recoveryEnabled:true,recoveryReadyFor:'d176eb95-c992-4d03-8189-c51c150c91c1',hasEdit:false,saving:false,requestActive:false,queuedRequests:0,messagesUnchanged:true};
  assert.equal(detachedChatDockEligible(ready),true);
  for(const change of [
    {activeChatId:'other'},
    {recoveryReadyFor:'other'},
    {hasEdit:true},
    {saving:true},
    {requestActive:true},
    {queuedRequests:1},
    {messagesUnchanged:false},
  ])assert.equal(detachedChatDockEligible({...ready,...change}),false);
  assert.equal(detachedChatDockEligible({...ready,recoveryEnabled:false,recoveryReadyFor:''}),true);
});

test('restored detached chats open sequentially, canonicalize IDs, and continue after one failure',async()=>{
  const calls=[];
  const ids=[
    'D176EB95-C992-4D03-8189-C51C150C91C1',
    'not-a-chat-id',
    '6E8BB734-E56A-420B-A78C-2615A7BC0000',
    'd176eb95-c992-4d03-8189-c51c150c91c1',
  ];
  const failed=await restoreDetachedChats(ids,async id=>{
    calls.push(id);
    if(id==='6e8bb734-e56a-420b-a78c-2615a7bc0000')throw new Error('transient open failure');
  });
  assert.deepEqual(calls,[
    'd176eb95-c992-4d03-8189-c51c150c91c1',
    '6e8bb734-e56a-420b-a78c-2615a7bc0000',
  ]);
  assert.deepEqual(failed,['6e8bb734-e56a-420b-a78c-2615a7bc0000']);
});

test('restoration is bounded to eight valid unique chats',async()=>{
  const ids=Array.from({length:10},()=>randomUUID());
  const calls=[];
  const failed=await restoreDetachedChats(['invalid',...ids,ids[0]],async id=>calls.push(id));
  assert.equal(calls.length,8);
  assert.equal(new Set(calls).size,8);
  assert.deepEqual(failed,[]);
});
