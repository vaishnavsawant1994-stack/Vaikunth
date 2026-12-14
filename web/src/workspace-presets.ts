import type {ChatArrangement} from './workspace-grid';

export type WorkspacePreset={id:string;name:string;arrangement:ChatArrangement;ratios:number[]};
const KEY='vaikunth.workspace.presets.v1';
const arrangements=new Set<ChatArrangement>(['balanced','primary-stack','columns','rows','grid']);
const validRatio=(value:unknown):value is number=>typeof value==='number'&&Number.isFinite(value)&&value>=.15&&value<=.85;

export function parseWorkspacePresets(value:unknown):WorkspacePreset[]{
 if(!Array.isArray(value))return [];
 const parsed:WorkspacePreset[]=[];const ids=new Set<string>();
 for(const item of value){
  if(!item||typeof item!=='object'||Array.isArray(item))continue;
  const record=item as Record<string,unknown>;
  if(typeof record.id!=='string'||record.id.length>80||!record.id||ids.has(record.id))continue;
  if(typeof record.name!=='string'||!record.name.trim()||record.name.trim().length>48)continue;
  if(typeof record.arrangement!=='string'||!arrangements.has(record.arrangement as ChatArrangement))continue;
  const ratios=Array.isArray(record.ratios)?record.ratios.filter(validRatio).slice(0,8):[];
  if(!Array.isArray(record.ratios)||record.ratios.length>8||ratios.length!==record.ratios.length)continue;
  ids.add(record.id);parsed.push({id:record.id,name:record.name.trim(),arrangement:record.arrangement as ChatArrangement,ratios});
  if(parsed.length===20)break;
 }
 return parsed;
}

export function readWorkspacePresets(storage:Pick<Storage,'getItem'>):WorkspacePreset[]{
 try{const value=storage.getItem(KEY);return value?parseWorkspacePresets(JSON.parse(value)):[];}catch{return [];}
}

export function writeWorkspacePresets(storage:Pick<Storage,'setItem'>,presets:readonly WorkspacePreset[]):boolean{
 try{const bounded=parseWorkspacePresets(presets);storage.setItem(KEY,JSON.stringify(bounded));return true;}catch{return false;}
}

export const workspacePresetsStorageKey=KEY;
