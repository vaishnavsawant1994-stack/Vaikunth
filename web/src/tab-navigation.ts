export type WorkspaceTabKey='ArrowLeft'|'ArrowRight'|'Home'|'End';

export function workspaceTabTabIndex(selected:boolean):0|-1{
 return selected?0:-1;
}

export function workspaceTabIndex(current:number,count:number,key:WorkspaceTabKey):number{
 if(!Number.isInteger(count)||count<1)return -1;
 if(key==='Home')return 0;
 if(key==='End')return count-1;
 const index=Number.isInteger(current)?current:0;
 return ((index+(key==='ArrowRight'?1:-1))%count+count)%count;
}

export function workspaceTabAfterClose(closedIndex:number,remainingCount:number):number{
 if(!Number.isInteger(closedIndex)||closedIndex<0||!Number.isInteger(remainingCount)||remainingCount<1)return -1;
 return Math.min(Math.max(0,closedIndex-1),remainingCount-1);
}

export function workspaceTabFocusIndex(selectedIndex:number,remainingCount:number):number{
 if(!Number.isInteger(selectedIndex)||!Number.isInteger(remainingCount)||remainingCount<1||selectedIndex<0||selectedIndex>=remainingCount)return -1;
 return selectedIndex;
}

export function existingConversationTabIndex<T extends {chat?:{id:string}|null}>(tabs:readonly T[],chatId:string):number{
 if(!chatId)return -1;
 return tabs.findIndex(tab=>tab.chat?.id===chatId);
}
