import test from 'node:test';
import assert from 'node:assert/strict';
import {hasConversationChanges} from '../src/chat-state.ts';

const page = Array.from({length: 50}, (_, index) => ({id:String(index),role:index%2?'assistant':'user',content:`message ${index}`}));
const meta = {folder:'',summary:'',favorite:false};

test('loading another history page does not mark saved content dirty',()=>{
  const expandedPage=[...Array.from({length:50},(_,i)=>({id:String(i+50),role:'user',content:`older ${i}`})),...page];
  assert.equal(hasConversationChanges(expandedPage,expandedPage,meta,{...meta}),false);
});

test('editing a loaded message remains dirty until it matches the saved page',()=>{
  const edited=page.map((message,index)=>index===12?{...message,content:'edited'}:message);
  assert.equal(hasConversationChanges(edited,page,meta,{...meta}),true);
});

test('metadata edits remain dirty even when message pages are unchanged',()=>{
  assert.equal(hasConversationChanges(page,page,{...meta,summary:'new summary'},meta),true);
});
