export type ProjectScheduleItem = {
  id: string;
  title: string;
  kind: string;
  status: string;
  due: string;
};

export type ProjectScheduleGroup = {
  key: 'overdue' | 'today' | 'upcoming' | 'unscheduled' | 'completed';
  label: string;
  items: ProjectScheduleItem[];
};

export function projectScheduleGroups(items: ProjectScheduleItem[], now = new Date()): ProjectScheduleGroup[] {
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1).getTime();
  const groups: ProjectScheduleGroup[] = [
    { key: 'overdue', label: 'Overdue', items: [] },
    { key: 'today', label: 'Due today', items: [] },
    { key: 'upcoming', label: 'Upcoming', items: [] },
    { key: 'unscheduled', label: 'No deadline', items: [] },
    { key: 'completed', label: 'Completed', items: [] },
  ];
  const byDue = (a: ProjectScheduleItem, b: ProjectScheduleItem) => {
    const time = Date.parse(a.due || '') - Date.parse(b.due || '');
    return (Number.isFinite(time) ? time : 0) || a.title.localeCompare(b.title) || a.id.localeCompare(b.id);
  };
  for (const item of items) {
    if (item.status === 'done') {
      groups[4].items.push(item);
      continue;
    }
    const due = Date.parse(item.due || '');
    if (!Number.isFinite(due)) groups[3].items.push(item);
    else if (due < start) groups[0].items.push(item);
    else if (due < tomorrow) groups[1].items.push(item);
    else groups[2].items.push(item);
  }
  for (const group of groups) group.items.sort(byDue);
  return groups.filter(group => group.items.length > 0);
}
