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
