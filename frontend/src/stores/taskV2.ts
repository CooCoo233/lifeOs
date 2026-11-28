import { defineStore } from 'pinia'
import type { TaskAction, TaskCreateV2, TaskEditV2, TaskResourceV2 } from '@/types/taskV2'
import { taskV2Api } from '@/utils/taskV2Api'
import { planningApi } from '@/utils/planningApi'
import { assertF3Write, useVersionedWorkspace } from './versionedWorkspace'
import { ObsoleteReadError, useVersionedCache } from './versionedCache'
import { useAuthStore } from './auth'
import { createKeyedSubmitter } from './keyedCreate'
import { businessDate } from '@/utils/date'

export const taskStatusLabels = {
  not_started: '未开始', in_progress: '进行中', completed: '已完成',
  skipped: '已跳过', on_hold: '已暂停', archived: '已归档',
} as const

export const useTaskV2Store = defineStore('taskV2', () => {
  const workspace = useVersionedWorkspace()
  const cache = useVersionedCache()
  const auth = useAuthStore()
  const creates = createKeyedSubmitter()
  const list = (filters: Parameters<typeof taskV2Api.list>[0] = {}) =>
    cache.read(['task', 'list', JSON.stringify(filters)], () => taskV2Api.list(filters))
  const habits = (id: string) =>
    cache.read(['edges', 'task-habits', id], () => planningApi.edges('task-habits', id))

  function creationScope() {
    assertF3Write()
    const owner = auth.sessionId
    const account = auth.user?.id
    if (!owner || account === undefined) throw new ObsoleteReadError()
    return { account, route: 'tasks', receipt: taskV2Api.creationReceipt, guard: () => {
      if (auth.sessionId !== owner || auth.user?.id !== account) throw new ObsoleteReadError()
    } }
  }
  function refreshCreated(task?: TaskResourceV2, pendingDay?: string) {
    const actualDay = task?.completed_at ? businessDate(new Date(task.completed_at)) : pendingDay
    cache.invalidate({ kind: 'task', habitDays: actualDay ? [actualDay] : undefined })
  }
  async function create(body: TaskCreateV2) {
    const scope = creationScope()
    const date = body.completion?.business_date
    const result = await creates.submit({ ...scope, body, date, send: taskV2Api.create })
    scope.guard()
    if (result.kind !== 'rejected') refreshCreated(result.kind === 'confirmed' ? result.value : undefined, date)
    return result
  }
  async function checkCreate() {
    const scope = creationScope()
    const date = creates.pending(scope)?.date
    const result = await creates.check(scope)
    scope.guard()
    if (result.kind !== 'rejected') refreshCreated(result.kind === 'confirmed' ? result.value : undefined, date)
    return result
  }
  const pendingCreate = () => creates.pending(creationScope())
  const acknowledgeCreateExpiry = () => creates.acknowledgeExpiry(creationScope(), () => {
    refreshCreated()
    return list()
  })

  function edit(id: string, body: TaskEditV2) {
    assertF3Write()
    return workspace.observeWrite(() => taskV2Api.edit(id, body), () => workspace.task(id), { kind: 'task' })
  }
  function action(id: string, body: TaskAction) {
    assertF3Write()
    return workspace.taskAction(id, body)
  }
  function relation(id: string, habitId: string, linked: boolean) {
    assertF3Write()
    return workspace.observeWrite(
      () => linked ? planningApi.link('task-habits', id, habitId) : planningApi.unlink('task-habits', id, habitId),
      () => habits(id), { kind: 'relation' },
    )
  }
  return { list, detail: workspace.task, options: taskV2Api.options, edit, action, habits, relation,
    creationOptions: taskV2Api.creationOptions, create, checkCreate, pendingCreate, acknowledgeCreateExpiry }
})
