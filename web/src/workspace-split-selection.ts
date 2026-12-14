export type SplitSelectionTab={chat?:{id:string;meta?:{archived?:boolean;deleted?:boolean}}|null};

/** Open, saved conversations that may occupy split panes in workspace order. */
export function eligibleOpenSplitChatIds(tabs:readonly SplitSelectionTab[],primaryChatId:string):string[]{
 const seen=new Set<string>(),ids:string[]=[];
 for(const tab of tabs){
  const chat=tab.chat;
  if(!chat?.id||chat.id===primaryChatId||chat.meta?.archived||chat.meta?.deleted||seen.has(chat.id))continue;
  seen.add(chat.id);ids.push(chat.id);
 }
 return ids;
}
