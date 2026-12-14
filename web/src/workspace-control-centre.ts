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
      // Unsaved tab titles can be derived from the first user message. Never let
      // that derived title leak prompt text into this cross-workspace overview.
      title: tab.chat ? tab.title || 'Untitled conversation' : 'Unsaved Chat',
      conversationId: tab.chat?.id || null,
      model: request.model || tab.meta.preferred_model || 'Default model (runtime selection pending)',
      state,
    });
  };
  if (running) append(running, 'running');
  queued.forEach(request => append(request, 'queued'));
  return rows;
}
