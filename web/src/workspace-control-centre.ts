export type ControlCentreTab = {
  id: string;
  title: string;
  chat: { id: string } | null;
  meta: { preferred_model?: string };
};

export type ControlCentreRequestInput = {
  requestId: string;
  tabId: string;
  model?: string;
};

export type ControlCentreRequestRow = {
  requestId: string;
  tabId: string;
  title: string;
  conversationId: string | null;
  model: string;
  state: 'running' | 'queued';
};

export type ControlCentreHistoryRow = {
  requestId: string;
  tabId: string;
  conversationId: string | null;
  state: 'completed' | 'failed' | 'cancelled';
  model: string;
  provider: string;
  durationMs: number;
  updatedAt: number;
};

/** Keep only bounded, content-free session telemetry for the Control Centre. */
export function appendControlCentreHistory(
  history: readonly ControlCentreHistoryRow[],
  row: ControlCentreHistoryRow,
  limit = 20,
): ControlCentreHistoryRow[] {
  if (!row.requestId || !Number.isFinite(row.durationMs) || row.durationMs < 0) return [...history];
  const boundedLimit = Math.max(1, Math.min(100, Math.floor(limit)));
  return [...history.filter(item => item.requestId !== row.requestId), row].slice(-boundedLimit);
}

/** Build content-free request rows. Never copy prompt or response text into the Control Centre. */
export function controlCentreRequestRows(
  running: ControlCentreRequestInput | null,
  queued: readonly ControlCentreRequestInput[],
  tabs: readonly ControlCentreTab[],
): ControlCentreRequestRow[] {
  const byId = new Map(tabs.map(tab => [tab.id, tab]));
  const rows: ControlCentreRequestRow[] = [];
  const append = (request: ControlCentreRequestInput, state: ControlCentreRequestRow['state']) => {
    const tab = byId.get(request.tabId);
    if (!tab || !request.requestId) return;
    rows.push({
      requestId: request.requestId,
      tabId: request.tabId,
      // Titles are user-controlled and can quote a prompt or summary. Keep this
      // cross-workspace overview content-free and identify saved chats by ID.
      title: tab.chat ? `Saved Chat ${tab.chat.id.slice(0, 8)}` : 'Unsaved Chat',
      conversationId: tab.chat?.id || null,
      model: request.model || tab.meta.preferred_model || 'Default model (runtime selection pending)',
      state,
    });
  };
  if (running) append(running, 'running');
  queued.forEach(request => append(request, 'queued'));
  return rows;
}
