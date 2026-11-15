import type { TaskPriority, TaskStatus } from '@/types'

export const taskPriorityLabels: Record<TaskPriority, string> = {
  high: '高',
  medium: '中',
  low: '低',
}

export const taskStatusLabels: Record<TaskStatus, string> = {
  todo: '待开始',
  doing: '进行中',
  done: '已完成',
}
