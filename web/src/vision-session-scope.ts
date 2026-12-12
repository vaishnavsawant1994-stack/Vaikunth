/** Identifies the conversation scope that owns transient Vision input and results. */
export function visionSessionScopeKey(tabId:string,conversationId:string,temporary:boolean,protectedChat:boolean):string{
  return JSON.stringify([tabId,conversationId,temporary,protectedChat]);
}
