import { ref } from 'vue'
import type { DateString, WeekStart } from '@/types'
import { addDays, getWeekday, parseDateString } from '@/utils/date'
import { normalizeHabitIcon } from '@/utils/habitIcons'
import { requestJson } from '@/utils/apiClient'

/**
 * 条目扩展设置（与手机同一形状）：预期 / 例外 / 标记 / 数值进度，
 * 另带 2026-12-20 同步的 frequency（四档）与 habit_type（一步到位/持续量）。
 * 后端为准、本机 localStorage 只做缓存（hydrateItemSettings 读回）；保存时同步 PUT，
 * 失败不阻塞、不假装成功（与手机 persistItemSettings 同口径）。
 */
export type ItemKind = 'habit' | 'plan' | 'task'
export type ExpectMode = 'manual' | 'long' | 'stage'
export type DayMark = 'missed' | 'skipped'
export type HabitFreqType = 'daily' | 'weekly' | 'monthly' | 'interval'
export type HabitType = 'once' | 'amount'

export interface HabitFrequencySpec { type: HabitFreqType; n: number }

export interface ItemSettings {
  expectMode: ExpectMode
  stageStart?: DateString
  stageDays?: number
  skipDates: DateString[]
  /** 旧字段：持续量开启标记，与 habit_type 同步维护，兼容手机旧数据。 */
  multi: boolean
  dailyTarget: number
  unit: string
  remind: string
  icon: string
  note: string
  marks: Record<DateString, DayMark>
  /** 数值进度：日期 -> 已记录数值（持续量为量，一步到位每日多次为次数）。 */
  progress: Record<DateString, number>
  planStart?: DateString
  planEnd?: DateString | null
  convertedFrom?: ItemKind
  frequency: HabitFrequencySpec
  habit_type: HabitType
  recoId?: string
  /** 最近一次实际打卡日（间隔频率判休息用，历史扫描的补充）。 */
  lastActualDate?: DateString
}

export const FREQ_LIMIT: Record<HabitFreqType, [number, number, string]> = {
  daily: [1, 3, '次'], weekly: [1, 7, '次'], monthly: [1, 31, '次'], interval: [1, 30, '天'],
}
export const FREQ_OPTS: Array<[HabitFreqType, string]> = [
  ['daily', '每日'], ['weekly', '每周'], ['monthly', '每月'], ['interval', '自定义间隔'],
]
export const AMOUNT_UNITS = ['次', '个', '杯', '页', '分钟', '千米', '千卡']

/** 频率归一：数值夹到各档范围；自定义间隔调到 1 自动切每日。 */
/** 兼容后端 wire 形状 frequency{type,count,interval_days}（mobile 契约）。 */
export function clampFrequency(
  freq: (Partial<HabitFrequencySpec> & { count?: number; interval_days?: number | null }) | undefined,
): HabitFrequencySpec {
  const type = freq && FREQ_OPTS.some(([value]) => value === freq.type) ? freq.type as HabitFreqType : 'daily'
  const [min, max] = FREQ_LIMIT[type]
  const raw = Math.round(Number(freq?.n ?? (type === 'interval' ? freq?.interval_days : freq?.count)))
  const n = Math.max(min, Math.min(max, Number.isFinite(raw) ? raw : min))
  if (type === 'interval' && n <= 1) return { type: 'daily', n: 1 }
  return { type, n }
}

export function defaultItemSettings(): ItemSettings {
  return {
    expectMode: 'manual', skipDates: [], multi: false, dailyTarget: 1, unit: '次',
    remind: '20:00', icon: 'default', note: '', marks: {}, progress: {},
    frequency: { type: 'daily', n: 1 }, habit_type: 'once',
  }
}

