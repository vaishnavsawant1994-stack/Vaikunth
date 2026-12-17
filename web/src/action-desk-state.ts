export type ActionDeskScope={temporary:boolean;folder?:string;project?:string;task?:string;linked_files?:string[];linked_memories?:string[]};

export function canOpenActionDesk(scope:ActionDeskScope):boolean{
  return !scope.temporary&&!scope.folder&&!scope.project&&!scope.task&&!(scope.linked_files?.length)&&!(scope.linked_memories?.length);
}
