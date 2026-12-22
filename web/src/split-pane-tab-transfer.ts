export type SplitPaneTabTransferSnapshot<Message>={hasUnsaved:boolean;draft:string;messages:readonly Message[]};
export type SplitPaneTabTransferDisposition='create-tab'|'use-floating-pane'|'keep-existing-tab'|'conflict';
export type FloatingPaneTransferState={requestActive:boolean;saving:boolean;paging:boolean;hasUnsentMessages:boolean};

/** Keep the source pane authoritative until requests and persistence work settle. */
export function floatingPaneCanMoveToTab(state:Pick<FloatingPaneTransferState,'requestActive'|'saving'|'paging'>):boolean{
 return !state.requestActive&&!state.saving&&!state.paging;
}

export type FloatingPaneTabMoveAction='move'|'queue'|'cancel-queued'|'blocked';
/** Keep inference in its owning pane, then transfer only after request/persistence state settles. */
export function floatingPaneTabMoveAction(state:{requestActive:boolean;saving:boolean;paging:boolean;queued:boolean;failed?:boolean}):FloatingPaneTabMoveAction{
 if(state.saving||state.paging)return 'blocked';
 if(state.requestActive)return state.queued?'cancel-queued':'queue';
 if(state.queued&&state.failed)return 'cancel-queued';
 return 'move';
}

/** Merge the bounded visible history with unsaved rows, preferring the unsaved version by stable ID. */
export function mergeSplitPaneTransferMessages<Message extends {id?:string}>(loaded:readonly Message[],unsaved:readonly Message[]):Message[]{
 const result=[...loaded],indexes=new Map<string,number>();
 result.forEach((message,index)=>{if(message.id)indexes.set(message.id,index);});
 for(const message of unsaved){
  if(!message.id){result.push(message);continue;}
  const index=indexes.get(message.id);
  if(index===undefined){indexes.set(message.id,result.length);result.push(message);}else result[index]=message;
 }
 return result;
}

/** Preserve the loaded canonical page separately from the pane's unsaved append rows. */
export function splitPaneSavedMessages<Message extends {id?:string}>(loaded:readonly Message[],unsaved:readonly Message[]):Message[]{
 const unsavedIds=new Set(unsaved.map(message=>message.id).filter((id):id is string=>!!id));
 return loaded.filter(message=>!message.id||!unsavedIds.has(message.id));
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
