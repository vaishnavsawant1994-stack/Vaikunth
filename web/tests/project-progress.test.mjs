import test from 'node:test';
import assert from 'node:assert/strict';
import {summarizeProjectTasks} from '../src/project-progress.ts';

test('project progress counts linked completed tasks without hiding open work',()=>{
 assert.deepEqual(summarizeProjectTasks([]),{total:0,completed:0,open:0,percent:0});
 assert.deepEqual(summarizeProjectTasks([{status:'active'},{status:'review'},{status:'done'},{status:'done'}]),{total:4,completed:2,open:2,percent:50});
});