function normalizeSettings(saved: Partial<ItemSettings> | undefined): ItemSettings {
  const base = defaultItemSettings()
  if (!saved || typeof saved !== 'object') return base
  const habitType: HabitType = saved.habit_type === 'amount' || saved.habit_type === 'once'
    ? saved.habit_type : saved.multi ? 'amount' : 'once'
  return {
    ...base, ...saved,
    skipDates: Array.isArray(saved.skipDates) ? [...saved.skipDates] : [],
    marks: saved.marks && typeof saved.marks === 'object' ? { ...saved.marks } : {},
    progress: saved.progress && typeof saved.progress === 'object' ? { ...saved.progress } : {},
    icon: normalizeHabitIcon(saved.icon),
    frequency: clampFrequency(saved.frequency),
    habit_type: habitType,
    multi: habitType === 'amount',
    dailyTarget: Number(saved.dailyTarget) > 0 ? Number(saved.dailyTarget) : 1,
    unit: typeof saved.unit === 'string' && saved.unit ? saved.unit : '次',
  }
}

/* ---------- 本机存储（按用户隔离） ---------- */

const settingsKey = (userId: number) => `lifeos.web.item-settings.v1.${userId}`
export const settingsVersion = ref(0)
let settings: Record<string, Partial<ItemSettings>> = {}
let boundUserId = 0

function readJson<T>(key: string): T | undefined {
  try {
    const raw = localStorage.getItem(key)
    return raw ? JSON.parse(raw) as T : undefined
  } catch { return undefined }
}
function writeJson(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* 本机偏好写不进去时只留在内存 */ }
}

export function bindItemSettings(userId: number | undefined) {
  const id = userId ?? 0
  if (id === boundUserId && id !== 0) return
  boundUserId = id
  const stored = id ? readJson<Record<string, Partial<ItemSettings>>>(settingsKey(id)) : undefined
  settings = stored && typeof stored === 'object' ? stored : {}
  settingsVersion.value++
}

const itemKey = (kind: ItemKind, id: string) => `${kind}:${id}`

export function itemSettings(kind: ItemKind, id: string): ItemSettings {
  return normalizeSettings(id ? settings[itemKey(kind, id)] : undefined)
}

export function hasItemSettings(kind: ItemKind, id: string): boolean {
  return Boolean(id && settings[itemKey(kind, id)])
}

export function saveItemSettings(kind: ItemKind, id: string, patch: Partial<ItemSettings>): ItemSettings {
  const next = normalizeSettings({ ...itemSettings(kind, id), ...patch })
  if (!id) return next
  settings = { ...settings, [itemKey(kind, id)]: next }
  if (boundUserId) writeJson(settingsKey(boundUserId), settings)
  settingsVersion.value++
  return next
}

/* ---------- 推荐来源标识 recoId ----------
 * 习惯/计划/任务记在各自条目设置里；目标/长期计划不是后端 item_settings
 * 的 kind、后端也没有 reco_id 字段，先记在同一份按账号隔离的本机设置里
 * （键 goal:/longterm:）。跨设备同步需后端迁移，见 utils/recommendations。 */
export type RecoMarkerKind = ItemKind | 'goal' | 'longterm'

export function recoMarkerOf(kind: RecoMarkerKind, id: string): string | undefined {
  const value = id ? settings[`${kind}:${id}`]?.recoId : undefined
  return typeof value === 'string' && value ? value : undefined
}

export function currentItemSettingsUserId(): number { return boundUserId }

export function saveRecoMarker(kind: RecoMarkerKind, id: string, recoId: string, expectedUserId?: number) {
  if (!id || !recoId) return
  if (expectedUserId !== undefined && expectedUserId !== boundUserId) return
  if (kind === 'goal' || kind === 'longterm') {
    settings = { ...settings, [`${kind}:${id}`]: { ...settings[`${kind}:${id}`], recoId } }
    if (boundUserId) writeJson(settingsKey(boundUserId), settings)
    settingsVersion.value++
    return
  }
  persistItemSettings(kind, id, { recoId }, expectedUserId)
}

