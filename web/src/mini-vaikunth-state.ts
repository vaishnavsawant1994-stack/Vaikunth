export type MiniInferenceMessage={role:'user'|'assistant';content:string};
export type MiniStoredMessage=MiniInferenceMessage&{id?:string};

/** A saved Mini Chat can become dirty again after a later manual-save message. */
export function miniMessagesChanged(current:MiniStoredMessage[],saved:MiniStoredMessage[]){
 if(current.length!==saved.length)return true;
 return current.some((message,index)=>message.id!==saved[index]?.id||message.role!==saved[index]?.role||message.content!==saved[index]?.content);
}

/** A compact chat never sends stored history, linked context, or cloud routing. */
export function miniInferencePayload(args:{messages:MiniInferenceMessage[];requestId:string;userMessageId:string;model:string;autoSave:boolean;chatId?:string}){
 return {
  messages:args.messages.slice(-40).map(({role,content})=>({role,content})),
  request_id:args.requestId,
  user_message_id:args.userMessageId,
  workspace_chat_id:args.autoSave?(args.chatId||''):'',
  workspace_folder_id:'',
  use_local_context:false,
  local_only:true,
  auto_select_local_model:false,
  local_model:args.model,
 };
}

export function miniCloseNeedsConfirmation(draft:string,messagesChanged:boolean){
 return !!draft.trim()||messagesChanged;
}
