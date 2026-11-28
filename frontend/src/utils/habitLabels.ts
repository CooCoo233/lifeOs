import type { HabitDefinition, HabitRule } from '@/types'

export const habitStatuses: Record<HabitDefinition['status'], string> = {
  active: '启用', paused: '暂停', archived: '已归档', draft: '尚未生效',
}

export function habitFrequency(rule?: HabitRule): string {
  if (!rule) return '尚无规则'
  return rule.frequency_kind === 'weekly' ? `每周 ${rule.weekly_target} 次` : '每日'
}
