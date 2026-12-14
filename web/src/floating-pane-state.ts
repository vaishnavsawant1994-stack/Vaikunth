export type FloatingPaneGeometry={x:number;y:number;width:number;height:number;zIndex:number;minimized:boolean;maximized:boolean;restore?:{x:number;y:number;width:number;height:number}};
export type ViewportSize={width:number;height:number};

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
 if(pane.maximized){const {restore,...base}=pane;return {...base,...(restore||{}),minimized:false,maximized:false};}
 return {...pane,restore:{x:pane.x,y:pane.y,width:pane.width,height:pane.height},x:0,y:0,width:viewport.width,height:viewport.height,minimized:false,maximized:true};
}
