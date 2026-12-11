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
