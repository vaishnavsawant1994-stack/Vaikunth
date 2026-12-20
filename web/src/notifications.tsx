import {useEffect,useState} from 'react';

type NotificationItem={event_id:string;record_id:string;module:'automation'|'communication';kind:'reminder'|'alarm'|'timer'|'calendar_event';title:string;content:string;due:string;delivered_at:string};
type NotificationPage={notifications:NotificationItem[];retention_days:number};

export function NotificationCentre({onNavigate}:{onNavigate:(page:'automation'|'calendar')=>void}){
 const [items,setItems]=useState<NotificationItem[]>([]),[retentionDays,setRetentionDays]=useState(90),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function refresh(signal?:AbortSignal){setBusy(true);setError('');try{const response=await fetch('/api/scheduler/reminders/history?limit=100',{cache:'no-store',signal});const body=await response.json() as NotificationPage&{detail?:unknown};if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Could not load notifications.');setItems(Array.isArray(body.notifications)?body.notifications:[]);setRetentionDays(Number.isInteger(body.retention_days)?body.retention_days:90);}catch(e){if(!(e instanceof DOMException&&e.name==='AbortError'))setError(e instanceof Error?e.message:'Could not load notifications.');}finally{if(!signal?.aborted)setBusy(false);}}
 async function mutate(path:string,payload?:unknown){setBusy(true);setError('');try{const response=await fetch('/api/scheduler/reminders/history/'+path,{method:path==='preferences'?'PUT':'POST',headers:{'Content-Type':'application/json'},body:payload?JSON.stringify(payload):undefined});const body=await response.json().catch(()=>({})) as {detail?:unknown};if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Could not update notification history.');await refresh();}catch(e){setError(e instanceof Error?e.message:'Could not update notification history.');setBusy(false);}}
 useEffect(()=>{
  let disposed=false,running=false;
  let controller:AbortController|null=null;
  const refreshVisible=()=>{
   if(disposed||document.visibilityState==='hidden'||running)return;
   running=true;controller=new AbortController();
   void refresh(controller.signal).finally(()=>{running=false;controller=null;});
  };
  refreshVisible();
  const interval=window.setInterval(refreshVisible,15_000);
  const onVisibility=()=>{if(document.visibilityState==='visible')refreshVisible();};
  window.addEventListener('vaikunth:records-changed',refreshVisible);
  document.addEventListener('visibilitychange',onVisibility);
  return()=>{disposed=true;window.clearInterval(interval);controller?.abort();window.removeEventListener('vaikunth:records-changed',refreshVisible);document.removeEventListener('visibilitychange',onVisibility);};
 },[]);
 return <section className="platform-setup" aria-label="Notification Centre">
  <div className="everyday-cards"><div><strong>{items.length}</strong><small>Recent delivered notifications</small></div><button type="button" disabled={busy} onClick={()=>void refresh()}>Refresh</button><button type="button" disabled={busy||!items.length} onClick={()=>{if(confirm('Clear delivered notifications from this Centre? Scheduler delivery records will be retained to prevent duplicate delivery.'))void mutate('clear');}}>Clear history</button></div>
  <label>Keep delivered notifications <select aria-label="Notification retention" disabled={busy} value={retentionDays} onChange={event=>void mutate('preferences',{retention_days:Number(event.target.value)})}><option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option><option value={180}>180 days</option><option value={365}>1 year</option><option value={0}>Forever</option></select></label>
  <p>Local reminders, alarms, timers and calendar events appear here after Vaikunth records their delivery. Clear hides items from this Centre while preserving scheduler deduplication records.</p>
  {error&&<p role="alert">{error}</p>}
  {busy&&!items.length?<p role="status">Loading notifications…</p>:null}
  {items.map(item=><article className="platform-record" key={item.event_id}>
   <h2>{item.title}</h2><p>{item.content}</p>
   <small>{item.kind.replace('_',' ')} · Delivered {new Date(item.delivered_at).toLocaleString()} · Scheduled {new Date(item.due).toLocaleString()}</small>
   <button type="button" className="voice-inline" onClick={()=>onNavigate(item.module==='communication'?'calendar':'automation')}>{item.module==='communication'?'Open Calendar':'Open reminders and timers'}</button><button type="button" className="voice-inline" disabled={busy} onClick={()=>void mutate('dismiss',{event_id:item.event_id})}>Dismiss</button>
  </article>)}
  {!busy&&!error&&!items.length&&<p>No delivered notifications yet.</p>}
 </section>;
}
