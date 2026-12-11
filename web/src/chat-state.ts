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

/** A bookmark jump needs a stable message ID and an available Chat workspace. */
export function isBookmarkJumpDisabled(messageId: string, locked: boolean, navigationLocked: boolean): boolean {
  return locked || navigationLocked || messageId.trim().length === 0;
}

/** A split pane needs a different saved conversation and an available workspace. */
export function canOpenSplitConversation(primaryId: string, splitId: string, navigationLocked: boolean): boolean {
  return !navigationLocked && primaryId.length > 0 && splitId.length > 0 && primaryId !== splitId;
}
