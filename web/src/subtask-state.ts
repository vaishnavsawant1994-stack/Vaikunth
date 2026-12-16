export function canCreateSubtask(kind: string, parentId?: string | null): boolean {
  return kind === 'task' && !parentId;
}
