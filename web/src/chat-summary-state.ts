export type SummaryRequestToken={chatId:string;generation:number};
export type SummarySuggestionOptions={title:boolean;summary:boolean;tags:boolean;folder:boolean};

/** Preselect only generated values that contain something to apply. */
export function defaultSummarySuggestionOptions(analysis:{title?:unknown;summary?:unknown;tags?:unknown},existing:{title?:unknown;summary?:unknown;tags?:unknown}={}):SummarySuggestionOptions{
  const hasText=(value:unknown):value is string=>typeof value==='string'&&value.trim().length>0;
  return {
    title:hasText(analysis.title)&&!hasText(existing.title),
    summary:hasText(analysis.summary)&&!hasText(existing.summary),
    tags:!hasText(existing.tags)&&Array.isArray(analysis.tags)&&analysis.tags.some(hasText),
    folder:false,
  };
}

/** Stale summary responses must never update the newly selected conversation. */
export function isCurrentSummaryRequest(token:SummaryRequestToken,activeChatId:string|undefined,currentGeneration:number):boolean{
  return !!token.chatId&&token.chatId===activeChatId&&token.generation===currentGeneration;
}

/** Warn before restoring over nonempty summary text with no saved history entry. */
export function shouldConfirmSummaryRestore(currentSummary:string,targetSummary:string,versionSummaries:readonly string[]):boolean{
  const current=currentSummary.trim();
  const target=targetSummary.trim();
  return !!current&&current!==target&&!versionSummaries.some(summary=>summary.trim()===current);
}
