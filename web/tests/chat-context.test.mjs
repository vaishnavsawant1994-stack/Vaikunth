import test from 'node:test';
import assert from 'node:assert/strict';
import {collaborationSourcesForRequest,contextCitations,relatedMessageTarget} from '../src/chat-context.ts';

const chatId='21eaea82-3b67-4b88-a7ec-20d30d551213';
const messageId='4fec07b2-9ff7-49b0-9288-0b630791faba';

test('cross-chat source IDs are excluded from Temporary and protected request payloads',()=>{
  const sources=[chatId];
  assert.deepEqual(collaborationSourcesForRequest(sources,false,false),sources);
  assert.deepEqual(collaborationSourcesForRequest(sources,true,false),[]);
  assert.deepEqual(collaborationSourcesForRequest(sources,false,true),[]);
});

test('related conversation citation resolves to its stable message identity',()=>{
  assert.deepEqual(relatedMessageTarget({kind:'related_conversation',id:`${chatId}:${messageId}`,title:'Backend decisions · Message 24'}),{
    chatId,messageId,title:'Backend decisions · Message 24',messageNumber:24,
  });
});

test('only well-formed related-conversation citations are navigable',()=>{
  assert.equal(relatedMessageTarget({kind:'memory',id:`${chatId}:${messageId}`,title:'Fact · Message 2'}),null);
  assert.equal(relatedMessageTarget({kind:'related_conversation',id:'../chat:message',title:'Untrusted source'}),null);
  assert.equal(relatedMessageTarget({kind:'related_conversation',id:`${chatId}:${messageId}:extra`}),null);
});

test('context citation normalization keeps bounded string fields only',()=>{
  assert.deepEqual(contextCitations([
    {id:`${chatId}:${messageId}`,title:'Source · Message 1',kind:'related_conversation'},
    {id:17,title:{unsafe:true},kind:'related_conversation'},
    'untrusted',null,
  ]),[
    {id:`${chatId}:${messageId}`,title:'Source · Message 1',kind:'related_conversation'},
    {id:undefined,title:undefined,kind:'related_conversation'},
  ]);
});

test('context citation normalization removes duplicate stable source links',()=>{
  assert.deepEqual(contextCitations([
    {id:`${chatId}:${messageId}`,title:'Source · Message 1',kind:'related_conversation'},
    {id:`${chatId}:${messageId}`,title:'Source · Message 1',kind:'related_conversation'},
    {id:`${chatId}:74bb7c73-516c-4e72-a09f-00c06b27ad0e`,title:'Source · Message 2',kind:'related_conversation'},
    {title:'Unidentified reference',kind:'knowledge'},
    {title:'Unidentified reference',kind:'knowledge'},
  ]),[
    {id:`${chatId}:${messageId}`,title:'Source · Message 1',kind:'related_conversation'},
    {id:`${chatId}:74bb7c73-516c-4e72-a09f-00c06b27ad0e`,title:'Source · Message 2',kind:'related_conversation'},
    {id:undefined,title:'Unidentified reference',kind:'knowledge'},
    {id:undefined,title:'Unidentified reference',kind:'knowledge'},
  ]);
});
