export type DraftPayload={content?:unknown;current_revision?:unknown};

/** Prefer the durable store. Migrate a legacy browser copy only when the durable
 * endpoint is available and empty; if it is unavailable, preserve the old fallback.
 */
export async function loadRecoveredDraft(
  readDurable:()=>Promise<DraftPayload>,
  readLegacy:()=>string,
  migrateLegacy?:(content:string,state:DraftPayload)=>Promise<void>,
):Promise<string>{
  try{
    const value=await readDurable();
    if(typeof value.content==='string'&&value.content)return value.content.slice(0,12000);
    if(!migrateLegacy)return '';
    try{
      const legacy=readLegacy().slice(0,12000);
      if(legacy)await migrateLegacy(legacy,value);
      return legacy;
    }catch{return '';}
  }catch{
    try{return readLegacy().slice(0,12000);}catch{return '';}
  }
}
