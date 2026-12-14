import test from 'node:test';
import assert from 'node:assert/strict';
import {miniCloseNeedsConfirmation,miniInferencePayload} from '../src/mini-vaikunth-state.ts';

test('Mini inference sends bounded conversation text through explicit local-only routing without linked context',()=>{
 const messages=Array.from({length:45},(_,index)=>({role:index%2?'assistant':'user',content:'message '+index}));
 const payload=miniInferencePayload({messages,requestId:'request-id',userMessageId:'user-id',model:'qwen2.5:0.5b-instruct',autoSave:false,chatId:'canonical-chat'});
 assert.equal(payload.messages.length,40);
 assert.equal(payload.messages[0].content,'message 5');
 assert.equal(payload.local_only,true);
 assert.equal(payload.use_local_context,false);
 assert.equal(payload.workspace_folder_id,'');
 assert.equal(payload.workspace_chat_id,'');
 assert.equal(payload.local_model,'qwen2.5:0.5b-instruct');
});

test('Mini autosave associates durable requests with the canonical chat only when opted in',()=>{
 const payload=miniInferencePayload({messages:[{role:'user',content:'hello'}],requestId:'request-id',userMessageId:'user-id',model:'local-model',autoSave:true,chatId:'saved-chat'});
 assert.equal(payload.workspace_chat_id,'saved-chat');
 assert.equal(payload.use_local_context,false);
 assert.equal(payload.local_only,true);
});

test('closing Mini asks before discarding any unsaved draft or transcript',()=>{
 assert.equal(miniCloseNeedsConfirmation(' unfinished ',0,false),true);
 assert.equal(miniCloseNeedsConfirmation('',2,false),true);
 assert.equal(miniCloseNeedsConfirmation('',2,true),false);
 assert.equal(miniCloseNeedsConfirmation('',0,false),false);
});
