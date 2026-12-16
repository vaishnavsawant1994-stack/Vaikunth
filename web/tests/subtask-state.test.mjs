import test from 'node:test';
import assert from 'node:assert/strict';
import {canCreateSubtask} from '../src/subtask-state.ts';

test('only top-level tasks can offer a one-level subtask action',()=>{
 assert.equal(canCreateSubtask('task'),true);
 assert.equal(canCreateSubtask('task',''),true);
 assert.equal(canCreateSubtask('task','parent-task-id'),false);
 assert.equal(canCreateSubtask('list'),false);
 assert.equal(canCreateSubtask('project'),false);
});
