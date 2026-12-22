import { defineStore } from 'pinia'
import { shallowRef, watch } from 'vue'
import { useAuthStore } from './auth'
import { ApiError, requestJson } from '@/utils/apiClient'
import { classifyWriteFailure } from '@/utils/writeFailure'
import { apiV2, canWriteF3 } from '@/config/api'
import { decodeWire, invalidWire, ref, resourcePath } from '@/utils/wire'
import { manualCheckinReceiptSchema } from '@/utils/taskV2Api'
import { decodeRestoreReceipt, entityKinds, purgeReceiptSchema, recycleBinApi } from '@/utils/recycleBinApi'
import type { TaskActionReceipt, ManualCheckinReceipt } from '@/types/taskV2'
import type { CoreReceipt } from '@/types/planning'
import type { EntityKind, PurgeReceipt, RestoreRequest } from '@/types/recycleBin'
import { useVersionedCache, type Mutation } from './versionedCache'

type Receipt = { event_id: string } | { operation_id: string }
const targets = ['tasks', 'habits', 'goals', 'milestones', 'plans', 'phases', 'purge', 'restore'] as const
type Target = typeof targets[number]
type Operation = {
  operationId: string
  target: Target
  entityId: string
  action: string
  expectedRevision?: number
  newName?: string
}
type Command<T extends Receipt> = Operation & {
  send: () => Promise<T>
  decodeReceipt: (value: unknown) => T
  changes: (receipt: T) => Mutation
}
type Pending = Operation & { command?: Command<Receipt> }
type Recovery = { kind: 'idle' | 'sending' | 'checking' }
  | { kind: 'unknown' | 'replayable' | 'rejected'; error: unknown }
  | { kind: 'confirmed'; receipt: Receipt }

