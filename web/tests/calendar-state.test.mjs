import test from 'node:test';
import assert from 'node:assert/strict';
import {eventOccursOn,eventOccurrence} from '../src/calendar-state.ts';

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
