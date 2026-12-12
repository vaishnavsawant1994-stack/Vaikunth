import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const main=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
const split=readFileSync(new URL('../src/split-chat-pane.tsx',import.meta.url),'utf8');

test('main virtual history exposes absolute positions and the full conversation size',()=>{
  assert.match(main,/className="conversation" ref=\{virtualList\} role="list" aria-label="Conversation messages"/);
  assert.match(main,/role="listitem" data-message-id=\{m\.id\|\|undefined\} aria-posinset=\{historyOffset\+i\+1\} aria-setsize=\{historyTotal\}/);
});

test('split virtual history exposes absolute positions and the full conversation size',()=>{
  assert.match(split,/className="split-pane-virtual-list" ref=\{virtualList\} role="list" aria-label="Split conversation messages"/);
  assert.match(split,/role="listitem" aria-posinset=\{offset\+i\+1\} aria-setsize=\{total\}/);
});
