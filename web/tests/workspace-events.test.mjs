import test from 'node:test';
import assert from 'node:assert/strict';
import {installWorkspaceEventBridge,publishWorkspaceRecordChanges,subscribeWorkspaceRecordChanges,WORKSPACE_RECORDS_CHANGED} from '../src/workspace-events.ts';

class FakeChannel{
 static peers=new Map();static messages=[];
 constructor(name){this.name=name;this.onmessage=null;this.closed=false;const peers=FakeChannel.peers.get(name)||new Set();peers.add(this);FakeChannel.peers.set(name,peers);}
 postMessage(data){FakeChannel.messages.push(structuredClone(data));for(const peer of FakeChannel.peers.get(this.name)||[])if(peer!==this&&!peer.closed)queueMicrotask(()=>peer.onmessage?.({data:structuredClone(data)}));}
 close(){this.closed=true;FakeChannel.peers.get(this.name)?.delete(this);}
}

test('record invalidation reaches peer windows without relaying record payloads or echoing',async()=>{
 FakeChannel.peers.clear();FakeChannel.messages=[];
 const first=new EventTarget(),second=new EventTarget();let firstCalls=0,secondCalls=0,peerDetail;
 first.addEventListener(WORKSPACE_RECORDS_CHANGED,()=>firstCalls++);
 second.addEventListener(WORKSPACE_RECORDS_CHANGED,event=>{secondCalls++;peerDetail=event.detail;});
 const stopFirst=installWorkspaceEventBridge(first,()=>new FakeChannel('test-workspace'));
 const stopSecond=installWorkspaceEventBridge(second,()=>new FakeChannel('test-workspace'));
 const change=new Event(WORKSPACE_RECORDS_CHANGED);
 Object.defineProperty(change,'detail',{value:{privateChat:'must not be relayed'}});
 first.dispatchEvent(change);
 await new Promise(resolve=>setTimeout(resolve,0));
 assert.equal(firstCalls,1);
 assert.equal(secondCalls,1);
 assert.deepEqual(FakeChannel.messages,[{type:WORKSPACE_RECORDS_CHANGED}]);
 assert.deepEqual(peerDetail,{__vaikunthCrossWindow:true});
 stopFirst();stopSecond();
});

test('unsupported cross-window transport leaves local events available',()=>{
 const target=new EventTarget();let calls=0;
 target.addEventListener(WORKSPACE_RECORDS_CHANGED,()=>calls++);
 const dispose=installWorkspaceEventBridge(target,()=>{throw new Error('unavailable');});
 target.dispatchEvent(new Event(WORKSPACE_RECORDS_CHANGED));
 assert.equal(calls,1);
 dispose();
});

test('workspace views can refresh on record invalidation and unsubscribe on unmount',()=>{
 const target=new EventTarget();let calls=0;
 const dispose=subscribeWorkspaceRecordChanges(target,()=>calls++);
 target.dispatchEvent(new Event(WORKSPACE_RECORDS_CHANGED));
 assert.equal(calls,1);
 dispose();
 target.dispatchEvent(new Event(WORKSPACE_RECORDS_CHANGED));
 assert.equal(calls,1);
});

test('record mutations publish an empty invalidation event to peer-window bridge',async()=>{
 FakeChannel.peers.clear();FakeChannel.messages=[];
 const source=new EventTarget(),peer=new EventTarget();let peerCalls=0;
 peer.addEventListener(WORKSPACE_RECORDS_CHANGED,()=>peerCalls++);
 const stopSource=installWorkspaceEventBridge(source,()=>new FakeChannel('test-mutation-publish'));
 const stopPeer=installWorkspaceEventBridge(peer,()=>new FakeChannel('test-mutation-publish'));
 publishWorkspaceRecordChanges(source);
 await new Promise(resolve=>setTimeout(resolve,0));
 assert.equal(peerCalls,1);
 assert.deepEqual(FakeChannel.messages,[{type:WORKSPACE_RECORDS_CHANGED}]);
 stopSource();stopPeer();
});

test('workspace event bridge preserves local behavior when BroadcastChannel is absent',()=>{
 const original=globalThis.BroadcastChannel;
 const target=new EventTarget();let calls=0;
 target.addEventListener(WORKSPACE_RECORDS_CHANGED,()=>calls++);
 try{
  Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:undefined});
  const dispose=installWorkspaceEventBridge(target);
  publishWorkspaceRecordChanges(target);
  assert.equal(calls,1);
  dispose();
 }finally{
  Object.defineProperty(globalThis,'BroadcastChannel',{configurable:true,value:original});
 }
});
