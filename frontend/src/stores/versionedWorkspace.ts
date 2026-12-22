import { defineStore } from 'pinia'
import { ref as vueRef, shallowRef, watch } from 'vue'
import type { TaskAction, TaskActionReceipt, ManualCheckinReceipt } from '@/types/taskV2'
import type { ArrangementEdit } from '@/types/historyV14'
import type { CoreAction, CoreReceipt, MilestoneAction, PlanHabitUpdate } from '@/types/planning'
import type { EntityKind, PurgeReceipt, PurgeRequest, RestoreRequest } from '@/types/recycleBin'
import type { GenerateOccurrences, TemplateEdit } from '@/types/recurrence'
import { taskV2Api, manualCheckinReceiptSchema } from '@/utils/taskV2Api'
import { historyV14Api } from '@/utils/historyV14Api'
import { planningApi } from '@/utils/planningApi'
import { purgeReceiptSchema, recycleBinApi } from '@/utils/recycleBinApi'
import { recurrenceApi } from '@/utils/recurrenceApi'
import { decodeWire, invalidWire, ref } from '@/utils/wire'
import { useAuthStore } from './auth'
import { useOperationRecovery } from './operationRecovery'
import { createKeyedSubmitter } from './keyedCreate'
import { useVersionedCache, ObsoleteReadError, type Mutation } from './versionedCache'
import { classifyWriteFailure } from '@/utils/writeFailure'
import { canWriteF3 } from '@/config/api'
import { ApiError, type CreateReceipt } from '@/utils/apiClient'

export function assertF3Write() {
  if (!canWriteF3) throw new Error('当前模式只读')
}

export function workspaceError(error: unknown) {
  return error instanceof Error ? error.message : '读取或保存失败，请重试'
}

/** Subscribes a page to the existing session-scoped query cache. */
export function useWorkspaceQuery<T>(key: () => string, read: () => Promise<T>, retainDraft = () => false) {
  const cache = useVersionedCache()
  const auth = useAuthStore()
  const data = shallowRef<T>()
  const error = vueRef('')
  const failure = shallowRef<unknown>()
  const attempt = vueRef(0)
  watch([key, () => auth.sessionId, () => cache.version, attempt], async (_, previous, onCleanup) => {
    let active = true
    onCleanup(() => { active = false })
    if (!previous || key() !== previous[0] || auth.sessionId !== previous[1]) data.value = undefined
    error.value = ''
    failure.value = undefined
    if (!auth.sessionId || !key()) return
    try {
      const result = await read()
      if (active) data.value = result
    } catch (cause) {
      if (active && !(cause instanceof ObsoleteReadError)) {
        if (!retainDraft()) data.value = undefined
        error.value = workspaceError(cause)
        failure.value = cause
      }
    }
  }, { immediate: true })
  return { data, error, failure, retry: () => { attempt.value += 1 } }
}

