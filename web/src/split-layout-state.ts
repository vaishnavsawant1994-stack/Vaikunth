const key='vaikunth.chat.split.v1';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export type PersistedSplitLayout={primaryChatId:string;splitChatId:string;splitChatIds?:string[];ratio:number;floatingPanes?:Record<string,{x:number;y:number;width:number;height:number}>};

export function splitLayoutIds(layout:PersistedSplitLayout):string[]{
 const ids=layout.splitChatIds?.length?layout.splitChatIds:[layout.splitChatId];
 return [...new Set(ids)].filter(id=>uuid.test(id)&&id!==layout.primaryChatId).slice(0,8);
}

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
  const splitChatIds=Array.isArray(value.splitChatIds)?[...new Set(value.splitChatIds.filter((id):id is string=>typeof id==='string'&&uuid.test(id)&&id!==value.primaryChatId))].slice(0,8):undefined;
  const splitChatId=typeof value.splitChatId==='string'&&uuid.test(value.splitChatId)?value.splitChatId:splitChatIds?.[0];
  if(!splitChatId)return null;
  const eligibleIds=new Set(splitChatIds||[splitChatId]);
  const floatingPanes:NonNullable<PersistedSplitLayout['floatingPanes']>={};
  if(value.floatingPanes&&typeof value.floatingPanes==='object'&&!Array.isArray(value.floatingPanes))for(const [id,geometry] of Object.entries(value.floatingPanes).slice(0,8)){
   if(!eligibleIds.has(id)||!geometry||![geometry.x,geometry.y,geometry.width,geometry.height].every(n=>typeof n==='number'&&Number.isFinite(n)))continue;
   floatingPanes[id]={x:Math.max(0,Math.min(10000,geometry.x)),y:Math.max(0,Math.min(10000,geometry.y)),width:Math.max(320,Math.min(5000,geometry.width)),height:Math.max(280,Math.min(5000,geometry.height))};
  }
  const result={primaryChatId:value.primaryChatId,splitChatId,ratio:Math.min(70,Math.max(30,value.ratio)),...(Object.keys(floatingPanes).length?{floatingPanes}:{})};
  return splitChatIds&&splitChatIds.length>1?{...result,splitChatIds}:result;
 }catch{return null;}
}

export function writeSplitLayout(storage:Pick<Storage,'setItem'>,layout:PersistedSplitLayout):boolean{
 const ids=splitLayoutIds(layout);
 if(!uuid.test(layout.primaryChatId)||!ids.length||ids.length!==(layout.splitChatIds?.length||1)||!Number.isFinite(layout.ratio))return false;
 const floatingPanes:NonNullable<PersistedSplitLayout['floatingPanes']>={};
 for(const id of ids){const geometry=layout.floatingPanes?.[id];if(!geometry||![geometry.x,geometry.y,geometry.width,geometry.height].every(n=>Number.isFinite(n)))continue;floatingPanes[id]={x:Math.max(0,Math.min(10000,geometry.x)),y:Math.max(0,Math.min(10000,geometry.y)),width:Math.max(320,Math.min(5000,geometry.width)),height:Math.max(280,Math.min(5000,geometry.height))};}
 try{storage.setItem(key,JSON.stringify({version:1,...layout,splitChatId:ids[0],splitChatIds:ids,ratio:Math.min(70,Math.max(30,layout.ratio)),...(Object.keys(floatingPanes).length?{floatingPanes}:{})}));return true;}catch{return false;}
}

export function clearSplitLayout(storage:Pick<Storage,'removeItem'>):void{
 try{storage.removeItem(key);}catch{/* Storage restrictions must not block the workspace. */}
}
