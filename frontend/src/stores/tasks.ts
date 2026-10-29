import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { CompletionSummary, DateString, Task, TaskInput } from '@/types'
import { createMockTasks } from '@/data/mock'
import { summarizeCompletion } from '@/utils/stats'

/** 任务：按截止日期归属到对应工作日 */
export const useTasksStore = defineStore('tasks', () => {
  const tasks = ref<Task[]>(createMockTasks())

  /** 获取某天到期的任务（无截止日期的任务不计入） */
  function getTasksByDate(date: DateString): Task[] {
    return tasks.value.filter((task) => task.due === date)
  }

  /** 某天任务完成情况 */
  function getDailySummary(date: DateString): CompletionSummary {
    const items = getTasksByDate(date).map((task) => ({ done: task.status === 'done' }))
    return summarizeCompletion(items)
  }

  /** 切换任务完成状态（done 与未完成之间切换，不改变其他任务） */
  function toggleTask(id: string): void {
    const task = tasks.value.find((item) => item.id === id)
    if (task) {
      task.status = task.status === 'done' ? 'todo' : 'done'
    }
  }

  /** 新增任务，允许无截止日期 */
  function addTask(input: TaskInput): void {
    const title = input.title.trim()
    if (!title) return
    const task: Task = {
      id: crypto.randomUUID(),
      title,
      priority: input.priority,
      status: input.status,
      due: input.due?.trim() || undefined,
      note: input.note?.trim() || undefined,
    }
    tasks.value.push(task)
  }

  /** 编辑任务（截止日期变化后自然归属新日期） */
  function updateTask(id: string, input: TaskInput): void {
    const task = tasks.value.find((item) => item.id === id)
    if (!task) return
    const title = input.title.trim()
    if (title) {
      task.title = title
    }
    task.priority = input.priority
    task.status = input.status
    task.due = input.due?.trim() || undefined
    task.note = input.note?.trim() || undefined
  }

  /** 删除指定任务 */
  function removeTask(id: string): void {
    tasks.value = tasks.value.filter((item) => item.id !== id)
  }

  return {
    tasks,
    getTasksByDate,
    getDailySummary,
    toggleTask,
    addTask,
    updateTask,
    removeTask,
  }
})