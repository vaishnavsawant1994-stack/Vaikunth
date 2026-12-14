export type PinnedWorkspaceTab = { id: string; pinned: boolean; temporary?: boolean };

export function toggleWorkspaceTabPin<T extends PinnedWorkspaceTab>(tabs: readonly T[], id: string): T[] {
  const target = tabs.find(tab => tab.id === id);
  if (!target || target.temporary) return [...tabs];
  const updated = tabs.map(tab => tab.id === id ? { ...tab, pinned: !tab.pinned } : tab);
  return [...updated.filter(tab => tab.pinned), ...updated.filter(tab => !tab.pinned)];
}

export function reorderWorkspaceTab<T extends PinnedWorkspaceTab>(tabs: readonly T[], from: string, to: string): T[] {
  const next = [...tabs];
  const sourceIndex = next.findIndex(tab => tab.id === from);
  const targetIndex = next.findIndex(tab => tab.id === to);
  if (sourceIndex < 0 || targetIndex < 0 || sourceIndex === targetIndex || next[sourceIndex].pinned !== next[targetIndex].pinned) return next;
  const [item] = next.splice(sourceIndex, 1);
  next.splice(targetIndex, 0, item);
  return next;
}

export function closeOtherWorkspaceTabs<T extends PinnedWorkspaceTab>(tabs: readonly T[], activeId: string): { kept: T[]; closed: T[] } {
  const kept = tabs.filter(tab => tab.id === activeId || tab.pinned);
  return { kept, closed: tabs.filter(tab => !kept.includes(tab)) };
}
