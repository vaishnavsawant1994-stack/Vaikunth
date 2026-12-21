import {useEffect,useMemo,useState} from 'react';
import {platformApi} from './platform';
import {calendarDateKey,calendarVisibleDates,eventOccursOn,eventOccurrence,shiftCalendarDate,type CalendarRangeView} from './calendar-state';

type EventKind='calendar_event'|'meeting';
type EventRecord={id:string;module:'communication';kind:EventKind;title:string;content:string;tags:string;status:'active'|'review'|'done'|'archived';due:string;repeat_days:number;parent_id:string;created:string;updated:string};
const localDate=(value:string)=>{if(!value)return '';const date=new Date(value);return new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16);};
const dateKey=(date:Date)=>`${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
const fresh=(kind:EventKind='calendar_event')=>({module:'communication',kind,title:'',content:'',tags:'',status:'active',due:'',repeat_days:0,parent_id:''});

export function CalendarPage(){
 const [events,setEvents]=useState<EventRecord[]>([]);
 const [view,setView]=useState<CalendarRangeView>('month');
 const [selected,setSelected]=useState(()=>dateKey(new Date()));
 const [entry,setEntry]=useState(fresh);
 const [editing,setEditing]=useState('');
 const [busy,setBusy]=useState(false);
 const [notice,setNotice]=useState('');

 async function refresh(){
  const [calendar,meetings]=await Promise.all([
   platformApi('/records?module=communication&kind=calendar_event&limit=300'),
   platformApi('/records?module=communication&kind=meeting&limit=300'),
  ]);
  setEvents([...calendar.records,...meetings.records]);
 }
 useEffect(()=>{
  let live=true;
  const load=()=>{void refresh().catch(e=>{if(live)setNotice(e instanceof Error?e.message:'Could not load calendar events.');});};
  load();window.addEventListener('vaikunth:records-changed',load);
  return()=>{live=false;window.removeEventListener('vaikunth:records-changed',load);};
 },[]);

 const days=useMemo(()=>calendarVisibleDates(selected,view),[selected,view]);
 const selectedDay=new Date(`${selected}T12:00:00`);
 const selectedEvents=events
  .filter(event=>eventOccursOn(event,selectedDay))
  .sort((a,b)=>eventOccurrence(a,selectedDay).getTime()-eventOccurrence(b,selectedDay).getTime());
 const rangeTitle=view==='month'
  ?selectedDay.toLocaleDateString(undefined,{month:'long',year:'numeric'})
  :view==='week'
   ?`${days[0]?.toLocaleDateString(undefined,{month:'short',day:'numeric'})} – ${days[6]?.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})}`
   :selectedDay.toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric',year:'numeric'});

 function navigateRange(direction:-1|1){
  const key=shiftCalendarDate(selected,view,direction);
  setSelected(key);setEditing('');setEntry({...fresh(),due:`${key}T09:00`});
 }
 function goToday(){
  const key=dateKey(new Date());
  setSelected(key);setEditing('');setEntry({...fresh(),due:`${key}T09:00`});
 }
 async function save(){
  if(!entry.title.trim()||!entry.content.trim()||!entry.due)return;
  setBusy(true);setNotice('');
  try{
   await platformApi(editing?'/records/'+editing:'/records',editing?'PUT':'POST',{...entry,due:new Date(entry.due).toISOString()});
   setEntry(fresh());setEditing('');await refresh();
   setNotice(entry.kind==='meeting'?'Meeting plan saved locally. No invitations were sent.':'Calendar event saved locally.');
  }catch(e){setNotice(e instanceof Error?e.message:'Could not save the plan.');}
  finally{setBusy(false);}
 }
 async function remove(id:string){
  if(!window.confirm('Delete this calendar plan?'))return;
  setBusy(true);
  try{
   await platformApi('/records/'+id,'DELETE');await refresh();
   if(editing===id){setEditing('');setEntry(fresh());}
   setNotice('Calendar plan deleted.');
  }catch(e){setNotice(e instanceof Error?e.message:'Could not delete the plan.');}
  finally{setBusy(false);}
 }

 return <section className="platform-setup voice-setup" aria-label="Calendar">
  <p className="setup-intro">Plan local events and meetings. They are stored in Vaikunth and remain available offline. Attendees are notes only; no invitations or external calendar connections are sent.</p>
  <div className="calendar-view-controls" role="group" aria-label="Calendar view">
   {(['day','week','month'] as const).map(option=><button type="button" key={option} aria-label={`Calendar ${option} view`} aria-pressed={view===option} onClick={()=>setView(option)}>{option[0].toUpperCase()+option.slice(1)}</button>)}
  </div>
  <div className="calendar-month-nav">
   <button type="button" aria-label={`Previous ${view}`} onClick={()=>navigateRange(-1)}>‹</button>
   <h2 aria-live="polite">{rangeTitle}</h2>
   <button type="button" aria-label={`Next ${view}`} onClick={()=>navigateRange(1)}>›</button>
   <button type="button" className="calendar-today" onClick={goToday}>Today</button>
  </div>
  {view!=='day'&&<div role="grid" aria-label={view==='month'?'Monthly calendar':'Weekly calendar'} style={{display:'grid',gridTemplateColumns:'repeat(7,minmax(0,1fr))',gap:'.35rem'}}>
   {['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(day=><strong role="columnheader" key={day}>{day}</strong>)}
   {days.map(day=>{
    const key=calendarDateKey(day);const count=events.filter(event=>eventOccursOn(event,day)).length;
    return <button type="button" role="gridcell" aria-label={`${day.toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric'})}${count?`, ${count} plans`:''}`} aria-pressed={selected===key} key={key} onClick={()=>{setSelected(key);setEntry({...fresh(),due:`${key}T09:00`});setEditing('');}} style={{minHeight:'3.5rem',opacity:view==='month'&&day.getMonth()!==selectedDay.getMonth()?.55:1,border:selected===key?'2px solid var(--accent,#49c7d4)':undefined}}>
     <span>{day.getDate()}</span>{count>0&&<small style={{display:'block'}}>{count} plan{count===1?'':'s'}</small>}
    </button>;
   })}
  </div>}
  {view==='day'&&<p className="calendar-day-summary" aria-live="polite">{selectedEvents.length?`${selectedEvents.length} plan${selectedEvents.length===1?'':'s'} on this day.`:'No plans on this day.'}</p>}
  <h3>Plans on {selectedDay.toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric',year:'numeric'})}</h3>
  <div className="platform-record">
   <h4>{editing?'Edit plan':'Add plan'}</h4>
   <label>Type<select aria-label="Calendar plan type" value={entry.kind} disabled={!!editing} onChange={e=>setEntry({...entry,kind:e.target.value as EventKind,repeat_days:0})}><option value="calendar_event">Event</option><option value="meeting">Meeting</option></select></label>
   <label>Title<input maxLength={160} value={entry.title} onChange={e=>setEntry({...entry,title:e.target.value})}/></label>
   {entry.kind==='meeting'&&<label>Attendees (notes only, comma separated)<input maxLength={200} value={entry.tags} onChange={e=>setEntry({...entry,tags:e.target.value})}/></label>}
   <label>{entry.kind==='meeting'?'Agenda and notes':'Details'}<textarea rows={3} maxLength={50000} value={entry.content} onChange={e=>setEntry({...entry,content:e.target.value})}/></label>
   <label>Date and time<input type="datetime-local" value={localDate(entry.due)} onChange={e=>{const due=e.target.value?new Date(e.target.value).toISOString():'';setEntry({...entry,due});if(e.target.value)setSelected(dateKey(new Date(e.target.value)));}}/></label>
   {entry.kind==='calendar_event'&&<label>Repeat every days (0 = one-time)<input aria-label="Repeat every days" type="number" min="0" max="365" step="1" value={entry.repeat_days} onChange={e=>setEntry({...entry,repeat_days:Math.max(0,Math.min(365,Number(e.target.value)||0))})}/></label>}
   <div className="voice-actions"><button type="button" disabled={busy||!entry.title.trim()||!entry.content.trim()||!entry.due} onClick={()=>void save()}>{editing?'Update plan':`Save ${entry.kind==='meeting'?'meeting':'event'}`}</button>{editing&&<button type="button" disabled={busy} onClick={()=>{setEditing('');setEntry(fresh());}}>Cancel edit</button>}</div>
  </div>
  {selectedEvents.map(event=><article className="platform-record" key={event.id}>
   <h4>{event.kind==='meeting'?'Meeting':'Event'}: {event.title}</h4>
   <p>{eventOccurrence(event,selectedDay).toLocaleTimeString(undefined,{hour:'numeric',minute:'2-digit'})} · {event.status}{event.repeat_days?` · Repeats every ${event.repeat_days} days`:''}</p>
   {event.kind==='meeting'&&event.tags&&<p>Attendees: {event.tags}</p>}
   <p>{event.content}</p>
   <div className="voice-actions"><button type="button" disabled={busy} onClick={()=>{setEditing(event.id);setEntry({module:event.module,kind:event.kind,title:event.title,content:event.content,tags:event.tags,status:event.status,due:localDate(event.due),repeat_days:event.repeat_days,parent_id:''});}}>Edit</button><button type="button" disabled={busy} onClick={()=>void remove(event.id)}>Delete</button></div>
  </article>)}
  {!selectedEvents.length&&<p>No events or meetings scheduled for this day.</p>}
  {notice&&<p role="status">{notice}</p>}
 </section>;
}
