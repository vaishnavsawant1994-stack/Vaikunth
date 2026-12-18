/** Gemini is Vaikunth's default Air AI provider; Local AI remains selectable separately. */
export const DEFAULT_AIR_PROVIDER = 'google';

/** Pick an initial everyday Gemini model only from the provider's live catalog.
 * Keep the user's explicit selection stable after inference failures. */
export function preferredCloudModel(provider:string,models:readonly string[]):string{
  if(!models.length)return '';
  if(provider!=='google')return models[0];
  // The account's live catalog can include named models it cannot invoke. The
  // Gemini stable alias is preferred when listed; it resolves at request time
  // and is still an explicit configured choice, never a silent retry fallback.
  if(models.includes('gemini-flash-latest'))return 'gemini-flash-latest';
  // Prefer Google's current stable, general-purpose model when the account's
  // catalog exposes it. These are preferences, never hidden runtime fallbacks.
  for(const preferred of ['gemini-4-hydrogen','gemini-3.8-flash','gemini-3.6-flash','gemini-3.5-flash-lite']){
    if(models.includes(preferred))return preferred;
  }
  const usableFlash=models.filter(model=>/^gemini-\d+(?:\.\d+)?-flash(?:-lite)?$/.test(model));
  if(usableFlash.length){
    return usableFlash.sort((left,right)=>{
      const version=(value:string)=>value.match(/^gemini-(\d+(?:\.\d+)?)-flash/)?.[1]||'0';
      return version(right).localeCompare(version(left),undefined,{numeric:true});
    })[0];
  }
  return models[0];
}

