export type DraftPayload={content?:unknown};

/** Prefer the durable store. Only fall back to browser storage when it is unavailable,
 * never when it successfully reports an empty draft (which means the draft was cleared).
 */
export async function loadRecoveredDraft(
  readDurable:()=>Promise<DraftPayload>,
  readLegacy:()=>string,
):Promise<string>{
  try{
    const value=await readDurable();
    return typeof value.content==='string'?value.content.slice(0,12000):'';
  }catch{
    try{return readLegacy().slice(0,12000);}catch{return '';}
  }
}
