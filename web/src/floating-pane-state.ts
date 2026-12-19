export type FloatingPaneGeometry={x:number;y:number;width:number;height:number;zIndex:number;minimized:boolean;maximized:boolean;restore?:{x:number;y:number;width:number;height:number}};
export type ViewportSize={width:number;height:number};

function clampRestoredGeometry(geometry:{x:number;y:number;width:number;height:number},viewport:ViewportSize):{x:number;y:number;width:number;height:number}{
 const width=Math.min(Math.max(0,viewport.width),Math.max(Math.min(320,Math.max(0,viewport.width)),geometry.width));
 const height=Math.min(Math.max(0,viewport.height),Math.max(Math.min(280,Math.max(0,viewport.height)),geometry.height));
 return {x:Math.max(0,Math.min(Math.max(0,viewport.width-width),geometry.x)),y:Math.max(0,Math.min(Math.max(0,viewport.height-height),geometry.y)),width,height};
}

export function initialFloatingPanePosition(index:number,viewport:ViewportSize):{x:number;y:number;width:number;height:number}{
 const width=Math.min(560,Math.max(320,viewport.width-24));
 const height=Math.min(520,Math.max(280,viewport.height-100));
 // Keep each new window title bar exposed so earlier windows can be raised
 // again after several chats have been floated.
 const offset=Math.max(0,index)*56;
 return {x:Math.max(0,Math.min(Math.max(0,viewport.width-width),Math.round((viewport.width-width)/2)+offset)),y:Math.max(0,Math.min(Math.max(0,viewport.height-height),80+offset)),width,height};
}

export function moveFloatingPane(pane:FloatingPaneGeometry,x:number,y:number,viewport:ViewportSize):FloatingPaneGeometry{
 if(pane.maximized)return pane;
 return {...pane,x:Math.max(0,Math.min(Math.max(0,viewport.width-pane.width),x)),y:Math.max(0,Math.min(Math.max(0,viewport.height-pane.height),y))};
}

export function resizeFloatingPane(pane:FloatingPaneGeometry,width:number,height:number,viewport:ViewportSize):FloatingPaneGeometry{
 if(pane.maximized||pane.minimized)return pane;
 const nextWidth=Math.max(320,Math.min(viewport.width,width)),nextHeight=Math.max(280,Math.min(viewport.height,height));
 return {...pane,width:nextWidth,height:nextHeight,x:Math.max(0,Math.min(Math.max(0,viewport.width-nextWidth),pane.x)),y:Math.max(0,Math.min(Math.max(0,viewport.height-nextHeight),pane.y))};
}

export function toggleFloatingPaneMinimized(pane:FloatingPaneGeometry):FloatingPaneGeometry{return {...pane,minimized:!pane.minimized};}

export function toggleFloatingPaneMaximized(pane:FloatingPaneGeometry,viewport:ViewportSize):FloatingPaneGeometry{
 if(pane.maximized){const {restore,...base}=pane;return {...base,...(restore?clampRestoredGeometry(restore,viewport):{}),minimized:false,maximized:false};}
 return {...pane,restore:{x:pane.x,y:pane.y,width:pane.width,height:pane.height},x:0,y:0,width:viewport.width,height:viewport.height,minimized:false,maximized:true};
}
