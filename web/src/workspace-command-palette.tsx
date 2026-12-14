import {useEffect,useMemo,useRef,useState} from 'react';
import {filterWorkspaceCommands} from './workspace-command-state';
import type {WorkspaceCommand} from './workspace-command-state';

export function WorkspaceCommandPalette({open,commands,onClose}:{open:boolean;commands:readonly WorkspaceCommand[];onClose:()=>void}){
 const dialog=useRef<HTMLDialogElement>(null),search=useRef<HTMLInputElement>(null);
 const [query,setQuery]=useState(''),[active,setActive]=useState(0);
 const results=useMemo(()=>filterWorkspaceCommands(commands,query),[commands,query]);
 useEffect(()=>{const node=dialog.current;if(!node)return;if(open&&!node.open){node.showModal();setQuery('');setActive(0);requestAnimationFrame(()=>search.current?.focus());}else if(!open&&node.open)node.close();},[open]);
 useEffect(()=>{if(active>=results.length)setActive(Math.max(0,results.length-1));},[active,results.length]);
 function choose(index=active){const command=results[index];if(!command)return;onClose();requestAnimationFrame(()=>command.run());}
 return <dialog ref={dialog} className="workspace-command-dialog" aria-labelledby="workspace-command-title" onClose={onClose} onClick={event=>{if(event.target===event.currentTarget)onClose();}} onKeyDown={event=>{if(event.key==='ArrowDown'){event.preventDefault();setActive(index=>results.length?(index+1)%results.length:0);}else if(event.key==='ArrowUp'){event.preventDefault();setActive(index=>results.length?(index-1+results.length)%results.length:0);}else if(event.key==='Enter'){event.preventDefault();choose();}}}>
  <section className="workspace-command-palette" aria-label="Vaikunth commands">
   <label id="workspace-command-title" htmlFor="workspace-command-search">Search commands and conversations</label>
   <input ref={search} id="workspace-command-search" role="combobox" aria-autocomplete="list" aria-expanded="true" aria-controls="workspace-command-results" aria-activedescendant={results[active]?`workspace-command-${results[active].id}`:undefined} value={query} onChange={event=>{setQuery(event.target.value);setActive(0);}} placeholder="Type a command…" />
   <div id="workspace-command-results" role="listbox" aria-label="Available commands">{results.map((command,index)=><button key={command.id} id={`workspace-command-${command.id}`} type="button" role="option" aria-selected={index===active} onMouseEnter={()=>setActive(index)} onClick={()=>choose(index)}><span><strong>{command.title}</strong><small>{command.description}</small></span>{command.shortcut&&<kbd>{command.shortcut}</kbd>}</button>)}</div>
   {results.length===0&&<p role="status">No matching commands.</p>}
   <footer><span>↑ ↓ Navigate</span><span>Enter Run</span><span>Esc Close</span></footer>
  </section>
 </dialog>;
}
