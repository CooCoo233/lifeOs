import { addDays, getWeekday, parseDateString } from '@/utils/date'
import type { DateString, DayMark, ExpectMode, FrequencySetting, WeekStart } from '@/types'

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

/* ---------- 打卡频率四档（每日 / 每周 / 每月 / 自定义间隔）纯函数 ----------
 * 口径（设计说明 38–42）：休息日不算未完成、不进分母；每周 / 每月配额只认实际记录，
 * 配额未满时今天没打也计入今日分母；预期与提醒只在打卡日（到期 / 未打满）出现；
 * 连续按周期数，休息日不断也不加；额外完成计入累计，不进分母、不增减连续。 */

export interface FrequencyInput {
  frequency: FrequencySetting
  frequencyAnchor?: DateString
  extraDates: DateString[]
  /** 日期 -> 当日实际完成单位数（一步到位记次数，持续量记 1）。 */
  actualLog: Record<DateString, number>
  date: DateString
  today: DateString
  weekStartsOn: WeekStart
  /** 服务端在 date 当天的实际完成（actualLog 缺失时兜底计 1 单位）。 */
  serverDoneOnDate: boolean
  /** 配额计数截止日（默认所选日与今天较早者）；连续周期回溯时内部调整。 */
  asOf?: DateString
}

export interface FrequencyState {
  /** 今天（所选日）是否计入今日列表与分母。 */
  due: boolean
  /** 是否进「今天可休息」灰卡（间隔不到期 / 周期配额已打满）。 */
  resting: boolean
  /** 休息日已记额外完成。 */
  extraDone: boolean
  /** 本周期实际进度（每周 / 每月配额；每日为今日次数；间隔为 0/1）。 */
  quotaDone: number
  quotaTotal: number
  periodLabel: '本周' | '本月' | ''
  /** 间隔档下次到期日。 */
  nextDue?: DateString
  /** 连续周期数（每周数周 / 每月数月 / 间隔数周期）；每日返回 null，用服务端连续天数。 */
  streakCycles: number | null
  streakUnit: '周' | '月' | '周期' | ''
  /** 预期 / 提醒今天是否出现：只在打卡日。 */
  expectToday: boolean
}

function unitsOn(input: FrequencyInput, day: DateString): number {
  if (input.extraDates.includes(day)) return 0
  const logged = input.actualLog[day]
  if (typeof logged === 'number') return Math.max(0, logged)
  return day === input.date && input.serverDoneOnDate ? 1 : 0
}

function periodOf(input: FrequencyInput): { start: DateString; end: DateString; label: '本周' | '本月' } {
  if (input.frequency.type === 'monthly') {
    const start = `${input.date.slice(0, 7)}-01` as DateString
    const parsed = parseDateString(start)
    const next = new Date(Date.UTC(parsed.getUTCFullYear(), parsed.getUTCMonth() + 1, 1))
    const end = addDays(next.toISOString().slice(0, 10) as DateString, -1)
    return { start, end, label: '本月' }
  }
  const days = weekDates(input.date, input.weekStartsOn)
  return { start: days[0], end: days[6], label: '本周' }
}

function quotaInPeriod(input: FrequencyInput, start: DateString, end: DateString): number {
  /* 配额只认实际：只数到所选日与今天中较早者，还没到的日子不数，预期不计。 */
  const until = input.asOf ?? (input.date < input.today ? input.date : input.today)
  let sum = 0
  for (let day = start; day <= end && day <= until; day = addDays(day, 1)) sum += unitsOn(input, day)
  return sum
}

function streakCycles(input: FrequencyInput): { count: number; unit: '周' | '月' | '周期' } | null {
  const { frequency } = input
  if (frequency.type === 'daily') return null
  if (frequency.type === 'interval') {
    const n = frequency.interval_days ?? 2
    const anchor = input.frequencyAnchor ?? input.date
    /* 从最近一个已到期日往回数：到期日有实际记录才续，休息日不参与。 */
    let cursor = input.date
    const offset = ((daysBetween(anchor, cursor) % n) + n) % n
    cursor = addDays(cursor, -offset)
    if (cursor === input.date && unitsOn(input, cursor) === 0) cursor = addDays(cursor, -n)
    let count = 0
    while (count < 365 && unitsOn(input, cursor) > 0) {
      count++
      cursor = addDays(cursor, -n)
    }
    return { count, unit: '周期' }
  }
  const stepDays = frequency.type === 'weekly' ? 7 : 0
  let probe: FrequencyInput = { ...input }
  let count = 0
  const cap = frequency.type === 'weekly' ? 260 : 120
  while (count < cap) {
    const period = periodOf(probe)
    const done = quotaInPeriod(probe, period.start, period.end)
    if (done >= frequency.count) {
      count++
    } else if (count > 0 || probe.date < input.date) {
      break
    }
    /* 当前周期未打满不打断连续：跳过它继续数上一周期。 */
    if (frequency.type === 'weekly') {
      probe = { ...probe, date: addDays(period.start, -stepDays), serverDoneOnDate: false, asOf: addDays(period.start, -1) }
    } else {
      probe = { ...probe, date: addDays(period.start, -1), serverDoneOnDate: false, asOf: addDays(period.start, -1) }
    }
    if (probe.date < '2000-01-01') break
  }
  return { count, unit: frequency.type === 'weekly' ? '周' : '月' }
}

