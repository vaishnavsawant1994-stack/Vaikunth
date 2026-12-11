/** Central privacy rules for browser-side Chat recovery and tab restoration. */
export function canRecoverChatDraft(recoveryEnabled: boolean, temporary: boolean): boolean {
  return recoveryEnabled && !temporary;
}

export function canRestoreChatTab(
  restoreEnabled: boolean,
  temporary: boolean,
  hasSavedConversation: boolean,
  draftRecoveryEnabled: boolean,
  draft: string,
): boolean {
  return restoreEnabled && !temporary && (hasSavedConversation || (draftRecoveryEnabled && !!draft.trim()));
}

/** Private-folder chat settings must not be duplicated into browser tab storage. */
export function restorableChatMeta<T extends {folder:string}>(meta:T,privateFolder:boolean):Partial<T>{
  return privateFolder?({folder:meta.folder} as Partial<T>):{...meta};
}
