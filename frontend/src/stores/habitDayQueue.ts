import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import { useAuthStore } from './auth'
import { useVersionedCache } from './versionedCache'
import { itemSettings, persistItemSettings } from './itemSettings'
import { canWriteF3, apiV2 } from '@/config/api'
import { ApiError, habitHistoryApi, requestJson } from '@/utils/apiClient'
import { taskV2Api } from '@/utils/taskV2Api'
import { classifyWriteFailure } from '@/utils/writeFailure'
import { confirmedManualCheckin, confirmedLegacyCheckin } from '@/utils/checkinConfirmation'
import type { HabitAudit } from '@/types'
import type { ManualCheckinReceipt } from '@/types/taskV2'

/**
 * PC 端 Dashboard / Habits 共用的打卡操作队列（B1–B5）。
 *
 * 规则：
 * - 队列键 `${userId}|${habitId}|${day}`；同键严格 FIFO，一次只发送一条；不同键并行。
 * - 每次用户操作生成独立 operationId；禁止合并、覆盖、折叠或丢弃任何操作。
 * - 新操作先成功写入 localStorage，才进入内存队列并允许发送；写盘失败则拒绝入队并提示。
 *   设计 §12 的「防抖写盘」不适用于新操作。
 * - 发送前先把 sending 状态和冻结的请求快照写盘，再发请求；刷新后 sending/checking
 *   一律进入核对，不会直接重发。
 *
 * Core / Legacy 兼容边界（B2/B3）：
 * - Core（V2）与 Legacy（V1）交互式写入都必须带 expected_revision（发送时绑定）和
 *   operation_id。中间进度（每日多次未达目标、持续量未达目标）也写入服务器。
 * - V1 现接受可选 operation_id；若请求带了 operation_id，服务端会按该 id 记审计，
 *   超时后可经 GET /api/v2/operations/{id} 核对。未带 operation_id 的旧快照仍不能
 *   按操作查询，只能读当前状态并保留 unknown——不把 Legacy 包装成已有同等幂等。
 * - 409 revision_conflict / operation_id_conflict 不落幂等记录；冲突后的 operation_id
 *   可在修正 expected_revision 后复用，但不能把冲突当成已执行。
 * - 迟到回执只证明原操作被记录；Confirmed 以 current / 重新读取的服务器状态为准，
 *   旧回执不覆盖当前 Confirmed。
 */

export type HabitDayIntent =
  | { kind: 'relative'; delta: number }
  | { kind: 'relative_set_completed'; completed: boolean }
  | { kind: 'absolute'; value: number }

export type HabitDayOpStatus =
  | 'queued' | 'sending' | 'checking' | 'unknown' | 'confirmed' | 'failed' | 'conflict' | 'paused'
  | 'local_pending'

export type HabitKind = 'once' | 'multi' | 'amount'
export type QueueMode = 'core' | 'legacy'

export interface CheckinWriteBody {
  completed: boolean
  operation_id: string
  expected_revision: number
  state?: 'actual' | 'expected' | 'missed' | 'skipped'
  value?: number
}

export interface SendSnapshot {
  mode: QueueMode
  targetCompleted: boolean
  /** 相对意图发送时算出的目标进度；绝对意图为用户输入值。 */
  targetValue: number | null
  /** B2 起中间进度也发服务器；保留字段仅兼容旧快照。 */
  localOnly: boolean
  body: CheckinWriteBody
  /** 发送瞬间绑定的服务器 revision；入队时不绑定。 */
  expectedRevision: number
}

export interface HabitDayOp {
  operationId: string
  userId: number
  habitId: string
  day: string
  seq: number
  /** 原始用户意图，入队后不改写。 */
  intent: HabitDayIntent
  habitKind: HabitKind
  dailyN: number
  dailyTarget: number
  /** 点击时页面看到的服务器完成状态，仅在队列尚未读到该键的服务器状态时使用。 */
  observedCompleted: boolean
  recordedVal?: number
  sendSnapshot: SendSnapshot | null
  status: HabitDayOpStatus
  error?: string
  pauseReason?: 'relative_out_of_range' | 'absolute_out_of_range' | 'ambiguous_rebase' | 'baseline_unknown' | 'count_exceeds_target'
  createdAt: number
}

interface ConfirmedDay {
  completed: boolean
  revision: number
  value: number | null
  state: string | null
  exists: boolean
  /** 最近一次由队列自己读回或确认的写入序号；页面旧数据不能覆盖更新的读回。 */
  stamp: number
}

interface ServerCheckin {
  completed: boolean
  revision: number
  value: number | null
  state: string | null
  exists: boolean
}

export interface ConfirmedCheckinEvent {
  operationId: string
  userId: number
  habitId: string
  day: string
  occurredAt: number
  occurredAtSource: 'server' | 'client'
}

export interface EnqueueInput {
  habitId: string
  day: string
  intent: HabitDayIntent
  habitKind: HabitKind
  dailyN: number
  dailyTarget: number
  observedCompleted: boolean
  recordedVal?: number
}

export type EnqueueResult =
  | { ok: true; operationId: string; settled: Promise<OpOutcome> }
  | { ok: false; message: string }

export type OpOutcome = HabitDayOpStatus | 'missing'

const STORAGE_PREFIX = 'lifeos.web.habit-day-queue.v1.'
const STATUSES: HabitDayOpStatus[] = ['queued', 'sending', 'checking', 'unknown', 'confirmed', 'failed', 'conflict', 'paused', 'local_pending']
const UNRESOLVED: HabitDayOpStatus[] = ['queued', 'sending', 'checking', 'unknown', 'failed', 'conflict', 'paused']

