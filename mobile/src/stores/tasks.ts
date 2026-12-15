import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import type { CompletionSummary, DateString, Task, TaskInput, TaskPatch } from '@/types'
import { summarizeCompletion } from '@/utils/stats'
import { useAuthStore } from '@/stores/auth'
import { createSessionWriteLock } from '@/stores/sessionWriteLock'
import { createBusinessCacheSync } from '@/stores/businessCacheSync'
import { ApiError, matchesTaskPatch, tasksApi } from '@/utils/apiClient'

/** 任务：按截止日期归属到对应工作日 */
export const useTasksStore = defineStore('tasks', () => {
  const auth = useAuthStore()
  const tasks = ref<Task[]>([])
  const loaded = ref(false)
  const readError = ref<string>()
  const upgradeRequired = ref(false)
  let pending: Promise<void> | undefined
  let sessionVersion = 0
  let cacheVersion = 0
  const writes = createSessionWriteLock(() => sessionVersion, () => sync.notify(), {
    operation: 'tasks', owner: () => auth.user?.id, reconcile: () => reconcileTasks(() => true),
  })
  const sync = createBusinessCacheSync('tasks', () => auth.sessionId,
    () => writes.writing.value || !writes.isDataCurrent(), async () => {
      cacheVersion += 1
      pending = undefined
      loaded.value = false
      await fetchTasks(false)
    })
  const ready = computed(() => loaded.value && !upgradeRequired.value && writes.isDataCurrent())
  const recordsReady = computed(() => loaded.value && !upgradeRequired.value && writes.isRecordDataCurrent())
  const loadError = computed(() => writes.getRecoveryLoadError() ?? readError.value)

  async function fetchTasks(activity = true): Promise<void> {
    const version = sessionVersion
    if (writes.getRecoveryLoadError()) await writes.retryFailedRecovery()
    if (version !== sessionVersion) return
    if (!auth.accessToken || loaded.value) return
    if (pending) return pending
    const cache = cacheVersion
    const isCurrent = () => version === sessionVersion && cache === cacheVersion
    readError.value = undefined
    pending = tasksApi.list(activity).then((items) => {
      if (!isCurrent()) return
      tasks.value = items
      loaded.value = true
      upgradeRequired.value = false
    }).catch((error: unknown) => {
      if (!isCurrent()) return
      upgradeRequired.value = error instanceof ApiError && error.kind === 'upgrade'
      readError.value = error instanceof Error ? error.message : '无法读取任务，请重试'
    }).finally(() => {
      if (isCurrent()) pending = undefined
    })
    return pending
  }

  watch(() => auth.sessionId, () => {
    sessionVersion += 1
    pending = undefined
    writes.reset()
    tasks.value = []
    loaded.value = false
    upgradeRequired.value = false
    readError.value = undefined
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

  function reconcileTasks(matches: (items: Task[]) => boolean) {
    return async (isCurrent: () => boolean) => {
      const items = await tasksApi.list()
      if (!isCurrent()) return false
      tasks.value = items
      return matches(items)
    }
  }

  async function addTask(input: TaskInput): Promise<boolean> {
    if (!ready.value) return false
    return writes.runCreate(undefined, () => ({
      title: input.title.trim(), priority: input.priority, status: input.status,
      due: input.due?.trim() || null, note: input.note?.trim() || null,
    }), tasksApi.createOnce, (saved) => {
      if (!tasks.value.some((task) => task.id === saved.id)) tasks.value.push(saved)
    })
  }

  async function updateTask(id: string, input: TaskPatch): Promise<boolean> {
    if (!recordsReady.value || !tasks.value.some((task) => task.id === id)) return false
    const changes = { ...input }
    if (input.title !== undefined) changes.title = input.title.trim()
    if (input.due !== undefined) changes.due = input.due?.trim() || null
    if (input.note !== undefined) changes.note = input.note?.trim() || null
    return writes.run(() => tasksApi.update(id, changes), (saved) => {
      tasks.value = tasks.value.map((task) => task.id === id ? saved : task)
    }, reconcileTasks((items) => items.some((task) => task.id === id && matchesTaskPatch(task, changes))))
  }

  async function removeTask(id: string): Promise<boolean> {
    if (!recordsReady.value || !tasks.value.some((task) => task.id === id)) return false
    return writes.run(() => tasksApi.remove(id), () => {
      tasks.value = tasks.value.filter((task) => task.id !== id)
    }, reconcileTasks((items) => !items.some((task) => task.id === id)))
  }

  return {
    tasks,
    ready,
    recordsReady,
    loadError,
    upgradeRequired,
    writing: writes.writing,
    writeRecovery: writes.recovery,
    createRecovery: writes.createRecovery,
    canRetryCreate: writes.canRetryCreate,
    creationBlocked: writes.creationBlocked,
    retryCreateRecovery: writes.retryCreateRecovery,
    acknowledgeExpiredCreate: writes.acknowledgeExpiredCreate,
    retryWriteRecovery: writes.retryRecovery,
    acknowledgeWriteRecovery: writes.acknowledgeRecovery,
    fetchTasks,
    getTasksByDate,
    getDailySummary,
    toggleTask,
    addTask,
    updateTask,
    removeTask,
  }
})
