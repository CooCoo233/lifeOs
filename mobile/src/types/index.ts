/** 日期字符串，统一格式为 YYYY-MM-DD */
export type DateString = string

/** 习惯定义 */
export interface Habit {
  id: string
  name: string
  note?: string
  createdAt: DateString
}

/** 新增/编辑习惯的表单输入 */
export interface HabitInput {
  name: string
  note?: string
}

/** 单条习惯打卡记录（API 边界用） */
export interface HabitRecord {
  habitId: string
  date: DateString
  completed: boolean
}

export type HabitStatus = 'active' | 'paused' | 'archived'
export type HabitFrequency = 'daily' | 'weekly'
export interface HabitRule {
  effective_from: DateString
  name: string
  note?: string | null
  status: HabitStatus
  frequency_kind: HabitFrequency
  weekly_target?: number | null
  created_at?: string | null
}
export interface HabitDefinition extends Habit {
  status: HabitStatus | 'draft'
  current_rule?: HabitRule
  scheduled_rule?: HabitRule
}
export interface HabitRuleInput {
  name: string
  note?: string | null
  status?: HabitStatus
  frequency_kind: HabitFrequency
  weekly_target: number | null
  effective_from?: DateString
  createdAt?: DateString // Only used to replay a pre-v9 creation intent.
}
export interface HabitAudit extends HabitRecord {
  created_at: string | null
  updated_at: string | null
}
export type HabitCompletion = Omit<CompletionSummary, 'rate'> & { rate: number | null }
export interface HabitStatsDay {
  date: DateString
  items: { habit_id: string; createdAt: DateString; rule: HabitRule; completed: boolean; streak: number }[]
  completion: HabitCompletion
}
export interface HabitStats { days: HabitStatsDay[]; completion: HabitCompletion }
export interface HabitWeekSegment {
  habit_id: string
  week_start: DateString
  start_date: DateString
  end_date: DateString
  partial: boolean
  rule_changed: boolean
  rule: HabitRule
  target: number
  done: number
  completed_dates: DateString[]
}
export interface HabitDayEntry {
  id: string
  rule?: HabitRule
  audit?: HabitAudit
}

/** 习惯打卡存储：日期 -> 习惯 ID -> 是否完成 */
export type HabitRecordMap = Record<DateString, Record<string, boolean>>

/** 习惯定义 + 某天的打卡状态 */
export interface DailyHabit extends Habit {
  completed: boolean
  streak: number
}

/** 每日计划项 */
export interface PlanItem {
  id: string
  date: DateString
  title: string
  time?: string
  done: boolean
  /** 旧每日计划的服务端版本。冻结快照和未带回该字段的响应可以省略。 */
  revision?: number
}

/** 新增/编辑计划的表单输入 */
export interface PlanInput {
  title: string
  time?: string
}

export type TaskPriority = 'high' | 'medium' | 'low'
export type TaskStatus = 'todo' | 'doing' | 'done'

/** 任务 */
export interface Task {
  id: string
  title: string
  priority: TaskPriority
  status: TaskStatus
  /** 截止日期，任务归属到对应日期展示 */
  due?: DateString
  note?: string
}

/** 新增/编辑任务的表单输入 */
export interface TaskInput {
  title: string
  priority: TaskPriority
  status: TaskStatus
  due?: DateString
  note?: string
}

/** 网络对象固定返回可空字段与 UTC 审计时间。 */
export interface TaskResource extends Omit<Task, 'due' | 'note'> {
  due: DateString | null
  note: string | null
  created_at: string
  updated_at: string
}

export type TaskWrite = Omit<TaskInput, 'due' | 'note'> & {
  due?: DateString | null
  note?: string | null
}

/** 省略的字段保持不变；显式 null 清除截止日或备注。 */
export type TaskPatch = Partial<TaskWrite>

/** 某一天的聚合记录 */
export interface DailyRecord {
  date: DateString
  habits: DailyHabit[]
  plans: PlanItem[]
  tasks: Task[]
}

/** 完成情况统计 */
export interface CompletionSummary {
  done: number
  total: number
  rate: number
}

export type WeekStart = 0 | 1

export interface UserPreferences {
  weekStartsOn: WeekStart
  updatedAt: string | null
}

export interface PreferencesWrite {
  week_start: WeekStart
}

export interface PreferencesResource extends PreferencesWrite {
  updated_at: string | null
}

/** 由服务端保存的记录与统计，两者均不随实时数据更新。 */
export interface HistorySnapshot {
  id: string
  date: DateString
  created_at: string
  schema_version: 1
  record: DailyRecord
  summary: Record<'habits' | 'plans' | 'tasks' | 'overall', CompletionSummary>
}

/** 月历中的单日信息 */
export interface CalendarDayInfo {
  date: DateString
  dayNumber: number
  /** 当日整体完成率 0-100，尚未加载时为空 */
  rate: number | null
  recorded?: boolean
  isToday: boolean
  isSelected: boolean
}

