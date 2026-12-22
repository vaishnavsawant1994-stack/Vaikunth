import test from 'node:test';
import assert from 'node:assert/strict';
import {appendControlCentreHistory,controlCentreContextReceipt,controlCentreRequestRows,controlCentreResourceWarnings} from '../src/workspace-control-centre.ts';

test('control centre context receipt keeps bounded metadata and excludes arbitrary content',()=>{
  const receipt=controlCentreContextReceipt({context_retrieval:'semantic',context_window_messages:37,context_profile_included:true,context_citations:[...Array.from({length:10},(_,index)=>({id:'source-'+index,title:'title-'+index,kind:'knowledge'})),{title:'<img src=x onerror=alert(1)>',content:'private prompt text'}]});
  assert.equal(receipt.retrieval,'semantic');
  assert.equal(receipt.windowMessages,37);
  assert.equal(receipt.profileIncluded,true);
  assert.equal(receipt.citations.length,8);
  assert.equal(receipt.citations.some(source=>source.title.includes('private prompt')),false);
  assert.equal(controlCentreContextReceipt({context_window_messages:-1}).windowMessages,null);
});

test('control centre keeps bounded session-only request metadata and replaces duplicate IDs',()=>{
  const first={requestId:'req-1',tabId:'tab-1',conversationId:'chat-1',state:'completed',model:'local-model',provider:'local',durationMs:1200,updatedAt:1,context:controlCentreContextReceipt(null)};
  const rows=appendControlCentreHistory([],first,2);
  const replaced=appendControlCentreHistory(rows,{...first,state:'failed',durationMs:800,updatedAt:2},2);
  assert.equal(replaced.length,1);
  assert.equal(replaced[0].state,'failed');
  const bounded=appendControlCentreHistory([...replaced,{...first,requestId:'req-2'},{...first,requestId:'req-3'}],{...first,requestId:'req-4'},2);
  assert.deepEqual(bounded.map(row=>row.requestId),['req-3','req-4']);
  assert.equal(JSON.stringify(bounded).includes('prompt'),false);
});

test('control centre reports completed, failed and cancelled request receipts by origin without prompt content',()=>{
  const context=controlCentreContextReceipt({context_retrieval:'bounded',context_window_messages:12,context_profile_included:false,context_citations:[{id:'knowledge-1',title:'Approved note',kind:'knowledge'}]});
  const states=['completed','failed','cancelled'];
  const history=states.map((state,index)=>({requestId:`request-${index}`,tabId:`tab-${index}`,conversationId:`conversation-${index}`,state,model:'qwen2.5:0.5b-instruct',provider:'local',durationMs:700+index,updatedAt:1000+index,context,retryEligibility:state==='failed'?'eligible':'not eligible'}));
  const rows=history.reduce((result,row)=>appendControlCentreHistory(result,row),[]);
  assert.deepEqual(rows.map(row=>({state:row.state,conversationId:row.conversationId,model:row.model,provider:row.provider,durationMs:row.durationMs,retryEligibility:row.retryEligibility,windowMessages:row.context.windowMessages,citationId:row.context.citations[0].id})),[
    {state:'completed',conversationId:'conversation-0',model:'qwen2.5:0.5b-instruct',provider:'local',durationMs:700,retryEligibility:'not eligible',windowMessages:12,citationId:'knowledge-1'},
    {state:'failed',conversationId:'conversation-1',model:'qwen2.5:0.5b-instruct',provider:'local',durationMs:701,retryEligibility:'eligible',windowMessages:12,citationId:'knowledge-1'},
    {state:'cancelled',conversationId:'conversation-2',model:'qwen2.5:0.5b-instruct',provider:'local',durationMs:702,retryEligibility:'not eligible',windowMessages:12,citationId:'knowledge-1'},
  ]);
  assert.equal(JSON.stringify(rows).includes('prompt'),false);
  assert.equal(JSON.stringify(rows).includes('response'),false);
});

test('control centre resource warnings follow measured local readiness and scheduler state',()=>{
  assert.deepEqual(controlCentreResourceWarnings({ai:{selected:{provider:'local',model:'qwen:3b'},ollama_online:false}}),[
    'Ollama is offline. Local inference is unavailable; Vaikunth will not switch to cloud AI automatically.',
  ]);
  assert.deepEqual(controlCentreResourceWarnings({ai:{selected:{provider:'local',model:'qwen:3b'},ollama_online:true,local_readiness:{selected_model_installed:true,selected_model_fits_memory:false},scheduler:{limit:1,active:1,queued:0}}}),[
    'Selected local model qwen:3b does not fit the current measured memory budget. Choose a smaller installed model or use automatic local selection.',
    'Local inference capacity is full. New requests will wait for a scheduler slot.',
  ]);
  assert.deepEqual(controlCentreResourceWarnings({ai:{selected:{provider:'google',model:'gemini'},ollama_online:false}}),[],'cloud selection must not report a local inference outage as its provider state');
  assert.deepEqual(controlCentreResourceWarnings(null),[]);
});

test('control centre attributes active and queued requests to their originating tabs without content',()=>{
  const rows=controlCentreRequestRows(
    {requestId:'request-a',tabId:'tab-a',model:'qwen-local',provider:'local',startedAt:8000},
    [{requestId:'request-b',tabId:'tab-b',model:'gemini-2.5-flash',provider:'Google Gemini',queuedAt:9000}],
    [
      {id:'tab-a',title:'Backend work',chat:{id:'chat-a'},meta:{preferred_model:'default-a'}},
      {id:'tab-b',title:'Research',chat:{id:'chat-b'},meta:{preferred_model:'default-b'}},
    ],
    10000,
  );
  assert.deepEqual(rows.map(({requestId,tabId,title,conversationId,model,provider,durationMs,state})=>({requestId,tabId,title,conversationId,model,provider,durationMs,state})),[
    {requestId:'request-a',tabId:'tab-a',title:'Saved Chat chat-a',conversationId:'chat-a',model:'qwen-local',provider:'local',durationMs:2000,state:'running'},
    {requestId:'request-b',tabId:'tab-b',title:'Saved Chat chat-b',conversationId:'chat-b',model:'gemini-2.5-flash',provider:'Google Gemini',durationMs:1000,state:'queued'},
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
