export const habitIconList = [
  { id: 'star', label: '星形', tint: 'green' },
  { id: 'sport', label: '运动', tint: 'green' },
  { id: 'run', label: '跑步', tint: 'amber' },
  { id: 'read', label: '阅读', tint: 'blue' },
  { id: 'study', label: '学习', tint: 'blue' },
  { id: 'rise', label: '早起', tint: 'amber' },
  { id: 'water', label: '喝水', tint: 'blue' },
  { id: 'sleep', label: '睡眠', tint: 'green' },
  { id: 'meal', label: '饮食', tint: 'amber' },
  { id: 'work', label: '工作', tint: 'green' },
  { id: 'write', label: '写作', tint: 'blue' },
  { id: 'meditate', label: '冥想', tint: 'green' },
  { id: 'music', label: '音乐', tint: 'blue' },
  { id: 'money', label: '理财', tint: 'amber' },
  { id: 'health', label: '健康', tint: 'green' },
  { id: 'home', label: '家务', tint: 'green' },
] as const

export type HabitIconId = typeof habitIconList[number]['id']

const paths: Record<HabitIconId, string[]> = {
  star: ['M12 3.5 14.2 8.8 20 9.4 15.7 13.2 16.9 19 12 16 7.1 19 8.3 13.2 4 9.4 9.8 8.8Z'],
  sport: ['M4 14c2-6 14-6 16 0', 'M8 14v5', 'M16 14v5', 'M7 19h10'],
  run: ['M14 5.5a1.4 1.4 0 1 0 0-2.8 1.4 1.4 0 0 0 0 2.8Z', 'M6 21l3.2-5.2 2.2 1.6 2-3.2', 'M9.2 15.8 7 11l4.2-1.6 2.4 2.2 3.2-1', 'M15.6 10.6 18 8'],
  read: ['M4 6.5h6.2A2.8 2.8 0 0 1 13 9.3V19a3 3 0 0 0-2.2-1H4Z', 'M20 6.5h-6.2A2.8 2.8 0 0 0 11 9.3V19a3 3 0 0 1 2.2-1H20Z'],
  study: ['M3 9 12 4l9 5-9 5-9-5Z', 'M7 11.5V16c1.6 1.4 8.4 1.4 10 0v-4.5'],
  rise: ['M12 4v8', 'M8.5 7.5 12 4l3.5 3.5', 'M5 18h14', 'M7 15h10'],
  water: ['M12 3s6 6.2 6 10.2A6 6 0 0 1 6 13.2C6 9.2 12 3 12 3Z'],
  sleep: ['M16 4.5A7.5 7.5 0 1 1 8.2 16 6.2 6.2 0 0 0 16 4.5Z'],
  meal: ['M6 4v7a2 2 0 0 0 4 0V4', 'M8 11v9', 'M16 4c1.6 2 2.2 4 2.2 6.2 0 1.6-1 2.8-2.4 2.8S13.4 11.8 13.4 10.2C13.4 8 14.4 6 16 4Z', 'M15.8 13v7'],
  work: ['M4 9h16v10H4Z', 'M9 9V7h6v2', 'M4 13h16'],
  write: ['M5 19h4l9.2-9.2a2 2 0 0 0-2.8-2.8L6.2 16.2 5 19Z', 'M13.2 7.2l2.8 2.8'],
  meditate: ['M12 8.5a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z', 'M5 19c1.2-3 3.4-4.5 7-4.5S17.8 16 19 19', 'M8.5 12.5 6 10', 'M15.5 12.5 18 10'],
  music: ['M9 17V6l10-2v11', 'M9 17a2.2 2.2 0 1 1-2.2-2.2A2.2 2.2 0 0 1 9 17Z', 'M19 15a2.2 2.2 0 1 1-2.2-2.2A2.2 2.2 0 0 1 19 15Z'],
  money: ['M4 8h16v8H4Z', 'M12 14.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z', 'M7 8v8', 'M17 8v8'],
  health: ['M12 20s-7-4.2-7-9a4 4 0 0 1 7-2 4 4 0 0 1 7 2c0 4.8-7 9-7 9Z'],
  home: ['M4 11.5 12 4l8 7.5', 'M7 10.8V20h10v-9.2'],
}

export function iconPaths(id: string): string[] {
  return paths[id as HabitIconId] ?? paths.star
}

export function isHabitIcon(id: string): id is HabitIconId {
  return habitIconList.some((icon) => icon.id === id)
}
