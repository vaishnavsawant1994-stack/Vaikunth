export type ChecklistParent={id:string;project_id?:string|null};
export type ChecklistItem={status:string};

export function checklistProgress(items:readonly ChecklistItem[]){
 const completed=items.filter(item=>item.status==='done').length;
 return {completed,total:items.length,progressMax:Math.max(1,items.length)};
}

export function checklistTaskRecord(parent:ChecklistParent,title:string){
 const value=title.trim();
 if(!value)throw new Error('Checklist item title is required.');
 return {module:'workspace',kind:'task',title:value,content:value,tags:'',status:'active',due:'',repeat_days:0,parent_id:parent.id,project_id:parent.project_id||''} as const;
}

export function rootWorkspaceRecords<T extends {parent_id?:string|null}>(records:readonly T[],query:string){
 return query.trim()?records:[...records.filter(record=>!record.parent_id)];
}

export function taskWorkspaceRecords<T extends {kind:string;parent_id?:string|null}>(records:readonly T[],query:string){
 return rootWorkspaceRecords(records,query).filter(record=>record.kind==='list'||record.kind==='task');
}
