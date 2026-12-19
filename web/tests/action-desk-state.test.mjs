import test from 'node:test';
import assert from 'node:assert/strict';
import {canOpenActionDesk,isCompoundActionInstruction,localDictationAvailable,localDictationUnavailableReason,normalizeActionDictation} from '../src/action-desk-state.ts';

test('local-only unscoped chats can open the deterministic Action Desk',()=>{
  assert.equal(canOpenActionDesk({temporary:false}),true);
});

test('Temporary and explicitly scoped chats cannot open the Action Desk',()=>{
  assert.equal(canOpenActionDesk({temporary:true}),false);
  assert.equal(canOpenActionDesk({temporary:false,folder:'folder-a'}),false);
  assert.equal(canOpenActionDesk({temporary:false,project:'project-a'}),false);
  assert.equal(canOpenActionDesk({temporary:false,task:'task-a'}),false);
  assert.equal(canOpenActionDesk({temporary:false,linked_files:['file-a']}),false);
  assert.equal(canOpenActionDesk({temporary:false,linked_memories:['memory-a']}),false);
});

test('empty local dictation is rejected without replacing an existing instruction',()=>{
  const existing='create note: release checklist';
  const dictated=normalizeActionDictation('  \n ');
  assert.equal(dictated,null);
  assert.equal(dictated??existing,existing);
});

test('local dictation is trimmed and bounded to the Action Desk instruction limit',()=>{
  assert.equal(normalizeActionDictation('  create task: QA  '),'create task: QA');
  assert.equal(normalizeActionDictation('x'.repeat(1005)),'x'.repeat(1000));
});

test('compound Action Desk routing recognizes every existing action command family',()=>{
  for(const instruction of [
    'create task: Prepare then rename task: Prepare to: Ship',
    'complete task: Prepare then retitle task: Prepare to: Ship',
    'create project: Roadmap and then update title of project: Roadmap to: Plan',
    'create note: QA then append to note: QA with content: passed',
    'create task: A then please cancel reminder: B',
  ])assert.equal(isCompoundActionInstruction(instruction),true,instruction);
  assert.equal(isCompoundActionInstruction('The word then appears in an ordinary question.'),false);
});

test('Action Desk requests the microphone only when the selected local speech model is installed',()=>{
  const models=[{id:'whisper-tiny',kind:'stt',installed:true},{id:'voice-en',kind:'tts',installed:true}];
  assert.equal(localDictationAvailable('whisper-tiny',true,models),true);
  assert.equal(localDictationAvailable('whisper-base',true,models),false);
  assert.equal(localDictationAvailable('whisper-tiny',false,models),false);
  assert.equal(localDictationAvailable('openai',true,models),false);
  assert.equal(localDictationAvailable('voice-en',true,models),false);
  assert.equal(localDictationAvailable('whisper-tiny',true,null),false);
});

test('dictation availability explains backend, runtime, and missing-model failures distinctly',()=>{
  const installed=[{id:'whisper-tiny',kind:'stt',installed:true}];
  assert.match(localDictationUnavailableReason(null,'whisper-tiny',installed),/backend connection/i);
  assert.match(localDictationUnavailableReason(false,'whisper-tiny',installed),/Whisper runtime/i);
  assert.match(localDictationUnavailableReason(true,'whisper-base',installed),/Download and select/i);
  assert.equal(localDictationUnavailableReason(true,'whisper-tiny',installed),null);
});
