import {useEffect,useState,type FormEvent} from 'react';
import {canResumeNativeApplicationFromHistory,canRetryNativeApplicationClaim,isNativeApplicationReceipt,nativeApplicationStatusLabel} from './action-native-launch';
import {isCompoundActionInstruction,normalizeActionDictation} from './action-desk-state';

type Plan={action:'task.create'|'task.complete'|'task.reschedule'|'task.rename'|'list.create'|'list.rename'|'note.create'|'note.append'|'document.create'|'preference.remember'|'reminder.create'|'reminder.cancel'|'reminder.reschedule'|'alarm.create'|'project.create'|'project.rename'|'milestone.create'|'timer.create'|'calendar_event.create'|'application.open';title:string;content:string;due:string;repeat_days:number;parent_id:string;parent_title:string;project_id:string;project_title:string;target_id:string;target_title:string;expected_updated:string;depends_on_index?:number|null;confirmation_required:true};
type Receipt={receipt_id:string;action:string;status:string;record:{id:string;title:string;module:string;kind:string;due?:string};native_launch?:{app_id:string;status:'pending'|'launching'|'launched'|'failed'|'interrupted';process_id?:number};replayed?:boolean};
type ReceiptSummary={id:string;action:string;status:string;created:string;record_id:string;native_launch_status?:string;native_launch_app_id?:string};
type CompoundResult={status:'completed'|'partial';completed:Receipt[];failed_index:number|null;error:string;retryable:boolean};
async function api<T>(path:string,init?:RequestInit):Promise<T>{
 const response=await fetch('/api/actions'+path,{...init,headers:{'Content-Type':'application/json',...(init?.headers||{})}});
 const body=await response.json().catch(()=>({}));
 if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:'The action request failed.');
 return body as T;
}

