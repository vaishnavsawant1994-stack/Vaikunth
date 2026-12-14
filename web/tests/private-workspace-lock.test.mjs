import test from 'node:test';
import assert from 'node:assert/strict';
import {lockedFolderTabIds} from '../src/private-workspace-lock.ts';

test('locking a folder invalidates saved and unsaved scoped tab content but preserves unrelated and Temporary tabs',()=>{
  const tabs=[
    {id:'saved-private',chat:{id:'chat-a',meta:{folder:'private-root'}},meta:{folder:''}},
    {id:'unsaved-private',chat:null,meta:{folder:'private-child'}},
    {id:'public',chat:{id:'chat-b',meta:{folder:'public-folder'}},meta:{folder:'public-folder'}},
    {id:'temporary',temporary:true,chat:null,meta:{folder:'private-root'}},
    {id:'unscoped',chat:{id:'chat-c',meta:{folder:''}},meta:{folder:''}},
  ];
  assert.deepEqual([...lockedFolderTabIds(tabs,new Set(['private-root','private-child']))],['saved-private','unsaved-private']);
});
