import test from 'node:test';
import assert from 'node:assert/strict';
import {createChatWorkspaceLayout,updateWorkspaceSplitRatios,workspaceGridForLayout,workspaceSplitNodes} from '../src/workspace-grid.ts';

const panels=(count)=>Array.from({length:count},(_,i)=>({id:`panel-${i}`,kind:'chat',conversationId:`chat-${i}`}));

test('recursive Chat layouts map horizontal and vertical splits to live grid placements',()=>{
  const horizontal=createChatWorkspaceLayout(panels(2),'columns');
  const horizontalGrid=workspaceGridForLayout(horizontal);
  assert.equal(horizontalGrid.placements['panel-0'].gridRow,'1 / 2');
  assert.equal(horizontalGrid.placements['panel-0'].gridColumn,'1 / 2');
  assert.equal(horizontalGrid.placements['panel-1'].gridColumn,'2 / 3');
  const vertical=workspaceGridForLayout(createChatWorkspaceLayout(panels(2),'rows'));
  assert.equal(vertical.placements['panel-1'].gridRow,'2 / 3');
  assert.equal(vertical.placements['panel-1'].gridColumn,'1 / 2');
});

test('balanced and primary-stack arrangements preserve the recursive topology and all panels',()=>{
  const balanced=createChatWorkspaceLayout(panels(5),'balanced');
  const balancedGrid=workspaceGridForLayout(balanced);
  assert.equal(Object.keys(balancedGrid.placements).length,5);
  assert.ok(workspaceSplitNodes(balanced).some(split=>split.axis==='horizontal'));
  assert.ok(workspaceSplitNodes(balanced).some(split=>split.axis==='vertical'));
  const stack=createChatWorkspaceLayout(panels(4),'primary-stack');
  assert.equal(stack.root.type,'split');
  assert.equal(stack.root.axis,'horizontal');
  assert.deepEqual(workspaceSplitNodes(stack).slice(1).map(split=>split.axis),['vertical','vertical']);
  assert.equal(Object.keys(workspaceGridForLayout(stack).placements).length,4);
});

test('each split ratio is adjustable and bounded without changing leaf identities',()=>{
  const layout=createChatWorkspaceLayout(panels(3),'balanced');
  const before=workspaceGridForLayout(layout);
  const first=workspaceSplitNodes(layout)[0];
  const updated=updateWorkspaceSplitRatios(layout,{[first.id]:0.7});
  assert.equal(workspaceSplitNodes(updated)[0].ratio,0.7);
  assert.equal(workspaceSplitNodes(updateWorkspaceSplitRatios(layout,{[first.id]:5}))[0].ratio,0.85);
  assert.deepEqual(Object.keys(workspaceGridForLayout(updated).placements),Object.keys(before.placements));
});

test('every arrangement preserves all pane identities from one through nine panels',()=>{
  for(const arrangement of ['balanced','primary-stack','columns','rows','grid']){
    for(let count=1;count<=9;count++){
      const layout=createChatWorkspaceLayout(panels(count),arrangement);
      const grid=workspaceGridForLayout(layout);
      assert.equal(Object.keys(grid.placements).length,count,`${arrangement} with ${count} panels`);
      for(let i=0;i<count;i++)assert.ok(grid.placements[`panel-${i}`],`${arrangement} retains panel-${i}`);
    }
  }
});

test('grid arrangement produces regular square tracks for four and nine panes',()=>{
 for(const count of [4,9]){
  const grid=workspaceGridForLayout(createChatWorkspaceLayout(panels(count),'grid'));
  assert.equal(grid.columns.trim().split(/\s+/).length,Math.sqrt(count));
  assert.equal(grid.rows.trim().split(/\s+/).length,Math.sqrt(count));
  assert.equal(new Set(Object.values(grid.placements).map(placement=>placement.gridColumn)).size,Math.sqrt(count));
  assert.equal(new Set(Object.values(grid.placements).map(placement=>placement.gridRow)).size,Math.sqrt(count));
 }
});

test('hybrid layouts place live module panel references beside Chat without duplicating identities',()=>{
  const mixed=[
    {id:'chat-primary',kind:'chat',conversationId:'conversation-1'},
    {id:'chat-research',kind:'chat',conversationId:'conversation-2'},
    {id:'files-main',kind:'files'},
    {id:'tasks-main',kind:'tasks'},
    {id:'memory-main',kind:'memory'},
    {id:'knowledge-main',kind:'knowledge'},
  ];
  const layout=createChatWorkspaceLayout(mixed,'balanced','hybrid-workspace');
  const grid=workspaceGridForLayout(layout);
  assert.deepEqual(Object.keys(grid.placements).sort(),mixed.map(panel=>panel.id).sort());
  assert.equal(layout.workspaceId,'hybrid-workspace');
  assert.throws(()=>createChatWorkspaceLayout([...mixed,{id:'files-main',kind:'files'}],'columns'));
});
