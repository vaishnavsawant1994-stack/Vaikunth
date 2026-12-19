export type WorkspaceCommand={
 id:string;
 title:string;
 description:string;
 keywords?:string[];
 shortcut?:string;
 disabled?:boolean;
 run:()=>void;
};

export type WorkspaceShortcut='palette'|'new-chat'|'next-tab'|'previous-tab'|'toggle-focus-mode'|null;

export function resolveWorkspaceShortcut(event:{key:string;ctrlKey?:boolean;metaKey?:boolean;shiftKey?:boolean;altKey?:boolean},editable=false):WorkspaceShortcut{
 if(!(event.ctrlKey||event.metaKey))return null;
 const key=event.key.toLowerCase();
 if(key==='f'&&event.altKey&&event.shiftKey&&!editable)return 'toggle-focus-mode';
 if(event.altKey)return null;
 if(key==='p'&&event.shiftKey)return 'palette';
 if(key==='n'&&!event.shiftKey&&!editable)return 'new-chat';
 if(key==='tab')return editable?null:event.shiftKey?'previous-tab':'next-tab';
 return null;
}

export function filterWorkspaceCommands(commands:readonly WorkspaceCommand[],query:string):WorkspaceCommand[]{
 const terms=query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
 if(!terms.length)return commands.filter(command=>!command.disabled);
 return commands.filter(command=>!command.disabled).map(command=>{
  const text=[command.title,command.description,...(command.keywords||[])].join(' ').toLocaleLowerCase();
  const score=terms.reduce((total,term)=>total+(text.includes(term)?1:0),0);
  return {command,score};
 }).filter(item=>item.score===terms.length).sort((a,b)=>b.score-a.score||a.command.title.localeCompare(b.command.title)).map(item=>item.command);
}

