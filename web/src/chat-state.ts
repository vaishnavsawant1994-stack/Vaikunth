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
