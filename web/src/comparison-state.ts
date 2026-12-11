export type ComparisonDisclosureInput = {ok?:unknown;truncated?:unknown;error?:unknown};

/** Surface partial-result status so an excerpt is not mistaken for a complete answer. */
export function comparisonResultDisclosure(result:ComparisonDisclosureInput):string{
  if(result.ok===true){
    return result.truncated===true
      ? 'Response shortened at 12,000 characters; this answer may be incomplete.'
      : '';
  }
  return typeof result.error==='string'&&result.error.trim()
    ? result.error
    : 'This model did not return a response.';
}
