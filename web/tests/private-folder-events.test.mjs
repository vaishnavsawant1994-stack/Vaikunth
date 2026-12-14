import test from 'node:test';
import assert from 'node:assert/strict';
import {announcePrivateFolderStateChange,subscribePrivateFolderStateChange} from '../src/private-folder-events.ts';

test('private-folder invalidation uses a generic, identifier-free notification and can unsubscribe',()=>{
  const originalWindow=globalThis.window;
  const originalStorage=globalThis.localStorage;
  const originalChannel=globalThis.BroadcastChannel;
  const target=new EventTarget();
  const stored=[];
  Object.defineProperty(globalThis,'window',{configurable:true,value:target});
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{
    setItem:(key,value)=>stored.push([key,value]),removeItem:key=>stored.push([key,null]),
  }});
  Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:undefined});
  try{
    let notifications=0;
    const unsubscribe=subscribePrivateFolderStateChange(()=>notifications++);
    announcePrivateFolderStateChange();
    assert.equal(notifications,1);
    assert.equal(stored[0][0],'vaikunth.private-folder-state-change');
    assert.match(stored[0][1],/^[0-9a-f-]{36}$/i);
    assert.equal(stored[1][1],null);
    unsubscribe();
    announcePrivateFolderStateChange();
    assert.equal(notifications,1);
  }finally{
    Object.defineProperty(globalThis,'window',{configurable:true,value:originalWindow});
    Object.defineProperty(globalThis,'localStorage',{configurable:true,value:originalStorage});
    Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:originalChannel});
  }
});
