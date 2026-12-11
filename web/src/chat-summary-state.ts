export type SummaryRequestToken={chatId:string;generation:number};

/** Stale summary responses must never update the newly selected conversation. */
export function isCurrentSummaryRequest(token:SummaryRequestToken,activeChatId:string|undefined,currentGeneration:number):boolean{
  return !!token.chatId&&token.chatId===activeChatId&&token.generation===currentGeneration;
}
