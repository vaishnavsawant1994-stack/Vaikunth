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
