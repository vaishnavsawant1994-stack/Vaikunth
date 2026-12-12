/** Assistant provenance uses the assistant's canonical zero-based message index. */
export function queuedAssistantProvenanceIndex(historyTotal:number,hasSavedConversation:boolean,nextMessageCount:number):number{
  return hasSavedConversation?historyTotal+1:nextMessageCount;
}
