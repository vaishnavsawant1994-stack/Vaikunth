import test from 'node:test';
import assert from 'node:assert/strict';
import {calendarDateKey,calendarVisibleDates,eventOccursOn,eventOccurrence,shiftCalendarDate} from '../src/calendar-state.ts';

const event={due:'2030-01-01T15:30:00.000Z',repeat_days:7,status:'active'};

test('recurring calendar event follows its interval from the start date',()=>{
 assert.equal(eventOccursOn(event,new Date(2030,0,1,12)),true);
 assert.equal(eventOccursOn(event,new Date(2030,0,8,12)),true);
 assert.equal(eventOccursOn(event,new Date(2030,0,15,12)),true);
 assert.equal(eventOccursOn(event,new Date(2030,0,9,12)),false);
 assert.equal(eventOccursOn(event,new Date(2029,11,31,12)),false);
});

test('one-time events and archived events are filtered correctly',()=>{
 assert.equal(eventOccursOn({...event,repeat_days:0},new Date(2030,0,2,12)),false);
 assert.equal(eventOccursOn({...event,status:'archived'},new Date(2030,0,1,12)),false);
});

test('recurring occurrence preserves the event local clock time on its selected day',()=>{
 const occurrence=eventOccurrence(event,new Date(2030,0,8,12));
 assert.equal(occurrence.getDate(),8);
 assert.equal(occurrence.getHours(),new Date(event.due).getHours());
 assert.equal(occurrence.getMinutes(),new Date(event.due).getMinutes());
});

test('calendar day and week views return the selected local dates with Monday week starts',()=>{
 assert.deepEqual(calendarVisibleDates('2026-12-23','day').map(calendarDateKey),['2026-12-23']);
 assert.deepEqual(calendarVisibleDates('2026-12-27','week').map(calendarDateKey),[
  '2026-12-21','2026-12-22','2026-12-23','2026-12-24','2026-12-25','2026-12-26','2026-12-27',
 ]);
});

test('month view returns a six-week grid containing the selected month',()=>{
 const days=calendarVisibleDates('2026-12-15','month').map(calendarDateKey);
 assert.equal(days.length,42);
 assert.equal(days[0],'2026-11-30');
 assert.equal(days[41],'2027-01-10');
 assert.ok(days.includes('2026-12-15'));
 assert.deepEqual(calendarVisibleDates('bad-date','week'),[]);
});

test('calendar navigation advances day, week, and month without month-end overflow',()=>{
 assert.equal(shiftCalendarDate('2026-12-21','day',1),'2026-12-22');
 assert.equal(shiftCalendarDate('2026-12-21','week',-1),'2026-12-14');
 assert.equal(shiftCalendarDate('2026-01-31','month',1),'2026-02-28');
 assert.equal(shiftCalendarDate('2024-01-31','month',1),'2024-02-29');
 assert.equal(shiftCalendarDate('2026-03-31','month',-1),'2026-02-28');
});
