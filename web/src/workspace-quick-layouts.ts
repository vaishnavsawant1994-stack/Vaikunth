import type {ChatArrangement} from './workspace-grid.ts';

export type WorkspaceQuickLayout={id:string;label:string;paneCount:number;arrangement:ChatArrangement};

export const workspaceQuickLayouts:readonly WorkspaceQuickLayout[]=[
 {id:'one-pane',label:'1 pane',paneCount:1,arrangement:'balanced'},
 {id:'two-columns',label:'2 panes · side by side',paneCount:2,arrangement:'columns'},
 {id:'two-rows',label:'2 panes · stacked',paneCount:2,arrangement:'rows'},
 {id:'three-columns',label:'3 panes · columns',paneCount:3,arrangement:'columns'},
 {id:'three-primary-stack',label:'3 panes · primary + stack',paneCount:3,arrangement:'primary-stack'},
 {id:'four-grid',label:'4 panes · grid',paneCount:4,arrangement:'grid'},
 ...Array.from({length:5},(_,index)=>{
  const paneCount=index+5;
  return {id:`${paneCount}-pane`,label:`${paneCount} panes · grid`,paneCount,arrangement:'grid' as const};
 }),
];

/** Keep each visible conversation in its existing pane when changing the pane count. */
export function selectWorkspaceChatIds(candidates:readonly string[],current:readonly string[],paneCount:number):string[]{
 const limit=Math.max(0,Math.min(8,Math.trunc(paneCount)-1));
 const available=new Set(candidates.filter(id=>typeof id==='string'&&id.length>0));
 const selected=[...current.filter(id=>available.has(id)),...candidates.filter(id=>!current.includes(id))];
 return [...new Set(selected)].slice(0,limit);
}
