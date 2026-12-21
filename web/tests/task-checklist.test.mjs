import test from 'node:test';
import assert from 'node:assert/strict';
import {checklistProgress,checklistTaskRecord,rootWorkspaceRecords,taskWorkspaceRecords} from '../src/task-checklist.ts';

test('checklist items become canonical one-level Workspace tasks under their parent',()=>{
 const item=checklistTaskRecord({id:'parent-1',project_id:'project-1'},'  Confirm backup  ');
 assert.deepEqual(item,{module:'workspace',kind:'task',title:'Confirm backup',content:'Confirm backup',tags:'',status:'active',due:'',repeat_days:0,parent_id:'parent-1',project_id:'project-1'});
 assert.throws(()=>checklistTaskRecord({id:'parent-1'},'   '),/title is required/);
});

test('checklist progress reports completed, total, and safe empty progress bounds',()=>{
 assert.deepEqual(checklistProgress([{status:'done'},{status:'active'},{status:'done'}]),{completed:2,total:3,progressMax:3});
 assert.deepEqual(checklistProgress([]),{completed:0,total:0,progressMax:1});
});

test('unfiltered Workspace roots do not duplicate nested checklist tasks while search can reveal them',()=>{
 const rows=[{id:'list',parent_id:''},{id:'parent',parent_id:''},{id:'child',parent_id:'parent'}];
 assert.deepEqual(rootWorkspaceRecords(rows,''),[rows[0],rows[1]]);
 assert.deepEqual(rootWorkspaceRecords(rows,'child'),rows);
});

test('Tasks & Reminders loads list parents so manually linked tasks remain visible',()=>{
 const rows=[
  {id:'list',kind:'list',parent_id:''},
  {id:'listed-task',kind:'task',parent_id:'list'},
  {id:'standalone-task',kind:'task',parent_id:''},
  {id:'subtask',kind:'task',parent_id:'standalone-task'},
  {id:'project',kind:'project',parent_id:''},
 ];
 assert.deepEqual(taskWorkspaceRecords(rows,''),[rows[0],rows[2]]);
 assert.deepEqual(taskWorkspaceRecords(rows.filter(row=>row.id==='listed-task'),'listed-task'),[rows[1]]);
 assert.deepEqual(taskWorkspaceRecords(rows.filter(row=>row.id==='subtask'),'subtask'),[rows[3]]);
});