/** 同层可转换的三种条目（顺序同 tab：习惯 / 计划 / 任务）。 */
export type ItemKind = 'habit' | 'plan' | 'task'

/** 预期三档：手动打卡 / 长期预期 / 阶段预期。任务不使用预期。 */
export type ExpectMode = 'manual' | 'long' | 'stage'

/** 某天在本机标注的状态；实际完成以服务端打卡为准，不在此重复存。 */
export type DayMark = 'missed' | 'skipped'

/** 习惯类型：一步到位（点勾即完成，每日可多次）/ 持续量（目标量 + 单位，点勾记满）。 */
export type HabitType = 'one_step' | 'continuous'

/**
 * 打卡频率四档（只在编辑高级设置里改）：
 * daily 每日 count 次（1–3，仅一步到位）；weekly 每周 count 次（1–7，一天最多记一次）；
 * monthly 每月 count 次（1–31，自然月）；interval 每 interval_days 天一次（2–30，1 归一为 daily）。
 * 与后端 settings 契约 frequency{type,count,interval_days} 对应。
 */
export interface FrequencySetting {
  type: 'daily' | 'weekly' | 'monthly' | 'interval'
  count: number
  interval_days: number | null
}

export const defaultFrequency = (): FrequencySetting => ({ type: 'daily', count: 1, interval_days: null })

/** 频率归一与范围校验：interval 1 天切每日，各档 count 夹到合法范围。 */
export function normalizeFrequency(raw: Partial<FrequencySetting> | undefined | null): FrequencySetting {
  const type = raw?.type
  if (type === 'interval') {
    const days = Math.floor(Number(raw?.interval_days) || 0)
    if (days <= 1) return defaultFrequency()
    return { type: 'interval', count: 1, interval_days: Math.min(30, days) }
  }
  if (type === 'weekly') return { type, count: Math.min(7, Math.max(1, Math.floor(Number(raw?.count) || 1))), interval_days: null }
  if (type === 'monthly') return { type, count: Math.min(31, Math.max(1, Math.floor(Number(raw?.count) || 1))), interval_days: null }
  return { type: 'daily', count: Math.min(3, Math.max(1, Math.floor(Number(raw?.count) || 1))), interval_days: null }
}

/**
 * 条目扩展设置。后端 settings 接口就绪前以本机 localStorage 为准，
 * 同步失败不阻塞保存。字段与预期设置在类型转换时整份复制到新条目，往返可恢复。
 */
export interface ItemSettings {
  expectMode: ExpectMode
  /** 阶段预期起始日（含）；结束日 = 起始 + stageDays - 1。 */
  stageStart?: DateString
  stageDays?: number
  /** 例外日期：预先标注跳过，不计入完成率分母，不断也不续连续。 */
  skipDates: DateString[]
  /** 每日多次：开启后按 dailyTarget + unit 记录数值进度。 */
  multi: boolean
  dailyTarget: number
  unit: string
  /** 提醒时间 HH:mm，默认 20:00；空字符串表示不提醒。 */
  remind: string
  icon: string
  note: string
  /** 本机标注：日期 -> 未完成 / 跳过。 */
  marks: Record<DateString, DayMark>
  /** 每日多次的数值进度：日期 -> 已记录数值（不含预期预记的一步）。 */
  progress: Record<DateString, number>
  /** 计划期限：planEnd 为 null 表示不限时间；undefined 表示尚未设定。 */
  planStart?: DateString
  planEnd?: DateString | null
  /** 转换来源，往返时据此恢复原期限等字段。 */
  convertedFrom?: ItemKind
  /** 习惯类型（后端 habit_type）；旧数据按 multi 推导：multi 为持续量。 */
  habitType: HabitType
  /** 打卡频率四档（后端 frequency）。 */
  frequency: FrequencySetting
  /** 自定义间隔锚点日（到期日由此推导）；改频率时重置。 */
  frequencyAnchor?: DateString
  /** 休息日额外完成日期：计入累计，不进分母、不增减连续周期。 */
  extraDates: DateString[]
  /** 本机实际完成日志：日期 -> 当日完成单位数（一步到位记次数，持续量记 1）。
   * 周期配额与连续周期只认实际记录，以此为准并与服务端当日完成合并。 */
  actualLog: Record<DateString, number>
  /** 点勾记满前的已记量：取消打卡时恢复（日期 -> 数值）。 */
  preCheckProgress: Record<DateString, number>
  /** 来源推荐模板 id（已添加判定与后端 reco_template_id 对应）。 */
  recoTemplateId?: string
  /** 持续量目标量暂存：切到一步到位调每日几次时收起，切回持续量恢复。 */
  amountTarget?: number
}

export const defaultItemSettings = (): ItemSettings => ({
  expectMode: 'manual',
  skipDates: [],
  multi: false,
  dailyTarget: 1,
  unit: '次',
  remind: '20:00',
  icon: 'star',
  note: '',
  marks: {},
  progress: {},
  habitType: 'one_step',
  frequency: defaultFrequency(),
  extraDates: [],
  actualLog: {},
  preCheckProgress: {},
})
