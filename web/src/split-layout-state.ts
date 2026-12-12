const key='vaikunth.chat.split.v1';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export type PersistedSplitLayout={primaryChatId:string;splitChatId:string;ratio:number};

export type SplitRestoreChatState={archived:boolean;deleted:boolean};
export type SplitRestoreProtectionState={key_protection_configured?:boolean;protected?:boolean;protected_by_ancestor?:boolean;unlocked?:boolean};

/** Refuse stale/archived conversations and protected panes unless their key is unlocked. */
export function canRestoreSplitConversation(chat:SplitRestoreChatState,protection?:SplitRestoreProtectionState):boolean{
 if(chat.archived||chat.deleted)return false;
 if(!protection)return true;
 const protectedFolder=!!(protection.key_protection_configured||protection.protected||protection.protected_by_ancestor);
 return !protectedFolder||protection.unlocked===true;
}

export function shouldRestoreSplitLayout(layout:PersistedSplitLayout|null,primaryChatId:string,primaryTemporary:boolean,restoreEnabled:boolean):boolean{
 return restoreEnabled&&!primaryTemporary&&!!layout&&!!primaryChatId&&layout.primaryChatId===primaryChatId&&layout.splitChatId!==primaryChatId;
}

export function readSplitLayout(storage:Pick<Storage,'getItem'>):PersistedSplitLayout|null{
 try{
  const raw=storage.getItem(key);if(!raw)return null;
  const value=JSON.parse(raw) as Partial<PersistedSplitLayout>&{version?:unknown};
  if(value.version!==1||typeof value.primaryChatId!=='string'||!uuid.test(value.primaryChatId)||typeof value.splitChatId!=='string'||!uuid.test(value.splitChatId)||value.primaryChatId===value.splitChatId||typeof value.ratio!=='number'||!Number.isFinite(value.ratio))return null;
  return {primaryChatId:value.primaryChatId,splitChatId:value.splitChatId,ratio:Math.min(70,Math.max(30,value.ratio))};
 }catch{return null;}
}

export function writeSplitLayout(storage:Pick<Storage,'setItem'>,layout:PersistedSplitLayout):boolean{
 if(!uuid.test(layout.primaryChatId)||!uuid.test(layout.splitChatId)||layout.primaryChatId===layout.splitChatId||!Number.isFinite(layout.ratio))return false;
 try{storage.setItem(key,JSON.stringify({version:1,...layout,ratio:Math.min(70,Math.max(30,layout.ratio))}));return true;}catch{return false;}
}

export function clearSplitLayout(storage:Pick<Storage,'removeItem'>):void{
 try{storage.removeItem(key);}catch{/* Storage restrictions must not block the workspace. */}
}
