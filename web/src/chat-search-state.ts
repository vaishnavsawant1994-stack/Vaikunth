export function chatSearchCriteriaKey(values:readonly (string|number)[]):string{
  return JSON.stringify(values);
}

export function searchPageMatchesCriteria(responseKey:string,currentKey:string):boolean{
  return !!currentKey&&responseKey===currentKey;
}

/** A new query/filter scope starts at its first result page. */
export function shouldResetSearchOffset(previousCriteria:string,currentCriteria:string,offset:number):boolean{
  return offset>0&&previousCriteria!==currentCriteria;
}

/** Keep repeated attachment snippets in one chat as distinct rendered search rows. */
export function chatSearchResultKey(hit:{chat_id:string;message_id?:string;folder_id?:string;kind:string;excerpt:string},index:number):string{
  if(hit.message_id)return `${hit.chat_id}:message:${hit.message_id}`;
  if(hit.folder_id)return `folder:${hit.folder_id}`;
  const base=`${hit.chat_id}:${hit.kind}:${hit.excerpt}`;
  return hit.kind==='attachment'?`${base}:${index}`:base;
}

/** Do not jump using an ordinal/page if the stable target changed between reads. */
export function searchTargetPageMatches(messageId:string,targetRevision:string,pageRevision:string,pageMessageIds:readonly string[],expectedRevision?:string):boolean{
  return !!messageId&&targetRevision===pageRevision&&(!expectedRevision||targetRevision===expectedRevision)&&pageMessageIds.includes(messageId);
}
