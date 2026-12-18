import assert from 'node:assert/strict';
import test from 'node:test';
import { formatStopwatch, initialStopwatch, resetStopwatch, stopwatchElapsed, toggleStopwatch } from '../src/stopwatch.ts';

test('stopwatch measures elapsed time from a monotonic start and pauses without losing time', () => {
  const running = toggleStopwatch(initialStopwatch(), 1000);
  assert.equal(stopwatchElapsed(running, 4750), 3750);
  const paused = toggleStopwatch(running, 5000);
  assert.equal(paused.startedAt, null);
  assert.equal(paused.elapsedMs, 4000);
  assert.equal(stopwatchElapsed(paused, 9000), 4000);
  const resumed = toggleStopwatch(paused, 10_000);
  assert.equal(stopwatchElapsed(resumed, 11_500), 5500);
});

test('reset clears elapsed and running state; invalid clocks are ignored', () => {
  const running = toggleStopwatch(initialStopwatch(), 100);
  assert.deepEqual(toggleStopwatch(running, Number.NaN), running);
  assert.equal(stopwatchElapsed(running, Number.NaN), 0);
  assert.deepEqual(resetStopwatch(), { elapsedMs: 0, startedAt: null });
});

test('display formats hours, minutes, seconds, and tenths', () => {
  assert.equal(formatStopwatch(0), '00:00:00.0');
  assert.equal(formatStopwatch(61_290), '00:01:01.2');
  assert.equal(formatStopwatch(3_661_900), '01:01:01.9');
  assert.equal(formatStopwatch(Number.POSITIVE_INFINITY), '00:00:00.0');
  assert.equal(formatStopwatch(-100), '00:00:00.0');
  assert.equal(stopwatchElapsed({ elapsedMs: 250, startedAt: 500 }, 400), 250);
});
