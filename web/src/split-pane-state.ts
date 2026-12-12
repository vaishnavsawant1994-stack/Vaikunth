export type SplitPanePreferences={model:string;useContext:boolean};
const key=(chatId:string)=>'vaikunth.split-pane.v1.'+chatId;
export function readSplitPanePreferences(storage:Pick<Storage,'getItem'>,chatId:string):SplitPanePreferences|null{
 try{const raw=storage.getItem(key(chatId));if(!raw)return null;const value=JSON.parse(raw);if(!value||typeof value!=='object'||typeof value.model!=='string'||value.model.length>200||typeof value.useContext!=='boolean')return null;return {model:value.model,useContext:value.useContext};}catch{return null;}
}
export function writeSplitPanePreferences(storage:Pick<Storage,'setItem'>,chatId:string,value:SplitPanePreferences):void{
 try{storage.setItem(key(chatId),JSON.stringify(value));}catch{/* Storage restrictions must not prevent using the split pane. */}
}
export function splitPaneHasUnsavedChanges(messageCount:number,draft:string):boolean{return messageCount>0||draft.trim().length>0;}
export function shouldClearSplitPaneDraft(previousConversationId:string,nextConversationId:string):boolean{return previousConversationId!==nextConversationId;}
