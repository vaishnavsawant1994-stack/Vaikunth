import type {ChatArrangement} from './workspace-grid.ts';

export type DockDirection='left'|'right'|'top'|'bottom';
export type DockablePanelRef={id:string};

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
