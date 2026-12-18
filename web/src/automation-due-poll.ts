type IntervalScheduler = {
  setInterval(callback: () => void, milliseconds: number): number;
  clearInterval(handle: number): void;
};

const browserScheduler: IntervalScheduler = {
  setInterval: (callback, milliseconds) => window.setInterval(callback, milliseconds),
  clearInterval: handle => window.clearInterval(handle),
};

/** Poll due records while Automation is visible; ignore late responses after unmount. */
export function startAutomationDuePolling<T>(
  load: () => Promise<T>,
  onRecords: (records: T) => void,
  onError: (error: unknown) => void,
  scheduler: IntervalScheduler = browserScheduler,
  intervalMs = 5_000,
): () => void {
  let active = true;
  const poll = () => {
    if (!active) return;
    void load().then(records => {
      if (active) onRecords(records);
    }).catch(error => {
      if (active) onError(error);
    });
  };
  const handle = scheduler.setInterval(poll, intervalMs);
  return () => {
    active = false;
    scheduler.clearInterval(handle);
  };
}
