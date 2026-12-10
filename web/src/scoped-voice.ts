export type ListeningModel = {id:string;kind:string;installed:boolean};

/** Protected and Temporary chats may dictate only through a downloaded local STT model. */
export function canDictateInChat(protectedChat:boolean,selectedStt:string,models:readonly ListeningModel[]):boolean{
 if(!protectedChat)return true;
 return models.some(model=>model.id===selectedStt&&model.kind==='stt'&&model.installed);
}
