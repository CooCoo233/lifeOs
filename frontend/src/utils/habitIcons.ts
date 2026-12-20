/** 习惯预设图标集：与手机同一套 16 个宽泛大类，第一个是默认星形。
 * 习惯只存 icon 标识（default/sport/run/reading…），两端共用同一字段。 */
export interface HabitIconDef {
  id: string
  label: string
  tone: 'g' | 'a' | 'b'
  path: string
}

export const HABIT_ICONS: HabitIconDef[] = [
  { id: 'default', label: '默认', tone: 'g', path: '<path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8L3.6 9.7l5.8-.8Z"/>' },
  { id: 'sport', label: '运动', tone: 'g', path: '<path d="M6.5 5.5v13M3.5 8.5v7M17.5 5.5v13M20.5 8.5v7M6.5 12h11"/>' },
  { id: 'run', label: '跑步', tone: 'g', path: '<path d="M3 18.5h18M3.5 18.5V14c0-.8.7-1.5 1.5-1.5h1c1.2 0 2.3-.5 3.1-1.4l2.2-2.4c.5-.5 1.3-.5 1.7.1l.8 1.2c.9 1.4 2.4 2.3 4 2.7l1.2.3c1 .2 1.7 1.1 1.7 2.1v3.4M10 13.4l2 1.3M12.2 11.5l1.9 1.2"/>' },
  { id: 'reading', label: '阅读', tone: 'a', path: '<path d="M12 6.2C10.2 4.7 7.6 4.2 4 4.5v14.4c3.6-.3 6.2.2 8 1.7 1.8-1.5 4.4-2 8-1.7V4.5c-3.6-.3-6.2.2-8 1.7Z"/><path d="M12 6.2v14.4"/>' },
  { id: 'study', label: '学习', tone: 'b', path: '<path d="M2.5 9.5 12 5l9.5 4.5L12 14Z"/><path d="M6.5 11.8V16c0 1.6 2.5 3 5.5 3s5.5-1.4 5.5-3v-4.2M21.5 9.5V15"/>' },
  { id: 'sunrise', label: '早起', tone: 'a', path: '<path d="M6.5 18a5.5 5.5 0 0 1 11 0"/><path d="M12 8.8V5.5M6 11.4 4.4 9.8M18 11.4l1.6-1.6M3 18h18M7.5 21h9"/>' },
  { id: 'water', label: '喝水', tone: 'b', path: '<path d="M12 3.5s6.5 7 6.5 11.3a6.5 6.5 0 1 1-13 0C5.5 10.5 12 3.5 12 3.5Z"/>' },
  { id: 'sleep', label: '睡眠', tone: 'b', path: '<path d="M20 14.8A8.2 8.2 0 1 1 9.2 4a6.8 6.8 0 0 0 10.8 10.8Z"/>' },
  { id: 'food', label: '饮食', tone: 'g', path: '<path d="M12 8.2c-1-1.9-3-2.7-4.8-2.1C4.8 6.9 3.8 9.4 4.3 12.3c.5 3.2 2.4 7.2 4.4 7.2 1.2 0 1.7-.6 3.3-.6s2.1.6 3.3.6c2 0 3.9-4 4.4-7.2.5-2.9-.5-5.4-2.9-6.2-1.8-.6-3.8.2-4.8 2.1Z"/><path d="M12 8.2c0-2.1.8-3.8 2.6-4.7.2 2.1-.8 4-2.6 4.7Z"/>' },
  { id: 'work', label: '工作', tone: 'b', path: '<rect x="3" y="7.5" width="18" height="12" rx="2.5"/><path d="M9 7.5V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1.5M3 13h18M10.5 13v1.8h3V13"/>' },
  { id: 'writing', label: '写作', tone: 'a', path: '<path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z"/><path d="m14.5 6.5 3 3"/>' },
  { id: 'meditation', label: '冥想', tone: 'g', path: '<path d="M12 4.5c1.9 2.1 2.8 4.2 2.8 6.3 0 2.4-1.2 4.2-2.8 5.2-1.6-1-2.8-2.8-2.8-5.2 0-2.1.9-4.2 2.8-6.3Z"/><path d="M10.8 16.2C7.2 16.4 4.6 13.8 3.8 9.6c3.4-.4 6.2.8 7.8 3.2M13.2 16.2c3.6.2 6.2-2.4 7-6.6-3.4-.4-6.2.8-7.8 3.2M4.5 18.2c2.3 1.5 4.8 2.3 7.5 2.3s5.2-.8 7.5-2.3"/>' },
  { id: 'music', label: '音乐', tone: 'a', path: '<path d="M9 18.2V6l10-2v11.2"/><circle cx="6.4" cy="18.2" r="2.6"/><circle cx="16.4" cy="15.2" r="2.6"/>' },
  { id: 'money', label: '理财', tone: 'g', path: '<circle cx="12" cy="12" r="8.5"/><path d="M8.6 7.8 12 11.8l3.4-4M12 11.8v5.4M9.2 13.4h5.6M9.2 15.4h5.6"/>' },
  { id: 'health', label: '健康', tone: 'g', path: '<path d="M12 20.2S4.5 15.6 4.5 10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 3c0 5.4-7.5 10-7.5 10Z"/>' },
  { id: 'home', label: '家务', tone: 'b', path: '<path d="M4 11 12 4l8 7"/><path d="M6.5 9.3V20h11V9.3M10 20v-5h4v5"/>' },
]

/** 手机旧版图标标识 → 新标识，读到旧数据时归一，不造第二套。 */
const LEGACY_ALIASES: Record<string, string> = {
  star: 'default', read: 'reading', rise: 'sunrise', meal: 'food',
  write: 'writing', meditate: 'meditation',
}

export function normalizeHabitIcon(id: string | undefined | null): string {
  if (!id) return 'default'
  const mapped = LEGACY_ALIASES[id] ?? id
  return HABIT_ICONS.some((icon) => icon.id === mapped) ? mapped : 'default'
}

export function habitIconDef(id: string | undefined | null): HabitIconDef {
  const normalized = normalizeHabitIcon(id)
  return HABIT_ICONS.find((icon) => icon.id === normalized) ?? HABIT_ICONS[0]
}

export function isHabitIcon(id: string): boolean {
  return HABIT_ICONS.some((icon) => icon.id === id)
}
