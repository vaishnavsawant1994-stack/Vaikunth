/** Run browser audio setup/playback and release only the request that failed. */
export async function withVoicePlaybackCleanup<T>(
 operation:()=>Promise<T>,
 isCurrent:()=>boolean,
 cleanup:()=>void,
):Promise<T>{
 try{return await operation();}
 catch(error){if(isCurrent())cleanup();throw error;}
}
