/** Compare the visible bounded page window to its saved baseline, not the full stored history. */
export function hasConversationChanges<TMessage, TMeta>(
  messages: TMessage[],
  savedPage: TMessage[],
  currentMeta: TMeta,
  savedMeta: TMeta,
): boolean {
  return JSON.stringify(messages) !== JSON.stringify(savedPage)
    || JSON.stringify(currentMeta) !== JSON.stringify(savedMeta);
}

const LAST_FOLDER_KEY = 'vaikunth.chat.last-folder.v1';

/** Restore only the folder identifier; this preference never contains chat content. */
export function readLastChatFolder(storage: Pick<Storage, 'getItem'>): string {
  try { return storage.getItem(LAST_FOLDER_KEY) || ''; } catch { return ''; }
}

/** Temporary Chat must not change the last eligible folder preference. */
export function writeLastChatFolder(storage: Pick<Storage, 'setItem' | 'removeItem'>, folderId: string, temporary: boolean): void {
  if (temporary || !folderId) return;
  try {
    storage.setItem(LAST_FOLDER_KEY, folderId);
  } catch { /* Folder restoration is best-effort when browser storage is unavailable. */ }
}

export function clearLastChatFolder(storage: Pick<Storage, 'removeItem'>): void {
  try { storage.removeItem(LAST_FOLDER_KEY); } catch { /* Best-effort cleanup. */ }
}

/** A deleted folder can leave a stale local selection; clear only the explicit missing-folder response. */
export function isMissingChatFolderSelection(folderId: string, error: unknown): boolean {
  return !!folderId && error instanceof Error && error.message.includes('Folder not found.');
}

/** A bookmark jump needs a stable message ID and an available Chat workspace. */
export function isBookmarkJumpDisabled(messageId: string, locked: boolean, navigationLocked: boolean): boolean {
  return locked || navigationLocked || messageId.trim().length === 0;
}

/** Reuse an open tab when navigating to a bookmarked message in that conversation. */
export function existingBookmarkTargetTab<T extends {id:string;chat?:{id:string}|null}>(tabs:readonly T[],chatId:string,activeTabId:string):{tabId:string;alreadyActive:boolean}|null{
  if(!chatId)return null;
  const tab=tabs.find(item=>item.chat?.id===chatId);
  return tab?{tabId:tab.id,alreadyActive:tab.id===activeTabId}:null;
}

/** A split pane needs a different saved conversation and an available workspace. */
export function canOpenSplitConversation(primaryId: string, splitId: string, navigationLocked: boolean): boolean {
  return !navigationLocked && primaryId.length > 0 && splitId.length > 0 && primaryId !== splitId;
}

/** Protected ancestors own every nested folder's key and must clear all descendant views on lock. */
export function isFolderInSubtree(folderId: string, rootFolderId: string, folders: Array<{id:string;parent:string}>): boolean {
  if (!folderId || !rootFolderId) return false;
  const parents = new Map(folders.map(folder => [folder.id, folder.parent]));
  const visited = new Set<string>();
  let current = folderId;
  while (current) {
    if (current === rootFolderId) return true;
    if (visited.has(current)) return false;
    visited.add(current);
    current = parents.get(current) || '';
  }
  return false;
}

/** Master Chat is available only for saved, local-only, unscoped standard conversations. */
export function canOpenMasterChat(active: {meta:{local_only:boolean;folder:string;project:string;task:string;mode:string}}|null): boolean {
  if (!active) return false;
  const meta=active.meta;
  return meta.local_only && !meta.folder && !meta.project && !meta.task && meta.mode!=='agent';
}
