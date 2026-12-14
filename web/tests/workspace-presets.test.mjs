import test from 'node:test';
import assert from 'node:assert/strict';
import {parseWorkspacePresets,readWorkspacePresets,writeWorkspacePresets,workspacePresetsStorageKey} from '../src/workspace-presets.ts';

const preset=(overrides={})=>({id:'layout-1',name:'Research',arrangement:'balanced',ratios:[.5,.6],...overrides});
function memoryStorage(seed={}){const values=new Map(Object.entries(seed));return {getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),values};}

test('saved layout parsing bounds names, count and ratios and rejects malformed records',()=>{
 const parsed=parseWorkspacePresets([preset(),preset({id:'layout-1',name:'duplicate'}),preset({id:'bad',arrangement:'freeform'}),preset({id:'bad-ratio',ratios:[.1]}),preset({id:'bad-long',name:'x'.repeat(49)})]);
 assert.deepEqual(parsed,[preset()]);
 assert.deepEqual(parseWorkspacePresets([preset({id:'grid',arrangement:'grid'})]),[preset({id:'grid',arrangement:'grid'})]);
 assert.equal(parseWorkspacePresets(Array.from({length:24},(_,i)=>preset({id:`layout-${i}`}))).length,20);
});

test('saved layout storage restores only validated layout metadata and handles unavailable storage',()=>{
 const storage=memoryStorage();
 assert.equal(writeWorkspacePresets(storage,[preset()]),true);
 assert.deepEqual(readWorkspacePresets(storage),[preset()]);
 assert.equal(storage.values.has(workspacePresetsStorageKey),true);
 assert.deepEqual(readWorkspacePresets({getItem:()=>'{broken'}),[]);
 assert.equal(writeWorkspacePresets({setItem:()=>{throw Error('blocked');}},[preset()]),false);
});