export function frequencyState(input: FrequencyInput): FrequencyState {
  const { frequency, date } = input
  const extraDone = input.extraDates.includes(date)
    || (frequency.type === 'interval' && input.serverDoneOnDate && !isIntervalDue(input))
  const streak = streakCycles(input)
  const base = {
    extraDone,
    streakCycles: streak?.count ?? null,
    streakUnit: streak?.unit ?? '' as const,
  }
  if (frequency.type === 'daily') {
    return {
      ...base, due: true, resting: false,
      quotaDone: Math.min(frequency.count, unitsOn(input, date)), quotaTotal: frequency.count,
      periodLabel: '', expectToday: true,
    }
  }
  if (frequency.type === 'interval') {
    const due = isIntervalDue(input)
    const n = frequency.interval_days ?? 2
    const anchor = input.frequencyAnchor ?? date
    const offset = ((daysBetween(anchor, date) % n) + n) % n
    return {
      ...base, due, resting: !due,
      quotaDone: unitsOn(input, date) > 0 ? 1 : 0, quotaTotal: 1, periodLabel: '',
      nextDue: due ? date : addDays(date, n - offset),
      expectToday: due,
    }
  }
  const period = periodOf(input)
  const raw = quotaInPeriod(input, period.start, period.end)
  const full = raw >= frequency.count
  return {
    ...base,
    /* 配额未满仍欠着：今天没打也进分母（说明 42）；打满进休息区，不进分母。 */
    due: !full, resting: full,
    quotaDone: Math.min(frequency.count, raw), quotaTotal: frequency.count,
    periodLabel: period.label,
    expectToday: !full,
  }
}

function isIntervalDue(input: FrequencyInput): boolean {
  const n = input.frequency.interval_days ?? 2
  if (n <= 1) return true
  const anchor = input.frequencyAnchor
  if (!anchor) return true
  return ((daysBetween(anchor, input.date) % n) + n) % n === 0
}

/** 行上频率小字：如「每周 3 次 · 本周 1 / 3」「每 2 天一次 · 下次 12 月 22 日」。 */
export function frequencyLabel(state: FrequencyState, frequency: FrequencySetting): string {
  if (frequency.type === 'weekly' || frequency.type === 'monthly') {
    const head = frequency.type === 'weekly' ? `每周 ${frequency.count} 次` : `每月 ${frequency.count} 次`
    return `${head} · ${state.periodLabel} ${state.quotaDone} / ${state.quotaTotal}`
  }
  if (frequency.type === 'interval') {
    const head = `每 ${frequency.interval_days ?? 2} 天一次`
    if (state.resting && state.nextDue) {
      return `${head} · 下次 ${Number(state.nextDue.slice(5, 7))} 月 ${Number(state.nextDue.slice(-2))} 日`
    }
    return head
  }
  return frequency.count > 1 ? `每日 ${frequency.count} 次` : ''
}

/* ---------- 全完成庆祝防抖（说明 41–42） ----------
 * 只在从未全完补到全完时触发；播放期间反复取消再补满不重飘，播完可再来。 */
export interface CelebrateState { done: number; total: number }

export function shouldCelebrate(
  prev: CelebrateState | null,
  next: CelebrateState,
  playing: boolean,
  enabled: boolean,
): boolean {
  if (!enabled || playing || !prev || prev.total === 0) return false
  const wasAll = prev.total > 0 && prev.done >= prev.total
  const isAll = next.total > 0 && next.done >= next.total
  return !wasAll && isAll
}

/* 五次彩带彩蛋：两分钟内反复补满逐次加量，第五次满屏；超时或第五次后重置。 */
export const CELEBRATE_WINDOW_MS = 120_000
export const CELEBRATE_PIECES = [36, 72, 120, 180, 320] as const
export function nextCelebrateLevel(count: number, lastAt: number, now: number): { level: number; count: number; lastAt: number } {
  const nextCount = lastAt && now - lastAt <= CELEBRATE_WINDOW_MS ? count + 1 : 1
  const level = Math.min(nextCount, 5)
  return level >= 5 ? { level, count: 0, lastAt: 0 } : { level, count: nextCount, lastAt: now }
}
