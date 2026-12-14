import {useEffect,useRef} from 'react';

const FOCUSABLE_DIALOG_CONTENT='a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),audio[controls],video[controls],iframe:not([tabindex="-1"]),[tabindex]:not([tabindex="-1"])';

/** Keep keyboard focus inside the active modal and return it to the opener on close. */
export function useDialogFocusTrap<T extends HTMLElement=HTMLElement>(open:boolean,onClose:()=>void){
 const dialog=useRef<T|null>(null);
 const close=useRef(onClose);
 close.current=onClose;
 useEffect(()=>{
  const element=dialog.current;
  if(!open||!element)return;
  const previous=document.activeElement instanceof HTMLElement?document.activeElement:null;
  const focusable=()=>Array.from(element.querySelectorAll<HTMLElement>(FOCUSABLE_DIALOG_CONTENT)).filter(item=>
   !item.closest('[hidden],[inert],[aria-hidden="true"]')&&item.getClientRects().length>0);
  focusable()[0]?.focus();
  const contain=(event:KeyboardEvent)=>{
   const dialogs=Array.from(document.querySelectorAll<HTMLElement>('[role="dialog"][aria-modal="true"]'));
   if(dialogs.at(-1)!==element)return;
   if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close.current();return;}
   if(event.key!=='Tab')return;
   const items=focusable();
   if(!items.length){event.preventDefault();element.focus();return;}
   const first=items[0],last=items[items.length-1],active=document.activeElement;
   if(event.shiftKey&&(active===first||!element.contains(active))){event.preventDefault();last.focus();}
   else if(!event.shiftKey&&(active===last||!element.contains(active))){event.preventDefault();first.focus();}
  };
  document.addEventListener('keydown',contain,true);
  return()=>{
   document.removeEventListener('keydown',contain,true);
   if(previous?.isConnected)previous.focus();
  };
 },[open]);
 return dialog;
}
