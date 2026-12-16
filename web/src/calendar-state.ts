export type RecurringEvent = { due:string; repeat_days:number; status?:string };

const calendarDayNumber=(date:Date)=>Date.UTC(date.getFullYear(),date.getMonth(),date.getDate())/86400000;

export function eventOccursOn(event:RecurringEvent, day:Date):boolean {
 if(!event.due||event.status==='archived')return false;
 const start=new Date(event.due);
 if(Number.isNaN(start.getTime()))return false;
 const delta=calendarDayNumber(day)-calendarDayNumber(start);
 return delta>=0&&(delta===0||(event.repeat_days>0&&delta%event.repeat_days===0));
}

export function eventOccurrence(event:RecurringEvent, day:Date):Date {
 const start=new Date(event.due);
 return new Date(day.getFullYear(),day.getMonth(),day.getDate(),start.getHours(),start.getMinutes(),start.getSeconds(),start.getMilliseconds());
}
