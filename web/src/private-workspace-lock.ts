export type PrivateWorkspaceTabRef={
 id:string;
 temporary?:boolean;
 chat?:{id:string;meta?:{folder?:string}}|null;
 meta?:{folder?:string};
 recoveryId?:string;
};

/** Identify in-memory tab views that must be discarded after a folder lock. */
export function lockedFolderTabIds(tabs:readonly PrivateWorkspaceTabRef[],lockedFolderIds:ReadonlySet<string>):Set<string>{
 const ids=new Set<string>();
 for(const tab of tabs){
  if(tab.temporary)continue;
  const folderId=tab.chat?.meta?.folder||tab.meta?.folder||'';
  if(folderId&&lockedFolderIds.has(folderId))ids.add(tab.id);
 }
 return ids;
}
