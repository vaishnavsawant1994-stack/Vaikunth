import test from 'node:test';
import assert from 'node:assert/strict';
import {addWorkspaceSnapshot,createWorkspaceSnapshot,deleteWorkspaceSnapshot,findWorkspaceSnapshot,parseWorkspaceSnapshotStore,readAutomaticWorkspaceSnapshots,readWorkspaceSnapshots,upsertWorkspaceSnapshot,validateWorkspaceSnapshotStore,workspaceSnapshotBackupStorageKey,workspaceSnapshotStorageKey,writeAutomaticWorkspaceSnapshots,writeWorkspaceSnapshots} from '../src/workspace-snapshots.ts';

const tabs=['11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222'];
const sample=(overrides={})=>({id:'snapshot-one',name:'Research setup',createdAt:'2026-12-14T00:00:00.000Z',workspaceId:'workspace-research',activeTabId:tabs[0],layout:{version:1,workspaceId:'workspace-research',root:{type:'group',id:'root',activePanelId:'primary-tab',panels:[{id:'primary-tab',kind:'chat',conversationId:'conversation-one'}]}},tabIds:[...tabs],tabs:[{id:tabs[0],conversationId:'conversation-one',recoveryId:'recovery-one',folderId:'',preferredModel:'qwen2.5:0.5b-instruct',providerPreference:'local',useContext:true,detailTab:'Chat',scrollTop:18,pinned:false,groupId:'group-one'},{id:tabs[1],conversationId:null,recoveryId:'recovery-two',folderId:'',preferredModel:'',providerPreference:'default',useContext:false,detailTab:'Chat',scrollTop:0,pinned:false,groupId:''}],tabGroups:[{id:'group-one',name:'Research',color:'cyan',collapsed:false,tabIds:[tabs[0]]}],...overrides});

test('manual workspace snapshots preserve bounded references but never tab content or Temporary Chat',()=>{
  const snapshot=createWorkspaceSnapshot(sample(),new Set([tabs[1]]));
  assert.deepEqual(snapshot.tabIds,[tabs[0]]);
  assert.deepEqual(snapshot.tabs.map(tab=>tab.id),[tabs[0]]);
  assert.deepEqual(snapshot.tabGroups[0].tabIds,[tabs[0]]);
  assert.equal(JSON.stringify(snapshot).includes('content'),false);
  assert.throws(()=>createWorkspaceSnapshot(sample({activeTabId:tabs[1]}),new Set([tabs[1]])),/active tab is temporary/);
});

test('snapshot store validates schema, bounds, groups and stable identifiers',()=>{
  assert.equal(validateWorkspaceSnapshotStore({version:2,snapshots:[sample()]}).snapshots.length,1);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:3,snapshots:[]}),/version or size/);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:2,snapshots:[{...sample(),content:'must not persist'}]}),/unsupported fields/);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:2,snapshots:[sample({activeTabId:'outside'})]}),/tab references/);
  assert.throws(()=>validateWorkspaceSnapshotStore({version:2,snapshots:Array.from({length:21},(_,i)=>sample({id:'snapshot-'+i}))}),/version or size/);
});

test('per-tab provider preference survives snapshot validation and old snapshots default safely',()=>{
  const parsed=validateWorkspaceSnapshotStore({version:2,snapshots:[sample()]}).snapshots[0];
  assert.equal(parsed.tabs[0].providerPreference,'local');
  const legacy=sample();delete legacy.tabs[0].providerPreference;
  const migrated=validateWorkspaceSnapshotStore({version:2,snapshots:[legacy]}).snapshots[0];
  assert.equal(migrated.tabs[0].providerPreference,'default');
  const air=sample();air.tabs[0].providerPreference='air';
  assert.equal(validateWorkspaceSnapshotStore({version:2,snapshots:[air]}).snapshots[0].tabs[0].providerPreference,'air');
});

test('version-one snapshots migrate to reference-only version two records',()=>{
  const {tabs:ignored,...legacy}=sample();
  const migrated=parseWorkspaceSnapshotStore(JSON.stringify({version:1,snapshots:[legacy]}));
  assert.equal(migrated.version,2);assert.deepEqual(migrated.snapshots[0].tabs.map(tab=>tab.conversationId),[null,null]);
});

