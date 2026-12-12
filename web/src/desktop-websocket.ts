export type WebSocketFactory=(url:string)=>WebSocket;

/** Open a native-backend websocket without placing its launch token in a URL. */
export function createDesktopWebSocket(
  apiBaseUrl:string,
  token:string,
  path:string,
  factory:WebSocketFactory=(url)=>new WebSocket(url),
):WebSocket{
  const url=apiBaseUrl.replace(/^http:/,'ws:').replace(/^https:/,'wss:')+path;
  const socket=factory(url);
  socket.addEventListener('open',()=>socket.send(JSON.stringify({type:'authenticate',token})),{once:true});
  return socket;
}

declare global {
  interface Window {
    __vaikunthOpenDesktopWebSocket?:(path:string)=>WebSocket;
  }
}
