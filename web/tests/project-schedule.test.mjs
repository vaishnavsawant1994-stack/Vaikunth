import test from 'node:test';
import assert from 'node:assert/strict';
import {projectScheduleGroups} from '../src/project-schedule.ts';

test('project schedule groups linked work by local due date and completion',()=>{
 const now=new Date(2026,11,21,15,30);
 const items=[
  {id:'later',title:'Later',kind:'task',status:'active',due:'2026-12-24T09:00:00'},
  {id:'done',title:'Done',kind:'milestone',status:'done',due:'2026-12-20T09:00:00'},
  {id:'today',title:'Today',kind:'task',status:'active',due:'2026-12-21T17:00:00'},
  {id:'late',title:'Late',kind:'task',status:'review',due:'2026-12-20T09:00:00'},
  {id:'none',title:'No date',kind:'task',status:'active',due:''},
 ];
 assert.deepEqual(projectScheduleGroups(items,now).map(g=>[g.key,g.items.map(i=>i.id)]),[
  ['overdue',['late']],['today',['today']],['upcoming',['later']],['unscheduled',['none']],['completed',['done']],
 ]);
});

test('project schedule treats invalid deadlines as unscheduled and orders dated work',()=>{
 const items=[
  {id:'bad',title:'Bad date',kind:'task',status:'active',due:'invalid'},
  {id:'b',title:'B',kind:'task',status:'active',due:'2026-12-22T12:00:00Z'},
  {id:'a',title:'A',kind:'milestone',status:'active',due:'2026-12-22T08:00:00Z'},
 ];
 const groups=projectScheduleGroups(items,new Date('2026-12-21T00:00:00Z'));
 assert.deepEqual(groups.find(g=>g.key==='upcoming')?.items.map(i=>i.id),['a','b']);
 assert.deepEqual(groups.find(g=>g.key==='unscheduled')?.items.map(i=>i.id),['bad']);
});
