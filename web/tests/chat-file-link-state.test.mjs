import test from 'node:test';
import assert from 'node:assert/strict';
import {showLinkedKnowledgeFiles} from '../src/chat-file-link-state.ts';

test('ordinary chats show linked Knowledge while private-file state is unresolved',()=>{
 assert.equal(showLinkedKnowledgeFiles('',null),true);
 assert.equal(showLinkedKnowledgeFiles(undefined,null),true);
});

test('folder chats hide linked Knowledge until the private scope is verified',()=>{
 assert.equal(showLinkedKnowledgeFiles('folder-1',null),false);
 assert.equal(showLinkedKnowledgeFiles('folder-1',true),false);
 assert.equal(showLinkedKnowledgeFiles('folder-1',false),true);
});
