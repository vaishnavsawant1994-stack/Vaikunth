export type ComparisonDisclosureInput = {ok?:unknown;truncated?:unknown;error?:unknown};

/** Explain the billing boundary for this local-only comparison path. */
export function localComparisonCostDisclosure():string{
  return 'Provider API charge: none — inference runs on installed local models. Electricity and hardware costs are not estimated.';
}

/** Clarify that comparing outputs does not establish which one is correct. */
export function localComparisonQualityDisclosure():string{
  return 'Responses are not fact-checked or quality-ranked; an optional model review can still miss errors. Verify important claims before accepting.';
}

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
