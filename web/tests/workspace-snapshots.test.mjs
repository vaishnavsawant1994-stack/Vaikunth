import test from 'node:test';
import assert from 'node:assert/strict';
import {addWorkspaceSnapshot,createWorkspaceSnapshot,deleteWorkspaceSnapshot,findWorkspaceSnapshot,parseWorkspaceSnapshotStore,readWorkspaceSnapshots,validateWorkspaceSnapshotStore,writeWorkspaceSnapshots} from '../src/workspace-snapshots.ts';

const tabs=['11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222'];
const sample=(overrides={})=>({id:'snapshot-one',name:'Research setup',createdAt:'2026-12-14T00:00:00.000Z',workspaceId:'workspace-research',activeTabId:tabs[0],layout:{version:1,workspaceId:'workspace-research',root:{type:'group',id:'root',activePanelId:'primary-tab',panels:[{id:'primary-tab',kind:'chat',conversationId:'conversation-one'}]}},tabIds:[...tabs],tabGroups:[{id:'group-one',name:'Research',color:'cyan',collapsed:false,tabIds:[tabs[0]]}],...overrides});

test('manual workspace snapshots preserve bounded references but never tab content or Temporary Chat',()=>{
  const snapshot=createWorkspaceSnapshot(sample(),new Set([tabs[1]]));
  assert.deepEqual(snapshot.tabIds,[tabs[0]]);
  assert.deepEqual(snapshot.tabGroups[0].tabIds,[tabs[0]]);
  assert.equal(JSON.stringify(snapshot).includes('content'),false);
  assert.throws(()=>createWorkspaceSnapshot(sample({activeTabId:tabs[1]}),new Set([tabs[1]])),/active tab is temporary/);
});

test('snapshot store validates schema, bounds, groups and stable identifiers',()=>{
  assert.equal(validateWorkspaceSnapshotStore({version:1,snapshots:[sample()]}).snapshots.length,1);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:2,snapshots:[]}),/version or size/);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:1,snapshots:[{...sample(),content:'must not persist'}]}),/unsupported fields/);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:1,snapshots:[sample({activeTabId:'outside'})]}),/tab references/);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:1,snapshots:Array.from({length:21},(_,i)=>sample({id:'snapshot-'+i}))}),/version or size/);
});

test('snapshot storage round-trips and deletion does not affect the workspace registry',()=>{
  const values=new Map(),storage={getItem:key=>values.get(key)||null,setItem:(key,value)=>values.set(key,value)},created=sample();
  const added=addWorkspaceSnapshot([],created);assert.equal(writeWorkspaceSnapshots(storage,added),true);
  assert.equal(readWorkspaceSnapshots(storage).length,1);assert.equal(parseWorkspaceSnapshotStore(values.values().next().value).snapshots[0].workspaceId,'workspace-research');
  assert.equal(findWorkspaceSnapshot(added,created.id).id,created.id);assert.deepEqual(deleteWorkspaceSnapshot(added,created.id),[]);
  assert.throws(()=>addWorkspaceSnapshot(Array.from({length:20},(_,i)=>sample({id:'snapshot-'+i})),sample()),/limit/);
});

test('snapshot storage denial remains non-fatal',()=>{
  assert.equal(readWorkspaceSnapshots({getItem(){throw Error('blocked')}}).length,0);
  assert.equal(writeWorkspaceSnapshots({setItem(){throw Error('blocked')}},[sample()]),false);
});
