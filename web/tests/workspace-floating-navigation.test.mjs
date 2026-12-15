import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const main=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
const css=readFileSync(new URL('../src/styles.css',import.meta.url),'utf8');

test('dashboard navigation keeps eligible floating split views in the existing keyed component tree',()=>{
  assert.ok(main.includes("(page!=='chat'?\x22 workspace-floating-only\x22:\x22\x22)"));
  assert.ok(main.includes("hidden={page!=='chat'&&(compact||!splitChatIds.some(id=>!!floatingSplitPanes[id]))}"));
  assert.ok(main.includes('splitChatIds.map((paneId,index)=><div key={paneId} className="workspace-split-item">'));
  assert.ok(main.includes("focusMode={page==='chat'&&splitFocus}"));
  assert.ok(css.includes('.chat-workspace-layout.workspace-floating-only:not([hidden]){display:contents!important}'));
  assert.ok(css.includes('.chat-workspace-layout.workspace-floating-only[hidden]{display:none!important}'));
  assert.ok(css.includes('.workspace-floating-only>.workspace-split-item>.split-chat-pane:not(.floating){display:none!important}'));
});

test('dashboard floating dock returns to Chat without bypassing navigation guards',()=>{
  assert.ok(main.includes("if(page==='chat')return true;"));
  assert.ok(main.includes("if(navigationBlocked){setSavedNotice('Finish the active capture or save before returning to Chat.');return false;}"));
  assert.ok(main.includes("navigate('chat');return true;"));
  assert.ok(main.includes('function dockSplitPane(id:string){if(!showChatForFloatingAction())return false;'));
  assert.ok(main.includes('if(!dockSplitPane(id))return;setWorkspacePanelOrder(order);'));
});
