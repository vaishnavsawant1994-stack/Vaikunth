export type RecurringEvent = { due:string; repeat_days:number; status?:string };
export type CalendarRangeView = 'day'|'week'|'month';

const calendarDayNumber=(date:Date)=>Date.UTC(date.getFullYear(),date.getMonth(),date.getDate())/86400000;
const parseDayKey=(key:string)=>{
 const match=/^(\d{4})-(\d{2})-(\d{2})$/.exec(key);
 if(!match)return null;
 const date=new Date(Number(match[1]),Number(match[2])-1,Number(match[3]),12);
 return date.getFullYear()===Number(match[1])&&date.getMonth()===Number(match[2])-1&&date.getDate()===Number(match[3])?date:null;
};

export function calendarDateKey(date:Date):string {
 return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
}

export function calendarVisibleDates(selectedKey:string, view:CalendarRangeView):Date[] {
 const selected=parseDayKey(selectedKey);
 if(!selected)return [];
 if(view==='day')return [selected];
 const first=view==='week'
  ? new Date(selected.getFullYear(),selected.getMonth(),selected.getDate()-((selected.getDay()+6)%7),12)
  : new Date(selected.getFullYear(),selected.getMonth(),1,12);
 if(view==='month')first.setDate(first.getDate()-((first.getDay()+6)%7));
 const count=view==='week'?7:42;
 return Array.from({length:count},(_,index)=>new Date(first.getFullYear(),first.getMonth(),first.getDate()+index,12));
}

export function shiftCalendarDate(selectedKey:string, view:CalendarRangeView, direction:-1|1):string {
 const selected=parseDayKey(selectedKey);
 if(!selected)return selectedKey;
 if(view==='day')selected.setDate(selected.getDate()+direction);
 else if(view==='week')selected.setDate(selected.getDate()+direction*7);
 else {
  const day=selected.getDate();
  const target=new Date(selected.getFullYear(),selected.getMonth()+direction,1,12);
  const lastDay=new Date(target.getFullYear(),target.getMonth()+1,0,12).getDate();
  target.setDate(Math.min(day,lastDay));
  return calendarDateKey(target);
 }
 return calendarDateKey(selected);
}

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
