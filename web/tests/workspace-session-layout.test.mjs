import test from 'node:test';
import assert from 'node:assert/strict';
import {reconcileWorkspaceChatLayout} from '../src/workspace-session-layout.ts';

const layout={version:1,workspaceId:'workspace-old',root:{type:'split',id:'split-root',axis:'horizontal',ratio:.58,first:{type:'group',id:'group-primary',activePanelId:'primary-old',panels:[{id:'primary-old',kind:'chat',conversationId:'conversation-primary'},{id:'files-panel',kind:'files',projectId:'project-old'}]},second:{type:'group',id:'group-secondary',activePanelId:'split-conversation-two',panels:[{id:'split-conversation-two',kind:'chat',conversationId:'conversation-two'},{id:'split-conversation-missing',kind:'chat',conversationId:'conversation-missing'}]}}};

test('workspace restoration rebinds the primary tab and retains only available chat panes',()=>{
  const result=reconcileWorkspaceChatLayout(layout,'tab-current','conversation-primary',new Set(['conversation-primary','conversation-two']));
  assert.deepEqual(result.splitConversationIds,['conversation-two']);
  assert.equal(result.layout.root.type,'split');
  assert.equal(result.layout.root.first.panels[0].id,'primary-tab-current');
  assert.equal(result.layout.root.second.panels.length,1);
  assert.equal(result.layout.root.second.panels[0].conversationId,'conversation-two');
  assert.equal(JSON.stringify(result.layout).includes('files-panel'),false);
  assert.equal(JSON.stringify(result.layout).includes('conversation-missing'),false);
});

test('workspace restoration safely drops unavailable splits and unsupported module panels',()=>{
  const result=reconcileWorkspaceChatLayout(layout,'tab-current','',new Set());
  assert.deepEqual(result.splitConversationIds,[]);
  assert.equal(result.layout.root.type,'group');
  assert.deepEqual(result.layout.root.panels,[{id:'primary-tab-current',kind:'chat'}]);
});

test('invalid and absent layouts restore to the generated default workspace',()=>{
  assert.deepEqual(reconcileWorkspaceChatLayout(null,'tab-current','',new Set()),{layout:null,splitConversationIds:[]});
  assert.deepEqual(reconcileWorkspaceChatLayout({...layout,root:{type:'unknown'}},'tab-current','',new Set()),{layout:null,splitConversationIds:[]});
});
