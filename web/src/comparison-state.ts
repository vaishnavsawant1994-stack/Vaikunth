export type ComparisonDisclosureInput = {ok?:unknown;truncated?:unknown;error?:unknown};

export const CLOUD_PRICING_URLS:Readonly<Record<string,string>>={
  openai:'https://developers.openai.com/api/docs/pricing',
  openrouter:'https://openrouter.ai/pricing',
  deepseek:'https://api-docs.deepseek.com/quick_start/pricing',
  groq:'https://console.groq.com/docs/models',
  xai:'https://api.x.ai/docs',
  anthropic:'https://docs.anthropic.com/en/docs/about-claude/pricing',
  google:'https://ai.google.dev/gemini-api/docs/pricing',
};

export function cloudComparisonPricingUrl(provider:string):string|undefined{
  return CLOUD_PRICING_URLS[provider];
}

/** Bind explicit cloud-send approval to one exact provider, model, and prompt. */
export function cloudComparisonConsentTarget(provider:string,model:string,prompt:string):string{
  return JSON.stringify([provider,model,prompt]);
}

export function cloudComparisonConsentIsCurrent(target:string,provider:string,model:string,prompt:string):boolean{
  return target===cloudComparisonConsentTarget(provider,model,prompt);
}

export function defaultCloudComparisonModel(provider:string,models:string[],current=''):string{
  if(current&&models.includes(current))return current;
  if(provider==='google'){
    for(const model of ['gemini-3.5-flash-lite','gemini-3.5-flash','gemini-2.5-flash-lite','gemini-2.5-flash'])
      if(models.includes(model))return model;
  }
  return models[0]||'';
}

export function cloudComparisonCostDisclosure():string{
  return 'Cloud requests send only the current prompt to the selected provider. Pricing, free-tier limits, and billable usage vary by model and account; Vaikunth does not estimate or guarantee the charge. Check the provider pricing page before sending.';
}

export function comparisonResultKey(result:{provider?:string;model?:string}):string{
  return `${result.provider||'local'}:${result.model||''}`;
}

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
