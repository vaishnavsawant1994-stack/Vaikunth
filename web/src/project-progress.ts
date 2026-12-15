export type ProjectTaskStatus={status:string};

export function summarizeProjectTasks(tasks:ProjectTaskStatus[]){
 const total=tasks.length;
 const completed=tasks.filter(task=>task.status==='done').length;
 return {total,completed,open:total-completed,percent:total?Math.round(completed/total*100):0};
}
