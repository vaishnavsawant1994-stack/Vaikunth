import test from 'node:test';
import assert from 'node:assert/strict';
import {dockArrangement,dockDirectionAt,dockPanelOrder,dockTargetBounds,retainWorkspacePanelOrder} from '../src/workspace-docking.ts';

test('touch docking uses the visible split pane when its logical wrapper has no box',()=>{
 const visible={left:700,top:400,width:600,height:450};
 assert.deepEqual(dockTargetBounds({left:0,top:0,width:0,height:0},visible),visible);
 assert.throws(()=>dockTargetBounds({left:0,top:0,width:0,height:0}));
});

test('pointer docking selects the nearest target edge and rejects invalid geometry',()=>{
 const bounds={left:10,top:20,width:200,height:100};
 assert.equal(dockDirectionAt(bounds,12,70),'left');
 assert.equal(dockDirectionAt(bounds,208,70),'right');
 assert.equal(dockDirectionAt(bounds,110,21),'top');
 assert.equal(dockDirectionAt(bounds,110,119),'bottom');
 assert.equal(dockDirectionAt(bounds,110,70),'left','center ties are deterministic');
 assert.throws(()=>dockDirectionAt({...bounds,width:0},20,30));
 assert.throws(()=>dockDirectionAt(bounds,Number.NaN,30));
});

test('floating pane docking places stable panel IDs on each side of its selected target',()=>{
 const original=['primary-a','split-b','split-c'];
 const expected={left:['split-b','primary-a','split-c'],right:['primary-a','split-b','split-c'],top:['split-b','primary-a','split-c'],bottom:['primary-a','split-b','split-c']};
 for(const [direction,order] of Object.entries(expected)){
  assert.deepEqual(dockPanelOrder(original,'split-b','primary-a',direction),order);
 }
 assert.deepEqual(original,['primary-a','split-b','split-c']);
});

test('docking chooses a row or column arrangement without changing pane identity',()=>{
 assert.equal(dockArrangement('left'),'columns');
 assert.equal(dockArrangement('right'),'columns');
 assert.equal(dockArrangement('top'),'rows');
 assert.equal(dockArrangement('bottom'),'rows');
});

test('docking rejects missing, identical, or duplicate pane identities without mutation',()=>{
 const original=['primary-a','split-b'];
 for(const args of [['missing','primary-a','left'],['split-b','missing','right'],['split-b','split-b','top']])
  assert.throws(()=>dockPanelOrder(original,...args));
 assert.throws(()=>dockPanelOrder(['same','same'],'same','other','left'));
 assert.deepEqual(original,['primary-a','split-b']);
});

test('workspace render order retains component keys and reconciles closed or newly opened panes',()=>{
 const panels=[{id:'primary-a',kind:'chat'},{id:'split-b',kind:'chat'},{id:'split-c',kind:'chat'}];
 const order=dockPanelOrder(panels.map(panel=>panel.id),'split-c','primary-a','left');
 const rendered=retainWorkspacePanelOrder(panels,order);
 assert.deepEqual(rendered.map(panel=>panel.id),['split-c','primary-a','split-b']);
 assert.equal(rendered[0],panels[2]);
 const next=retainWorkspacePanelOrder([...panels.slice(0,1),{id:'split-d',kind:'chat'}],order);
 assert.deepEqual(next.map(panel=>panel.id),['primary-a','split-d']);
});
