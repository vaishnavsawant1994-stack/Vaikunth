export function reminderRepeatDescription(repeatDays:number):string|null{
 if(!Number.isInteger(repeatDays)||repeatDays<=0)return null;
 return repeatDays===1?'Repeats every day':`Repeats every ${repeatDays} days`;
}
