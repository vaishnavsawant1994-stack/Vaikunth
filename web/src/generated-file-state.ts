export function canSaveGeneratedResponse(input:{savedConversation:boolean;temporary:boolean;role:string;content:string}):boolean{
  return input.savedConversation&&!input.temporary&&input.role==='assistant'&&!!input.content.trim();
}

export function generatedResponseFilename(messageId:string):string{
  const safeId=messageId.replace(/[^A-Za-z0-9_-]/g,'_').slice(0,32)||'response';
  return `vaikunth-response-${safeId}.md`;
}
