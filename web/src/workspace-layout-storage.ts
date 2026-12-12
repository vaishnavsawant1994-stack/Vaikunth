import {parseWorkspaceLayout,serializeWorkspaceLayout,WorkspaceLayoutError} from './workspace-layout.ts';
import type {WorkspaceLayout} from './workspace-layout.ts';

const STORAGE_KEY='vaikunth.workspace.layout.v1';

/** Layout restoration is opt-in. This store contains references and geometry only. */
export function readWorkspaceLayout(storage:Pick<Storage,'getItem'>,enabled:boolean):WorkspaceLayout|null{
 if(!enabled)return null;
 try{
  const serialized=storage.getItem(STORAGE_KEY);
  return serialized?parseWorkspaceLayout(serialized):null;
 }catch{return null;}
}

/** Temporary panel references are removed before persistence; no conversation text is accepted. */
export function writeWorkspaceLayout(storage:Pick<Storage,'setItem'|'removeItem'>,layout:WorkspaceLayout,enabled:boolean,temporaryPanelIds:ReadonlySet<string>=new Set()):boolean{
 if(!enabled){clearWorkspaceLayout(storage);return false;}
 try{
  const serialized=serializeWorkspaceLayout(layout,temporaryPanelIds);
  if(!serialized){clearWorkspaceLayout(storage);return false;}
  storage.setItem(STORAGE_KEY,serialized);
  return true;
 }catch(error){
  if(error instanceof WorkspaceLayoutError)return false;
  return false;
 }
}

export function clearWorkspaceLayout(storage:Pick<Storage,'removeItem'>):void{
 try{storage.removeItem(STORAGE_KEY);}catch{/* Storage denial must not prevent workspace use. */}
}

export const workspaceLayoutStorageKey=STORAGE_KEY;