export function stageEnd(start: DateString, days: number): DateString {
  return addDays(start, Math.max(1, Math.floor(days)) - 1)
}

/** 本机设置为准；尝试同步后端 settings 接口，失败不阻塞、不假装成功。 */
export function syncItemSettings(kind: ItemKind, id: string): Promise<boolean> {
  if (!id) return Promise.resolve(false)
  const s = itemSettings(kind, id)
  const body = {
    expectation_kind: s.expectMode === 'stage' ? 'staged' : s.expectMode,
    expectation_from: s.expectMode === 'manual' ? null : (s.stageStart ?? null),
    expectation_until: s.expectMode === 'stage' && s.stageStart ? stageEnd(s.stageStart, s.stageDays ?? 7) : null,
    daily_target: s.habit_type === 'amount' && s.dailyTarget > 0 ? s.dailyTarget : null,
    unit: s.unit || null,
    multi: s.habit_type === 'amount',
    /* 后端 wire 形状：frequency{type,count,interval_days}、habit_type one_step/continuous；
       icon 不在 settings 契约里，只存本机。 */
    frequency: s.frequency.type === 'interval'
      ? { type: 'interval', count: 1, interval_days: s.frequency.n }
      : { type: s.frequency.type, count: s.frequency.n, interval_days: null },
    habit_type: s.habit_type === 'amount' ? 'continuous' : 'one_step',
    goal_id: null,
    longterm_id: null,
  }
  return requestJson(`/api/v2/items/${kind}/${encodeURIComponent(id)}/settings`, { method: 'PUT', body })
    .then(() => true).catch(() => false)
}

export function persistItemSettings(kind: ItemKind, id: string, patch: Partial<ItemSettings>, expectedUserId?: number): ItemSettings {
  if (expectedUserId !== undefined && expectedUserId !== boundUserId) return itemSettings(kind, id)
  const next = saveItemSettings(kind, id, patch)
  void syncItemSettings(kind, id)
  return next
}

/* ---------- 后端读回（小克裁决④：以后端为准） ----------
 * persisted=true：后端字段覆盖本机缓存（本机独有 icon/marks/progress/skipDates/recoId 保留）；
 * persisted=false 且本机有设置：补传一次；读取失败：沿用缓存，绝不当每日覆盖回去。 */
interface ServerItemSettings {
  persisted?: boolean
  expectation_kind?: string
  expectation_from?: DateString | null
  expectation_until?: DateString | null
  daily_target?: number | null
  unit?: string | null
  frequency?: { type?: string; count?: number; interval_days?: number | null }
  habit_type?: string
}
const hydratedKeys = new Set<string>()
export async function hydrateItemSettings(kind: ItemKind, ids: string[]): Promise<void> {
  const userId = boundUserId
  const todo = [...new Set(ids)].filter((id) => id && !hydratedKeys.has(`${userId}:${kind}:${id}`))
  await Promise.all(todo.map(async (id) => {
    const key = `${userId}:${kind}:${id}`
    try {
      const row = await requestJson<ServerItemSettings>(
        `/api/v2/items/${kind}/${encodeURIComponent(id)}/settings`)
      if (userId !== boundUserId) return
      hydratedKeys.add(key)
      if (!row?.persisted) {
        if (hasItemSettings(kind, id)) void syncItemSettings(kind, id)
        return
      }
      const local = itemSettings(kind, id)
      const expectMode: ExpectMode = row.expectation_kind === 'long' ? 'long'
        : row.expectation_kind === 'staged' ? 'stage' : 'manual'
      const stageDays = expectMode === 'stage' && row.expectation_from && row.expectation_until
        ? daysBetween(row.expectation_from, row.expectation_until) + 1 : local.stageDays
      saveItemSettings(kind, id, {
        expectMode,
        stageStart: row.expectation_from ?? undefined,
        stageDays,
        dailyTarget: typeof row.daily_target === 'number' && row.daily_target > 0 ? row.daily_target : local.dailyTarget,
        unit: row.unit || local.unit,
        frequency: clampFrequency(row.frequency as Partial<HabitFrequencySpec> & { count?: number; interval_days?: number | null }),
        habit_type: row.habit_type === 'continuous' ? 'amount' : 'once',
      })
    } catch { /* 读取失败沿用本机缓存，下次再试 */ }
  }))
}

