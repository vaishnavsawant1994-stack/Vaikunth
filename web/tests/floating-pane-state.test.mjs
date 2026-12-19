import test from 'node:test';
import assert from 'node:assert/strict';
import {initialFloatingPanePosition,moveFloatingPane,resizeFloatingPane,toggleFloatingPaneMaximized,toggleFloatingPaneMinimized} from '../src/floating-pane-state.ts';

const pane={x:80,y:60,width:560,height:520,zIndex:2,minimized:false,maximized:false};

test('floating pane movement and resize stay inside the available viewport',()=>{
 assert.deepEqual(moveFloatingPane(pane,900,700,{width:1000,height:700}),{...pane,x:440,y:180});
 assert.deepEqual(resizeFloatingPane(pane,800,600,{width:1000,height:700}),{...pane,x:80,y:60,width:800,height:600});
});

test('maximizing restores the previous geometry and minimizing preserves it',()=>{
 const maximized=toggleFloatingPaneMaximized(pane,{width:1280,height:720});
 assert.equal(maximized.maximized,true);
 assert.deepEqual({x:maximized.x,y:maximized.y,width:maximized.width,height:maximized.height},{x:0,y:0,width:1280,height:720});
 assert.deepEqual(toggleFloatingPaneMaximized(maximized,{width:800,height:700}),pane);
 assert.deepEqual(toggleFloatingPaneMinimized(pane),{...pane,minimized:true});
});

test('restoring a maximized pane clamps saved geometry to the current viewport',()=>{
 const saved={...pane,restore:{x:900,y:700,width:560,height:520},x:0,y:0,width:1280,height:720,maximized:true};
 const restored=toggleFloatingPaneMaximized(saved,{width:640,height:400});
 assert.deepEqual({x:restored.x,y:restored.y,width:restored.width,height:restored.height},{x:80,y:0,width:560,height:400});
 assert.equal(restored.maximized,false);
 assert.equal('restore' in restored,false);
});

test('restored floating geometry respects the available size when viewport is below pane minimums',()=>{
 const saved={...pane,restore:{x:50,y:30,width:560,height:520},x:0,y:0,width:1280,height:720,maximized:true};
 const restored=toggleFloatingPaneMaximized(saved,{width:300,height:240});
 assert.deepEqual({x:restored.x,y:restored.y,width:restored.width,height:restored.height},{x:0,y:0,width:300,height:240});
});

test('maximized panes ignore move and resize attempts',()=>{
 const maximized=toggleFloatingPaneMaximized(pane,{width:1280,height:720});
 assert.equal(moveFloatingPane(maximized,20,20,{width:1280,height:720}),maximized);
 assert.equal(resizeFloatingPane(maximized,700,400,{width:1280,height:720}),maximized);
});

test('new floating panes cascade far enough to expose earlier title bars',()=>{
 const first=initialFloatingPanePosition(0,{width:1280,height:720});
 const second=initialFloatingPanePosition(1,{width:1280,height:720});
 assert.deepEqual(first,{x:360,y:80,width:560,height:520});
 assert.deepEqual(second,{x:416,y:136,width:560,height:520});
 assert.ok(second.x-first.x>=56);
 assert.ok(second.y-first.y>=56);
});
