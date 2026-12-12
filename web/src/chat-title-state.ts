export type AutoTitleTabTarget={chatId:string;revision:string}|null;

/** A generated title may update only the conversation revision it was based on. */
export function canApplyAutoTitleToTab(target:AutoTitleTabTarget,chatId:string,revision:string):boolean{
  return target===null||(target.chatId===chatId&&target.revision===revision);
}
