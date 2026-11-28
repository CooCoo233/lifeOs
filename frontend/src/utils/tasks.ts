import type { DateString, Task, TaskPriority } from '@/types'
import { businessDate } from '@/utils/date'

const priorityOrder: Record<TaskPriority, number> = { high: 0, medium: 1, low: 2 }

/** 在同一组内先显示未完成任务，再按截止日和优先级排列。 */
export function compareTasks(first: Task, second: Task): number {
  const completion = Number(first.status === 'done') - Number(second.status === 'done')
  if (completion) return completion
  if (first.due && second.due && first.due !== second.due) {
    return first.due < second.due ? -1 : 1
  }
  return priorityOrder[first.priority] - priorityOrder[second.priority]
}

export function isTaskOverdue(task: Task, today: DateString = businessDate()): boolean {
  return Boolean(task.due && task.due < today && task.status !== 'done')
}