export function UniversalActionDesk({open,onClose,onDictate,dictationReady=false,dictationUnavailableReason='',voiceRecording=false,voiceBusy=false,voiceNotice='',onStopVoice=()=>{},onCancelVoice=()=>{}}:{open:boolean;onClose:()=>void;onDictate?:(onText:(text:string)=>void)=>void;dictationReady?:boolean;dictationUnavailableReason?:string;voiceRecording?:boolean;voiceBusy?:boolean;voiceNotice?:string;onStopVoice?:()=>void;onCancelVoice?:()=>void}){
 const [instruction,setInstruction]=useState('');const [plans,setPlans]=useState<Plan[]>([]);const [key,setKey]=useState('');const [receipts,setReceipts]=useState<Receipt[]>([]);const [history,setHistory]=useState<ReceiptSummary[]>([]);const [error,setError]=useState('');const [busy,setBusy]=useState(false);const [nativeDesktop,setNativeDesktop]=useState(false);
 async function refresh(){try{setHistory((await api<{receipts:ReceiptSummary[]}>('/receipts')).receipts);}catch(e){setError(e instanceof Error?e.message:'Could not load action history.');}}
 useEffect(()=>{
  if(!open){
   // A preview is a single explicit-approval session. Do not carry its
   // instruction, preview or approval key into a later visit to the desk.
   setInstruction('');setPlans([]);setKey('');setReceipts([]);setError('');
   return;
  }
  void refresh();
 },[open]);
 useEffect(()=>{if(!open)return;let alive=true;void import('@tauri-apps/api/core').then(({isTauri})=>{if(alive)setNativeDesktop(isTauri());}).catch(()=>{if(alive)setNativeDesktop(false);});return()=>{alive=false;};},[open]);
 async function preview(event:FormEvent){
  event.preventDefault();setBusy(true);setError('');setReceipts([]);setPlans([]);
  const payload={instruction,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'};
  try{
   if(isCompoundActionInstruction(instruction)){const next=await api<{actions:Plan[]}>('/compound/preview',{method:'POST',body:JSON.stringify(payload)});setPlans(next.actions);}
   else{const next=await api<Plan>('/preview',{method:'POST',body:JSON.stringify(payload)});setPlans([next]);}
   setKey(crypto.randomUUID());
  }catch(e){setError(e instanceof Error?e.message:'Could not prepare the action.');}finally{setBusy(false);}
 }
 async function runNativeLaunch(receiptId:string){
  const {invoke}=await import('@tauri-apps/api/core');
  const result=await invoke<{receipt_id:string;app_id:string;status:'launching'|'launched'|'failed'|'pending'|'interrupted';process_id:number}>('desktop_execute_approved_builtin_app',{receiptId});
  const title=result.app_id==='calculator'?'Calculator':'Notepad';
  setReceipts(current=>current.some(item=>item.receipt_id===receiptId)?current.map(item=>item.receipt_id===receiptId?{...item,native_launch:{app_id:result.app_id,status:result.status,process_id:result.process_id}}:item):[...current,{receipt_id:receiptId,action:'application.open',status:'completed',record:{id:'',module:'system',kind:'application',title},native_launch:{app_id:result.app_id,status:result.status,process_id:result.process_id}}]);
 }
 async function retryNativeLaunch(receiptId:string){setBusy(true);setError('');try{await runNativeLaunch(receiptId);}catch(e){setError(e instanceof Error?e.message:'Native launch status could not be checked. Retrying the same receipt will not duplicate an already claimed launch.');}finally{setBusy(false);}}
 async function execute(){
  if(!plans.length||!key)return;
  if(plans.some(plan=>plan.action==='application.open')&&!nativeDesktop){setError('Opening a built-in application is available only in the native Windows app.');return;}
  setBusy(true);setError('');
  try{
   if(plans.length>1){
    const result=await api<CompoundResult>('/compound/execute',{method:'POST',body:JSON.stringify({actions:plans,idempotency_key:key,approved:true})});
    setReceipts(result.completed);
    if(result.status==='partial')setError(`Completed ${result.completed.length} of ${plans.length} actions. Action ${Number(result.failed_index)+1} did not complete: ${result.error} ${result.retryable?'Retry safely to resume the same approved plan.':''}`);
    else{setPlans([]);setInstruction('');setKey('');}
    window.dispatchEvent(new Event('vaikunth:records-changed'));await refresh();
   }else{
    const done=await api<Receipt>('/execute',{method:'POST',body:JSON.stringify({...plans[0],idempotency_key:key,approved:true})});
    setReceipts([done]);setPlans([]);setInstruction('');setKey('');window.dispatchEvent(new Event('vaikunth:records-changed'));await refresh();
    if(isNativeApplicationReceipt(done)){try{await runNativeLaunch(done.receipt_id);}catch(e){setError(e instanceof Error?e.message:'Approval was saved, but native launch status is uncertain. Retry this receipt safely below.');}}
   }
  }catch(e){setError(e instanceof Error?e.message:'Action status is unknown. Retry safely using this same approval.');}finally{setBusy(false);}
 }
 async function undo(receipt:Receipt){setBusy(true);setError('');try{await api(`/receipts/${receipt.receipt_id}/undo`,{method:'POST',body:JSON.stringify({approved:true})});setReceipts(current=>current.map(item=>item.receipt_id===receipt.receipt_id?{...item,status:'undone'}:item));window.dispatchEvent(new Event('vaikunth:records-changed'));await refresh();}catch(e){setError(e instanceof Error?e.message:'Could not undo the action.');}finally{setBusy(false);}}
 function applyDictation(text:string){const normalized=normalizeActionDictation(text);if(!normalized){setError('No speech recognized. Your existing instruction was kept; try dictating again or enter it manually.');return;}setInstruction(normalized);setPlans([]);setKey('');setReceipts([]);setError('');}
 if(!open)return null;
 return <div className="workspace-source-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget&&!busy&&!voiceRecording&&!voiceBusy)onClose();}}>
  <section className="workspace-source-dialog universal-action-desk" role="dialog" aria-modal="true" aria-labelledby="universal-action-title">
   <header><h2 id="universal-action-title">Vaikunth Actions</h2><button type="button" onClick={()=>{if(voiceRecording)onStopVoice();else if(voiceBusy)onCancelVoice();onClose();}} disabled={busy}>Close</button></header>
   <p>This desk processes only the instruction you enter with Vaikunth's local action API; Chat history is not included. Review every action preview before approval. Compound instructions use “then” between actions and run in order. Application actions use a fixed native allowlist; no shell commands or user-supplied executable paths are accepted.</p>
   <form onSubmit={preview}>
    <label>Describe or update a task, to-do list, project milestone, note, preference, document, reminder, alarm, project, timer, calendar event, or built-in app<textarea rows={3} maxLength={1000} value={instruction} disabled={busy||plans.length>0||voiceRecording||voiceBusy} onChange={event=>{setInstruction(event.target.value);setPlans([]);setKey('');}} placeholder="Create task: Prepare release then create note: Record QA result · Append to note: Release log with content: QA passed" required/></label>
    <div className="action-desk-buttons">{onDictate&&<button type="button" disabled={busy||plans.length>0||(!voiceRecording&&!voiceBusy&&!dictationReady)} title={!dictationReady&&!voiceRecording&&!voiceBusy?dictationUnavailableReason||'Local dictation is unavailable.':undefined} onClick={()=>voiceBusy&&!voiceRecording?onCancelVoice():voiceRecording?onStopVoice():onDictate(applyDictation)}>{voiceBusy&&!voiceRecording?'Cancel dictation':voiceRecording?'Stop dictation':'Dictate locally'}</button>}<button type="submit" disabled={busy||voiceRecording||voiceBusy||!instruction.trim()||plans.length>0}>Preview action(s)</button></div>
    {onDictate&&!dictationReady&&!voiceRecording&&!voiceBusy&&<p className="voice-muted" role="status">{dictationUnavailableReason||'Local dictation is unavailable. Audio is never sent to a cloud provider.'}</p>}
    {(voiceRecording||voiceBusy)&&<p role="status">{voiceRecording?'Listening locally. Stop when you are finished.':'Local voice request in progress.'}</p>}{voiceNotice&&!voiceRecording&&!voiceBusy&&<p className="voice-muted" role="status">{voiceNotice}</p>}
   </form>
   {plans.length>0&&<section className="platform-record" aria-label="Action preview">
    <h3>{plans.length>1?`Review all ${plans.length} actions in order`:'Review before execution'}</h3>
    {plans.map((plan,index)=><article key={index} className="platform-record"><p><strong>{index+1}. {plan.action}</strong> · {plan.title}</p>{['task.rename','list.rename','project.rename'].includes(plan.action)?<><p>Target {plan.action==='list.rename'?'list':plan.action==='project.rename'?'project':'task'}: {plan.target_title}</p><p>New title: {plan.content}</p></>:plan.action==='reminder.cancel'?<><p>Target reminder: {plan.target_title}</p><p>{plan.content} It remains in archived Automation records and can be restored there or by Undo.</p></>:plan.action==='reminder.reschedule'?<><p>Target reminder: {plan.target_title}</p><p>{plan.content}</p></>:plan.action==='note.append'?<><p>Target note: {plan.target_title}</p><p>Append this text:</p><pre>{plan.content}</pre></>:<><p>{plan.content}</p>{plan.target_title&&<p>Target task: {plan.target_title}</p>}</>}{plan.action==='preference.remember'&&<p className="voice-muted">This will be stored in local Memory. Memory records are plaintext in the local database. Chat context uses them only when local memory is enabled and that chat opts in; stored context is not sent to cloud models.</p>}{plan.parent_title&&<p>Parent: {plan.parent_title}</p>}{plan.project_title&&<p>Project: {plan.project_title}</p>}{plan.depends_on_index!==undefined&&plan.depends_on_index!==null&&<p role="note">Uses the project created in action {plan.depends_on_index+1}; earlier actions must finish first.</p>}{plan.action==='application.open'&&<p role="status">This action is available only in the native Windows app. Review the application-specific notice above before approving.</p>}{plan.action==='application.open'&&!nativeDesktop&&<p role="alert">Open this Action Desk in Vaikunth Desktop to approve and launch the selected built-in application.</p>}{plan.due&&<p>Due: {new Date(plan.due).toLocaleString()}</p>}{plan.repeat_days>0&&<p>Repeats every {plan.repeat_days} days</p>}</article>)}
    {receipts.length>0&&<p role="status">{receipts.length} action(s) completed. A retry reuses the same keys and will not duplicate those records.</p>}
    <div className="action-desk-buttons"><button type="button" disabled={busy||plans.some(plan=>plan.action==='application.open'&&!nativeDesktop)} onClick={()=>void execute()}>{busy?'Executing…':receipts.length?'Retry remaining actions':'Approve and execute all'}</button><button type="button" disabled={busy} onClick={()=>{setPlans([]);setKey('');setReceipts([]);}}>{receipts.length?'Stop remaining actions':'Cancel'}</button></div>
   </section>}
    {receipts.map(receipt=><section className="platform-record" role="status" key={receipt.receipt_id}><h3>Execution receipt</h3><p>{isNativeApplicationReceipt(receipt)?nativeApplicationStatusLabel(receipt):`${receipt.status}: ${receipt.record.kind} ${receipt.record.title}`}</p><p>{isNativeApplicationReceipt(receipt)?`Native action receipt ${receipt.receipt_id}`:`Canonical record ${receipt.record.id} | receipt ${receipt.receipt_id}`}{receipt.replayed?' · safe retry':''}</p>{canRetryNativeApplicationClaim(receipt)&&nativeDesktop&&<button type="button" disabled={busy} onClick={()=>void retryNativeLaunch(receipt.receipt_id)}>Check or continue launch safely</button>}{receipt.status==='completed'&&receipt.action!=='application.open'&&<button type="button" disabled={busy} onClick={()=>void undo(receipt)}>{receipt.action==='task.complete'?'Undo task completion':receipt.action==='task.reschedule'?'Undo task reschedule':receipt.action==='task.rename'?'Undo task rename':receipt.action==='list.rename'?'Undo list rename':receipt.action==='project.rename'?'Undo project rename':receipt.action==='note.append'?'Undo note append':receipt.action==='reminder.cancel'?'Restore reminder':receipt.action==='reminder.reschedule'?'Undo reminder reschedule':'Undo created record'}</button>}</section>)}
   {error&&<p role="alert" className="error">{error}</p>}
   <details><summary>Recent action history ({history.length})</summary>{history.length?<ul className="control-request-list">{history.map(item=><li key={item.id}><span>{item.action} | {item.status}{item.native_launch_status?` | native ${item.native_launch_status}`:''} | {new Date(item.created).toLocaleString()}</span>{nativeDesktop&&canResumeNativeApplicationFromHistory(item.action,item.native_launch_status||'')&&<button type="button" disabled={busy} onClick={()=>void retryNativeLaunch(item.id)}>{item.native_launch_status==='pending'?'Resume approved launch':'Check launch status safely'}</button>}</li>)}</ul>:<p>No actions recorded.</p>}</details>
  </section>
 </div>;
}
