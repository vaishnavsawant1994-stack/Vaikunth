import assert from 'node:assert/strict';
import test from 'node:test';
import { startAutomationDuePolling } from '../src/automation-due-poll.ts';

function controlledScheduler() {
  let tick;
  let cleared;
  return {
    scheduler: {
      setInterval(callback, milliseconds) {
        assert.equal(milliseconds, 5_000);
        tick = callback;
        return 17;
      },
      clearInterval(handle) {
        cleared = handle;
      },
    },
    fire() { tick?.(); },
    cleared: () => cleared,
  };
}

test('due polling updates the view on schedule and stops cleanly', async () => {
  const timer = controlledScheduler();
  const records = [];
  const errors = [];
  let calls = 0;
  const stop = startAutomationDuePolling(async () => {
    calls += 1;
    return [{ id: 'qa-timer', status: 'active' }];
  }, rows => records.push(rows), error => errors.push(error), timer.scheduler);

  timer.fire();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(calls, 1);
  assert.deepEqual(records, [[{ id: 'qa-timer', status: 'active' }]]);
  assert.deepEqual(errors, []);

  stop();
  timer.fire();
  assert.equal(timer.cleared(), 17);
  assert.equal(calls, 1);
});

test('a pending due response and error cannot update an unmounted screen', async () => {
  const timer = controlledScheduler();
  const records = [];
  const errors = [];
  let resolveLoad;
  const stop = startAutomationDuePolling(() => new Promise(resolve => { resolveLoad = resolve; }), rows => records.push(rows), error => errors.push(error), timer.scheduler);

  timer.fire();
  stop();
  resolveLoad([{ id: 'late' }]);
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(records, []);
  assert.deepEqual(errors, []);
});
