import test from 'node:test';
import assert from 'node:assert/strict';
import {calculateVirtualWindow,scrollTopForStableAnchor,scrollTopForStableId,sliceVirtualWindow} from '../src/virtual-window.ts';

test('variable-height window bounds mounted rows for long histories',()=>{
  const ids=Array.from({length:10000},(_,i)=>`message-${i}`);
  const heights=new Map(ids.slice(0,80).map((id,i)=>[id,80+(i%5)*40]));
  const window=calculateVirtualWindow(ids,heights,420000,760,180,240,24);
  assert.ok(window.end-window.start<=14,`mounted range was ${window.end-window.start}`);
  assert.ok(window.start>2000);
  assert.ok(window.top>0&&window.bottom>0);
  assert.equal(window.total>1000000,true);
  assert.equal(sliceVirtualWindow(ids,window).length,window.end-window.start);
  assert.ok(sliceVirtualWindow(ids,window).length<=14);
});

test('window clamps stale scroll positions after switching to a shorter history',()=>{
  const ids=Array.from({length:12},(_,i)=>`short-${i}`);
  const window=calculateVirtualWindow(ids,new Map(),50000,700,180,420,29);
  assert.equal(window.end,ids.length);
  assert.equal(window.start<ids.length,true);
  assert.equal(window.bottom,0);
  assert.equal(sliceVirtualWindow(ids,window).length>0,true);
});

test('stable row anchor retains the same viewport-relative top after prepending pages',()=>{
  const oldScroll=410,oldTop=452,newTop=8452;
  const nextScroll=scrollTopForStableAnchor(oldScroll,oldTop,newTop);
  assert.equal(newTop-nextScroll,oldTop-oldScroll);
});

test('stable-ID target scrolling centers measured targets and rejects missing IDs',()=>{
  const ids=['a','b','target','d'];
  const heights=new Map([['a',100],['b',240],['target',320]]);
  assert.equal(scrollTopForStableId(ids,'target',heights,400,180,20),340);
  assert.equal(scrollTopForStableId(ids,'absent',heights,400),null);
});
