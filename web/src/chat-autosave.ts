export function shouldCreateInactiveOriginChat(hasSavedChat:boolean,originIsActive:boolean):boolean{
  return !hasSavedChat&&!originIsActive;
}

export function shouldPersistFirstMessageBeforeInference(autoSave:boolean,temporary:boolean,hasSavedChat:boolean):boolean{
  return autoSave&&!temporary&&!hasSavedChat;
}

export function unsavedChatAutosavePayload<TMessage,TMeta>(title:string,messages:TMessage[],meta:TMeta,requestId:string){
  return{title,messages,meta,idempotency_key:requestId};
}
