const CHAT_ID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function restoreDetachedChats(
  chatIds:string[],
  open:(chatId:string)=>Promise<unknown>,
):Promise<string[]>{
  const failed:string[]=[];
  const seen=new Set<string>();
  for(const chatId of chatIds){
    if(!CHAT_ID.test(chatId))continue;
    const normalized=chatId.toLowerCase();
    if(seen.has(normalized)||seen.size>=8)continue;
    seen.add(normalized);
    try{await open(normalized);}
    catch{failed.push(normalized);}
  }
  return failed;
}
