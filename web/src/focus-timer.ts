export const FOCUS_TIMER_PRESETS = [
  { label: 'Focus - 25 min', minutes: 25 },
  { label: 'Focus - 50 min', minutes: 50 },
  { label: 'Short break - 5 min', minutes: 5 },
] as const;

export type FocusTimerRecord = {
  module: 'automation';
  kind: 'timer';
  title: string;
  content: string;
  tags: string;
  status: 'active';
  due: string;
  repeat_days: 0;
  parent_id: '';
  project_id: '';
};

/** Build a canonical countdown record for a user-started focus session. */
export function focusTimerRecord(minutes: number, now = Date.now()): FocusTimerRecord {
  if (!Number.isInteger(minutes) || minutes < 1 || minutes > 180) {
    throw new Error('Focus timer duration must be from 1 to 180 whole minutes.');
  }
  if (!Number.isFinite(now)) throw new Error('Focus timer start time is invalid.');
  const dueTime = new Date(now + minutes * 60_000);
  if (!Number.isFinite(dueTime.getTime())) throw new Error('Focus timer due time is outside the supported date range.');
  return {
    module: 'automation',
    kind: 'timer',
    title: `Focus timer - ${minutes} min`,
    content: `Focus session countdown for ${minutes} minutes.`,
    tags: 'focus',
    status: 'active',
    due: dueTime.toISOString(),
    repeat_days: 0,
    parent_id: '',
    project_id: '',
  };
}