test('snapshot storage round-trips and deletion does not affect the workspace registry',()=>{
  const values=new Map(),storage={getItem:key=>values.get(key)||null,setItem:(key,value)=>values.set(key,value)},created=sample();
  const added=addWorkspaceSnapshot([],created);assert.equal(writeWorkspaceSnapshots(storage,added),true);
  assert.equal(readWorkspaceSnapshots(storage).length,1);assert.equal(parseWorkspaceSnapshotStore(values.values().next().value).snapshots[0].workspaceId,'workspace-research');
  assert.equal(findWorkspaceSnapshot(added,created.id).id,created.id);assert.deepEqual(deleteWorkspaceSnapshot(added,created.id),[]);
  assert.throws(()=>addWorkspaceSnapshot(Array.from({length:20},(_,i)=>sample({id:'snapshot-'+i})),sample()),/limit/);
});

test('interrupted snapshot writes preserve a validated previous generation for recovery',()=>{
  const current=[sample({id:'snapshot-current'})],next=[sample({id:'snapshot-next'})],values=new Map([[workspaceSnapshotStorageKey,JSON.stringify({version:2,snapshots:current})]]);
  let interruptPrimary=true;
  const storage={getItem:key=>values.get(key)||null,setItem(key,value){if(key===workspaceSnapshotStorageKey&&interruptPrimary)throw Error('simulated interruption');values.set(key,value);}};
  assert.equal(writeWorkspaceSnapshots(storage,next),false);
  assert.equal(readWorkspaceSnapshots(storage)[0].id,'snapshot-current');
  assert.ok(values.has(workspaceSnapshotBackupStorageKey));
  values.set(workspaceSnapshotStorageKey,'{corrupt primary');
  assert.equal(readWorkspaceSnapshots(storage)[0].id,'snapshot-current');
  interruptPrimary=false;
  assert.equal(writeWorkspaceSnapshots(storage,next),true);
  assert.equal(readWorkspaceSnapshots(storage)[0].id,'snapshot-next');
});

test('automatic snapshots replace their own entry without evicting manual snapshots',()=>{
  const manual=sample({id:'manual-one'}),automatic=sample({id:'automatic-workspace-research',name:'Automatic · Research'});
  const first=upsertWorkspaceSnapshot([manual],automatic);
  const refreshed=upsertWorkspaceSnapshot(first,{...automatic,createdAt:'2026-12-14T01:00:00.000Z'});
  assert.equal(refreshed.length,2);assert.equal(refreshed[0].id,manual.id);assert.equal(refreshed[1].createdAt,'2026-12-14T01:00:00.000Z');
  assert.throws(()=>upsertWorkspaceSnapshot(Array.from({length:20},(_,i)=>sample({id:'manual-'+i})),automatic),/limit/);
});

test('automatic snapshot preference is opt-in and unavailable storage remains disabled',()=>{
  const values=new Map(),storage={getItem:key=>values.get(key)||null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
  assert.equal(readAutomaticWorkspaceSnapshots(storage),false);assert.equal(writeAutomaticWorkspaceSnapshots(storage,true),true);assert.equal(readAutomaticWorkspaceSnapshots(storage),true);
  assert.equal(writeAutomaticWorkspaceSnapshots(storage,false),true);assert.equal(readAutomaticWorkspaceSnapshots(storage),false);
  assert.equal(readAutomaticWorkspaceSnapshots({getItem(){throw Error('blocked');}}),false);
  assert.equal(writeAutomaticWorkspaceSnapshots({setItem(){throw Error('blocked');},removeItem(){}},true),false);
});

test('snapshot storage denial remains non-fatal',()=>{
  assert.equal(readWorkspaceSnapshots({getItem(){throw Error('blocked')}}).length,0);
  assert.equal(writeWorkspaceSnapshots({getItem(){return null;},setItem(){throw Error('blocked')}},[sample()]),false);
});
