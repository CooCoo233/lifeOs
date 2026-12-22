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
  /** v22：打卡行版本；无行时客户端按 0 处理。 */
  revision?: number
  state?: 'actual' | 'expected' | 'missed' | 'skipped' | null
  value?: number | null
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
