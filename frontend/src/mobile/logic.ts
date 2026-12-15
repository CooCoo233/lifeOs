import { addDays, getWeekday } from '@/utils/date'
import type { DateString, WeekStart } from '@/types'

export type SkyPeriod = 'morning' | 'day' | 'night'

/** 业务时区小时：5–12 清晨，12–18 蓝天，其余星空。 */
export function skyForHour(hour: number): { period: SkyPeriod; greet: string; sub: string } {
  if (hour >= 5 && hour < 12) return { period: 'morning', greet: '早上好☀️', sub: '新的一天，慢慢来' }
  if (hour >= 12 && hour < 18) return { period: 'day', greet: '下午好🌤️', sub: '今天也要加油' }
  return { period: 'night', greet: '晚上好🌙', sub: '辛苦了，早点休息' }
}

export function businessMinutes(instant: Date): number {
  const parts = new Intl.DateTimeFormat('en', {
    timeZone: 'Asia/Shanghai', hourCycle: 'h23', hour: '2-digit', minute: '2-digit',
  }).formatToParts(instant)
  const hour = Number(parts.find((part) => part.type === 'hour')?.value)
  const minute = Number(parts.find((part) => part.type === 'minute')?.value)
  if (!Number.isFinite(hour) || !Number.isFinite(minute)) return 0
  return hour * 60 + minute
}

export function weekDates(anchor: DateString, weekStartsOn: WeekStart): DateString[] {
  const delta = (getWeekday(anchor) - weekStartsOn + 7) % 7
  const start = addDays(anchor, -delta)
  return Array.from({ length: 7 }, (_, index) => addDays(start, index))
}

export type SearchKind = 'task' | 'habit' | 'plan' | 'goal' | 'milestone' | 'long-plan'

export interface SearchDoc {
  id: string
  kind: SearchKind
  title: string
  note: string
}

export function normalizeQuery(value: string): string {
  return value.trim().toLocaleLowerCase()
}

export function matchesQuery(doc: Pick<SearchDoc, 'title' | 'note'>, query: string): boolean {
  const needle = normalizeQuery(query)
  if (!needle) return false
  return doc.title.toLocaleLowerCase().includes(needle) || doc.note.toLocaleLowerCase().includes(needle)
}

export function splitHighlight(text: string, query: string): Array<{ text: string; hit: boolean }> {
  const needle = query.trim()
  if (!needle) return [{ text, hit: false }]
  const lower = text.toLocaleLowerCase()
  const target = needle.toLocaleLowerCase()
  if (lower.length !== text.length || target.length !== needle.length) return [{ text, hit: false }]
  const parts: Array<{ text: string; hit: boolean }> = []
  let cursor = 0
  while (cursor < text.length) {
    const at = lower.indexOf(target, cursor)
    if (at < 0) {
      parts.push({ text: text.slice(cursor), hit: false })
      break
    }
    if (at > cursor) parts.push({ text: text.slice(cursor, at), hit: false })
    parts.push({ text: text.slice(at, at + target.length), hit: true })
    cursor = at + target.length
  }
  return parts.filter((part) => part.text.length > 0)
}

export type OfflinePolicyKind = 'checkin' | 'edit' | 'create' | 'delete' | 'purge' | 'restore' | 'login' | 'logout' | 'register'

/** 账号和删除类操作不进入离线队列。 */
export function offlinePolicy(kind: OfflinePolicyKind): 'queue' | 'refuse' {
  if (kind === 'delete' || kind === 'purge' || kind === 'restore' || kind === 'login' || kind === 'logout' || kind === 'register') {
    return 'refuse'
  }
  return 'queue'
}

export function retentionDays(eligibleAt: string | null, nowMs: number): number | null {
  if (!eligibleAt) return null
  const end = Date.parse(eligibleAt)
  if (!Number.isFinite(end)) return null
  return Math.max(0, Math.ceil((end - nowMs) / 86_400_000))
}

export function heatLevel(rate: number | null): 0 | 1 | 2 | 3 | 4 {
  if (rate === null || rate <= 0) return 0
  if (rate < 40) return 1
  if (rate < 70) return 2
  if (rate < 100) return 3
  return 4
}

export function letterAvatar(name: string): string {
  const char = [...name.trim()][0]
  return char ? char.toLocaleUpperCase() : '我'
}

export function parseClock(value: string): string | null {
  return /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value) ? value : null
}

export function minutesOfClock(value: string): number | null {
  const clock = parseClock(value)
  if (!clock) return null
  const [hour, minute] = clock.split(':').map(Number)
  return hour * 60 + minute
}

export interface GroupableTask {
  due?: string | null
  done: boolean
  life?: string
  status?: string
}

/** 未完成且不是今天到期的任务进入「进行中」，包括未开始、无截止日期和未来截止。 */
export function groupTasks<T extends GroupableTask>(rows: T[], today: string) {
  const visible = rows.filter((item) => item.life !== 'archived' && item.status !== 'archived')
  return {
    due: visible.filter((item) => !item.done && item.due === today),
    doing: visible.filter((item) => !item.done && item.due !== today),
    done: visible.filter((item) => item.done),
  }
}
