let queueTail:Promise<void>=Promise.resolve();

/** Serialize in-process model calls across tabs and split panes. */
export async function withInferenceSlot<T>(task:()=>Promise<T>,signal?:AbortSignal):Promise<T>{
 const previous=queueTail;
 let release!:()=>void;
 const current=new Promise<void>(resolve=>{release=resolve;});
 queueTail=current;
 let abortListener:(()=>void)|undefined;
 try{
  if(signal){
   if(signal.aborted)throw new DOMException('Inference cancelled while queued.','AbortError');
   const aborted=new Promise<never>((_,reject)=>{abortListener=()=>reject(new DOMException('Inference cancelled while queued.','AbortError'));signal.addEventListener('abort',abortListener,{once:true});});
   await Promise.race([previous,aborted]);
   if(signal.aborted)throw new DOMException('Inference cancelled while queued.','AbortError');
  }else await previous;
 }catch(error){
  void previous.then(release,release);
  throw error;
 }finally{if(signal&&abortListener)signal.removeEventListener('abort',abortListener);}
 try{return await task();}finally{release();}
}
