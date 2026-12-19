const CHAT_ID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function detachedChatDockEligible(state:{detachedChatId:string|null;activeChatId:string|null;recoveryEnabled:boolean;recoveryReadyFor:string;hasDraft:boolean;hasEdit:boolean;saving:boolean;requestActive:boolean;queuedRequests:number;messagesUnchanged:boolean}):boolean{
 return !!state.detachedChatId&&state.activeChatId===state.detachedChatId&&(!state.recoveryEnabled||state.recoveryReadyFor===state.detachedChatId)&&!state.hasDraft&&!state.hasEdit&&!state.saving&&!state.requestActive&&state.queuedRequests===0&&state.messagesUnchanged;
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
