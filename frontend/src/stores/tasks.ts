import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import type { CompletionSummary, DateString, Task, TaskInput, TaskPatch } from '@/types'
import { summarizeCompletion } from '@/utils/stats'
import { useAuthStore } from '@/stores/auth'
import { createSessionWriteLock } from '@/stores/sessionWriteLock'
import { tasksApi } from '@/utils/apiClient'

/** 任务：按截止日期归属到对应工作日 */
export const useTasksStore = defineStore('tasks', () => {
  const auth = useAuthStore()
  const tasks = ref<Task[]>([])
  const ready = ref(false)
  const loadError = ref<string>()
  let pending: Promise<void> | undefined
  let sessionVersion = 0
  const writes = createSessionWriteLock(() => sessionVersion)

  async function fetchTasks(activity = true): Promise<void> {
    if (!auth.accessToken || ready.value) return
    if (pending) return pending
    const version = sessionVersion
    loadError.value = undefined
    pending = tasksApi.list(activity).then((items) => {
      if (version !== sessionVersion) return
      tasks.value = items
      ready.value = true
    }).catch((error: unknown) => {
      if (version !== sessionVersion) return
      loadError.value = error instanceof Error ? error.message : '无法读取任务，请重试'
    }).finally(() => {
      if (version === sessionVersion) pending = undefined
    })
    return pending
  }

  watch(() => auth.sessionId, () => {
    sessionVersion += 1
    pending = undefined
    writes.reset()
    tasks.value = []
    ready.value = false
    loadError.value = undefined
    void fetchTasks(false)
  }, { immediate: true, flush: 'sync' })

  /** 获取某天到期的任务（无截止日期的任务不计入） */
  function getTasksByDate(date: DateString): Task[] {
    return tasks.value.filter((task) => task.due === date)
  }

  /** 某天任务完成情况 */
  function getDailySummary(date: DateString): CompletionSummary {
    const items = getTasksByDate(date).map((task) => ({ done: task.status === 'done' }))
    return summarizeCompletion(items)
  }

  /** 根据当前已确认状态计算目标状态，再发送 PATCH。 */
  function toggleTask(id: string): Promise<boolean> {
    const task = tasks.value.find((item) => item.id === id)
    if (!task) return Promise.resolve(false)
    return updateTask(id, { status: task.status === 'done' ? 'todo' : 'done' })
  }

  async function addTask(input: TaskInput): Promise<boolean> {
    if (!ready.value) return false
    return writes.run(() => tasksApi.create({
      ...input, title: input.title.trim(), due: input.due?.trim() || null, note: input.note?.trim() || null,
    }), (saved) => { tasks.value.push(saved) })
  }

  async function updateTask(id: string, input: TaskPatch): Promise<boolean> {
    if (!ready.value || !tasks.value.some((task) => task.id === id)) return false
    const changes = { ...input }
    if (input.title !== undefined) changes.title = input.title.trim()
    if (input.due !== undefined) changes.due = input.due?.trim() || null
    if (input.note !== undefined) changes.note = input.note?.trim() || null
    return writes.run(() => tasksApi.update(id, changes), (saved) => {
      tasks.value = tasks.value.map((task) => task.id === id ? saved : task)
    })
  }

  async function removeTask(id: string): Promise<boolean> {
    if (!ready.value || !tasks.value.some((task) => task.id === id)) return false
    return writes.run(() => tasksApi.remove(id), () => {
      tasks.value = tasks.value.filter((task) => task.id !== id)
    })
  }

  return {
    tasks,
    ready,
    loadError,
    writing: writes.writing,
    fetchTasks,
    getTasksByDate,
    getDailySummary,
    toggleTask,
    addTask,
    updateTask,
    removeTask,
  }
})
