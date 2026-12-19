export type ActionDeskScope={temporary:boolean;folder?:string;project?:string;task?:string;linked_files?:string[];linked_memories?:string[]};

export function normalizeActionDictation(text:string):string|null{
  const normalized=text.trim();
  return normalized?normalized.slice(0,1000):null;
}

export function isCompoundActionInstruction(instruction:string):boolean{
  return /\s+(?:and\s+then|then)\s+(?=(?:please\s+)?(?:could you |can you |create |add |make |start |set |schedule |remind |remember |write |jot |take |i need to|i should|complete |finish |mark |reschedule |move |postpone |cancel |stop |open |launch |rename |retitle |update |append ))/i.test(instruction);
}

export function localDictationAvailable(selectedModel:string,engineReady:boolean,models:readonly {id:string;kind:string;installed:boolean}[]|null|undefined):boolean{
  return engineReady&&!!models?.some(model=>model.id===selectedModel&&model.kind==='stt'&&model.installed);
}

export function localDictationUnavailableReason(engineReady:boolean|null,selectedModel:string,models:readonly {id:string;kind:string;installed:boolean}[]|null|undefined):string|null{
  if(engineReady===null)return 'Local voice status is unavailable. Check the Vaikunth backend connection and try again. Audio is never sent to a cloud provider.';
  if(!engineReady)return 'Local speech recognition is unavailable. Check the installed Whisper runtime in Setup Voice. Audio is never sent to a cloud provider.';
  if(!models?.some(model=>model.id===selectedModel&&model.kind==='stt'&&model.installed))return 'Download and select an installed local listening model in Setup Voice to dictate actions. Audio is never sent to a cloud provider.';
  return null;
}

export function canOpenActionDesk(scope:ActionDeskScope):boolean{
  return !scope.temporary&&!scope.folder&&!scope.project&&!scope.task&&!(scope.linked_files?.length)&&!(scope.linked_memories?.length);
}
