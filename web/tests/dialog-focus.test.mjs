import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const source=(path)=>readFileSync(new URL(path,import.meta.url),'utf8');
const hook=source('../src/dialog-focus.ts');

test('shared source dialogs trap Tab, handle Escape, and return focus to the opener',()=>{
  assert.match(hook,/document\.addEventListener\('keydown',contain,true\)/);
  assert.match(hook,/event\.key==='Escape'[\s\S]*close\.current\(\)/);
  assert.match(hook,/event\.shiftKey[\s\S]*last\.focus\(\)/);
  assert.match(hook,/!element\.contains\(active\)[\s\S]*first\.focus\(\)/);
  assert.match(hook,/previous\?\.isConnected\)previous\.focus\(\)/);
});

test('both primary and split source pickers use the shared focus trap',()=>{
  for(const path of ['../src/main.tsx','../src/split-chat-pane.tsx']){
    const app=source(path);
    assert.match(app,/useDialogFocusTrap\(sourcePickerOpen/);
    assert.match(app,/ref=\{sourceDialog\} tabIndex=\{-1\} className="workspace-source-dialog"/);
  }
});

test('private attachment previews trap focus while media is open',()=>{
  const files=source('../src/private-chat-files.tsx');
  assert.match(files,/if\(!active\|\|!active\.meta\.folder\)return;/);
  assert.match(files,/useDialogFocusTrap<HTMLDivElement>\(Boolean\(preview\),\(\)=>setPreview\(null\)\)/);
  assert.match(files,/<div ref=\{previewDialog\} tabIndex=\{-1\} role="dialog" aria-modal="true"/);
});

test('dialog focus order includes native media and iframe preview controls',()=>{
  assert.match(hook,/audio\[controls\],video\[controls\],iframe:not\(\[tabindex="-1"\]\)/);
  const files=source('../src/private-chat-files.tsx');
  assert.match(files,/<audio controls src=\{preview\.url\}/);
  assert.match(files,/<video controls src=\{preview\.url\}/);
  assert.match(files,/<iframe title=\{.*?\} src=\{preview\.url\} sandbox=""/);
});
