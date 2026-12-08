export type FolderModelPreference={id:string;parent:string;preferred_model:string};

export function inheritedFolderModel(folders:FolderModelPreference[],folderId:string):string{
 const byId=new Map(folders.map(folder=>[folder.id,folder]));
 let current=byId.get(folderId),depth=0;
 while(current&&depth++<32){
  const model=current.preferred_model.trim();
  if(model)return model;
  current=byId.get(current.parent);
 }
 return '';
}
