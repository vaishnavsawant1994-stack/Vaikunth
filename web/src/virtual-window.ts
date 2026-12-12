export type VirtualWindow={start:number;end:number;top:number;bottom:number;total:number};

export function sliceVirtualWindow<T>(items:readonly T[],window:Pick<VirtualWindow,'start'|'end'>):T[]{
  const start=Math.max(0,Math.min(items.length,window.start)),end=Math.max(start,Math.min(items.length,window.end));
  return items.slice(start,end);
}

/** Calculate the stable-ID row window for a variable-height list. */
export function calculateVirtualWindow(
  ids:readonly string[],
  measuredHeights:ReadonlyMap<string,number>,
  scrollTop:number,
  viewportHeight:number,
  estimatedHeight=180,
  overscan=300,
  gap=0,
):VirtualWindow{
  const estimate=Math.max(1,estimatedHeight),spacing=Math.max(0,gap);
  const heights=ids.map(id=>Math.max(1,measuredHeights.get(id)||estimate));
  const prefix:number[]=[0];
  for(const height of heights)prefix.push(prefix[prefix.length-1]+height+spacing);
  if(prefix.length>1)prefix[prefix.length-1]-=spacing;
  const total=prefix[prefix.length-1]||0;
  if(!ids.length)return{start:0,end:0,top:0,bottom:0,total:0};
  const boundedScrollTop=Math.min(Math.max(0,total-Math.max(0,viewportHeight)),Math.max(0,scrollTop));
  const startAt=Math.max(0,boundedScrollTop-Math.max(0,overscan));
  const endAt=Math.max(startAt,boundedScrollTop+Math.max(0,viewportHeight)+Math.max(0,overscan));
  let start=0;while(start<ids.length&&prefix[start+1]<startAt)start++;
  let end=start;while(end<ids.length&&prefix[end]<endAt)end++;
  end=Math.min(ids.length,Math.max(start+1,end));
  return{start,end,top:prefix[start],bottom:Math.max(0,total-prefix[end]),total};
}

/** Preserve a visible row's viewport-relative top after rows are inserted above it. */
export function scrollTopForStableAnchor(oldScrollTop:number,oldRowTop:number,newRowTop:number):number{
  return Math.max(0,oldScrollTop+newRowTop-oldRowTop);
}

/** Center a stable-ID target row in the viewport using measured or estimated heights. */
export function scrollTopForStableId(
  ids:readonly string[],
  targetId:string,
  measuredHeights:ReadonlyMap<string,number>,
  viewportHeight:number,
  estimatedHeight=180,
  gap=0,
):number|null{
  const index=ids.indexOf(targetId);if(index<0)return null;
  const estimate=Math.max(1,estimatedHeight),spacing=Math.max(0,gap);
  let top=0;
  for(let i=0;i<index;i++)top+=Math.max(1,measuredHeights.get(ids[i])||estimate)+spacing;
  const height=Math.max(1,measuredHeights.get(targetId)||estimate);
  return Math.max(0,top+height/2-Math.max(0,viewportHeight)/2);
}

export function offsetForStableId(ids:readonly string[],targetId:string,measuredHeights:ReadonlyMap<string,number>,estimatedHeight=180,gap=0):number|null{
  const index=ids.indexOf(targetId);if(index<0)return null;
  const estimate=Math.max(1,estimatedHeight),spacing=Math.max(0,gap);
  let top=0;for(let i=0;i<index;i++)top+=Math.max(1,measuredHeights.get(ids[i])||estimate)+spacing;
  return top;
}
