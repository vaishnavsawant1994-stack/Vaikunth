const CHAT_ID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function canDetachSavedChat(state:{chatId:string|null;temporary:boolean;folderId:string;projectId:string;taskId:string;archived:boolean;deleted:boolean;editing:boolean;hasUnsavedChanges:boolean;saving:boolean;requestActive:boolean;queuedRequests:number}):boolean{
 return !!state.chatId&&!state.temporary&&!state.folderId&&!state.projectId&&!state.taskId&&!state.archived&&!state.deleted&&!state.editing&&!state.hasUnsavedChanges&&!state.saving&&!state.requestActive&&state.queuedRequests===0;
}

export function detachedChatDockEligible(state:{detachedChatId:string|null;activeChatId:string|null;recoveryEnabled:boolean;recoveryReadyFor:string;hasEdit:boolean;saving:boolean;requestActive:boolean;queuedRequests:number;messagesUnchanged:boolean}):boolean{
 return !!state.detachedChatId&&state.activeChatId===state.detachedChatId&&(!state.recoveryEnabled||state.recoveryReadyFor===state.detachedChatId)&&!state.hasEdit&&!state.saving&&!state.requestActive&&state.queuedRequests===0&&state.messagesUnchanged;
}

/** Keep two distinct unsaved composers in separate views of the same canonical Chat. */
export function dockedDraftsConflict(existingDraft:string,transferredDraft:string):boolean{
 return !!existingDraft.trim()&&!!transferredDraft.trim()&&existingDraft!==transferredDraft;
}

export async function restoreDetachedChats(
  chatIds:string[],
  open:(chatId:string)=>Promise<unknown>,
):Promise<string[]>{
  const failed:string[]=[];
  const seen=new Set<string>();
  for(const chatId of chatIds){
    if(!CHAT_ID.test(chatId))continue;
    const normalized=chatId.toLowerCase();
    if(seen.has(normalized)||seen.size>=8)continue;
    seen.add(normalized);
    try{await open(normalized);}
    catch{failed.push(normalized);}
  }
  return failed;
}
