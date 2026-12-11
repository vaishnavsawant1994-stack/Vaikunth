export const MAX_MANAGED_FILES_PER_BATCH=20;

export type ManagedFileUploadFailure={name:string;message:string};
export type ManagedFileUploadResult={total:number;uploaded:number;failures:ManagedFileUploadFailure[]};

/** Upload files sequentially so failures are isolated and progress is observable. */
export async function uploadManagedFileBatch<T>(
  files:Iterable<T>,
  uploadOne:(file:T)=>Promise<void>,
  nameOf:(file:T)=>string,
  onProgress?:(index:number,total:number,file:T)=>void,
):Promise<ManagedFileUploadResult>{
  const queue=Array.from(files);
  if(queue.length>MAX_MANAGED_FILES_PER_BATCH)throw new Error(`Select up to ${MAX_MANAGED_FILES_PER_BATCH} files per upload batch.`);
  const result:ManagedFileUploadResult={total:queue.length,uploaded:0,failures:[]};
  for(let index=0;index<queue.length;index++){
    const file=queue[index];
    onProgress?.(index+1,queue.length,file);
    try{await uploadOne(file);result.uploaded++;}
    catch(error){result.failures.push({name:nameOf(file),message:error instanceof Error?error.message:'Upload failed.'});}
  }
  return result;
}
