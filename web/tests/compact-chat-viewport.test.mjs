import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const css=readFileSync(new URL('../src/styles.css',import.meta.url),'utf8');

test('short windows reserve a nonzero message viewport and keep chat controls reachable',()=>{
  assert.ok(css.includes('@media(max-height:900px)'));
  assert.ok(css.includes('.main>.chat-workspace-tabs{max-height:120px;min-height:40px;flex:0 1 auto;overflow:auto;white-space:normal}'));
  assert.ok(css.includes('.main>.chat-session-bar{max-height:90px;min-height:0;flex:0 1 auto;overflow:auto;align-content:flex-start}'));
  assert.ok(css.includes('.main>.composer-wrap{max-height:200px;min-height:0;flex:0 1 auto;overflow-y:auto}'));
  assert.ok(css.includes('@media(max-height:760px)'));
  assert.ok(css.includes('.main>.chat-workspace-tabs{max-height:80px;min-height:40px;flex:0 1 auto;overflow:auto;white-space:normal}'));
  assert.ok(css.includes('.main>.chat-session-bar{max-height:52px;min-height:0;flex:0 1 auto;overflow:auto;align-content:flex-start}'));
  assert.ok(css.includes('.main>.chat-detail-tabs{display:flex;min-height:40px;max-height:44px;flex:0 0 auto;overflow-x:auto;overflow-y:hidden;white-space:nowrap}'));
  assert.ok(css.includes('.main>.composer-wrap{max-height:170px;min-height:0;flex:0 1 auto;overflow-y:auto}'));
});
