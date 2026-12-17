/** Gemini is Vaikunth's default Air AI provider; Local AI remains selectable separately. */
export const DEFAULT_AIR_PROVIDER = 'google';

/** Pick the initial Gemini model from the live discovery result, without switching
 * providers or changing an explicit model after an inference failure. */
export function preferredCloudModel(provider:string,models:readonly string[]):string{
  if(!models.length)return '';
  if(provider!=='google')return models[0];
  if(models.includes('gemini-flash-latest'))return 'gemini-flash-latest';
  const usableFlash=models.filter(model=>/^gemini-\d+(?:\.\d+)?-flash(?:-lite)?$/.test(model));
  if(usableFlash.length){
    return usableFlash.sort((left,right)=>{
      const version=(value:string)=>value.match(/^gemini-(\d+(?:\.\d+)?)-flash/)?.[1]||'0';
      return version(right).localeCompare(version(left),undefined,{numeric:true});
    })[0];
  }
  return models[0];
}

