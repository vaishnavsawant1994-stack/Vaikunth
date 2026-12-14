import {createWorkspaceLayout,validateWorkspaceLayout} from './workspace-layout.ts';
import type {PanelGroupNode,SplitAxis,SplitNode,WorkspaceLayout,WorkspaceLayoutNode,WorkspacePanelRef} from './workspace-layout.ts';

export type ChatArrangement='balanced'|'primary-stack'|'columns'|'rows'|'grid';
export type WorkspaceGridPlacement={gridColumn:string;gridRow:string};
export type WorkspaceGrid={columns:string;rows:string;placements:Record<string,WorkspaceGridPlacement>};
const usableRatio=(numerator:number,denominator:number)=>Math.max(.15,Math.min(.85,numerator/denominator));

function groupFor(panel:WorkspacePanelRef,index:number,workspaceId:string):PanelGroupNode{
 return {type:'group',id:`${workspaceId}-group-${index}`,activePanelId:panel.id,panels:[panel]};
}

export function createChatWorkspaceLayout(panels:readonly WorkspacePanelRef[],arrangement:ChatArrangement,workspaceId='chat-workspace-live'):WorkspaceLayout{
 if(!panels.length)throw new Error('A live workspace requires at least one panel.');
 const unique=new Set<string>();for(const panel of panels){if(unique.has(panel.id))throw new Error('A live workspace cannot render the same panel twice.');unique.add(panel.id);}
 const single=createWorkspaceLayout(workspaceId,panels[0],`${workspaceId}-group-0`);
 if(panels.length===1)return single;
 if(arrangement==='grid'){
  const columnCount=Math.ceil(Math.sqrt(panels.length));
  const rows:Array<{start:number;end:number}>=[];
  let start=0;
  while(start<panels.length){
   const remaining=panels.length-start,remainingRows=Math.ceil(remaining/columnCount),size=Math.ceil(remaining/remainingRows);
   rows.push({start,end:start+size});start+=size;
  }
  const columns=(rowIndex:number,from:number,to:number):WorkspaceLayoutNode=>{
   if(to-from===1)return groupFor(panels[from],from,workspaceId);
   const middle=from+Math.floor((to-from)/2);
   return {type:'split',id:`${workspaceId}-grid-columns-${rowIndex}-${from}-${to}`,axis:'horizontal',ratio:usableRatio(middle-from,to-from),first:columns(rowIndex,from,middle),second:columns(rowIndex,middle,to)};
  };
  const gridRows=(from:number,to:number):WorkspaceLayoutNode=>{
   if(to-from===1){const row=rows[from];return columns(from,row.start,row.end);}
   const middle=from+Math.floor((to-from)/2);
   return {type:'split',id:`${workspaceId}-grid-rows-${from}-${to}`,axis:'vertical',ratio:usableRatio(middle-from,to-from),first:gridRows(from,middle),second:gridRows(middle,to)};
  };
  return validateWorkspaceLayout({...single,root:gridRows(0,rows.length)});
 }
 const split=(start:number,end:number,axis:SplitAxis):WorkspaceLayoutNode=>{
  if(end-start===1)return groupFor(panels[start],start,workspaceId);
  if(arrangement==='primary-stack'&&start===0&&end===panels.length){
   const stack=(from:number):WorkspaceLayoutNode=>end-from===1?groupFor(panels[from],from,workspaceId):{type:'split',id:`${workspaceId}-split-stack-${from}-${end}`,axis:'vertical',ratio:usableRatio(1,end-from),first:groupFor(panels[from],from,workspaceId),second:stack(from+1)};
   const rest=stack(1);
   return {type:'split',id:`${workspaceId}-split-primary`,axis:'horizontal',ratio:0.5,first:groupFor(panels[0],0,workspaceId),second:rest};
  }
  if(arrangement==='columns')return {type:'split',id:`${workspaceId}-split-${start}-${end}`,axis:'horizontal',ratio:usableRatio(1,end-start),first:groupFor(panels[start],start,workspaceId),second:split(start+1,end,'horizontal')};
  if(arrangement==='rows')return {type:'split',id:`${workspaceId}-split-${start}-${end}`,axis:'vertical',ratio:usableRatio(1,end-start),first:groupFor(panels[start],start,workspaceId),second:split(start+1,end,'vertical')};
  const middle=start+Math.floor((end-start)/2);
  const nextAxis:SplitAxis=axis==='horizontal'?'vertical':'horizontal';
  return {type:'split',id:`${workspaceId}-split-${start}-${end}`,axis,ratio:usableRatio(middle-start,end-start),first:split(start,middle,nextAxis),second:split(middle,end,nextAxis)};
 };
 return validateWorkspaceLayout({...single,root:split(0,panels.length,arrangement==='rows'?'vertical':'horizontal')});
}

