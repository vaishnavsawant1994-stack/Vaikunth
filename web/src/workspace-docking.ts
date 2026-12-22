import type {ChatArrangement} from './workspace-grid.ts';

export type DockDirection='left'|'right'|'top'|'bottom';
export type DockablePanelRef={id:string};
export type DockBounds={left:number;top:number;width:number;height:number};

/** Use a rendered child when a logical workspace wrapper has no layout box. */
export function dockTargetBounds(primary:DockBounds,fallback?:DockBounds):DockBounds{
 const usable=(bounds:DockBounds)=>[bounds.left,bounds.top,bounds.width,bounds.height].every(Number.isFinite)&&bounds.width>0&&bounds.height>0;
 if(usable(primary))return primary;
 if(fallback&&usable(fallback))return fallback;
 throw new Error('A visible destination pane is required.');
}

/** Select the closest workspace edge for a pointer position. */
export function dockDirectionAt(bounds:DockBounds,clientX:number,clientY:number):DockDirection{
 if(![bounds.left,bounds.top,bounds.width,bounds.height,clientX,clientY].every(Number.isFinite)||bounds.width<=0||bounds.height<=0)throw new Error('A visible destination pane is required.');
 const x=Math.max(0,Math.min(1,(clientX-bounds.left)/bounds.width));
 const y=Math.max(0,Math.min(1,(clientY-bounds.top)/bounds.height));
 const distances:[DockDirection,number][]=[['left',x],['right',1-x],['top',y],['bottom',1-y]];
 distances.sort((a,b)=>a[1]-b[1]);
 return distances[0][0];
}

/** Order immutable workspace panel references around a selected destination. */
export function dockPanelOrder(panelIds:readonly string[],movingId:string,targetId:string,direction:DockDirection):string[]{
 if(new Set(panelIds).size!==panelIds.length)throw new Error('Workspace panel identities must be unique.');
 if(movingId===targetId)throw new Error('Choose a different destination pane.');
 const sourceIndex=panelIds.indexOf(movingId),targetIndex=panelIds.indexOf(targetId);
 if(sourceIndex<0||targetIndex<0)throw new Error('Moving and destination panes must both be active in this workspace.');
 if(!['left','right','top','bottom'].includes(direction))throw new Error('Choose a valid docking direction.');
 const next=panelIds.filter(id=>id!==movingId),destination=next.indexOf(targetId);
 next.splice(destination+(direction==='right'||direction==='bottom'?1:0),0,movingId);
 return next;
}

export function dockArrangement(direction:DockDirection):ChatArrangement{
 return direction==='left'||direction==='right'?'columns':'rows';
}

/** Keep only still-active order entries and append newly opened panels in canonical order. */
export function retainWorkspacePanelOrder<T extends DockablePanelRef>(panels:readonly T[],preferred:readonly string[]):T[]{
 const byId=new Map(panels.map(panel=>[panel.id,panel]));
 const ordered:T[]=[];
 for(const id of preferred){const panel=byId.get(id);if(panel){ordered.push(panel);byId.delete(id);}}
 for(const panel of panels)if(byId.has(panel.id)){ordered.push(panel);byId.delete(panel.id);}
 return ordered;
}