/* ---------- 频率 / 配额 / 休息 / 预期（口径与模拟器一致） ----------
 * 休息日（间隔不到期、每周/每月配额已被其他日子实际打满）不进今日分母；
 * 配额未满时这一项仍欠着，今天没打也计入分母、不进分子；配额只认实际
 * 记录，预期不计。休息日真做了记今日额外完成：进累计，不进分母。
 * 连续按周期数（天/周/月/周期）。 */

export function freqLabel(freq: HabitFrequencySpec): string {
  if (freq.type === 'interval') return freq.n === 2 ? '隔天一次' : `每 ${freq.n} 天一次`
  if (freq.type === 'weekly') return `每周 ${freq.n} 次`
  if (freq.type === 'monthly') return `每月 ${freq.n} 次`
  return freq.n > 1 ? `每日 ${freq.n} 次` : '每日'
}

export function daysBetween(a: DateString, b: DateString): number {
  return Math.round((parseDateString(b).getTime() - parseDateString(a).getTime()) / 86_400_000)
}

export function expectActiveOn(s: ItemSettings, date: DateString): boolean {
  if (s.expectMode === 'long') return true
  if (s.expectMode === 'stage' && s.stageStart && s.stageDays) {
    return date >= s.stageStart && date <= stageEnd(s.stageStart, s.stageDays)
  }
  return false
}

/** 周期范围（每周按用户周起始、每月按自然月）；非配额频率返回 null。 */
export function periodRange(date: DateString, freq: HabitFrequencySpec, weekStartsOn: WeekStart = 1):
  { start: DateString; end: DateString; label: string } | null {
  if (freq.type === 'weekly') {
    const delta = (getWeekday(date) - weekStartsOn + 7) % 7
    const start = addDays(date, -delta)
    return { start, end: addDays(start, 6), label: '本周' }
  }
  if (freq.type === 'monthly') {
    const parsed = parseDateString(date)
    const start = `${date.slice(0, 7)}-01`
    const last = new Date(Date.UTC(parsed.getUTCFullYear(), parsed.getUTCMonth() + 1, 0)).getUTCDate()
    return { start, end: `${date.slice(0, 7)}-${String(last).padStart(2, '0')}`, label: '本月' }
  }
  return null
}

export type HabitDayState = 'done' | 'expected' | 'skipped' | 'missed' | 'partial' | 'none' | 'rest' | 'extra'

export interface HabitDayDerived {
  state: HabitDayState
  offSchedule: boolean
  /** 今日已记数值：持续量为量，一步到位为次数；预期未确认时为预期步长。 */
  todayVal: number
  recorded: boolean
  period: { done: number; total: number; label: string } | null
  streakText: string
  nextDueLabel: string
  meta: string
}

export interface HabitDayInput {
  settings: ItemSettings
  /** 服务端实际打卡（今天）。 */
  completed: boolean
  date: DateString
  today: DateString
  /** 实际打卡日期集合（含今天若已打卡），配额/间隔/连续只认它。 */
  actualDates: ReadonlySet<DateString>
  /** 后端每日连续天数（每日频率用）。 */
  streak: number
  weekStartsOn?: WeekStart
  note?: string
}

function occurrencesOn(s: ItemSettings, date: DateString, actualDates: ReadonlySet<DateString>): number {
  const progress = s.progress[date]
  if (s.habit_type === 'once' && typeof progress === 'number' && progress > 0) {
    return s.frequency.type === 'daily' ? Math.min(progress, s.frequency.n) : Math.min(progress, 1)
  }
  return actualDates.has(date) ? 1 : 0
}

