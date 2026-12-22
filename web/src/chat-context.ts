export type ContextCitation={id?:string;title?:string;kind?:string};
export type RelatedMessageTarget={chatId:string;messageId:string;title:string;messageNumber:number|null};

/** Cross-chat sources are never forwarded from transient or protected tabs. */
export function collaborationSourcesForRequest(sourceIds:readonly string[],temporary:boolean,protectedChat:boolean):string[]{
  return temporary||protectedChat?[]:[...sourceIds];
}

const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

/** Parse only stable message citations returned by authorized cross-chat retrieval. */
export function relatedMessageTarget(citation:ContextCitation):RelatedMessageTarget|null{
  if(citation.kind!=='related_conversation'||typeof citation.id!=='string')return null;
  const parts=citation.id.split(':');
  if(parts.length!==2||!UUID.test(parts[0])||!UUID.test(parts[1]))return null;
  const match=typeof citation.title==='string'?citation.title.match(/\bMessage\s+(\d+)\s*$/i):null;
  const messageNumber=match?Number(match[1]):null;
  return{chatId:parts[0],messageId:parts[1],title:typeof citation.title==='string'?citation.title:'Related conversation',messageNumber:messageNumber!==null&&Number.isSafeInteger(messageNumber)&&messageNumber>0?messageNumber:null};
}

export function contextCitations(value:unknown):ContextCitation[]{
  if(!Array.isArray(value))return[];
  const seen=new Set<string>();
  return value.filter((item):item is ContextCitation=>!!item&&typeof item==='object'&&('id' in item||'title' in item||'kind' in item)).map(item=>({id:typeof item.id==='string'?item.id:undefined,title:typeof item.title==='string'?item.title:undefined,kind:typeof item.kind==='string'?item.kind:undefined})).filter(item=>{
    // Retrieval can surface the same stable source through more than one authorized
    // context path. Keep one navigable citation per source while retaining entries
    // without IDs, which cannot be safely compared.
    if(!item.id)return true;
    const key=`${item.kind||''}\u0000${item.id}`;
    if(seen.has(key))return false;
    seen.add(key);
    return true;
  });
}
