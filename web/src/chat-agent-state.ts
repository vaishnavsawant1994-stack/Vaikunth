export type AgentRequestToken={chatId:string;generation:number};
export type FolderKeyProtectionStatus={key_protection_configured:boolean;protected?:boolean;protected_by_ancestor?:boolean};

export function isCurrentAgentRequest(token:AgentRequestToken,activeChatId:string|undefined,currentGeneration:number):boolean{
  return !!activeChatId&&token.chatId===activeChatId&&token.generation===currentGeneration;
}

export function requiresProtectedTaskExportConfirmation(status:FolderKeyProtectionStatus):boolean{
  return status.key_protection_configured||status.protected===true||status.protected_by_ancestor===true;
}

export function agentPlanningLabel(model:string):string{
  return ['deterministic:explicit-task','deterministic:explicit-note','deterministic:explicit-reminder','deterministic:explicit-calendar-event','deterministic:explicit-project'].includes(model)
    ? 'exact user request (no model inference)'
    : model;
}
