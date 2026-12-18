import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {appendAssistantProvenance,queuedAssistantProvenanceIndex} from '../src/chat-provenance-index.ts';

test('queued reply provenance follows the canonical saved-history index, not the bounded tab cache',()=>{
  assert.equal(queuedAssistantProvenanceIndex(10000,true,51),10001);
  assert.equal(queuedAssistantProvenanceIndex(8,true,151),9);
});

test('new-conversation reply provenance uses its in-memory message index',()=>{
  assert.equal(queuedAssistantProvenanceIndex(0,false,1),1);
  assert.equal(queuedAssistantProvenanceIndex(0,false,7),7);
});

test('queued inference does not derive saved provenance from the active tab cache',()=>{
  const source=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
  assert.match(source,/queuedAssistantProvenanceIndex\(job\.historyTotal,!!job\.chat,job\.next\.length\)/);
  assert.doesNotMatch(source,/job\.historyTotal\+\(job\.next\.length-\(tabsRef\.current\.find\(t=>t\.id===job\.tabId\)/);
});

test('split-message append records provider metadata at canonical message indexes',()=>{
  const result=appendAssistantProvenance({'1':{provider:'local',model:'previous'}},[
    {role:'user',content:'question'},
    {role:'assistant',content:'answer',provider:'local',model:'qwen2.5:0.5b-instruct'},
  ],2);
  assert.deepEqual(result,{
    '1':{provider:'local',model:'previous'},
    '3':{provider:'local',model:'qwen2.5:0.5b-instruct'},
  });
  const split=readFileSync(new URL('../src/split-chat-pane.tsx',import.meta.url),'utf8');
  assert.match(split,/appendAssistantProvenance\(chat\.meta\.provenance,batch,total\)/);
  assert.match(split,/m\.role==='assistant'&&m\.provider&&m\.model&&<small className="voice-muted">\{m\.provider\} · \{m\.model\}<\/small>/);
});

test('queued append synchronizes the active conversation after the backend confirms save',()=>{
  const source=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
  assert.match(source,/if\(activeTabIdRef\.current===job\.tabId\)\{historySnapshot\.current=persistedWindow;setActiveChat\(savedChat\);setNewMeta\(saved\.meta\);setMessages\(persistedWindow\);setHistoryOffset\(offset\);setHistoryTotal\(saved\.message_count\);setSavedNotice\('Conversation saved\.'\);\}/);
});
