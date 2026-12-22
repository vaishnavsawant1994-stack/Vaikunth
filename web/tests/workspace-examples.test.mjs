import test from 'node:test';
import assert from 'node:assert/strict';
import {createDefaultVirtualWorkspaceRegistry} from '../src/virtual-workspaces.ts';
import {createWorkspaceExample,workspaceExamples} from '../src/workspace-examples.ts';

function panels(node){return node.type==='split'?[...panels(node.first),...panels(node.second)]:node.panels;}

test('built-in workspace examples create useful reference-only layouts without project scope',()=>{
  let registry=createDefaultVirtualWorkspaceRegistry();
  for(const example of workspaceExamples){
    const id=`workspace-${example.id}-example`;
    registry=createWorkspaceExample(registry,id,example.id);
    const workspace=registry.workspaces.find(item=>item.id===id);
    assert.ok(workspace,`${example.name} workspace exists`);
    assert.equal(workspace.name,example.id==='personal'?'Personal (2)':example.name);
    assert.equal(workspace.icon,example.icon);
    assert.equal(workspace.color,example.color);
    assert.equal(workspace.projectId,null,'examples never link a project automatically');
    assert.deepEqual(panels(workspace.layout.root).map(panel=>panel.kind),example.panels);
    assert.ok(panels(workspace.layout.root).every(panel=>!panel.conversationId&&!panel.projectId&&!panel.taskId&&!panel.temporary));
  }
  assert.equal(registry.workspaces.length,6,'the existing Personal workspace is preserved');
});

test('reusing a workspace example chooses a distinct name and leaves existing workspaces intact',()=>{
  const first=createWorkspaceExample(createDefaultVirtualWorkspaceRegistry(),'workspace-development','development');
  const second=createWorkspaceExample(first,'workspace-development-copy','development');
  assert.equal(second.workspaces.find(item=>item.id==='workspace-development')?.name,'Development');
  assert.equal(second.workspaces.find(item=>item.id==='workspace-development-copy')?.name,'Development (2)');
  assert.equal(second.activeWorkspaceId,'workspace-development-copy');
});

test('unknown workspace example IDs are rejected',()=>{
  assert.throws(()=>createWorkspaceExample(createDefaultVirtualWorkspaceRegistry(),'workspace-invalid','unknown'),/supported workspace example/);
});

test('workspace examples cover each required WM-10 hybrid composition',()=>{
  const required=[
    ['chat','files'],
    ['chat','tasks'],
    ['chat','knowledge'],
    ['chat','notes','tasks'],
    ['chat','control-centre'],
  ];
  for(const composition of required){
    assert.ok(
      workspaceExamples.some(example=>composition.every(kind=>example.panels.includes(kind))),
      `an example includes ${composition.join(', ')}`,
    );
  }
});
