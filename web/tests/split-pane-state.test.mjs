import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {readSplitPanePreferences,shouldClearSplitPaneDraft,splitPaneHasUnsavedChanges,writeSplitPanePreferences} from '../src/split-pane-state.ts';
import {findRetryableSplitRequest} from '../src/split-request-recovery.ts';
import {isSplitHistoryRevisionCurrent,SplitHistoryGate} from '../src/split-history.ts';

test('split-pane model and context preferences persist independently per conversation',()=>{
  const values=new Map();
  const storage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)};
  writeSplitPanePreferences(storage,'chat-a',{model:'llama3.2:latest',useContext:true,providerPreference:'local'});
  writeSplitPanePreferences(storage,'chat-b',{model:'',useContext:false,providerPreference:'default'});
  writeSplitPanePreferences(storage,'chat-air',{model:'',useContext:false,providerPreference:'air'});
  assert.deepEqual(readSplitPanePreferences(storage,'chat-a'),{model:'llama3.2:latest',useContext:true,providerPreference:'local'});
  assert.deepEqual(readSplitPanePreferences(storage,'chat-b'),{model:'',useContext:false,providerPreference:'default'});
  assert.deepEqual(readSplitPanePreferences(storage,'chat-air'),{model:'',useContext:false,providerPreference:'air'});
  assert.equal(readSplitPanePreferences(storage,'chat-c'),null);
});

test('invalid and unavailable browser storage safely falls back to defaults',()=>{
  assert.equal(readSplitPanePreferences({getItem:()=>'{broken'},'chat-a'),null);
  assert.equal(readSplitPanePreferences({getItem:()=>JSON.stringify({model:'x'.repeat(201),useContext:true})},'chat-a'),null);
  assert.equal(readSplitPanePreferences({getItem:()=>JSON.stringify({model:'',useContext:false,providerPreference:'unknown'})},'chat-a'),null);
  assert.doesNotThrow(()=>writeSplitPanePreferences({setItem(){throw Error('blocked');}},'chat-a',{model:'',useContext:false,providerPreference:'default'}));
});

test('legacy split preferences infer Local for a pinned model and Configured for an empty model',()=>{
  assert.deepEqual(readSplitPanePreferences({getItem:()=>JSON.stringify({model:'qwen2.5:0.5b-instruct',useContext:false})},'chat-a'),{model:'qwen2.5:0.5b-instruct',useContext:false,providerPreference:'local'});
  assert.deepEqual(readSplitPanePreferences({getItem:()=>JSON.stringify({model:'',useContext:false})},'chat-b'),{model:'',useContext:false,providerPreference:'default'});
});

test('split pane sends its independent provider preference and keeps local model override local',()=>{
  const source=readFileSync(new URL('../src/split-chat-pane.tsx',import.meta.url),'utf8');
  assert.match(source,/chatInferencePolicy\(\{\.\.\.chat\.meta,provider_preference:providerPreference\}/);
  assert.match(source,/aria-label="Split Chat AI source"/);
  assert.match(source,/disabled=\{pending\|\|providerPreference!==\x27local\x27\}/);
});

test('split request retry requires the same retained request ID and never retries unrecoverable history',()=>{
  const requests=[
    {request_id:'failed-one',provider:'local',model:'qwen2.5:0.5b',retryable:true},
    {request_id:'manual-save',provider:'local',model:'qwen2.5:0.5b',retryable:false},
    {request_id:'providerless',provider:'',model:'',retryable:true},
  ];
  assert.equal(findRetryableSplitRequest(requests,'failed-one'),requests[0]);
  assert.equal(findRetryableSplitRequest(requests,'manual-save'),null);
  assert.equal(findRetryableSplitRequest(requests,'providerless'),null);
  assert.equal(findRetryableSplitRequest(requests,'different-id'),null);
  const source=readFileSync(new URL('../src/split-chat-pane.tsx',import.meta.url),'utf8');
  assert.ok(source.includes("fetch('/api/chat/requests/'+encodeURIComponent(target.requestId)+'/retry'"));
  assert.ok(source.includes("'/requests/'+encodeURIComponent(target.requestId)+'/recover'"));
});

test('split history gate rejects duplicate paging and ignores a response from a replaced conversation',()=>{
  const gate=new SplitHistoryGate();
  const first=gate.begin();
  assert.notEqual(first,null);
  assert.equal(gate.begin(),null,'a second click cannot issue the same page concurrently');
  gate.switchConversation();
  assert.equal(gate.isCurrent(first),false,'the in-flight response is stale after switching chats');
  assert.equal(gate.finish(first),false,'a stale request cannot clear the new pane loading state');
  const next=gate.begin();
  assert.notEqual(next,null);
  assert.equal(gate.isCurrent(next),true);
  assert.equal(gate.finish(next),true);
});

test('split history pages from a changed conversation revision are rejected',()=>{
  assert.equal(isSplitHistoryRevisionCurrent('rev-a','rev-a'),true);
  assert.equal(isSplitHistoryRevisionCurrent('rev-a','rev-b'),false);
  assert.equal(isSplitHistoryRevisionCurrent('','rev-a'),false);
});

test('clean split pane does not require a destructive-transition confirmation',()=>{
  assert.equal(splitPaneHasUnsavedChanges(0,''),false);
  assert.equal(splitPaneHasUnsavedChanges(0,'  \n  '),false);
  assert.equal(splitPaneHasUnsavedChanges(1,''),true);
  assert.equal(splitPaneHasUnsavedChanges(0,'unsent draft'),true);
});

test('successful split autosave clears dirty state using the post-submit draft',()=>{
  const source=readFileSync(new URL('../src/split-chat-pane.tsx',import.meta.url),'utf8');
  assert.match(source,/async function persist\(items:ChatMessage\[\],draftAfterSave:string\)/);
  assert.match(source,/unsavedState\.current=splitPaneHasUnsavedChanges\(0,draftAfterSave\)/);
  assert.match(source,/await persist\(pendingMessages,''\)/);
});

test('split-pane draft is cleared when its conversation identity changes',()=>{
  assert.equal(shouldClearSplitPaneDraft('chat-a','chat-a'),false);
  assert.equal(shouldClearSplitPaneDraft('chat-a','chat-b'),true);
});
