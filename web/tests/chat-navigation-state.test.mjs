import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {isChatNavigationBlocked} from '../src/chat-navigation-state.ts';

test('speech playback does not lock chat navigation while saving and capture still do',()=>{
  assert.equal(isChatNavigationBlocked({saving:false,recording:false,captureBusy:false}),false);
  assert.equal(isChatNavigationBlocked({saving:true,recording:false,captureBusy:false}),true);
  assert.equal(isChatNavigationBlocked({saving:false,recording:true,captureBusy:false}),true);
  assert.equal(isChatNavigationBlocked({saving:false,recording:false,captureBusy:true}),true);
  const main=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
  assert.match(main,/isChatNavigationBlocked\(\{saving:savingChat,recording:voice\.recording,captureBusy:voice\.busy\}\)/);
});

test('workspace tab controls remain navigable during cancellable speech playback',()=>{
  const main=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
  assert.match(main,/draggable=\{!savingChat&&!voice\.recording&&!voice\.busy\}/);
  assert.match(main,/disabled=\{savingChat\|\|voice\.recording\|\|voice\.busy\} title=\{tabAccessibleName\}/);
  assert.match(main,/workspace-tab-state-draft/);
  assert.match(main,/workspace-tab-state-running/);
  assert.match(main,/workspace-tab-state-unread/);
  assert.match(main,/aria-label=\{'Close '\+title\} disabled=\{savingChat\|\|voice\.recording\|\|voice\.busy\}/);
});
