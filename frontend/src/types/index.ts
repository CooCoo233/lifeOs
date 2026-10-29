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

/** 月历中的单日信息 */
export interface CalendarDayInfo {
  date: DateString
  dayNumber: number
  /** 当日整体完成率 0-100 */
  rate: number
  isToday: boolean
  isSelected: boolean
}

/** 侧边栏导航项 */
export interface NavItem {
  path: string
  label: string
  /** 导航前缀标记（单字） */
  mark: string
}