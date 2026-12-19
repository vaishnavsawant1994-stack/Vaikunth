/**
 * Ordinary Knowledge links are available immediately for chats without a
 * folder. Folder chats stay closed until the private attachment check confirms
 * the folder is not protected.
 */
export function showLinkedKnowledgeFiles(folderId:string|undefined,protectedFilesMode:boolean|null):boolean{
 return !folderId||protectedFilesMode===false;
}
