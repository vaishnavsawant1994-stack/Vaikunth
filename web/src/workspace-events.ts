export const WORKSPACE_RECORDS_CHANGED='vaikunth:records-changed';
const CHANNEL_NAME='vaikunth-workspace-events-v1';
const BRIDGED_DETAIL='__vaikunthCrossWindow';
type ChannelLike=BroadcastChannel;
type ChannelFactory=(name:string)=>BroadcastChannel;

/** Subscribe to a generic invalidation signal without exposing record contents. */
export function subscribeWorkspaceRecordChanges(target:Pick<EventTarget,'addEventListener'|'removeEventListener'>,onChange:()=>void):()=>void{
 target.addEventListener(WORKSPACE_RECORDS_CHANGED,onChange);
 return ()=>target.removeEventListener(WORKSPACE_RECORDS_CHANGED,onChange);
}

/** Publish an empty record-invalidation event; never attach record content. */
export function publishWorkspaceRecordChanges(target?:Pick<EventTarget,'dispatchEvent'>):void{
 const host=target??(typeof window!=='undefined'?window:undefined);
 if(host)host.dispatchEvent(new Event(WORKSPACE_RECORDS_CHANGED));
}

/** Relay only a generic invalidation signal between same-origin Vaikunth windows.
 * Record contents, chat text, credentials, and action payloads never cross this channel.
 */
export function installWorkspaceEventBridge(target?:Window,factory?:ChannelFactory):()=>void{
 const host=target??(typeof window!=='undefined'?window:undefined);
 if(!host)return ()=>{};
 let channel:ChannelLike;
 try{
  const create=factory??(typeof globalThis.BroadcastChannel==='function'?name=>new globalThis.BroadcastChannel(name):undefined);
  if(!create)return ()=>{};
  channel=create(CHANNEL_NAME);
 }catch{return ()=>{};}
 channel.onmessage=event=>{
  const message=event.data as {type?:unknown}|null;
  if(message?.type!==WORKSPACE_RECORDS_CHANGED)return;
  host.dispatchEvent(new CustomEvent(WORKSPACE_RECORDS_CHANGED,{detail:{[BRIDGED_DETAIL]:true}}));
 };
 const relay=(event:Event)=>{
  const detail=(event as CustomEvent).detail as Record<string,unknown>|undefined;
  if(detail?.[BRIDGED_DETAIL]===true)return;
  try{channel.postMessage({type:WORKSPACE_RECORDS_CHANGED});}catch{/* A closed or unavailable peer does not affect the local update. */}
 };
 host.addEventListener(WORKSPACE_RECORDS_CHANGED,relay);
 return ()=>{host.removeEventListener(WORKSPACE_RECORDS_CHANGED,relay);channel.onmessage=null;channel.close();};
}
