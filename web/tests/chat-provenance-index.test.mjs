import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {queuedAssistantProvenanceIndex} from '../src/chat-provenance-index.ts';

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

test('queued append synchronizes the active conversation after the backend confirms save',()=>{
  const source=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
  assert.match(source,/if\(activeTabIdRef\.current===job\.tabId\)\{historySnapshot\.current=persistedWindow;setActiveChat\(savedChat\);setNewMeta\(saved\.meta\);setMessages\(persistedWindow\);setHistoryOffset\(offset\);setHistoryTotal\(saved\.message_count\);setSavedNotice\('Conversation saved\.'\);\}/);
});
