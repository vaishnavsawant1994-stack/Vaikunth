export function chatSearchCriteriaKey(values:readonly (string|number)[]):string{
  return JSON.stringify(values);
}

export function searchPageMatchesCriteria(responseKey:string,currentKey:string):boolean{
  return !!currentKey&&responseKey===currentKey;
}
