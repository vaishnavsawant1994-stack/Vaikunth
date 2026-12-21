export type PinnedWorkspaceTab = { id: string; pinned: boolean; temporary?: boolean };
export type WorkspaceTabGroup = { id: string; name: string; color: 'cyan' | 'blue' | 'violet' | 'amber' | 'green'; collapsed: boolean };
const groupColors = new Set<WorkspaceTabGroup['color']>(['cyan','blue','violet','amber','green']);

export function readWorkspaceTabGroups(value: unknown): WorkspaceTabGroup[] {
  if (!Array.isArray(value)) return [];
  const groups: WorkspaceTabGroup[] = [];
  const ids = new Set<string>();
  for (const item of value.slice(0, 20)) {
    if (!item || typeof item !== 'object') continue;
    const candidate = item as Partial<WorkspaceTabGroup>;
    const id = typeof candidate.id === 'string' ? candidate.id.trim() : '';
    const name = typeof candidate.name === 'string' ? candidate.name.trim().slice(0, 48) : '';
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(id) || ids.has(id) || !name) continue;
    groups.push({id,name,color:groupColors.has(candidate.color as WorkspaceTabGroup['color'])?candidate.color as WorkspaceTabGroup['color']:'cyan',collapsed:candidate.collapsed===true});
    ids.add(id);
  }
  return groups;
}

export function restorableWorkspaceTabGroups(
  workspaces: readonly {id:string;tabGroups:unknown}[],
  activeWorkspaceId: string,
  activeGroups: readonly WorkspaceTabGroup[],
  tabs: readonly {workspaceId?:string;groupId?:string}[],
  blockedGroupIds: ReadonlySet<string> = new Set(),
): WorkspaceTabGroup[] {
  const result:WorkspaceTabGroup[]=[];
  const seen=new Set<string>();
  for(const workspace of workspaces){
    const groups=workspace.id===activeWorkspaceId?activeGroups:readWorkspaceTabGroups(workspace.tabGroups);
    for(const group of groups){
      if(seen.has(group.id)||blockedGroupIds.has(group.id))continue;
      if(!tabs.some(tab=>(tab.workspaceId||activeWorkspaceId)===workspace.id&&tab.groupId===group.id))continue;
      result.push(group);seen.add(group.id);
    }
  }
  return result;
}

/** Resolve saved groups per workspace, falling back to eligible session groups when a workspace registry write was missed. */
export function workspaceTabGroupsForRestore(
  workspaces: readonly {id:string;tabGroups:unknown}[],
  workspaceId: string,
  savedGroups: readonly WorkspaceTabGroup[],
  savedTabs: readonly {workspaceId?:string;groupId?:string}[],
): WorkspaceTabGroup[] {
  const workspace = workspaces.find(item => item.id === workspaceId);
  const stored = readWorkspaceTabGroups(workspace?.tabGroups);
  const storedById = new Map(stored.map(group => [group.id, group]));
  const referenced = new Set(savedTabs
    .filter(tab => (tab.workspaceId || workspaceId) === workspaceId && !!tab.groupId)
    .map(tab => tab.groupId!));
  const result: WorkspaceTabGroup[] = [];
  for (const groupId of referenced) {
    const group = storedById.get(groupId) || savedGroups.find(item => item.id === groupId);
    if (group) result.push(group);
  }
  return result;
}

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

export function adjacentWorkspaceTabId<T extends PinnedWorkspaceTab & { groupId?: string }>(tabs: readonly T[], id: string, direction: -1|1): string | null {
  const tab = tabs.find(item => item.id === id);
  if (!tab) return null;
  const peers = tabs.filter(item => item.pinned === tab.pinned && (item.groupId || '') === (tab.groupId || ''));
  const index = peers.findIndex(item => item.id === id);
  return peers[index + direction]?.id || null;
}

export function closeOtherWorkspaceTabs<T extends PinnedWorkspaceTab>(tabs: readonly T[], activeId: string): { kept: T[]; closed: T[] } {
  const kept = tabs.filter(tab => tab.id === activeId || tab.pinned);
  return { kept, closed: tabs.filter(tab => !kept.includes(tab)) };
}

export function closeUnpinnedWorkspaceTabs<T extends PinnedWorkspaceTab>(tabs: readonly T[]): { kept: T[]; closed: T[] } {
  const kept = tabs.filter(tab => tab.pinned);
  return { kept, closed: tabs.filter(tab => !tab.pinned) };
}

export function duplicateWorkspaceTabView<T extends { id:string; pinned:boolean; temporary?:boolean; groupId?:string; recoveryId?:string; draft?:string }>(source:T|undefined,newId:string):T|null{
  if(!source||source.temporary||!newId||newId===source.id)return null;
  return {...source,id:newId,recoveryId:newId,pinned:false,groupId:'',draft:''};
}

export function orderWorkspaceTabs<T extends PinnedWorkspaceTab & { groupId?: string }>(tabs: readonly T[], groups: readonly WorkspaceTabGroup[]): T[] {
  const groupOrder = new Map(groups.map((group,index)=>[group.id,index]));
  return tabs.map((tab,index)=>({tab,index})).sort((left,right)=>Number(right.tab.pinned)-Number(left.tab.pinned)
    || (groupOrder.get(left.tab.groupId||'')??groups.length)-(groupOrder.get(right.tab.groupId||'')??groups.length)
    || left.index-right.index).map(item=>item.tab);
}

export function assignWorkspaceTabGroup<T extends { id: string; groupId?: string }>(tabs: readonly T[], tabId: string, groupId: string): T[] {
  return tabs.map(tab=>tab.id===tabId?{...tab,groupId}:tab);
}

export function moveWorkspaceTabGroup(groups: readonly WorkspaceTabGroup[], groupId: string, direction: -1|1): WorkspaceTabGroup[] {
  const next=[...groups],index=next.findIndex(group=>group.id===groupId),target=index+direction;
  if(index<0||target<0||target>=next.length)return next;
  [next[index],next[target]]=[next[target],next[index]];
  return next;
}

export function closeWorkspaceTabGroup<T extends { groupId?: string }>(tabs: readonly T[], groupId: string): { kept:T[];closed:T[] } {
  const closed=tabs.filter(tab=>tab.groupId===groupId);
  return {kept:tabs.filter(tab=>tab.groupId!==groupId),closed};
}

export function workspaceTabsHavePendingRequests(tabs:readonly {id:string}[],runningTabId:string,queuedTabIds:readonly string[]):boolean {
  const queued=new Set(queuedTabIds);
  return tabs.some(tab=>tab.id===runningTabId||queued.has(tab.id));
}

export function reconcileWorkspaceTabGroup<T extends { groupId?: string }>(tab:T,groups:readonly WorkspaceTabGroup[]):T {
  return tab.groupId&&groups.some(group=>group.id===tab.groupId)?tab:{...tab,groupId:''};
}