function periodDone(s: ItemSettings, start: DateString, end: DateString,
  actualDates: ReadonlySet<DateString>, before?: DateString): number {
  let total = 0
  for (let date = start; date <= end; date = addDays(date, 1)) {
    if (before && date >= before) break
    total += occurrencesOn(s, date, actualDates)
  }
  return total
}

function lastActualBefore(input: HabitDayInput): DateString | undefined {
  let last: DateString | undefined
  for (const date of input.actualDates) {
    if (date < input.date && (!last || date > last)) last = date
  }
  const stored = input.settings.lastActualDate
  if (stored && stored < input.date && (!last || stored > last)) last = stored
  return last
}

function nextDueLabel(last: DateString | undefined, n: number, date: DateString): string {
  if (!last) return '明天'
  const next = addDays(last, n)
  const diff = daysBetween(date, next)
  if (diff <= 1) return '明天'
  if (diff === 2) return '后天'
  const [, month, day] = next.split('-')
  return `${Number(month)}月${Number(day)}日`
}

function streakText(input: HabitDayInput, period: HabitDayDerived['period']): string {
  const { settings: s, date, actualDates } = input
  const freq = s.frequency
  const weekStartsOn = input.weekStartsOn ?? 1
  if (freq.type === 'daily') return `连续 ${input.streak} 天`
  if (freq.type === 'interval') {
    const sorted = [...actualDates].filter((d) => d <= date).sort().reverse()
    let count = 0
    let prev: DateString | undefined
    for (const day of sorted) {
      if (prev && daysBetween(day, prev) > freq.n) break
      count++
      prev = day
    }
    return `连续 ${count} 周期`
  }
  const unit = freq.type === 'weekly' ? '周' : '月'
  let count = 0
  let cursor = date
  for (let i = 0; i < 60; i++) {
    const range = periodRange(cursor, freq, weekStartsOn)
    if (!range) break
    const done = periodDone(s, range.start, range.end, actualDates)
    if (done >= freq.n) count++
    else if (i > 0) break
    cursor = addDays(range.start, -1)
  }
  void period
  return `连续 ${count} ${unit}`
}

/** 服务器已确认的当天进度。known 为 false 表示这次还没读到服务器，本机 progress 不能当作已确认进度。 */
export interface ServerDayProgress {
  known: boolean
  completed: boolean
  value: number | null
}

/** 已读到服务器时，用服务器 value 覆盖本机 progress；没有数值且未完成时清掉本机缓存，避免另一台设备的旧进度盖住服务器。 */
export function settingsWithServerProgress(
  settings: ItemSettings,
  date: DateString,
  server: ServerDayProgress,
): ItemSettings {
  if (!server.known) {
    const progress = { ...settings.progress }
    delete progress[date]
    return { ...settings, progress }
  }
  const progress = { ...settings.progress }
  if (typeof server.value === 'number' && Number.isFinite(server.value)) {
    if (server.value > 0) progress[date] = server.value
    else delete progress[date]
  } else if (!server.completed) {
    delete progress[date]
  } else {
    delete progress[date]
  }
  return { ...settings, progress }
}

