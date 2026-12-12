import test from 'node:test';
import assert from 'node:assert/strict';
import {createDesktopWebSocket} from '../src/desktop-websocket.ts';

test('desktop websocket puts launch authentication in the first frame, never the URL',()=>{
  let openHandler,createdUrl,sent;
  const socket={
    addEventListener:(name,handler,options)=>{assert.equal(name,'open');assert.equal(options.once,true);openHandler=handler;},
    send:message=>{sent=message;},
  };
  const result=createDesktopWebSocket('http://127.0.0.1:49321','synthetic-launch-token','/api/voice/gemini-live',url=>(createdUrl=url,socket));
  assert.equal(result,socket);
  assert.equal(createdUrl,'ws://127.0.0.1:49321/api/voice/gemini-live');
  assert.equal(createdUrl.includes('synthetic-launch-token'),false);
  openHandler();
  assert.deepEqual(JSON.parse(sent),{type:'authenticate',token:'synthetic-launch-token'});
});
