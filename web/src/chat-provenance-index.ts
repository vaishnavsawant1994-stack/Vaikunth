/** Assistant provenance uses the assistant's canonical zero-based message index. */
export function queuedAssistantProvenanceIndex(historyTotal:number,hasSavedConversation:boolean,nextMessageCount:number):number{
  return hasSavedConversation?historyTotal+1:nextMessageCount;
}

/** Add provider metadata for assistant messages being appended to canonical history. */
export function appendAssistantProvenance(provenance:Record<string,{provider:string;model:string}>,messages:Array<{role:string;provider?:string;model?:string}>,offset:number):Record<string,{provider:string;model:string}>{
  const next={...provenance};
  messages.forEach((message,index)=>{
    if(message.role==='assistant'&&message.provider?.trim()&&message.model?.trim())next[String(offset+index)]={provider:message.provider,model:message.model};
  });
  return next;
}
