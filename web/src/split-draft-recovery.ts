const prefix='vaikunth.split-draft-recovery-id.v1.';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Use a separate durable draft record for the split composer. The saved
 * conversation ID is the primary-pane draft key, so reusing it would allow one
 * pane to overwrite the other. Only the opaque draft ID is stored in browser
 * storage; the draft body stays in the governed backend recovery store.
 */
export function splitDraftRecoveryId(
  storage:Pick<Storage,'getItem'|'setItem'>,
  chatId:string,
  enabled:boolean,
  createId:()=>string,
):string{
  if(!enabled||!chatId)return '';
  try{
    const storageKey=prefix+chatId;
    const existing=storage.getItem(storageKey)||'';
    if(uuid.test(existing)&&existing!==chatId)return existing;
    const created=createId();
    if(!uuid.test(created)||created===chatId)return '';
    storage.setItem(storageKey,created);
    return created;
  }catch{return '';}
}

export function clearSplitDraftRecoveryId(storage:Pick<Storage,'removeItem'>,chatId:string):void{
  if(!chatId)return;
  try{storage.removeItem(prefix+chatId);}catch{/* Restricted storage must not prevent chat use. */}
}

export function splitDraftRecoveryAllowed(enabled:boolean,protectedFolder:boolean,unlocked:boolean):boolean{
  return enabled&&(!protectedFolder||unlocked);
}

export function splitFolderIsProtected(status:{key_protection_configured:boolean;protected?:boolean;protected_by_ancestor?:boolean}):boolean{
  return status.key_protection_configured||status.protected===true||status.protected_by_ancestor===true;
}

export function shouldPersistSplitDraft(state:{enabled:boolean;ready:boolean;pending:boolean;needsReview:boolean;draftId:string}):boolean{
  return state.enabled&&state.ready&&!state.pending&&!state.needsReview&&!!state.draftId;
}
