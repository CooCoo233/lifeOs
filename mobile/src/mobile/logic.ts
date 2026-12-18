import { addDays, getWeekday, parseDateString } from '@/utils/date'
import type { DateString, DayMark, ExpectMode, WeekStart } from '@/types'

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

/* ---------- 预期（默认完成、只标注例外）纯函数 ---------- */

/** 两个日期相差天数（b - a），同日为 0。 */
export function daysBetween(a: DateString, b: DateString): number {
  return Math.round((parseDateString(b).getTime() - parseDateString(a).getTime()) / 86_400_000)
}

/** 阶段预期结束日（含首尾）：起始 + 天数 - 1。 */
export function stageEnd(start: DateString, days: number): DateString {
  return addDays(start, Math.max(1, Math.floor(days)) - 1)
}

/** 还剩天数（含今天）：已结束返回 0，今天是最后一天返回 1。 */
export function remainingDays(end: DateString, today: DateString): number {
  return Math.max(0, daysBetween(today, end) + 1)
}

export interface StageWindow { start: DateString; days: number; end: DateString; remaining: number }

/**
 * 阶段预期续期：未到期时从原结束日之后续（不吞剩余天数）；
 * 已到期时从今天重新开始。续期天数由调用方传入，与阈值无关。
 */
export function renewStage(current: { start: DateString; days: number }, today: DateString, addDaysCount: number): StageWindow {
  const add = Math.max(1, Math.floor(addDaysCount))
  const end = stageEnd(current.start, current.days)
  if (today <= end) {
    const days = current.days + add
    const nextEnd = stageEnd(current.start, days)
    return { start: current.start, days, end: nextEnd, remaining: remainingDays(nextEnd, today) }
  }
  const nextEnd = stageEnd(today, add)
  return { start: today, days: add, end: nextEnd, remaining: remainingDays(nextEnd, today) }
}

/** 某天是否落在预期生效范围内（长期恒生效；阶段只在窗口内）。 */
export function expectActiveOn(mode: ExpectMode, stageStart: DateString | undefined, stageDays: number | undefined, date: DateString): boolean {
  if (mode === 'long') return true
  if (mode === 'stage' && stageStart && stageDays) return date >= stageStart && date <= stageEnd(stageStart, stageDays)
  return false
}

export type ExpectState = 'actual' | 'expected' | 'pending-expect' | 'missed' | 'skipped' | 'todo' | 'future'

export interface ExpectInput {
  mode: ExpectMode
  stageStart?: DateString
  stageDays?: number
  date: DateString
  today: DateString
  /** 服务端实际完成（打卡 / 计划 done）。 */
  serverDone: boolean
  mark?: DayMark
  skipDates?: DateString[]
}

/**
 * 行状态推导：实际 > 跳过 > 未完成标注 > 预期（今天及过去）/ 待预期（未来）> 手动待办。
 * 过去的手动未打卡显示未完成（灰叉）；未来的手动显示 future。
 */
export function expectState(input: ExpectInput): ExpectState {
  const { date, today } = input
  if (input.serverDone) return 'actual'
  if (input.mark === 'skipped' || input.skipDates?.includes(date)) return 'skipped'
  if (input.mark === 'missed') return 'missed'
  const active = expectActiveOn(input.mode, input.stageStart, input.stageDays, date)
  if (date > today) return active ? 'pending-expect' : 'future'
  if (active) return 'expected'
  return date < today ? 'missed' : 'todo'
}

export interface ExpectSummary {
  actual: number
  expected: number
  missed: number
  skipped: number
  /** 分母：跳过不计入。 */
  total: number
  /** 实际完成率（统计以实际为准），无分母时为 null。 */
  actualRate: number | null
  /** 预期辅助数：实际 + 预期，仅作辅助展示，不并入实际率。 */
  withExpected: number
}

export function summarizeExpect(states: ExpectState[]): ExpectSummary {
  const count = (state: ExpectState) => states.filter((item) => item === state).length
  const actual = count('actual')
  const expected = count('expected') + count('pending-expect')
  const skipped = count('skipped')
  const total = states.length - skipped
  return {
    actual, expected, missed: count('missed'), skipped, total,
    actualRate: total ? Math.round(actual / total * 100) : null,
    withExpected: actual + expected,
  }
}

/** 两位小数取整，数值目标与进度统一口径。 */
export function round2(value: number): number {
  return Math.round(value * 100) / 100
}

/** 每日目标步进：小于 1 时步进 0.1，否则步进 1；结果保留两位小数且不小于 0.01。 */
export function stepTarget(value: number, direction: 1 | -1): number {
  const step = value < 1 ? 0.1 : 1
  return Math.max(0.01, round2(value + direction * step))
}

/** 预期数值只预记一步：一步为 1 个单位，但不超过每日目标。 */
export function expectPreStep(dailyTarget: number): number {
  return round2(Math.min(1, Math.max(0, dailyTarget)))
}

/** 新建计划默认 7 天（含首尾）的结束日。 */
export function defaultPlanEnd(start: DateString): DateString {
  return stageEnd(start, 7)
}

/** 转回有结束日期的计划时：还剩天数（0 表示已结束，需要用户选择延长 / 不限 / 保持）。 */
export function planRemaining(planEnd: DateString | null | undefined, today: DateString): number | null {
  if (!planEnd) return null
  return remainingDays(planEnd, today)
}

/** 已结束计划延长后的新结束日：从今天起算 days 天（含首尾）。 */
export function extendPlanEnd(today: DateString, days: number): DateString {
  return stageEnd(today, days)
}
