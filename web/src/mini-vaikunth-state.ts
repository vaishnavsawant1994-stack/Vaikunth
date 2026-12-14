export type MiniInferenceMessage={role:'user'|'assistant';content:string};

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

export function miniCloseNeedsConfirmation(draft:string,messageCount:number,savedChat:boolean){
 return !!draft.trim()||(messageCount>0&&!savedChat);
}
