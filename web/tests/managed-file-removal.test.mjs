import test from 'node:test';
import assert from 'node:assert/strict';
import {managedFileRemovalConfirmation} from '../src/managed-file-removal.ts';

test('managed file removal confirmation explains record and saved-chat effects',()=>{
  const message=managedFileRemovalConfirmation('design-notes.txt');
  assert.match(message,/Permanently delete design-notes\.txt/);
  assert.match(message,/Knowledge record/);
  assert.match(message,/unlinks it from saved chats/);
});
