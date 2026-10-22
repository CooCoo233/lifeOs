/** 习惯条目 */
export interface Habit {
  id: string
  name: string
  completed: boolean
  streak: number
}

/** 每日计划条目 */
export interface PlanItem {
  id: string
  time: string
  title: string
  done: boolean
}

export type TaskPriority = 'high' | 'medium' | 'low'
export type TaskStatus = 'todo' | 'doing' | 'done'

/** 任务条目 */
export interface Task {
  id: string
  title: string
  priority: TaskPriority
  status: TaskStatus
  due?: string
}

/** 侧边栏导航项 */
export interface NavItem {
  path: string
  label: string
  /** 导航前缀标记（单字） */
  mark: string
}