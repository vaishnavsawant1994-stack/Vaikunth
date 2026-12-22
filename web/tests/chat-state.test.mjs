import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {canOpenMasterChat,canOpenSplitConversation,clearLastChatFolder,existingBookmarkTargetTab,hasConversationChanges,isBookmarkJumpDisabled,isFolderInSubtree,isMissingChatFolderSelection,readLastChatFolder,writeLastChatFolder} from '../src/chat-state.ts';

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

test('last folder is restored as an identifier and Temporary Chat cannot replace it',()=>{
  const values=new Map();
  const storage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
  writeLastChatFolder(storage,'folder-1',false);
  assert.equal(readLastChatFolder(storage),'folder-1');
  writeLastChatFolder(storage,'temporary-folder',true);
  assert.equal(readLastChatFolder(storage),'folder-1');
  writeLastChatFolder(storage,'',false);
  assert.equal(readLastChatFolder(storage),'folder-1');
  clearLastChatFolder(storage);
  assert.equal(readLastChatFolder(storage),'');
});

test('last folder preference safely tolerates unavailable browser storage',()=>{
  const storage={getItem(){throw Error('blocked');},setItem(){throw Error('blocked');},removeItem(){throw Error('blocked');}};
  assert.equal(readLastChatFolder(storage),'');
  assert.doesNotThrow(()=>writeLastChatFolder(storage,'folder-1',false));
});

test('only a confirmed missing-folder response clears a saved Chat folder selection',()=>{
  assert.equal(isMissingChatFolderSelection('folder-1',Error('Folder not found.')),true);
  assert.equal(isMissingChatFolderSelection('',Error('Folder not found.')),false);
  assert.equal(isMissingChatFolderSelection('folder-1',Error('Network unavailable')),false);
});

test('bookmark jumps require a stable message ID and an available workspace',()=>{
  assert.equal(isBookmarkJumpDisabled('message-42',false,false),false);
  assert.equal(isBookmarkJumpDisabled(' ',false,false),true);
  assert.equal(isBookmarkJumpDisabled('message-42',true,false),true);
  assert.equal(isBookmarkJumpDisabled('message-42',false,true),true);
});

test('bookmark navigation reuses the existing conversation tab without creating another',()=>{
  const tabs=[{id:'tab-a',chat:{id:'chat-a'}},{id:'tab-b',chat:{id:'chat-b'}}];
  assert.deepEqual(existingBookmarkTargetTab(tabs,'chat-b','tab-a'),{tabId:'tab-b',alreadyActive:false});
  assert.deepEqual(existingBookmarkTargetTab(tabs,'chat-a','tab-a'),{tabId:'tab-a',alreadyActive:true});
  assert.equal(existingBookmarkTargetTab(tabs,'chat-c','tab-a'),null);
});

test('split pane opens only for a different saved conversation when navigation is available',()=>{
  assert.equal(canOpenSplitConversation('chat-a','chat-b',false),true);
  assert.equal(canOpenSplitConversation('chat-a','chat-a',false),false);
  assert.equal(canOpenSplitConversation('','chat-b',false),false);
  assert.equal(canOpenSplitConversation('chat-a','',false),false);
  assert.equal(canOpenSplitConversation('chat-a','chat-b',true),false);
});

test('split width slider remains exposed to accessibility APIs',()=>{
  const source=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
  const desktop=JSON.parse(readFileSync(new URL('../src-tauri/tauri.conf.json',import.meta.url),'utf8'));
  assert.match(source,/<div className="split-divider"><input type="range" aria-label="Primary pane width"/);
  assert.doesNotMatch(source,/<div className="split-divider" role="separator"/);
  assert.ok(desktop.app.windows[0].minWidth<=760,'Native minimum width must allow the compact split-pane fallback.');
});

test('locking a protected folder includes every descendant and handles malformed ancestry safely',()=>{
  const folders=[{id:'root',parent:''},{id:'child',parent:'root'},{id:'grandchild',parent:'child'},{id:'other',parent:''}];
  assert.equal(isFolderInSubtree('root','root',folders),true);
  assert.equal(isFolderInSubtree('child','root',folders),true);
  assert.equal(isFolderInSubtree('grandchild','root',folders),true);
  assert.equal(isFolderInSubtree('other','root',folders),false);
  assert.equal(isFolderInSubtree('missing','root',folders),false);
  assert.equal(isFolderInSubtree('','root',folders),false);
  assert.equal(isFolderInSubtree('cycle-a','root',[{id:'cycle-a',parent:'cycle-b'},{id:'cycle-b',parent:'cycle-a'}]),false);
});

test('Master Chat is available for saved local-only unscoped standard conversations',()=>{
  const eligible={meta:{local_only:true,folder:'',project:'',task:'',mode:'general'}};
  assert.equal(canOpenMasterChat(eligible),true);
  assert.equal(canOpenMasterChat(null),false);
  assert.equal(canOpenMasterChat({meta:{...eligible.meta,local_only:false}}),false);
  assert.equal(canOpenMasterChat({meta:{...eligible.meta,folder:'folder-id'}}),false);
  assert.equal(canOpenMasterChat({meta:{...eligible.meta,project:'project-id'}}),false);
  assert.equal(canOpenMasterChat({meta:{...eligible.meta,task:'task-id'}}),false);
  assert.equal(canOpenMasterChat({meta:{...eligible.meta,mode:'agent'}}),false);
});
