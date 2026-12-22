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
  provider?: string;
  startedAt?: number;
  queuedAt?: number;
};

export type ControlCentreRequestRow = {
  requestId: string;
  tabId: string;
  title: string;
  conversationId: string | null;
  model: string;
  provider: string;
  durationMs: number;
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
  context: ControlCentreContextReceipt;
  retryEligibility?: 'checking' | 'eligible' | 'not eligible' | 'unknown';
};

export type ControlCentreContextReceipt={
  retrieval:string;
  windowMessages:number|null;
  profileIncluded:boolean;
  citations:Array<{id:string;title:string;kind:string}>;
};

export type ControlCentreResourceState={ai:{selected?:{provider?:string;model?:string};ollama_online?:boolean;local_readiness?:{selected_model_installed?:boolean;selected_model_fits_memory?:boolean};scheduler?:{limit?:number;active?:number;queued?:number}}};

/** Explain deterministic local runtime blockers without probing or invoking a model. */
export function controlCentreResourceWarnings(snapshot:ControlCentreResourceState|null):string[]{
 if(!snapshot)return [];
 const ai=snapshot.ai,selected=ai.selected,warnings:string[]=[];
 if(selected?.provider==='local'&&!ai.ollama_online)warnings.push('Ollama is offline. Local inference is unavailable; Vaikunth will not switch to cloud AI automatically.');
 else if(selected?.provider==='local'&&ai.ollama_online&&ai.local_readiness?.selected_model_installed===false)warnings.push(`Selected local model ${selected.model||'(unnamed)'} is not installed. Install it or select an available model.`);
 else if(selected?.provider==='local'&&ai.ollama_online&&ai.local_readiness?.selected_model_fits_memory===false)warnings.push(`Selected local model ${selected.model||'(unnamed)'} does not fit the current measured memory budget. Choose a smaller installed model or use automatic local selection.`);
 const scheduler=ai.scheduler;
 if(scheduler&&Number.isFinite(scheduler.limit)&&Number(scheduler.limit)>0&&Number(scheduler.active||0)+Number(scheduler.queued||0)>=Number(scheduler.limit))warnings.push('Local inference capacity is full. New requests will wait for a scheduler slot.');
 return warnings;
}

/** Retain only a small, plain-text receipt; model input and output are never included. */
export function controlCentreContextReceipt(value:unknown):ControlCentreContextReceipt{
  const source=value&&typeof value==='object'?value as Record<string,unknown>:{};
  const raw=Array.isArray(source.context_citations)?source.context_citations:[];
  const citations=raw.slice(0,8).flatMap(item=>{
    if(!item||typeof item!=='object')return[];
    const row=item as Record<string,unknown>;
    return [{id:typeof row.id==='string'?row.id.slice(0,160):'',title:typeof row.title==='string'?row.title.slice(0,160):'Untitled source',kind:typeof row.kind==='string'?row.kind.slice(0,64):'reference'}];
  });
  return {
    retrieval:typeof source.context_retrieval==='string'?source.context_retrieval.slice(0,48):'none',
    windowMessages:Number.isInteger(source.context_window_messages)&&Number(source.context_window_messages)>=0?Number(source.context_window_messages):null,
    profileIncluded:source.context_profile_included===true,
    citations,
  };
}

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
  now = Date.now(),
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
      provider:request.provider||'Provider selection pending',
      durationMs:Number.isFinite(state==='running'?request.startedAt:request.queuedAt)?Math.max(0,now-(state==='running'?request.startedAt!:request.queuedAt!)):0,
      state,
    });
  };
  if (running) append(running, 'running');
  queued.forEach(request => append(request, 'queued'));
  return rows;
}