export function deriveHabitDay(input: HabitDayInput): HabitDayDerived {
  const s = input.settings
  const freq = s.frequency
  const weekStartsOn = input.weekStartsOn ?? 1
  const range = periodRange(input.date, freq, weekStartsOn)
  const periodBase = range ? periodDone(s, range.start, range.end, input.actualDates, input.date) : 0
  const progressToday = s.progress[input.date]
  const recorded = typeof progressToday === 'number' && progressToday > 0
  const todayOcc = s.habit_type === 'amount'
    ? (input.completed ? 1 : 0)
    : freq.type === 'daily'
      ? Math.min(recorded ? progressToday : input.completed ? freq.n : 0, freq.n)
      : input.completed ? 1 : 0
  const period = range
    ? { done: periodBase + todayOcc, total: freq.n, label: range.label }
    : null

  const last = lastActualBefore(input)
  let offSchedule = false
  if (freq.type === 'interval') {
    offSchedule = Boolean(last) && daysBetween(last as DateString, input.date) < freq.n
  } else if (range) {
    offSchedule = periodBase >= freq.n
  }

  const mark = s.marks[input.date]
  const skipped = !input.completed && (mark === 'skipped' || s.skipDates.includes(input.date))
  const missedMark = !input.completed && mark === 'missed'
  const expected = !input.completed && !skipped && !missedMark && !offSchedule
    && input.date <= input.today && expectActiveOn(s, input.date)
  const partial = !input.completed && !expected && recorded
    && (s.habit_type === 'amount' ? progressToday < s.dailyTarget : todayOcc > 0 && todayOcc < freq.n)

  const state: HabitDayState = input.completed
    ? offSchedule ? 'extra' : 'done'
    : skipped ? 'skipped'
      : missedMark ? 'missed'
        : expected ? 'expected'
          : offSchedule ? 'rest'
            : partial ? 'partial' : 'none'

  const expectStep = Math.min(1, Math.max(0, s.dailyTarget))
  const todayVal = s.habit_type === 'amount'
    ? recorded ? progressToday : input.completed ? s.dailyTarget : expected ? expectStep : 0
    : todayOcc

  const parts: string[] = []
  if (input.note) parts.push(input.note)
  if (s.habit_type === 'amount') {
    if (state === 'expected') parts.push(`预期先记 ${todayVal} ${s.unit}，点勾确认记满 ${s.dailyTarget} ${s.unit}`)
    else parts.push(`今日 ${todayVal}/${s.dailyTarget} ${s.unit}`)
  }
  if (freq.type === 'daily' && s.habit_type === 'once' && freq.n > 1) {
    parts.push(`今日 ${todayOcc}/${freq.n} 次`)
  }
  if (period) {
    parts.push(`${freqLabel(freq)} · ${period.label} ${period.done}/${period.total}`
      + (period.done >= period.total ? ` · ${period.label}已打满` : ''))
  }
  const dueLabel = nextDueLabel(last, freq.n, input.date)
  if (freq.type === 'interval') {
    parts.push(freqLabel(freq) + (offSchedule
      ? state === 'extra' ? ` · 今日额外完成，下次 ${dueLabel}` : ` · 今天休息，下次 ${dueLabel}`
      : ' · 今天打卡'))
  }

  return {
    state, offSchedule, todayVal, recorded, period,
    streakText: streakText(input, period),
    nextDueLabel: dueLabel,
    meta: parts.filter(Boolean).join(' · '),
  }
}

export interface HabitCounts {
  done: number; exp: number; skipped: number; extra: number; rest: number
  total: number; left: number
}

/** 今日口径：休息与跳过不进分母，额外完成不进分母，预期单独看。 */
export function habitCounts(rows: Array<Pick<HabitDayDerived, 'state' | 'offSchedule'>>): HabitCounts {
  const counted = rows.filter((row) => !row.offSchedule && row.state !== 'skipped')
  const done = counted.filter((row) => row.state === 'done').length
  const exp = counted.filter((row) => row.state === 'expected').length
  return {
    done, exp,
    skipped: rows.filter((row) => row.state === 'skipped').length,
    extra: rows.filter((row) => row.state === 'extra').length,
    rest: rows.filter((row) => row.state === 'rest').length,
    total: counted.length,
    left: counted.length - done - exp,
  }
}

export const STATE_TAGS: Record<HabitDayState, string> = {
  done: '已完成', expected: '预期完成', skipped: '例外跳过', missed: '未完成',
  partial: '进行中', none: '待打卡', rest: '今天休息', extra: '额外完成',
}
