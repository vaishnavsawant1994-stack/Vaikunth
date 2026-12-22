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

test('private-folder broadcast reaches other windows without duplicate local invalidation',()=>{
  const originalWindow=globalThis.window;
  const originalStorage=globalThis.localStorage;
  const originalChannel=globalThis.BroadcastChannel;
  const target=new EventTarget();
  const stored=[];
  class Channel {
    static all=[];
    static failNextPost=false;
    constructor(name){this.name=name;this.onmessage=null;this.closed=false;Channel.all.push(this);}
    postMessage(data){if(this.fail||Channel.failNextPost){Channel.failNextPost=false;throw Error('synthetic broadcast failure');}for(const peer of Channel.all)if(peer!==this&&!peer.closed&&peer.name===this.name)peer.onmessage?.({data});}
    close(){this.closed=true;}
  }
  Object.defineProperty(globalThis,'window',{configurable:true,value:target});
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{setItem:(key,value)=>stored.push([key,value]),removeItem:key=>stored.push([key,null])}});
  Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:Channel});
  try{
    let notifications=0;
    const unsubscribe=subscribePrivateFolderStateChange(()=>notifications++);
    const remote=new Channel('vaikunth-private-folder-state');
    const received=[];remote.onmessage=message=>received.push(message.data);
    announcePrivateFolderStateChange();
    assert.equal(notifications,1,'the sender WebView should revalidate once');
    assert.deepEqual(received,[{type:'revalidate'}]);
    assert.deepEqual(stored,[],'storage fallback should not duplicate successful BroadcastChannel delivery');
    const localChannel=Channel.all.find(channel=>channel!==remote);
    remote.postMessage({type:'revalidate'});
    assert.equal(notifications,2,'a separate WebView invalidation should be delivered once');
    unsubscribe();
    assert.ok(localChannel?.closed,'the last subscriber releases its shared channel');
    const priorChannelCount=Channel.all.length;
    announcePrivateFolderStateChange();
    assert.equal(Channel.all.length,priorChannelCount+1,'an unsubscribed sender uses a one-shot channel');
    assert.ok(Channel.all.at(-1).closed,'one-shot sender channel is closed immediately');
    assert.deepEqual(received,[{type:'revalidate'},{type:'revalidate'}],'remote windows still receive identifier-free invalidation');
    Channel.failNextPost=true;
    announcePrivateFolderStateChange();
    assert.equal(stored.length,2,'storage is used when posting on BroadcastChannel fails');
    assert.equal(notifications,2,'an unsubscribed view is not notified by the fallback');
  }finally{
    for(const channel of Channel.all)channel.close();
    Object.defineProperty(globalThis,'window',{configurable:true,value:originalWindow});
    Object.defineProperty(globalThis,'localStorage',{configurable:true,value:originalStorage});
    Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:originalChannel});
  }
});
