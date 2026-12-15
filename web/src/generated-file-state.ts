export function canSaveGeneratedResponse(input:{savedConversation:boolean;temporary:boolean;role:string;content:string}):boolean{
  return input.savedConversation&&!input.temporary&&input.role==='assistant'&&!!input.content.trim();
}

export function generatedResponseFilename(messageId:string):string{
  const safeId=messageId.replace(/[^A-Za-z0-9_-]/g,'_').slice(0,32)||'response';
  return `vaikunth-response-${safeId}.md`;
}

export function generatedAttachmentScope(status:unknown):'managed'|'private'{
  if(!status||typeof status!=='object')throw Error('Could not verify this folder’s attachment protection status.');
  const value=status as {key_protection_configured?:unknown;protected?:unknown;protected_by_ancestor?:unknown;unlocked?:unknown};
  if(typeof value.key_protection_configured!=='boolean'||typeof value.protected!=='boolean'||typeof value.protected_by_ancestor!=='boolean'||typeof value.unlocked!=='boolean'){
    throw Error('Could not verify this folder’s attachment protection status.');
  }
  const isPrivate=value.key_protection_configured||value.protected||value.protected_by_ancestor;
  if(isPrivate&&!value.unlocked)throw Error('Unlock this protected folder before saving a response as a private attachment.');
  return isPrivate?'private':'managed';
}
