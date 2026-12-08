import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withInferenceSlot} from '../src/inference-queue.ts';

function deferred(){
 let resolve;
 const promise=new Promise(done=>{resolve=done;});
 return {promise,resolve};
}

const turn=()=>new Promise(resolve=>setImmediate(resolve));

test('inference slots serialize model calls',async()=>{
 const firstGate=deferred(),started=[];
 const first=withInferenceSlot(async()=>{started.push('first');await firstGate.promise;return 'one';});
 const second=withInferenceSlot(async()=>{started.push('second');return 'two';});
 await turn();
 assert.deepEqual(started,['first']);
 firstGate.resolve();
 assert.deepEqual(await Promise.all([first,second]),['one','two']);
 assert.deepEqual(started,['first','second']);
});

test('cancelling a queued call does not block the next call',async()=>{
 const firstGate=deferred(),started=[],controller=new AbortController();
 const first=withInferenceSlot(async()=>{started.push('first');await firstGate.promise;});
 const cancelled=withInferenceSlot(async()=>{started.push('cancelled task');},controller.signal);
 const third=withInferenceSlot(async()=>{started.push('third');return 'ready';});
 await turn();
 controller.abort();
 await assert.rejects(cancelled,{name:'AbortError'});
 assert.deepEqual(started,['first']);
 firstGate.resolve();
 await first;
 assert.equal(await third,'ready');
 assert.deepEqual(started,['first','third']);
});

test('an already aborted queued call never invokes its task',async()=>{
 const firstGate=deferred(),controller=new AbortController(),started=[];
 const first=withInferenceSlot(async()=>{await firstGate.promise;});
 controller.abort();
 const queued=withInferenceSlot(async()=>{started.push('should not run');},controller.signal);
 const rejected=assert.rejects(queued,{name:'AbortError'});
 await turn();
 await rejected;
 firstGate.resolve();
 await first;
 assert.deepEqual(started,[]);
});
