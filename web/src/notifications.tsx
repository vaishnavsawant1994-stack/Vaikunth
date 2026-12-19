import {useEffect,useState} from 'react';

type NotificationItem={event_id:string;record_id:string;module:'automation'|'communication';kind:'reminder'|'alarm'|'timer'|'calendar_event';title:string;content:string;due:string;delivered_at:string};
type NotificationPage={notifications:NotificationItem[]};

export function NotificationCentre({onNavigate}:{onNavigate:(page:'automation'|'calendar')=>void}){
 const [items,setItems]=useState<NotificationItem[]>([]),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function refresh(signal?:AbortSignal){setBusy(true);setError('');try{const response=await fetch('/api/scheduler/reminders/history?limit=100',{cache:'no-store',signal});const body=await response.json() as NotificationPage&{detail?:unknown};if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Could not load notifications.');setItems(Array.isArray(body.notifications)?body.notifications:[]);}catch(e){if(!(e instanceof DOMException&&e.name==='AbortError'))setError(e instanceof Error?e.message:'Could not load notifications.');}finally{if(!signal?.aborted)setBusy(false);}}
 useEffect(()=>{const controller=new AbortController();void refresh(controller.signal);return()=>controller.abort();},[]);
 return <section className="platform-setup" aria-label="Notification Centre">
  <div className="everyday-cards"><div><strong>{items.length}</strong><small>Recent delivered notifications</small></div><button type="button" disabled={busy} onClick={()=>void refresh()}>Refresh</button></div>
  <p>Local reminders, alarms, timers and calendar events appear here after Vaikunth records their delivery. This history uses the existing schedule records.</p>
  {error&&<p role="alert">{error}</p>}
  {busy&&!items.length?<p role="status">Loading notifications…</p>:null}
  {items.map(item=><article className="platform-record" key={item.event_id}>
   <h2>{item.title}</h2><p>{item.content}</p>
   <small>{item.kind.replace('_',' ')} · Delivered {new Date(item.delivered_at).toLocaleString()} · Scheduled {new Date(item.due).toLocaleString()}</small>
   <button type="button" className="voice-inline" onClick={()=>onNavigate(item.module==='communication'?'calendar':'automation')}>{item.module==='communication'?'Open Calendar':'Open reminders and timers'}</button>
  </article>)}
  {!busy&&!error&&!items.length&&<p>No delivered notifications yet.</p>}
 </section>;
}
