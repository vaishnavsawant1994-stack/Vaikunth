export type ManagedFileAccessResult={blob:Blob;mediaType:string};

/** Read attachment bytes through fetch so the native desktop bridge can attach its launch token. */
export async function fetchManagedFile(
  id:string,
  action:'content'|'download',
  fetcher:typeof fetch=fetch,
):Promise<ManagedFileAccessResult>{
  const response=await fetcher('/api/setup/files/'+encodeURIComponent(id)+'/'+action,{cache:'no-store'});
  if(!response.ok){
    const payload=await response.json().catch(()=>({}));
    throw new Error(typeof payload.detail==='string'?payload.detail:'Could not access the managed file.');
  }
  return {blob:await response.blob(),mediaType:response.headers.get('content-type')||'application/octet-stream'};
}
