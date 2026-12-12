/** Prevent saved request records from rendering outside their owning conversation. */
export function requestHistoryMatchesChat(historyChatId:string,activeChatId:string):boolean{
  return !!activeChatId&&historyChatId===activeChatId;
}
