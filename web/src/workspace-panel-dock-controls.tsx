import {useEffect,useState} from 'react';
import type {DockDirection} from './workspace-docking.ts';

export type WorkspaceDockTargetOption={id:string;label:string};

export function WorkspacePanelDockControls({panelId,label,targets,onDock}:{panelId:string;label:string;targets:WorkspaceDockTargetOption[];onDock:(panelId:string,targetId:string,direction:DockDirection)=>void}){
 const available=targets.filter(target=>target.id!==panelId);
 const [targetId,setTargetId]=useState(available[0]?.id||'');
 const [direction,setDirection]=useState<DockDirection>('right');
 useEffect(()=>{if(!available.some(target=>target.id===targetId))setTargetId(available[0]?.id||'');},[available,targetId]);
 if(!available.length)return null;
 return <details className="workspace-panel-dock-controls">
  <summary>Dock panel</summary>
  <label>Beside <select aria-label={`Dock ${label} beside`} value={targetId} onChange={event=>setTargetId(event.target.value)}>{available.map(target=><option key={target.id} value={target.id}>{target.label}</option>)}</select></label>
  <label>Position <select aria-label={`Dock ${label} position`} value={direction} onChange={event=>setDirection(event.target.value as DockDirection)}><option value="left">Left</option><option value="right">Right</option><option value="top">Top</option><option value="bottom">Bottom</option></select></label>
  <button type="button" disabled={!targetId} onClick={()=>onDock(panelId,targetId,direction)}>Apply dock</button>
 </details>;
}
