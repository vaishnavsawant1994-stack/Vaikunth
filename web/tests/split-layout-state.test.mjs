import test from 'node:test';
import assert from 'node:assert/strict';
import {canRestoreSplitConversation,clearSplitLayout,readSplitLayout,shouldRestoreSplitLayout,writeSplitLayout} from '../src/split-layout-state.ts';

function memoryStorage(){const values=new Map();return{values,getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};}

test('eligible saved primary and split conversation IDs persist with a bounded pane ratio',()=>{
 const storage=memoryStorage(),layout={primaryChatId:'11111111-1111-4111-8111-111111111111',splitChatId:'22222222-2222-4222-8222-222222222222',ratio:75};
 assert.equal(writeSplitLayout(storage,layout),true);
 assert.deepEqual(readSplitLayout(storage),{...layout,ratio:70});
 assert.equal(shouldRestoreSplitLayout(readSplitLayout(storage),layout.primaryChatId,false,true),true);
 assert.equal(shouldRestoreSplitLayout(readSplitLayout(storage),layout.primaryChatId,true,true),false);
 assert.equal(shouldRestoreSplitLayout(readSplitLayout(storage),layout.primaryChatId,false,false),false);
 assert.equal(shouldRestoreSplitLayout(readSplitLayout(storage),layout.splitChatId,false,true),false);
 clearSplitLayout(storage);assert.equal(readSplitLayout(storage),null);
});

test('multi-pane split state restores at most eight unique saved conversations',()=>{
 const storage=memoryStorage(),primaryChatId='11111111-1111-4111-8111-111111111111';
 const splitChatIds=Array.from({length:8},(_,index)=>`${String(index+2).padStart(8,'0')}-1111-4111-8111-111111111111`);
 assert.equal(writeSplitLayout(storage,{primaryChatId,splitChatId:splitChatIds[0],splitChatIds,ratio:48}),true);
 assert.deepEqual(readSplitLayout(storage),{primaryChatId,splitChatId:splitChatIds[0],splitChatIds,ratio:48});
 assert.equal(writeSplitLayout(storage,{primaryChatId,splitChatId:splitChatIds[0],splitChatIds:[...splitChatIds,`${'10'.padStart(8,'0')}-1111-4111-8111-111111111111`],ratio:48}),false);
});

test('floating pane positions and sizes persist only for eligible split conversations and are bounded',()=>{
 const storage=memoryStorage(),primaryChatId='11111111-1111-4111-8111-111111111111',splitChatId='22222222-2222-4222-8222-222222222222',otherId='33333333-3333-4333-8333-333333333333';
 assert.equal(writeSplitLayout(storage,{primaryChatId,splitChatId,ratio:50,floatingPanes:{[splitChatId]:{x:140,y:90,width:620,height:540},[otherId]:{x:1,y:1,width:600,height:500}}}),true);
 assert.deepEqual(readSplitLayout(storage),{primaryChatId,splitChatId,ratio:50,floatingPanes:{[splitChatId]:{x:140,y:90,width:620,height:540}}});
 const raw=JSON.parse(storage.values.get('vaikunth.chat.split.v1'));raw.floatingPanes[splitChatId]={x:-20,y:20000,width:100,height:9000};storage.setItem('vaikunth.chat.split.v1',JSON.stringify(raw));
 assert.deepEqual(readSplitLayout(storage).floatingPanes[splitChatId],{x:0,y:10000,width:320,height:5000});
});

test('split restoration rejects duplicate, malformed, temporary-like, and corrupt state',()=>{
 const storage=memoryStorage(),id='11111111-1111-4111-8111-111111111111';
 assert.equal(writeSplitLayout(storage,{primaryChatId:id,splitChatId:id,ratio:50}),false);
 storage.setItem('vaikunth.chat.split.v1',JSON.stringify({version:1,primaryChatId:id,splitChatId:id,ratio:50}));
 assert.equal(readSplitLayout(storage),null);
 storage.setItem('vaikunth.chat.split.v1','{');assert.equal(readSplitLayout(storage),null);
});

test('split restoration excludes archived/deleted chats and locked protected folders',()=>{
 const active={archived:false,deleted:false};
 assert.equal(canRestoreSplitConversation(active),true);
 assert.equal(canRestoreSplitConversation({...active,archived:true}),false);
 assert.equal(canRestoreSplitConversation({...active,deleted:true}),false);
 assert.equal(canRestoreSplitConversation(active,{key_protection_configured:true,unlocked:false}),false);
 assert.equal(canRestoreSplitConversation(active,{protected:true,unlocked:true}),true);
 assert.equal(canRestoreSplitConversation(active,{protected_by_ancestor:true,unlocked:false}),false);
 assert.equal(canRestoreSplitConversation(active,{protected_by_ancestor:true,unlocked:true}),true);
 assert.equal(canRestoreSplitConversation(active,{key_protection_configured:false,protected:false,protected_by_ancestor:false,unlocked:false}),true);
});

test('storage denial is non-fatal to split-pane use',()=>{
 const storage={getItem(){throw Error('denied');},setItem(){throw Error('denied');},removeItem(){throw Error('denied');}};
 assert.equal(readSplitLayout(storage),null);
 assert.equal(writeSplitLayout(storage,{primaryChatId:'11111111-1111-4111-8111-111111111111',splitChatId:'22222222-2222-4222-8222-222222222222',ratio:52}),false);
 assert.doesNotThrow(()=>clearSplitLayout(storage));
});
