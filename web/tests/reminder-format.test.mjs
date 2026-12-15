import assert from 'node:assert/strict';
import test from 'node:test';
import {reminderRepeatDescription} from '../src/reminder-format.ts';

test('saved reminder cadence is omitted for one-time schedules',()=>{
  assert.equal(reminderRepeatDescription(0),null);
  assert.equal(reminderRepeatDescription(-1),null);
  assert.equal(reminderRepeatDescription(1.5),null);
});

test('saved reminder cadence uses clear singular and plural labels',()=>{
  assert.equal(reminderRepeatDescription(1),'Repeats every day');
  assert.equal(reminderRepeatDescription(7),'Repeats every 7 days');
});
