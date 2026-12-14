import test from 'node:test';
import assert from 'node:assert/strict';
import {controlCentreRequestRows} from '../src/workspace-control-centre.ts';

test('control centre attributes active and queued requests to their originating tabs without content',()=>{
  const rows=controlCentreRequestRows(
    {requestId:'request-a',tabId:'tab-a',model:'qwen-local'},
    [{requestId:'request-b',tabId:'tab-b',model:'gemini-2.5-flash'}],
    [
      {id:'tab-a',title:'Backend work',chat:{id:'chat-a'},meta:{preferred_model:'default-a'}},
      {id:'tab-b',title:'Research',chat:{id:'chat-b'},meta:{preferred_model:'default-b'}},
    ],
  );
  assert.deepEqual(rows.map(({requestId,tabId,title,conversationId,model,state})=>({requestId,tabId,title,conversationId,model,state})),[
    {requestId:'request-a',tabId:'tab-a',title:'Backend work',conversationId:'chat-a',model:'qwen-local',state:'running'},
    {requestId:'request-b',tabId:'tab-b',title:'Research',conversationId:'chat-b',model:'gemini-2.5-flash',state:'queued'},
  ]);
  assert.equal(JSON.stringify(rows).includes('prompt'),false);
});

test('control centre skips requests whose tab is no longer available',()=>{
  assert.deepEqual(controlCentreRequestRows({requestId:'request-x',tabId:'closed'},[],[]),[]);
});

test('control centre never exposes prompt-derived titles from unsaved chats',()=>{
  const rows=controlCentreRequestRows(
    {requestId:'request-private',tabId:'unsaved-tab'},
    [],
    [{id:'unsaved-tab',title:'The user prompt must stay private',chat:null,meta:{}}],
  );
  assert.equal(rows[0].title,'Unsaved Chat');
  assert.equal(JSON.stringify(rows).includes('The user prompt'),false);
});