export function updateWorkspaceSplitRatios(layout:WorkspaceLayout,ratios:Readonly<Record<string,number>>):WorkspaceLayout{
 const visit=(node:WorkspaceLayoutNode):WorkspaceLayoutNode=>node.type==='group'?node:{...node,ratio:Number.isFinite(ratios[node.id])?Math.max(.15,Math.min(.85,ratios[node.id])):node.ratio,first:visit(node.first),second:visit(node.second)};
 return validateWorkspaceLayout({...layout,root:visit(layout.root)});
}

export function workspaceSplitNodes(layout:WorkspaceLayout):SplitNode[]{
 const found:SplitNode[]=[];const visit=(node:WorkspaceLayoutNode)=>{if(node.type==='group')return;found.push(node);visit(node.first);visit(node.second);};visit(layout.root);return found;
}

export function workspaceGridForLayout(layout:WorkspaceLayout):WorkspaceGrid{
 type Bounds={x0:number;x1:number;y0:number;y1:number};
 const leaves:Array<{id:string;bounds:Bounds}>=[];
 const visit=(node:WorkspaceLayoutNode,bounds:Bounds)=>{
  if(node.type==='group'){for(const panel of node.panels)leaves.push({id:panel.id,bounds});return;}
  if(node.axis==='horizontal'){
   const cut=bounds.x0+(bounds.x1-bounds.x0)*node.ratio;
   visit(node.first,{...bounds,x1:cut});visit(node.second,{...bounds,x0:cut});
  }else{
   const cut=bounds.y0+(bounds.y1-bounds.y0)*node.ratio;
   visit(node.first,{...bounds,y1:cut});visit(node.second,{...bounds,y0:cut});
  }
 };
 visit(layout.root,{x0:0,x1:1,y0:0,y1:1});
 const round=(value:number)=>Math.round(value*1_000_000)/1_000_000;
 const xs=[...new Set([0,1,...leaves.flatMap(leaf=>[round(leaf.bounds.x0),round(leaf.bounds.x1)])])].sort((a,b)=>a-b);
 const ys=[...new Set([0,1,...leaves.flatMap(leaf=>[round(leaf.bounds.y0),round(leaf.bounds.y1)])])].sort((a,b)=>a-b);
 // Keep each pane large enough to expose its composer and usable controls.
 // Short displays scroll the workspace instead of clipping or squeezing panes.
 const tracks=(values:number[])=>values.slice(1).map((value,index)=>`minmax(360px,${((value-values[index])*100).toFixed(4)}fr)`).join(' ')||'minmax(360px,1fr)';
 const index=(values:number[],value:number)=>values.findIndex(item=>Math.abs(item-round(value))<0.000001);
 const placements:Record<string,WorkspaceGridPlacement>={};
 for(const leaf of leaves){const x0=index(xs,leaf.bounds.x0),x1=index(xs,leaf.bounds.x1),y0=index(ys,leaf.bounds.y0),y1=index(ys,leaf.bounds.y1);if(x0<0||x1<0||y0<0||y1<0)throw new Error('Workspace layout produced an invalid grid boundary.');placements[leaf.id]={gridColumn:`${x0+1} / ${x1+1}`,gridRow:`${y0+1} / ${y1+1}`};}
 return {columns:tracks(xs),rows:tracks(ys),placements};
}
