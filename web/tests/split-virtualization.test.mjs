import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {calculateVirtualWindow,sliceVirtualWindow} from '../src/virtual-window.ts';

const source=readFileSync(new URL('../src/split-chat-pane.tsx',import.meta.url),'utf8');

test('split pane exposes only a bounded slice for a 10,000-message history',()=>{
  const ids=Array.from({length:10000},(_,i)=>`split-${i}`);
  const window=calculateVirtualWindow(ids,new Map(),600000,700,150,360,26);
  const mounted=sliceVirtualWindow(ids,window);
  assert.ok(mounted.length>0&&mounted.length<30);
  assert.equal(window.start>0,true);
  assert.equal(window.top>0&&window.bottom>0,true);
  assert.match(source,/sliceVirtualWindow\(visible,virtualWindow\)/);
});

test('split pane recalculates its virtual window when viewport size changes',()=>{
  assert.match(source,/new ResizeObserver\(refreshVirtualWindow\)/);
  assert.match(source,/observer\.observe\(box\)/);
  assert.match(source,/rowHeights\.current\.clear\(\)/);
});

test('split pane exposes an accessible jump-to-latest control and respects reduced motion',()=>{
  assert.match(source,/<button type="button" onClick=\{jumpToLatest\}>Jump to latest<\/button>/);
  assert.match(source,/scrollTo\(\{top:box\.scrollHeight,behavior:window\.matchMedia\('\(prefers-reduced-motion: reduce\)'\)\.matches\?'auto':'smooth'\}\)/);
});
