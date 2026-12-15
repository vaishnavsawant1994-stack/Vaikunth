/** A comparison response may update UI only while its originating request owns the slot. */
export function isCurrentComparisonRequest(active:AbortController|null,request:AbortController):boolean{
 return active===request&&!request.signal.aborted;
}