export const useOperationRecovery = defineStore('operationRecovery', () => {
  const auth = useAuthStore()
  const cache = useVersionedCache()
  const state = shallowRef<Recovery>({ kind: 'idle' })
  const operation = shallowRef<Operation>()
  let pending: Pending | undefined
  const storageKey = (account: number) => 'lifeos:operation-recovery:v1:' + account
  function save(account: number, value?: Operation) {
    try {
      if (value) sessionStorage.setItem(storageKey(account), JSON.stringify({
        operationId: value.operationId, target: value.target, entityId: value.entityId, action: value.action, expectedRevision: value.expectedRevision, newName: value.newName,
      }))
      else sessionStorage.removeItem(storageKey(account))
      return true
    } catch { return false }
  }
  function load(account: number): Operation | undefined {
    try {
      const raw = sessionStorage.getItem(storageKey(account))
      const value = raw ? JSON.parse(raw) as Partial<Operation> | null : null
      if (value && typeof value.operationId === 'string'
        && /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/iu.test(value.operationId)
        && value.target && targets.includes(value.target)
        && typeof value.action === 'string' && /^[a-z-]{1,32}$/u.test(value.action)
        && typeof value.entityId === 'string' && /^[\w:-]{1,260}$/u.test(value.entityId)) {
        if (value.target === 'restore' && (value.action !== 'restore'
          || !Number.isSafeInteger(value.expectedRevision) || value.expectedRevision! < 1
          || !entityKinds.some(kind => value.entityId!.startsWith(kind + ':')))) return
        return { operationId: value.operationId, target: value.target, entityId: value.entityId,
          action: value.action, expectedRevision: value.expectedRevision,
          newName: typeof value.newName === 'string' ? value.newName.slice(0, 40) : undefined }
      }
    } catch { /* Storage is optional. */ }
  }
  watch(() => auth.sessionId, (owner) => {
    pending = undefined
    operation.value = undefined
    state.value = { kind: 'idle' }
    if (owner === null || !auth.user) return
    const saved = load(auth.user.id)
    if (!saved) return
    let entry: Pending = saved
    if (saved.target === 'restore') {
      if (!canWriteF3) return
      const kind = entityKinds.find(value => saved.entityId.startsWith(value + ':'))!
      entry = { ...saved, command: restoreCommand(kind, saved.entityId.slice(kind.length + 1), {
        operation_id: saved.operationId, expected_revision: saved.expectedRevision!, new_name: saved.newName,
      }) }
    }
    pending = entry
    operation.value = saved
    void check(entry, owner)
  }, { immediate: true, flush: 'sync' })

  function decodeRestored(value: unknown, entry: Operation): { receipt: Receipt; changes: Mutation } {
    if (entry.target === 'tasks') {
      const receipt = decodeWire<TaskActionReceipt>(value, ref('TaskActionReceipt'))
      return { receipt, changes: { kind: 'task', habitDays: receipt.habit_results?.map(item => item.business_date) } }
    }
    if (entry.target === 'habits') {
      const receipt = decodeWire<ManualCheckinReceipt>(value, manualCheckinReceiptSchema)
      if (receipt.checkin.habitId !== entry.entityId) invalidWire()
      return { receipt, changes: { kind: 'habit' } }
    }
    if (entry.target === 'purge') {
      const receipt = decodeWire<PurgeReceipt>(value, purgeReceiptSchema)
      if (receipt.kind + ':' + receipt.id !== entry.entityId) invalidWire()
      return { receipt, changes: { kind: 'recycle' } }
    }
    const receipt = decodeWire<CoreReceipt>(value, ref('CoreReceipt'))
    if (receipt.id !== entry.entityId || receipt.action !== entry.action) invalidWire()
    return { receipt, changes: { kind: entry.target === 'goals' || entry.target === 'milestones' ? 'goal' : 'plan' } }
  }

  function finish() {
    if (auth.user) save(auth.user.id)
    pending = undefined
  }

  function confirm(entry: Pending, receipt: Receipt, changes: Mutation) {
    if (('event_id' in receipt ? receipt.event_id : receipt.operation_id) !== entry.operationId) invalidWire()
    cache.invalidate(changes)
    finish()
    state.value = { kind: 'confirmed', receipt }
  }

  async function check(entry: Pending, owner: number) {
    state.value = { kind: 'checking' }
    try {
      const value = await requestJson<unknown>(resourcePath(`${apiV2}/operations`, entry.operationId), { expectedStatus: 200 })
      if (pending !== entry || auth.sessionId !== owner) return
      if (entry.command) {
        const receipt = entry.command.decodeReceipt(value)
        confirm(entry, receipt, entry.command.changes(receipt))
      } else {
        const { receipt, changes } = decodeRestored(value, entry)
        confirm(entry, receipt, changes)
      }
    } catch (error) {
      if (pending !== entry || auth.sessionId !== owner) return
      const missing = error instanceof ApiError && error.status === 404 && error.detail === '操作不存在'
      state.value = { kind: missing && entry.command ? 'replayable' : 'unknown', error }
    }
  }

  async function send(entry: Pending, command: Command<Receipt>, owner: number, priorUncertainty: boolean) {
    state.value = { kind: 'sending' }
    try {
      const result = await command.send()
      if (pending === entry && auth.sessionId === owner) confirm(entry, result, command.changes(result))
    } catch (error) {
      if (pending !== entry || auth.sessionId !== owner) return
      const rejected = classifyWriteFailure(error) !== 'unknown'
      const restoreConflict = entry.target === 'restore' && error instanceof ApiError && [404, 409].includes(error.status)
      if (rejected && (!priorUncertainty || restoreConflict)) {
        if (restoreConflict) cache.invalidate({ kind: 'recycle' })
        finish()
        state.value = { kind: 'rejected', error }
      } else await check(entry, owner)
    }
  }

  async function submit<T extends Receipt>(command: Command<T>) {
    const owner = auth.sessionId
    if (pending || !owner || !auth.user) return
    // Capture all payload values in send() before calling submit; retries use this same closure.
    const captured: Command<Receipt> = { ...command, changes: (receipt) => command.changes(receipt as T) }
    const { operationId, target, entityId, action, expectedRevision, newName } = captured
    const entry = { operationId, target, entityId, action, expectedRevision, newName }
    if (!save(auth.user.id, entry) && target === 'restore') throw new Error('无法保存恢复操作，请允许当前页面使用会话存储。')
    pending = { ...entry, command: captured }
    operation.value = entry
    await send(pending, captured, owner, false)
  }

  function restoreCommand(kind: EntityKind, id: string, body: RestoreRequest): Command<Receipt> {
    return {
      operationId: body.operation_id, target: 'restore', entityId: kind + ':' + id, action: 'restore',
      expectedRevision: body.expected_revision, newName: body.new_name,
      async send() {
        await recycleBinApi.restore(kind, id, body)
        return { operation_id: body.operation_id }
      },
      decodeReceipt: (value) => decodeRestoreReceipt(value, kind, id, body),
      changes: () => ({ kind: 'recycle' }),
    }
  }

  const restore = (kind: EntityKind, id: string, intent: RestoreRequest) =>
    submit(restoreCommand(kind, id, { ...intent }))

  async function recheck() {
    const owner = auth.sessionId
    if (owner && pending && ['unknown', 'replayable'].includes(state.value.kind)) await check(pending, owner)
  }

  async function replay() {
    const owner = auth.sessionId
    const entry = pending
    if (!owner || !entry?.command || state.value.kind !== 'replayable') return
    await check(entry, owner)
    if (pending === entry && auth.sessionId === owner && state.value.kind === 'replayable') {
      await send(entry, entry.command, owner, true)
    }
  }

  const matches = (target: Target, id: string) =>
    operation.value?.target === target && operation.value.entityId === id

  return { state, operation, matches, submit, restore, recheck, replay }
})