export const useVersionedWorkspace = defineStore('versionedWorkspace', () => {
  const auth = useAuthStore()
  const cache = useVersionedCache()
  const recovery = useOperationRecovery()
  const keyedCreate = createKeyedSubmitter()

  const task = (id: string) => cache.read(['task', 'detail', id], () => taskV2Api.get(id))
  const dayPlan = (day: string, view: 'pending' | 'all' = 'pending') =>
    cache.read(['daily-plan', day, view], () => taskV2Api.dayPlan(day, view))
  const dailySummary = (day: string) => cache.read(['daily-summary', day], () => historyV14Api.dailySummary(day))
  const arrangements = (day: string) => cache.read(['arrangement', day], () => historyV14Api.arrangements(day))
  const arrangement = (id: string) => cache.read(['arrangement', 'detail', id], () => historyV14Api.arrangement(id))
  const templates = () => cache.read(['template', 'list'], recurrenceApi.list)
  const template = (id: string) => cache.read(['template', 'detail', id], () => recurrenceApi.get(id))
  const occurrences = (id: string) => cache.read(['template', 'occurrences', id], () => recurrenceApi.occurrences(id))
  const recycled = () => cache.read(['recycle', 'list'], recycleBinApi.list)
  const deleteImpact = (kind: EntityKind, id: string) =>
    cache.read(['recycle', kind, id], () => recycleBinApi.impact(kind, id))
  const plan = (id: string) => cache.read(['plan', 'detail', id], () => planningApi.plan(id))
  const goal = (id: string) => cache.read(['goal', 'detail', id], () => planningApi.goal(id))
  const planTasks = (id: string) => cache.read(['edges', 'plan-tasks', id], () => planningApi.edges('plan-tasks', id))

  function planningCreation<B extends { name: string; start_date?: string | null }, T>(
    endpoint: { route: string; send: (body: B, key: string) => Promise<CreateReceipt<T>>; receipt: (key: string) => Promise<T> },
    kind: 'goal' | 'plan', readCurrent: () => Promise<unknown>,
  ) {
    function scope() {
      assertF3Write()
      const owner = auth.sessionId
      const account = auth.user?.id
      if (!owner || account === undefined) throw new ObsoleteReadError()
      return { account, route: endpoint.route, receipt: endpoint.receipt, guard: () => {
        if (auth.sessionId !== owner || auth.user?.id !== account) throw new ObsoleteReadError()
      } }
    }
    function refresh() { cache.invalidate({ kind }) }
    return {
      pending: () => keyedCreate.pending(scope()),
      async submit(body: B) {
        const current = scope()
        const result = await keyedCreate.submit({ ...current, body, date: body.start_date ?? undefined, send: endpoint.send })
        current.guard()
        if (result.kind !== 'rejected' || (result.error instanceof ApiError && result.error.status === 409)) refresh()
        return result
      },
      async check() {
        const current = scope()
        const result = await keyedCreate.check(current)
        current.guard()
        if (result.kind === 'confirmed') refresh()
        return result
      },
      acknowledgeExpiry: () => keyedCreate.acknowledgeExpiry(scope(), () => { refresh(); return readCurrent() }),
    }
  }

  async function taskAction(id: string, intent: TaskAction) {
    const body = JSON.parse(JSON.stringify(intent)) as TaskAction
    await recovery.submit({
      operationId: body.operation_id,
      target: 'tasks',
      entityId: id,
      action: body.action,
      send: () => taskV2Api.action(id, body),
      decodeReceipt: (value) => decodeWire<TaskActionReceipt>(value, ref('TaskActionReceipt')),
      changes: (receipt) => ({
        kind: 'task', days: [receipt.business_date], habitDays: receipt.habit_results?.map((item) => item.business_date),
      }),
    })
  }

  async function checkin(id: string, day: string, completed: boolean, operationId: string, expectedRevision: number) {
    await recovery.submit({
      operationId,
      target: 'habits',
      entityId: id,
      action: completed ? 'checkin' : 'cancel',
      send: () => taskV2Api.checkin(id, day, { completed, operation_id: operationId, expected_revision: expectedRevision }),
      decodeReceipt: (value) => decodeWire<ManualCheckinReceipt>(value, manualCheckinReceiptSchema),
      changes: () => ({ kind: 'habit', days: [day] }),
    })
  }

  type WriteResult<T, R> =
    | { kind: 'confirmed'; value: T }
    | { kind: 'rejected'; error: unknown }
    | { kind: 'unconfirmed'; reason: 'conflict' | 'unknown'; observed?: R; error: unknown; verificationError?: unknown }

  // Read-back tells the caller the current state. It does not assign that state to this request.
  async function observeWrite<T, R>(write: () => Promise<T>, read: () => Promise<R>, mutation: Mutation):
    Promise<WriteResult<T, R>> {
    const owner = auth.sessionId
    if (!owner) throw new ObsoleteReadError()
    const guard = () => { if (auth.sessionId !== owner) throw new ObsoleteReadError() }
    try {
      const value = await write()
      guard()
      cache.invalidate(mutation)
      return { kind: 'confirmed', value }
    } catch (error) {
      guard()
      const reason = classifyWriteFailure(error)
      if (reason === 'rejected') return { kind: 'rejected', error }
      cache.invalidate(mutation)
      try {
        const observed = await read()
        guard()
        return { kind: 'unconfirmed', reason, observed, error }
      } catch (verificationError) {
        guard()
        return { kind: 'unconfirmed', reason, error, verificationError }
      }
    }
  }

  function editArrangement(id: string, previousDay: string, body: ArrangementEdit) {
    return observeWrite(() => historyV14Api.editArrangement(id, body), () => arrangement(id), {
      kind: 'arrangement', days: body.arrangement_date ? [previousDay, body.arrangement_date] : [previousDay],
      datesComplete: true,
    })
  }
  function editTemplate(id: string, body: TemplateEdit) {
    assertF3Write()
    return observeWrite(() => recurrenceApi.edit(id, body), () => template(id), { kind: 'template' })
  }
  function occurrenceScope(id: string) {
    assertF3Write()
    const owner = auth.sessionId
    const account = auth.user?.id
    if (!owner || account === undefined) throw new ObsoleteReadError()
    return { account, route: `task-templates/${encodeURIComponent(id)}/occurrences`, guard: () => {
      if (auth.sessionId !== owner || auth.user?.id !== account) throw new ObsoleteReadError()
    } }
  }
  async function generateOccurrences(id: string, body: GenerateOccurrences) {
    const scope = occurrenceScope(id)
    const result = await keyedCreate.submit({ ...scope, body,
      send: (input, key) => recurrenceApi.generate(id, input, key), receipt: key => recurrenceApi.generatedReceipt(id, key),
    })
    scope.guard()
    if (result.kind !== 'rejected') cache.invalidate({ kind: 'template' })
    return result
  }
  function acknowledgeOccurrenceExpiry(id: string) {
    const scope = occurrenceScope(id)
    return keyedCreate.acknowledgeExpiry(scope, () => {
      cache.invalidate({ kind: 'template' })
      return occurrences(id)
    })
  }
  const setPlanTask = (planId: string, taskId: string, body: PlanHabitUpdate) => observeWrite(
    () => planningApi.setPhaseEdge('plan-tasks', planId, taskId, body),
    () => planningApi.edges('plan-tasks', planId), { kind: 'relation' },
  )
  async function coreAction(
    kind: 'goals' | 'plans' | 'phases' | 'milestones', id: string, intent: CoreAction | MilestoneAction,
  ) {
    assertF3Write()
    const body = { ...intent }
    await recovery.submit({
      operationId: body.operation_id,
      target: kind,
      entityId: id,
      action: body.action,
      send: () => kind === 'milestones'
        ? planningApi.action(kind, id, body as MilestoneAction)
        : planningApi.action(kind, id, body as CoreAction),
      decodeReceipt: (value) => {
        const receipt = decodeWire<CoreReceipt>(value, ref('CoreReceipt'))
        return receipt.id === id && receipt.action === body.action ? receipt : invalidWire()
      },
      changes: () => ({ kind: kind === 'goals' || kind === 'milestones' ? 'goal' : 'plan' }),
    })
  }
  const remove = (kind: EntityKind, id: string) => observeWrite(
    () => recycleBinApi.remove(kind, id), () => recycleBinApi.impact(kind, id), { kind: 'recycle' },
  )
  function restore(kind: EntityKind, id: string, intent: RestoreRequest) {
    assertF3Write()
    return recovery.restore(kind, id, intent)
  }
  async function purge(kind: EntityKind, id: string, intent: PurgeRequest) {
    assertF3Write()
    const body = { ...intent }
    const owner = auth.sessionId
    await recovery.submit({
      operationId: body.operation_id,
      target: 'purge',
      entityId: kind + ':' + id,
      action: 'purge',
      send: () => recycleBinApi.purge(kind, id, body),
      decodeReceipt: (value) => {
        const receipt = decodeWire<PurgeReceipt>(value, purgeReceiptSchema)
        return receipt.kind === kind && receipt.id === id ? receipt : invalidWire()
      },
      changes: () => ({ kind: 'recycle' }),
    })
    if (owner === auth.sessionId && recovery.state.kind === 'rejected') cache.invalidate({ kind: 'recycle' })
  }

  return { task, dayPlan, dailySummary, arrangements, arrangement, plan, goal, planTasks, taskAction, coreAction,
    planningCreation, observeWrite, checkin, editArrangement, templates, template, occurrences, editTemplate, generateOccurrences, acknowledgeOccurrenceExpiry,
    setPlanTask, recycled, deleteImpact, remove, restore, purge }
})
