export type StopwatchState = {
  elapsedMs: number;
  startedAt: number | null;
};

export const initialStopwatch = (): StopwatchState => ({ elapsedMs: 0, startedAt: null });

export function stopwatchElapsed(state: StopwatchState, now: number): number {
  const elapsedMs = Number.isFinite(state.elapsedMs) ? Math.max(0, state.elapsedMs) : 0;
  if (!Number.isFinite(now)) return elapsedMs;
  const delta = state.startedAt === null || !Number.isFinite(state.startedAt) ? 0 : Math.max(0, now - state.startedAt);
  return elapsedMs + delta;
}

export function toggleStopwatch(state: StopwatchState, now: number): StopwatchState {
  if (!Number.isFinite(now)) return state;
  if (state.startedAt !== null) return { elapsedMs: stopwatchElapsed(state, now), startedAt: null };
  return { ...state, startedAt: now };
}

export function resetStopwatch(): StopwatchState {
  return initialStopwatch();
}

export function formatStopwatch(milliseconds: number): string {
  const tenths = Math.floor((Number.isFinite(milliseconds) ? Math.max(0, milliseconds) : 0) / 100);
  const hours = Math.floor(tenths / 36_000);
  const minutes = Math.floor((tenths % 36_000) / 600);
  const seconds = Math.floor((tenths % 600) / 10);
  const fraction = tenths % 10;
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${fraction}`;
}
