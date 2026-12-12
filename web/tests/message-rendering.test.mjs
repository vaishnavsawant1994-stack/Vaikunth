import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

test('bounded chat and split messages use browser-assisted offscreen rendering without hiding their nodes',()=>{
  const css=readFileSync(new URL('../src/styles.css',import.meta.url),'utf8');
  assert.match(css,/@supports\s*\(content-visibility:\s*auto\)/);
  assert.match(css,/\.turn\s*,\s*\.split-pane-message\s*\{[^}]*content-visibility:\s*auto/);
  assert.match(css,/contain-intrinsic-size:\s*auto\s+12rem/);
  assert.doesNotMatch(css,/\.turn\s*,\s*\.split-pane-message\s*\{[^}]*display:\s*none/);
});
