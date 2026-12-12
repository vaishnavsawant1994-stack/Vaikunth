import test from 'node:test';
import assert from 'node:assert/strict';
import {defaultSummarySuggestionOptions,isCurrentSummaryRequest,shouldConfirmSummaryRestore} from '../src/chat-summary-state.ts';

test('a summary result belongs only to the selected conversation and generation',()=>{
  const request={chatId:'chat-a',generation:3};
  assert.equal(isCurrentSummaryRequest(request,'chat-a',3),true);
  assert.equal(isCurrentSummaryRequest(request,'chat-b',3),false);
  assert.equal(isCurrentSummaryRequest(request,'chat-a',4),false);
  assert.equal(isCurrentSummaryRequest(request,undefined,3),false);
});

test('summary history refresh and restore results are discarded after switching chats',()=>{
  const refresh={chatId:'chat-a',generation:8};
  const restore={chatId:'chat-a',generation:9};
  assert.equal(isCurrentSummaryRequest(refresh,'chat-a',8),true);
  assert.equal(isCurrentSummaryRequest(refresh,'chat-b',8),false);
  assert.equal(isCurrentSummaryRequest(restore,'chat-b',9),false);
  assert.equal(isCurrentSummaryRequest(restore,'chat-a',10),false);
});

test('late summary decision and linked-record actions cannot update a newly selected chat',()=>{
  const action={chatId:'chat-a',generation:12};
  assert.equal(isCurrentSummaryRequest(action,'chat-a',12),true);
  assert.equal(isCurrentSummaryRequest(action,'chat-b',12),false);
  assert.equal(isCurrentSummaryRequest(action,'chat-a',13),false);
});

test('generated summary defaults do not select blank fields that could clear saved metadata',()=>{
  assert.deepEqual(defaultSummarySuggestionOptions({title:'A clear title',summary:'',tags:[]}),{
    title:true,summary:false,tags:false,folder:false,
  });
  assert.deepEqual(defaultSummarySuggestionOptions({title:'  ',summary:'Useful summary',tags:['', 'research']}),{
    title:false,summary:true,tags:true,folder:false,
  });
});

test('generated suggestions leave populated user title summary and tags opt-in',()=>{
  assert.deepEqual(defaultSummarySuggestionOptions(
    {title:'Generated title',summary:'Generated summary',tags:['generated']},
    {title:'Manual title',summary:'Manual summary',tags:'manual, reviewed'},
  ),{title:false,summary:false,tags:false,folder:false});
  assert.deepEqual(defaultSummarySuggestionOptions(
    {title:'Generated title',summary:'Generated summary',tags:['generated']},
    {title:'',summary:'',tags:''},
  ),{title:true,summary:true,tags:true,folder:false});
});

test('restoring generated history warns before replacing an unversioned user summary',()=>{
  assert.equal(shouldConfirmSummaryRestore('Manual notes','Earlier generated summary',['Earlier generated summary']),true);
  assert.equal(shouldConfirmSummaryRestore('Earlier generated summary','Another generated summary',['Earlier generated summary','Another generated summary']),false);
  assert.equal(shouldConfirmSummaryRestore('','Earlier generated summary',['Earlier generated summary']),false);
  assert.equal(shouldConfirmSummaryRestore('Manual notes','Manual notes',['Manual notes']),false);
});
