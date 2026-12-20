export type SplitPaneTabTransferSnapshot<Message>={hasUnsaved:boolean;draft:string;messages:readonly Message[]};
export type SplitPaneTabTransferDisposition='create-tab'|'use-floating-pane'|'keep-existing-tab'|'conflict';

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
