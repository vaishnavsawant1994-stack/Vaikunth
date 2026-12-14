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
    {requestId:'request-a',tabId:'tab-a',title:'Saved Chat chat-a',conversationId:'chat-a',model:'qwen-local',state:'running'},
    {requestId:'request-b',tabId:'tab-b',title:'Saved Chat chat-b',conversationId:'chat-b',model:'gemini-2.5-flash',state:'queued'},
  ]);
  assert.equal(JSON.stringify(rows).includes('Backend work'),false);
  assert.equal(JSON.stringify(rows).includes('Research'),false);
});

test('control centre skips requests whose tab is no longer available',()=>{
  assert.deepEqual(controlCentreRequestRows({requestId:'request-x',tabId:'closed'},[],[]),[]);
});

test('control centre never exposes user-controlled titles from saved or unsaved chats',()=>{
  const rows=controlCentreRequestRows(
    {requestId:'request-private',tabId:'unsaved-tab'},
    [{requestId:'request-private-saved',tabId:'saved-tab'}],
    [
      {id:'unsaved-tab',title:'The unsaved user prompt must stay private',chat:null,meta:{}},
      {id:'saved-tab',title:'A private saved title must stay private',chat:{id:'saved-12345678'},meta:{}},
    ],
  );
  assert.equal(rows[0].title,'Unsaved Chat');
  assert.equal(rows[1].title,'Saved Chat saved-12');
  const serialized=JSON.stringify(rows);
  assert.equal(serialized.includes('unsaved user prompt'),false);
  assert.equal(serialized.includes('private saved title'),false);
});
