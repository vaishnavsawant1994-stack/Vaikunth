export type AutoTitleTabTarget={chatId:string;revision:string}|null;

type AutoTitleMessage={role:string;content:string;provider?:string};

/** Retry title generation only while the canonical title is still the first user prompt. */
export function canGenerateLocalTitle(title:string,messages:readonly AutoTitleMessage[]):boolean{
  const firstUser=messages.find(message=>message.role==='user')?.content.replace(/\s+/g,' ').trim().slice(0,160);
  return !!firstUser&&title===firstUser&&messages.some(message=>message.role==='assistant'&&message.provider==='local');
}

/** A generated title may update only the conversation revision it was based on. */
export function canApplyAutoTitleToTab(target:AutoTitleTabTarget,chatId:string,revision:string):boolean{
  return target===null||(target.chatId===chatId&&target.revision===revision);
}
