import test from 'node:test';
import assert from 'node:assert/strict';
import {installWorkspaceEventBridge,publishWorkspaceRecordChanges,WORKSPACE_RECORDS_CHANGED} from '../src/workspace-events.ts';

test('workspace invalidation crosses windows without record payloads or echo loops',()=>{
  const peers=new Set();
  class Channel{
    onmessage=null;
    closed=false;
    constructor(name){this.name=name;peers.add(this);}
    postMessage(message){for(const peer of peers)if(peer!==this&&!peer.closed&&peer.name===this.name)peer.onmessage?.({data:structuredClone(message)});}
    close(){this.closed=true;peers.delete(this);}
  }
  const factory=name=>new Channel(name);
  const first=new EventTarget();
  const second=new EventTarget();
  let firstEvents=0;
  let secondEvents=0;
  let relayedDetail;
  first.addEventListener(WORKSPACE_RECORDS_CHANGED,()=>firstEvents++);
  second.addEventListener(WORKSPACE_RECORDS_CHANGED,event=>{secondEvents++;relayedDetail=event.detail;});
  const stopFirst=installWorkspaceEventBridge(first,factory);
  const stopSecond=installWorkspaceEventBridge(second,factory);
  try{
    publishWorkspaceRecordChanges(first);
    assert.equal(firstEvents,1);
    assert.equal(secondEvents,1);
    assert.deepEqual(Object.keys(relayedDetail).sort(),['__vaikunthCrossWindow']);
    assert.equal(relayedDetail.record,undefined);
    assert.equal(relayedDetail.content,undefined);
  }finally{
    stopFirst();
    stopSecond();
    for(const peer of [...peers])peer.close();
  }
});

test('workspace invalidation bridge degrades safely when BroadcastChannel is unavailable',()=>{
  const target=new EventTarget();
  const original=globalThis.BroadcastChannel;
  try{
    Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:undefined});
    const stop=installWorkspaceEventBridge(target);
    assert.doesNotThrow(()=>publishWorkspaceRecordChanges(target));
    stop();
  }finally{
    Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:original});
  }
});
