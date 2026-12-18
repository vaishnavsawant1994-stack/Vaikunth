import assert from 'node:assert/strict';
import test from 'node:test';
import { FOCUS_TIMER_PRESETS, focusTimerRecord } from '../src/focus-timer.ts';

test('focus presets create ordinary canonical automation timers', () => {
  const now = Date.parse('2026-12-18T10:00:00.000Z');
  for (const preset of FOCUS_TIMER_PRESETS) {
    const record = focusTimerRecord(preset.minutes, now);
    assert.equal(record.module, 'automation');
    assert.equal(record.kind, 'timer');
    assert.equal(record.status, 'active');
    assert.equal(record.repeat_days, 0);
    assert.equal(Date.parse(record.due), now + preset.minutes * 60_000);
    assert.match(record.title, /Focus timer/);
  }
});

test('custom focus timer duration is bounded to one through 180 whole minutes', () => {
  assert.equal(focusTimerRecord(1, 0).due, '1970-01-01T00:01:00.000Z');
  assert.equal(focusTimerRecord(180, 0).due, '1970-01-01T03:00:00.000Z');
  for (const minutes of [0, -1, 1.5, 181, Number.NaN]) {
    assert.throws(() => focusTimerRecord(minutes, 0), /1 to 180 whole minutes/);
  }
  assert.throws(() => focusTimerRecord(25, Number.NaN), /start time is invalid/);
  assert.throws(() => focusTimerRecord(25, Number.MAX_VALUE), /outside the supported date range/);
});
