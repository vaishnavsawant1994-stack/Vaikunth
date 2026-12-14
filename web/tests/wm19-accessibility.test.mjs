import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const css=readFileSync(new URL('../src/styles.css',import.meta.url),'utf8');

test('main workspace exposes visible keyboard focus for form controls and tabs',()=>{
  assert.match(css,/button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,\[role=tab\]:focus-visible\{outline:2px solid #7ed3ff/);
  assert.doesNotMatch(css,/\.composer textarea(?::focus-visible)?\{[^}]*outline:none/);
});

test('main workspace reduces scrolling, animation, and transition motion when requested',()=>{
  assert.match(css,/@media\(prefers-reduced-motion:reduce\)/);
  assert.match(css,/\.app \*, \.app \*::before, \.app \*::after\{[^}]*scroll-behavior:auto!important/);
  assert.match(css,/animation-duration:\.01ms!important/);
  assert.match(css,/transition-duration:\.01ms!important/);
});
