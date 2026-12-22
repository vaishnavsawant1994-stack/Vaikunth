export type SplitPaneTabTransferSnapshot<Message>={hasUnsaved:boolean;draft:string;messages:readonly Message[]};
export type SplitPaneTabTransferDisposition='create-tab'|'use-floating-pane'|'keep-existing-tab'|'conflict';
export type FloatingPaneTransferState={requestActive:boolean;saving:boolean;paging:boolean;hasUnsentMessages:boolean};

/** Keep the source pane authoritative until requests and persistence work settle. */
export function floatingPaneCanMoveToTab(state:Pick<FloatingPaneTransferState,'requestActive'|'saving'|'paging'>):boolean{
 return !state.requestActive&&!state.saving&&!state.paging;
}

export type FloatingPaneTabMoveAction='move'|'queue'|'cancel-queued'|'blocked';
/** Keep inference in its owning pane, then transfer only after request/persistence state settles. */
export function floatingPaneTabMoveAction(state:{requestActive:boolean;saving:boolean;paging:boolean;queued:boolean}):FloatingPaneTabMoveAction{
 if(state.saving||state.paging)return 'blocked';
 if(state.requestActive)return state.queued?'cancel-queued':'queue';
 return 'move';
}

/** Native detach additionally requires canonical messages to be saved first. */
export function floatingPaneCanDetach(state:FloatingPaneTransferState):boolean{
 return floatingPaneCanMoveToTab(state)&&!state.hasUnsentMessages;
}

/** Reuse the canonical open tab when possible and refuse to overwrite two divergent unsaved views. */
export function splitPaneTabTransferDisposition<Message>(
  existing:SplitPaneTabTransferSnapshot<Message>|null,
  incoming:SplitPaneTabTransferSnapshot<Message>,
):SplitPaneTabTransferDisposition{
  if(!existing)return 'create-tab';
  if(existing.hasUnsaved&&incoming.hasUnsaved){
    return existing.draft===incoming.draft&&JSON.stringify(existing.messages)===JSON.stringify(incoming.messages)
      ?'keep-existing-tab':'conflict';
  }
  return existing.hasUnsaved?'keep-existing-tab':'use-floating-pane';
}