const keyOf = (userId: number, habitId: string, day: string) => `${userId}|${habitId}|${day}`

function validIntent(value: unknown): value is HabitDayIntent {
  if (!value || typeof value !== 'object') return false
  const intent = value as Record<string, unknown>
  if (intent.kind === 'relative') return typeof intent.delta === 'number' && Number.isFinite(intent.delta)
  if (intent.kind === 'relative_set_completed') return typeof intent.completed === 'boolean'
  if (intent.kind === 'absolute') return typeof intent.value === 'number' && Number.isFinite(intent.value)
  return false
}

function validOp(value: unknown, userId: number): value is HabitDayOp {
  if (!value || typeof value !== 'object') return false
  const op = value as Record<string, unknown>
  return typeof op.operationId === 'string' && op.operationId.length > 0
    && op.userId === userId
    && typeof op.habitId === 'string' && typeof op.day === 'string'
    && Number.isSafeInteger(op.seq)
    && validIntent(op.intent)
    && ['once', 'multi', 'amount'].includes(String(op.habitKind))
    && STATUSES.includes(op.status as HabitDayOpStatus)
    && (op.sendSnapshot === null || (typeof op.sendSnapshot === 'object' && op.sendSnapshot !== null))
}

export const useHabitDayQueue = defineStore('habitDayQueue', () => {
  const auth = useAuthStore()
  const cache = useVersionedCache()
  const ops = ref<HabitDayOp[]>([])
  const confirmed = ref<Record<string, ConfirmedDay>>({})
  /** 队列存储损坏或无法解析时的说明；此时禁止入队，也不覆盖原始数据。 */
  const storageProblem = ref('')
  const notice = ref('')
  const revision = ref(0)
  let loadedUser: number | undefined
  let corruptRaw: string | null = null
  let stamp = 0
  const running = new Set<string>()
  const waiters = new Map<string, Array<(status: OpOutcome) => void>>()
  /** 持续量完成前的本地数值，随队列文档持久化，刷新后仍可用于撤销。键为 habitId|day。 */
  let amountPrev: Record<string, number> = {}
  /** Core 最近一次本操作回执，供习惯管理弹窗展示。Legacy 没有这种回执，不伪造。 */
  let receipts: Record<string, ManualCheckinReceipt> = {}
  const receiptTick = ref(0)
  const confirmedEvents = ref<ConfirmedCheckinEvent[]>([])
  /** 已确认并从队列移除的操作副本，供页面提示使用。 */
  const settledOps = new Map<string, HabitDayOp>()
  const SETTLED_OPS_LIMIT = 200
  function pruneSettledMemory() {
    while (settledOps.size > SETTLED_OPS_LIMIT) {
      const oldest = settledOps.keys().next().value
      if (oldest === undefined) break
      settledOps.delete(oldest)
    }
  }
  const held = new Set<string>()
  const heldTick = ref(0)
  const rerun = new Set<string>()
  const pumpDone = new Map<string, Promise<void>>()

  const currentUser = () => auth.user?.id
  const mode = (): QueueMode => (canWriteF3 ? 'core' : 'legacy')

  function touch() { revision.value += 1 }

  function settle(operationId: string, status: OpOutcome) {
    const list = waiters.get(operationId)
    if (!list) return
    waiters.delete(operationId)
    for (const resolve of list) resolve(status)
  }

  function serialize(): string {
    return JSON.stringify({ version: 1, ops: ops.value, amountPrev, receipts })
  }

  /** 同步写盘并读回核对。失败返回 false，调用方不得继续发送。 */
  function persist(): boolean {
    const userId = loadedUser
    if (userId === undefined) return false
    if (corruptRaw !== null) return false
    try {
      const text = serialize()
      localStorage.setItem(STORAGE_PREFIX + userId, text)
      return localStorage.getItem(STORAGE_PREFIX + userId) === text
    } catch {
      return false
    }
  }

  function load(userId: number | undefined) {
    loadedUser = userId
    ops.value = []
    confirmed.value = {}
    storageProblem.value = ''
    corruptRaw = null
    amountPrev = {}
    receipts = {}
    receiptTick.value += 1
    running.clear()
    held.clear()
    heldTick.value += 1
    if (userId === undefined) { touch(); return }
    let raw: string | null
    try {
      raw = localStorage.getItem(STORAGE_PREFIX + userId)
    } catch {
      storageProblem.value = '无法读取本机保存的打卡队列，暂不能记录新的打卡。原数据未被清除。'
      corruptRaw = ''
      touch()
      return
    }
    if (raw === null) { touch(); return }
    let parsed: unknown
    try {
      parsed = JSON.parse(raw)
    } catch {
      parsed = undefined
    }
    const doc = parsed as { version?: unknown; ops?: unknown } | undefined
    if (!doc || typeof doc !== 'object' || doc.version !== 1 || !Array.isArray(doc.ops)
      || !doc.ops.every((op) => validOp(op, userId))) {
      // 损坏、过期或无法解析的数据保留原文，不静默清空，也不覆盖。
      corruptRaw = raw
      storageProblem.value = '本机保存的打卡队列无法识别，已原样保留，没有清空。请先核对后再继续打卡。'
      touch()
      return
    }
    const extra = doc as { amountPrev?: unknown; receipts?: unknown }
    if (extra.amountPrev !== undefined) {
      if (!extra.amountPrev || typeof extra.amountPrev !== 'object' || Array.isArray(extra.amountPrev)
        || Object.values(extra.amountPrev as Record<string, unknown>).some((value) => typeof value !== 'number' || !Number.isFinite(value))) {
        corruptRaw = raw
        storageProblem.value = '本机保存的打卡队列无法识别，已原样保留，没有清空。请先核对后再继续打卡。'
        touch()
        return
      }
      amountPrev = { ...(extra.amountPrev as Record<string, number>) }
    }
    if (extra.receipts !== undefined) {
      if (!extra.receipts || typeof extra.receipts !== 'object' || Array.isArray(extra.receipts)) {
        corruptRaw = raw
        storageProblem.value = '本机保存的打卡队列无法识别，已原样保留，没有清空。请先核对后再继续打卡。'
        touch()
        return
      }
      receipts = { ...(extra.receipts as Record<string, ManualCheckinReceipt>) }
      receiptTick.value += 1
    }
    const restored = (doc.ops as HabitDayOp[]).map((op) => ({ ...op }))
    let changed = false
    for (const op of restored) {
      if (op.status === 'sending' || op.status === 'checking') {
        // 刷新时处于发送中的请求可能已经到达服务器：进入核对，不直接重发。
        op.status = 'checking'
        changed = true
      } else if (op.status === 'local_pending') {
        // B2：旧的仅本机中间进度改为重新排队发送到服务器，不冒充已确认。
        op.status = 'queued'
        op.sendSnapshot = null
        op.error = undefined
        changed = true
      }
    }
    ops.value = restored
    if (changed) persist()
    touch()
  }

  watch(() => auth.user?.id, (userId) => {
    if (userId === loadedUser && userId !== undefined) return
    load(userId)
    if (userId !== undefined) void resume()
  }, { immediate: true, flush: 'sync' })

  if (typeof window !== 'undefined') {
    // 卸载时补充写盘，只是补充，不是唯一保障：新操作在入队时已经写盘。
    window.addEventListener('pagehide', () => { if (loadedUser !== undefined && corruptRaw === null) persist() })
  }

  function keyOps(key: string): HabitDayOp[] {
    return ops.value
      .filter((op) => keyOf(op.userId, op.habitId, op.day) === key && UNRESOLVED.includes(op.status))
      .sort((a, b) => a.seq - b.seq)
  }

  function stillOwned(op: HabitDayOp): boolean {
    return loadedUser === op.userId && find(op.operationId) === op
  }

  function confirmedCompleted(key: string, fallback: boolean): boolean {
    return confirmed.value[key]?.completed ?? fallback
  }

  function setConfirmed(key: string, state: ServerCheckin) {
    stamp += 1
    confirmed.value = {
      ...confirmed.value,
      [key]: {
        completed: state.completed,
        revision: state.revision,
        value: state.value,
        state: state.state,
        exists: state.exists,
        stamp,
      },
    }
    touch()
  }

  function applyCurrentPayload(key: string, current: Record<string, unknown>) {
    const revision = typeof current.revision === 'number' && Number.isFinite(current.revision) ? current.revision : 0
    const completed = Boolean(current.completed)
    const value = typeof current.value === 'number' && Number.isFinite(current.value) ? current.value : null
    const state = typeof current.state === 'string' || current.state === null ? (current.state as string | null) : null
    const exists = current.exists === undefined ? revision > 0 || completed || value !== null : Boolean(current.exists)
    setConfirmed(key, { completed, revision, value, state, exists })
  }

  /** 页面读到服务器状态时登记。该键仍有未完成操作时不覆盖队列自己的读回。 */
  function noteServerState(habitId: string, day: string, completed: boolean, extras?: Partial<ServerCheckin>) {
    const userId = loadedUser
    if (userId === undefined) return
    const key = keyOf(userId, habitId, day)
    if (keyOps(key).length && confirmed.value[key]) return
    const next: ServerCheckin = {
      completed,
      revision: extras?.revision ?? confirmed.value[key]?.revision ?? 0,
      value: extras?.value ?? confirmed.value[key]?.value ?? null,
      state: extras?.state ?? confirmed.value[key]?.state ?? null,
      exists: extras?.exists ?? confirmed.value[key]?.exists ?? false,
    }
    const prev = confirmed.value[key]
    if (prev && prev.completed === next.completed && prev.revision === next.revision
      && prev.value === next.value && prev.state === next.state && prev.exists === next.exists) return
    setConfirmed(key, next)
  }

  function localCount(op: Pick<HabitDayOp, 'habitId' | 'day' | 'dailyN'>, completed: boolean): number {
    const stored = itemSettings('habit', op.habitId).progress[op.day]
    if (typeof stored === 'number') return Math.max(0, stored)
    return completed ? op.dailyN : 0
  }

  interface Projection { completed: boolean; count: number; amount: number }

  function project(key: string, habitId: string, day: string, habitKind: HabitKind, dailyN: number,
    dailyTarget: number, observedCompleted: boolean): Projection {
    const base = confirmedCompleted(key, observedCompleted)
    const stored = itemSettings('habit', habitId).progress[day]
    const projection: Projection = {
      completed: base,
      count: typeof stored === 'number' ? Math.max(0, stored) : base ? dailyN : 0,
      amount: typeof stored === 'number' ? stored : base ? dailyTarget : 0,
    }
    for (const op of keyOps(key)) {
      applyIntent(projection, op.intent, habitKind, dailyN)
    }
    return projection
  }

  function applyIntent(projection: Projection, intent: HabitDayIntent, habitKind: HabitKind, dailyN: number) {
    if (intent.kind === 'relative') {
      projection.count += intent.delta
      projection.completed = habitKind === 'multi' ? projection.count >= dailyN : projection.completed
    } else if (intent.kind === 'relative_set_completed') {
      projection.completed = intent.completed
      if (habitKind === 'multi') projection.count = intent.completed ? dailyN : 0
    } else {
      projection.amount = intent.value
    }
  }

  /**
   * 把一次点击翻译成意图。连续点击按「已确认状态 + 已排队意图」推算，
   * 所以上一条还在同步时，下一次点击仍然是独立且方向正确的操作。
   */
  function intentForClick(input: {
    habitId: string; day: string; habitKind: HabitKind; dailyN: number; dailyTarget: number; observedCompleted: boolean
  }): HabitDayIntent {
    const userId = loadedUser ?? -1
    const key = keyOf(userId, input.habitId, input.day)
    const projection = project(key, input.habitId, input.day, input.habitKind, input.dailyN,
      input.dailyTarget, input.observedCompleted)
    if (input.habitKind === 'multi') {
      return { kind: 'relative', delta: projection.count >= input.dailyN ? -1 : 1 }
    }
    return { kind: 'relative_set_completed', completed: !projection.completed }
  }

  function enqueue(input: EnqueueInput): EnqueueResult {
    const userId = currentUser()
    if (userId === undefined || loadedUser !== userId) {
      return { ok: false, message: '请先登录后再打卡' }
    }
    if (corruptRaw !== null) {
      return { ok: false, message: storageProblem.value || '本机打卡队列不可用，没有记录这次操作' }
    }
    const key = keyOf(userId, input.habitId, input.day)
    const seq = ops.value.filter((op) => keyOf(op.userId, op.habitId, op.day) === key)
      .reduce((max, op) => Math.max(max, op.seq), 0) + 1
    const op: HabitDayOp = {
      operationId: crypto.randomUUID(),
      userId,
      habitId: input.habitId,
      day: input.day,
      seq,
      intent: JSON.parse(JSON.stringify(input.intent)) as HabitDayIntent,
      habitKind: input.habitKind,
      dailyN: input.dailyN,
      dailyTarget: input.dailyTarget,
      observedCompleted: input.observedCompleted,
      ...(input.recordedVal !== undefined ? { recordedVal: input.recordedVal } : {}),
      sendSnapshot: null,
      status: 'queued',
      createdAt: Date.now(),
    }
    const previous = ops.value
    ops.value = [...previous, op]
    if (!persist()) {
      // 没有写盘成功就不算排队，界面也不能显示已排队。
      ops.value = previous
      touch()
      return { ok: false, message: '本机存储写入失败，这次打卡没有排队，也没有发送。请检查浏览器存储空间后重试。' }
    }
    touch()
    const settled = new Promise<OpOutcome>((resolve) => {
      const list = waiters.get(op.operationId) ?? []
      list.push(resolve)
      waiters.set(op.operationId, list)
    })
    void pump(key)
    return { ok: true, operationId: op.operationId, settled }
  }

  /** 持续量精确编辑：绝对数值意图，用户明确保存时提交服务器。 */
  function recordAbsoluteIntent(input: Omit<EnqueueInput, 'intent'> & { value: number }): EnqueueResult {
    return enqueue({ ...input, intent: { kind: 'absolute', value: input.value } })
  }

  function find(operationId: string) {
    return ops.value.find((op) => op.operationId === operationId)
  }

  async function readServerCheckin(habitId: string, day: string): Promise<ServerCheckin> {
    const rows = await habitHistoryApi.audit(day)
    const row = rows.find((item: HabitAudit) => item.habitId === habitId)
    if (!row) {
      return { completed: false, revision: 0, value: null, state: null, exists: false }
    }
    const revision = typeof row.revision === 'number' && Number.isFinite(row.revision) ? row.revision : 1
    const value = typeof row.value === 'number' && Number.isFinite(row.value) ? row.value : null
    const state = typeof row.state === 'string' || row.state === null || row.state === undefined
      ? (row.state ?? null) : null
    return { completed: Boolean(row.completed), revision, value, state, exists: true }
  }

  /** 以服务器当前状态更新 Confirmed；读不到时不使用回执内容代替。旧回执不覆盖。 */
  async function refreshConfirmed(op: HabitDayOp): Promise<ServerCheckin | undefined> {
    try {
      const state = await readServerCheckin(op.habitId, op.day)
      setConfirmed(keyOf(op.userId, op.habitId, op.day), state)
      return state
    } catch {
      return undefined
    }
  }

  function conflictDetail(error: unknown): { code?: string; current?: Record<string, unknown>; message?: string } | undefined {
    if (!(error instanceof ApiError) || !error.detail || typeof error.detail !== 'object') return undefined
    const detail = error.detail as Record<string, unknown>
    const current = detail.current && typeof detail.current === 'object'
      ? detail.current as Record<string, unknown> : undefined
    return {
      code: typeof detail.code === 'string' ? detail.code : undefined,
      current,
      message: typeof detail.message === 'string' ? detail.message : error.message,
    }
  }


  function writeLocalProgress(op: HabitDayOp, snapshot: SendSnapshot) {
    const settings = itemSettings('habit', op.habitId)
    const progress = { ...settings.progress }
    const intent = op.intent
    if (op.habitKind === 'amount') {
      if (intent.kind === 'relative_set_completed' && !intent.completed) {
        const key = op.habitId + '|' + op.day
        const back = amountPrev[key]
        delete amountPrev[key]
        const serverVal = confirmed.value[keyOf(op.userId, op.habitId, op.day)]?.value
        const restored = back !== undefined ? back : (typeof serverVal === 'number' ? serverVal : undefined)
        if (restored !== undefined && restored > 0 && restored < settings.dailyTarget) progress[op.day] = restored
        else delete progress[op.day]
        persistItemSettings('habit', op.habitId, { progress })
        return
      }
      if (intent.kind === 'relative_set_completed' && intent.completed) {
        const recorded = op.recordedVal ?? 0
        amountPrev[`${op.habitId}|${op.day}`] = recorded
        progress[op.day] = Math.max(recorded, settings.dailyTarget)
        persistItemSettings('habit', op.habitId, { progress, lastActualDate: op.day })
        return
      }
      if (intent.kind === 'absolute') {
        const serverVal = confirmed.value[keyOf(op.userId, op.habitId, op.day)]?.value
        if (typeof serverVal === 'number' && Number.isFinite(serverVal)) {
          if (serverVal > 0) progress[op.day] = serverVal
          else delete progress[op.day]
          persistItemSettings('habit', op.habitId, {
            progress,
            ...(snapshot.targetCompleted ? { lastActualDate: op.day } : {}),
          })
        }
      }
      return
    }
    if (op.habitKind === 'multi') {
      const next = snapshot.targetValue ?? 0
      if (next > 0) progress[op.day] = next
      else delete progress[op.day]
      persistItemSettings('habit', op.habitId, { progress, ...(snapshot.targetCompleted ? { lastActualDate: op.day } : {}) })
      return
    }
    if (snapshot.targetCompleted) {
      progress[op.day] = 1
      persistItemSettings('habit', op.habitId, { progress, lastActualDate: op.day })
    } else {
      delete progress[op.day]
      persistItemSettings('habit', op.habitId, { progress })
    }
  }

  function finish(op: HabitDayOp, status: HabitDayOpStatus, error?: string) {
    op.status = status
    if (error) op.error = error
    // 已确认的操作从待处理队列移除；失败、冲突、暂停、未知一律保留。
    if (status === 'confirmed') {
      settledOps.set(op.operationId, { ...op })
      ops.value = ops.value.filter((item) => item !== op)
      pruneSettledMemory()
    }
    const saved = persist()
    if (!saved && corruptRaw === null) {
      notice.value = '打卡队列状态没能写入本机存储，刷新后可能需要重新核对。'
    }
    touch()
    settle(op.operationId, status)
  }

  type Materialized = { pause?: HabitDayOp['pauseReason']; snapshot?: Omit<SendSnapshot, 'mode' | 'body' | 'expectedRevision'> }

  function serverCount(op: HabitDayOp, server: ServerCheckin): number {
    if (typeof server.value === 'number' && Number.isFinite(server.value)) return Math.max(0, server.value)
    return server.completed ? op.dailyN : 0
  }

  function materialize(op: HabitDayOp, server: ServerCheckin): Materialized {
    const intent = op.intent
    if (intent.kind === 'absolute') {
      if (intent.value < 0) return { pause: 'absolute_out_of_range' }
      const targetCompleted = intent.value >= op.dailyTarget
      return { snapshot: { targetCompleted, targetValue: intent.value, localOnly: false } }
    }
    if (intent.kind === 'relative') {
      const current = serverCount(op, server)
      const next = current + intent.delta
      if (op.habitKind === 'multi' && (next < 0 || next > op.dailyN)) {
        return { pause: next > op.dailyN ? 'count_exceeds_target' : 'relative_out_of_range' }
      }
      const targetCompleted = op.habitKind === 'multi' ? next >= op.dailyN : server.completed
      return { snapshot: { targetCompleted, targetValue: next, localOnly: false } }
    }
    return { snapshot: { targetCompleted: intent.completed, targetValue: null, localOnly: false } }
  }

  function buildBody(op: HabitDayOp, draft: Omit<SendSnapshot, 'mode' | 'body' | 'expectedRevision'>, expectedRevision: number): CheckinWriteBody {
    const body: CheckinWriteBody = {
      completed: draft.targetCompleted,
      operation_id: op.operationId,
      expected_revision: expectedRevision,
    }
    if (draft.targetValue !== null && (op.habitKind === 'multi' || op.intent.kind === 'absolute')) {
      body.value = draft.targetValue
      body.state = draft.targetCompleted ? 'actual' : 'expected'
    }
    return body
  }

  async function sendSnapshot(op: HabitDayOp, snapshot: SendSnapshot): Promise<unknown> {
    if (snapshot.mode === 'core') {
      return taskV2Api.checkin(op.habitId, op.day, snapshot.body)
    }
    return habitHistoryApi.checkin(op.habitId, op.day, snapshot.body)
  }


  function receiptMatches(op: HabitDayOp, snapshot: SendSnapshot, receipt: unknown): boolean {
    // Legacy V1 直接 PUT 的响应仍是扁平审计行；带 operation_id 后经
    // GET /api/v2/operations/{id} 核对得到的是 Core 形回执（operation_id + checkin）。
    const shaped = receipt && typeof receipt === 'object'
      && 'operation_id' in receipt && 'checkin' in receipt
    if (snapshot.mode === 'core' || shaped) {
      return confirmedManualCheckin(receipt, snapshot.body.operation_id ?? op.operationId, op.habitId, op.day,
        snapshot.body.completed)
    }
    return confirmedLegacyCheckin(receipt, op.habitId, op.day, snapshot.body.completed)
  }

  function rememberReceipt(op: HabitDayOp, receipt: unknown) {
    if (!receipt || typeof receipt !== 'object') return
    const value = receipt as Record<string, unknown>
    if (typeof value.operation_id !== 'string' || typeof value.business_date !== 'string') return
    if (!value.checkin || typeof value.checkin !== 'object') return
    receipts[op.habitId + '|' + op.day] = receipt as ManualCheckinReceipt
    receiptTick.value += 1
  }

  function applyReceiptCurrent(op: HabitDayOp, receipt: unknown) {
    if (!receipt || typeof receipt !== 'object') return
    const value = receipt as Record<string, unknown>
    if (value.current && typeof value.current === 'object') {
      applyCurrentPayload(keyOf(op.userId, op.habitId, op.day), value.current as Record<string, unknown>)
      return
    }
    const checkin = value.checkin
    if (checkin && typeof checkin === 'object') {
      const row = checkin as Record<string, unknown>
      applyCurrentPayload(keyOf(op.userId, op.habitId, op.day), {
        habitId: op.habitId,
        date: op.day,
        completed: Boolean(row.completed),
        state: row.state ?? null,
        value: typeof row.value === 'number' ? row.value : null,
        revision: typeof row.revision === 'number' ? row.revision : 1,
        exists: true,
      })
    }
  }


  function occurrenceOf(receipt: unknown): { occurredAt: number; occurredAtSource: 'server' | 'client' } {
    const parse = (value: unknown) => {
      if (typeof value !== 'string' || !value.trim()) return undefined
      const at = Date.parse(value)
      return Number.isFinite(at) ? at : undefined
    }
    if (receipt && typeof receipt === 'object') {
      const value = receipt as Record<string, unknown>
      const checkin = value.checkin && typeof value.checkin === 'object'
        ? value.checkin as Record<string, unknown> : undefined
      const fromCheckin = parse(checkin?.updated_at)
      if (fromCheckin !== undefined) return { occurredAt: fromCheckin, occurredAtSource: 'server' }
      const fromFlat = parse(value.updated_at)
      if (fromFlat !== undefined) return { occurredAt: fromFlat, occurredAtSource: 'server' }
    }
    return { occurredAt: Date.now(), occurredAtSource: 'client' }
  }

  function noteConfirmedEvent(op: HabitDayOp, receipt: unknown) {
    if (confirmedEvents.value.some((event) => event.operationId === op.operationId)) return
    const time = occurrenceOf(receipt)
    confirmedEvents.value = [...confirmedEvents.value, {
      operationId: op.operationId,
      userId: op.userId,
      habitId: op.habitId,
      day: op.day,
      occurredAt: time.occurredAt,
      occurredAtSource: time.occurredAtSource,
    }]
    pruneSettledMemory()
  }

  async function confirmOp(op: HabitDayOp, receipt?: unknown) {
    if (!stillOwned(op)) return
    const snapshot = op.sendSnapshot!
    if (snapshot.mode === 'core' && receipt !== undefined) rememberReceipt(op, receipt)
    // 旧回执只证明原操作被记录。当前 confirmed 只接受随后的服务器回读。
    const key = keyOf(op.userId, op.habitId, op.day)
    const previous = confirmed.value[key] ? { ...confirmed.value[key] } : undefined
    const server = await refreshConfirmed(op)
    if (!stillOwned(op)) return
    if (server === undefined) {
      if (previous) confirmed.value = { ...confirmed.value, [key]: previous }
      else if (confirmed.value[key]) {
        const next = { ...confirmed.value }
        delete next[key]
        confirmed.value = next
      }
      op.status = 'unknown'
      op.error = '写入已返回，但重新读取服务器当前状态失败。回执不能代表当前状态，结果待核对。'
      persist()
      touch()
      settle(op.operationId, 'unknown')
      return
    }
    writeLocalProgress(op, snapshot)
    cache.invalidate({ kind: 'habit', days: [op.day] })
    noteConfirmedEvent(op, receipt)
    finish(op, 'confirmed')
  }


  async function markUnknown(op: HabitDayOp, message: string) {
    await refreshConfirmed(op)
    op.status = 'unknown'
    op.error = message
    persist()
    touch()
    settle(op.operationId, 'unknown')
  }

  /** Core：先查原 operation_id 的回执；只有确认服务端没有记录时才用同一快照重放。 */
  async function recoverCore(op: HabitDayOp) {
    const snapshot = op.sendSnapshot
    if (!snapshot) {
      finish(op, 'failed', '这条操作没有发送记录，未发送')
      return
    }
    op.status = 'checking'
    persist()
    touch()
    let receipt: unknown
    try {
      receipt = await requestJson<unknown>(`${apiV2}/operations/${encodeURIComponent(op.operationId)}`, { expectedStatus: 200 })
    } catch (error) {
      // 只有明确 404「操作不存在」才能认定未记录并重放；其它响应（含无法判定）不得重放。
      const missing = error instanceof ApiError && error.status === 404
        && (error.detail === '操作不存在' || error.message === '操作不存在'
          || (typeof error.detail === 'object' && error.detail !== null
            && (error.detail as { message?: unknown }).message === '操作不存在'))
      if (!missing) {
        await markUnknown(op, '暂时无法核对这次打卡的结果，请稍后重新核对。')
        return
      }
      // 服务端明确没有这条操作：同一 operation_id、同一请求体重放是幂等的。
      try {
        const replay = await sendSnapshot(op, snapshot)
        if (!receiptMatches(op, snapshot, replay)) {
          await markUnknown(op, '重放返回的回执与本次操作不一致，结果待核对。')
          return
        }
        await confirmOp(op, replay)
      } catch (replayError) {
        const kind = classifyWriteFailure(replayError)
        if (kind === 'unknown') await markUnknown(op, '重放结果仍不确定，请稍后重新核对。')
        else {
          await refreshConfirmed(op)
          finish(op, kind === 'conflict' ? 'conflict' : 'failed',
            replayError instanceof Error ? replayError.message : '打卡没有保存')
        }
      }
      return
    }
    if (!receiptMatches(op, snapshot, receipt)) {
      await markUnknown(op, '查到的回执与本次操作不一致，结果待核对。')
      return
    }
    await confirmOp(op, receipt)
  }

  /**
   * Legacy：V1 写入若带了 operation_id，可按 GET /api/v2/operations/{id} 查询当时结果。
   * 只有查询明确 404「操作不存在」时才允许用同一快照重放；无法判定时不得重放。
   * 未带 operation_id 的旧快照无法按操作核对，只读当前状态并保留 unknown，不自动重发。
   */
  async function recoverLegacy(op: HabitDayOp) {
    const snapshot = op.sendSnapshot
    if (snapshot?.body.operation_id) {
      await recoverCore(op)
      return
    }
    op.status = 'checking'
    persist()
    touch()
    const current = await refreshConfirmed(op)
    op.status = 'unknown'
    op.error = current === undefined
      ? '这次打卡的结果不确定，暂时读不到服务器状态。该 Legacy 快照没有操作编号，不会自动重发，请稍后重新核对。'
      : ('这次打卡的结果不确定。服务器当前为' + (current.completed ? '已完成' : '未完成') + '。该 Legacy 快照没有操作编号，不会自动重发，请核对后再决定。')
    persist()
    touch()
    settle(op.operationId, 'unknown')
  }

  async function processHead(op: HabitDayOp) {
    if (op.status === 'checking') {
      if (op.sendSnapshot?.mode === 'legacy') await recoverLegacy(op)
      else if (op.sendSnapshot) await recoverCore(op)
      else finish(op, 'failed', '这条操作没有发送记录')
      return
    }
    if (op.status !== 'queued') return
    let server: ServerCheckin
    try {
      server = await readServerCheckin(op.habitId, op.day)
      setConfirmed(keyOf(op.userId, op.habitId, op.day), server)
    } catch {
      op.pauseReason = 'baseline_unknown'
      op.error = '发送前读不到服务器当前状态，已暂停发送，请重新核对。后续操作已保留。'
      finish(op, 'paused')
      return
    }
    if (!stillOwned(op)) return
    const result = materialize(op, server)
    if (result.pause) {
      op.pauseReason = result.pause
      op.error = result.pause === 'count_exceeds_target'
        ? '这次操作按最新状态计算后超过每日目标次数，已暂停并保留，没有改成封顶值。后续操作也保留。'
        : '这次操作按最新状态计算后超出允许范围，已暂停并保留，后续操作也保留。没有自动改动目标。'
      finish(op, 'paused')
      return
    }
    const sendMode = mode()
    const expectedRevision = server.revision
    const snapshot: SendSnapshot = {
      ...result.snapshot!,
      mode: sendMode,
      expectedRevision,
      body: buildBody(op, result.snapshot!, expectedRevision),
    }
    op.sendSnapshot = snapshot
    op.status = 'sending'
    if (!persist()) {
      op.status = 'queued'
      op.sendSnapshot = null
      notice.value = '打卡队列状态没能写入本机存储，这次操作暂不发送。'
      held.add(op.operationId)
      heldTick.value += 1
      touch()
      settle(op.operationId, 'queued')
      return
    }
    touch()
    try {
      const receipt = await sendSnapshot(op, snapshot)
      if (find(op.operationId) !== op || op.status !== 'sending') return
      if (!receiptMatches(op, snapshot, receipt)) {
        if (snapshot.mode === 'legacy') await recoverLegacy(op)
        else await recoverCore(op)
        return
      }
      await confirmOp(op, receipt)
    } catch (error) {
      if (find(op.operationId) !== op || op.status !== 'sending') return
      const detail = conflictDetail(error)
      const kind = classifyWriteFailure(error)
      if (kind === 'conflict' && detail?.code === 'revision_conflict' && detail.current) {
        // 409 不落幂等：用当前状态重算后复用同一 operation_id 再发。
        applyCurrentPayload(keyOf(op.userId, op.habitId, op.day), detail.current)
        const attempts = Number((op as HabitDayOp & { rebaseAttempts?: number }).rebaseAttempts ?? 0)
        if (attempts >= 3) {
          finish(op, 'conflict', detail.message || '版本持续冲突，已停止自动重试。后续操作已保留。')
          return
        }
        ;(op as HabitDayOp & { rebaseAttempts?: number }).rebaseAttempts = attempts + 1
        op.sendSnapshot = null
        op.status = 'queued'
        op.error = undefined
        persist()
        touch()
        // 立刻按新 revision 再试一轮；超过上限则停，避免死循环。
        await processHead(op)
        return
      }
      if (kind === 'conflict' && detail?.code === 'operation_id_conflict' && detail.current) {
        applyCurrentPayload(keyOf(op.userId, op.habitId, op.day), detail.current)
        finish(op, 'conflict', detail.message || '操作编号冲突，未写入。请按当前状态重新确认。')
        return
      }
      if (kind === 'rejected' && error instanceof ApiError && error.status === 422) {
        const code = detail?.code
        if (code === 'count_exceeds_target') {
          if (detail?.current) applyCurrentPayload(keyOf(op.userId, op.habitId, op.day), detail.current)
          op.pauseReason = 'count_exceeds_target'
          finish(op, 'paused', detail?.message || '超过每日目标次数，已暂停，没有改成封顶值。')
          return
        }
        if (detail?.current) applyCurrentPayload(keyOf(op.userId, op.habitId, op.day), detail.current)
        finish(op, 'failed', detail?.message || (error instanceof Error ? error.message : '打卡没有保存'))
        return
      }
      if (kind !== 'unknown') {
        await refreshConfirmed(op)
        finish(op, kind === 'conflict' ? 'conflict' : 'failed',
          error instanceof Error ? error.message : '打卡没有保存')
        return
      }
      if (snapshot.mode === 'legacy') await recoverLegacy(op)
      else await recoverCore(op)
    }
  }


  async function pump(key: string): Promise<void> {
    const active = pumpDone.get(key)
    if (active) {
      // 正在处理时再次请求：等这一轮结束，并保证之后再跑一轮，调用方等到这一轮结束。
      rerun.add(key)
      await active
      if (rerun.has(key) || pumpDone.has(key)) await pump(key)
      return
    }
    let release = () => {}
    pumpDone.set(key, new Promise<void>((resolve) => { release = resolve }))
    running.add(key)
    try {
      for (;;) {
        const head = keyOps(key)[0]
        if (!head) break
        if (head.status !== 'queued' && head.status !== 'checking') break
        const before = head.status
        await processHead(head)
        if (head.status === before && before === 'queued') break
        // 队首未确认（失败、冲突、暂停、未知）：后续操作保留在队列里等待，不越过它发送。
        if (find(head.operationId) === head && UNRESOLVED.includes(head.status) && head.status !== 'queued' && head.status !== 'checking') break
        if (held.has(head.operationId)) break
      }
    } finally {
      running.delete(key)
      pumpDone.delete(key)
      release()
    }
    if (rerun.delete(key)) await pump(key)
  }

  const hasHeldSends = () => { void heldTick.value; return held.size > 0 }

  /** 发送前写盘失败后，由用户手动再试。仍写不进去时会再次暂扣，不会越过队首发送。 */
  async function retryHeld() {
    if (!held.size) return
    held.clear()
    heldTick.value += 1
    await resume()
  }

  async function resume() {
    const keys = new Set(ops.value.filter((op) => UNRESOLVED.includes(op.status))
      .map((op) => keyOf(op.userId, op.habitId, op.day)))
    await Promise.all([...keys].map((key) => pump(key)))
  }

  /** 用户手动重新核对。Legacy 仍然只读服务器状态，不重发。 */
  async function recheck(operationId: string) {
    const op = find(operationId)
    if (!op) return
    if (op.status === 'paused' && op.pauseReason === 'baseline_unknown') {
      op.status = 'queued'
      op.pauseReason = undefined
      op.error = undefined
      persist()
      await pump(keyOf(op.userId, op.habitId, op.day))
      return
    }
    if (op.status !== 'unknown') return
    op.status = 'checking'
    persist()
    await pump(keyOf(op.userId, op.habitId, op.day))
  }

  function lastReceipt(habitId: string, day: string): ManualCheckinReceipt | undefined {
    void receiptTick.value
    const receipt = receipts[`${habitId}|${day}`]
    return receipt ? { ...receipt } : undefined
  }

  function localPending(habitId: string, day: string): HabitDayOp[] {
    const userId = loadedUser
    if (userId === undefined) return []
    return ops.value.filter((op) => op.userId === userId && op.habitId === habitId && op.day === day && op.status === 'local_pending')
  }

  function unresolved(habitId: string, day: string): HabitDayOp[] {
    const userId = loadedUser
    if (userId === undefined) return []
    return keyOps(keyOf(userId, habitId, day))
  }

  function isSyncing(habitId: string, day: string): boolean {
    return unresolved(habitId, day).some((op) => ['queued', 'sending', 'checking'].includes(op.status))
  }

  const attention = () => ops.value.filter((op) => ['failed', 'conflict', 'paused', 'unknown', 'local_pending'].includes(op.status))
    .sort((a, b) => a.createdAt - b.createdAt)

  function statusOf(operationId: string): OpOutcome {
    return find(operationId)?.status ?? settledOps.get(operationId)?.status ?? 'missing'
  }

  function outcomeOf(operationId: string): HabitDayOp | undefined {
    const op = find(operationId) ?? settledOps.get(operationId)
    return op ? { ...op } : undefined
  }

  return {
    ops, confirmed, confirmedEvents, storageProblem, notice, revision,
    enqueue, recordAbsoluteIntent, intentForClick, noteServerState, resume, recheck,
    unresolved, isSyncing, attention, statusOf, outcomeOf, lastReceipt, localPending,
    hasHeldSends, retryHeld,
  }
})
