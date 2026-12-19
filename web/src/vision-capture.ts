/** Permit only one browser camera or screen permission request at a time. */
export function canStartVisionSourceRequest(pending:boolean,busy:boolean,captureLocked:boolean):boolean{
 return !pending&&!busy&&!captureLocked;
}

export function canAcceptVisionSourceStream(mounted:boolean,generation:number,requestGeneration:number):boolean{
 return mounted&&generation===requestGeneration;
}

export function finishVisionSourceRequest(pendingGeneration:number|null,requestGeneration:number):number|null{
 return pendingGeneration===requestGeneration?null:pendingGeneration;
}
