export type AgentRequestToken={chatId:string;generation:number};

export function isCurrentAgentRequest(token:AgentRequestToken,activeChatId:string|undefined,currentGeneration:number):boolean{
  return !!activeChatId&&token.chatId===activeChatId&&token.generation===currentGeneration;
}
