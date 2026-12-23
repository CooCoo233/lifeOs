import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { readFile } from 'node:fs/promises'
import { createPinia, disposePinia } from 'pinia'
import { createServer } from 'vite'

process.env.VITE_LIFEOS_F3_MODE = 'core'

const root = fileURLToPath(new URL('../', import.meta.url))
const src = join(root, 'src')
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-habit-day-queue-')),
  resolve: { alias: { '@': src } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
  define: { 'import.meta.env.VITE_LIFEOS_F3_MODE': JSON.stringify('core') },
})
after(() => vite.close())

const { useAuthStore } = await vite.ssrLoadModule('/src/stores/auth.ts')
const { setApiSessionProvider } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
const { useHabitDayQueue } = await vite.ssrLoadModule('/src/stores/habitDayQueue.ts')
const { useHabitCheckin } = await vite.ssrLoadModule('/src/composables/useHabitCheckin.ts')
const { itemSettings, persistItemSettings, bindItemSettings } = await vite.ssrLoadModule('/src/stores/itemSettings.ts')
const { canWriteF3 } = await vite.ssrLoadModule('/src/config/api.ts')

const day = '2026-12-22'

function jwt(id) {
  const claims = Buffer.from(JSON.stringify({ sub: String(id), exp: Math.floor(Date.now() / 1000) + 600, serial: 0 })).toString('base64url')
  return `header.${claims}.signature`
}

function receipt(operationId, habitId, completed, businessDate = day, extra = {}) {
  const revision = extra.revision ?? 1
  const value = extra.value ?? null
  const state = extra.state ?? (completed ? 'actual' : 'missed')
  const checkin = { habitId, date: businessDate, completed, state, value, revision, created_at: null, updated_at: null }
  return {
    operation_id: operationId,
    business_date: businessDate,
    checkin,
    sources: [],
    released_source_ids: [],
    replayed: Boolean(extra.replayed),
    current: { habitId, date: businessDate, completed, state, value, revision, exists: true },
  }
}

function habitFromUrl(url) {
  const match = String(url).match(/habits\/([^/]+)\/checkins\//)
  return match ? decodeURIComponent(match[1]) : ''
}

async function session(t, handler) {
  const storage = new Map()
  const originalFetch = globalThis.fetch
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  const local = {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => { storage.set(key, String(value)) },
    removeItem: (key) => { storage.delete(key) },
  }
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: local })
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    getItem: () => null, setItem: () => {}, removeItem: () => {},
  } })
  const calls = []
  const server = new Map()
  globalThis.fetch = async (url, options = {}) => {
    const path = String(url)
    const body = options.body ? JSON.parse(options.body) : undefined
    if (path === '/api/auth/login') {
      return Response.json({
        token_type: 'bearer', access_token: jwt(1), user: { id: 1, username: 'first', nickname: 'first' },
      })
    }
    calls.push({ url: path, method: options.method ?? 'GET', body })
    return handler(path, options.method ?? 'GET', body, { calls, server, storage })
  }
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  bindItemSettings(1)
  const queue = useHabitDayQueue(pinia)
  t.after(() => {
    disposePinia(pinia)
    setApiSessionProvider(() => null)
    globalThis.fetch = originalFetch
    if (storageDescriptor) Object.defineProperty(globalThis, 'localStorage', storageDescriptor)
    else delete globalThis.localStorage
  })
  return { auth, pinia, queue, calls, server, storage, local }
}

function defaultHandler(path, method, body, ctx) {
  if (path.includes('/operations/')) {
    const id = decodeURIComponent(path.split('/operations/')[1])
    const saved = ctx.receipts?.get(id)
    if (saved) return Response.json(saved)
    return Response.json({ detail: '操作不存在' }, { status: 404 })
  }
  if (path.includes('/checkins') && method === 'GET' && !path.includes('/checkins/')) {
    const date = new URL(path, 'http://local').searchParams.get('start_date') ?? day
    return Response.json([...ctx.server.entries()].map(([habitId, row]) => {
      const completed = typeof row === 'object' ? row.completed : Boolean(row)
      const revision = typeof row === 'object' ? row.revision : (completed ? 1 : 0)
      const value = typeof row === 'object' ? row.value : null
      const state = typeof row === 'object' ? row.state : (completed ? 'actual' : null)
      if (!completed && revision === 0 && value == null && !state) return null
      return { habitId, date, completed, state, value, revision: revision || 1, created_at: null, updated_at: null }
    }).filter(Boolean))
  }
  if (path.includes('/checkins/') && method === 'PUT') {
    const habitId = habitFromUrl(path)
    if (body?.expected_revision === undefined || body?.expected_revision === null) {
      return Response.json({ detail: { code: 'expected_revision_required', message: '缺少 expected_revision', current: { habitId, date: day, completed: false, state: null, value: null, revision: 0, exists: false } } }, { status: 422 })
    }
    const prev = ctx.server.get(habitId)
    const prevRev = typeof prev === 'object' ? prev.revision : (prev ? 1 : 0)
    if (body.expected_revision !== prevRev) {
      const current = typeof prev === 'object' ? prev : { completed: Boolean(prev), revision: prevRev, value: null, state: prev ? 'actual' : null }
      return Response.json({ detail: { code: 'revision_conflict', message: '版本冲突', current: { habitId, date: day, completed: Boolean(current.completed), state: current.state ?? null, value: current.value ?? null, revision: current.revision ?? 0, exists: prevRev > 0 } } }, { status: 409 })
    }
    const completed = Boolean(body.completed)
    const value = body.value ?? (completed ? 1 : 0)
    const state = body.state ?? (completed ? 'actual' : (value > 0 ? 'expected' : 'missed'))
    const revision = prevRev + 1
    const row = { completed, revision, value, state }
    ctx.server.set(habitId, row)
    if (!ctx.receipts) ctx.receipts = new Map()
    const payload = receipt(body.operation_id, habitId, completed, day, { revision, value, state })
    if (body.operation_id) ctx.receipts.set(body.operation_id, payload)
    if (path.includes('/api/v2/')) return Response.json(payload)
    return Response.json({ habitId, date: day, completed, state, value, revision, created_at: null, updated_at: null })
  }
  if (path.includes('/settings')) return Response.json({})
  return Response.json([])
}

function click(queue, habitId, completed, extra = {}) {
  queue.noteServerState(habitId, day, completed)
  const intent = queue.intentForClick({
    habitId, day, habitKind: extra.habitKind ?? 'once', dailyN: extra.dailyN ?? 1,
    dailyTarget: extra.dailyTarget ?? 1, observedCompleted: completed,
  })
  return queue.enqueue({
    habitId, day, intent, habitKind: extra.habitKind ?? 'once', dailyN: extra.dailyN ?? 1,
    dailyTarget: extra.dailyTarget ?? 1, observedCompleted: completed,
  })
}

function puts(calls) {
  return calls.filter((call) => call.method === 'PUT' && call.url.includes('/checkins/'))
}

async function waitFor(predicate, ms = 1000) {
  const start = Date.now()
  while (Date.now() - start < ms) {
    if (predicate()) return
    await new Promise((resolve) => setTimeout(resolve, 10))
  }
  assert.fail('等待条件超时')
}

test('测试运行在 core 模式', () => {
  assert.equal(canWriteF3, true)
})

test('同一习惯连续完成、撤销、完成，三条都保留并按序发送', async (t) => {
  const gates = []
  const ctx = await session(t, async (path, method, body, state) => {
    if (path.includes('/api/v2/') && path.includes('/checkins/') && method === 'PUT') {
      await new Promise((resolve) => gates.push(resolve))
    }
    return defaultHandler(path, method, body, state)
  })
  const first = click(ctx.queue, 'habit-a', false)
  assert.equal(first.ok, true)
  await waitFor(() => puts(ctx.calls).length === 1)
  const second = click(ctx.queue, 'habit-a', false)
  const third = click(ctx.queue, 'habit-a', false)
  assert.equal(second.ok && third.ok, true)
  const ids = [first.operationId, second.operationId, third.operationId]
  assert.equal(new Set(ids).size, 3)
  const queued = ctx.queue.ops.filter((op) => op.habitId === 'habit-a')
  assert.equal(queued.length, 3)
  assert.deepEqual(queued.map((op) => op.intent), [
    { kind: 'relative_set_completed', completed: true },
    { kind: 'relative_set_completed', completed: false },
    { kind: 'relative_set_completed', completed: true },
  ])
  assert.equal(puts(ctx.calls).length, 1)
  gates.shift()()
  await waitFor(() => puts(ctx.calls).length === 2)
  gates.shift()()
  await waitFor(() => puts(ctx.calls).length === 3)
  gates.shift()()
  assert.deepEqual(await Promise.all([first.settled, second.settled, third.settled]), ['confirmed', 'confirmed', 'confirmed'])
  assert.deepEqual(puts(ctx.calls).map((call) => call.body.completed), [true, false, true])
  assert.deepEqual(puts(ctx.calls).map((call) => call.body.operation_id), ids)
})

test('同一习惯连续多次点击，按点击顺序发送', async (t) => {
  const order = []
  const ctx = await session(t, (path, method, body, state) => {
    if (method === 'PUT' && path.includes('/checkins/')) order.push(body.completed)
    return defaultHandler(path, method, body, state)
  })
  const results = [click(ctx.queue, 'habit-a', false), click(ctx.queue, 'habit-a', false), click(ctx.queue, 'habit-a', false)]
  assert.equal(results.every((item) => item.ok), true)
  await Promise.all(results.map((item) => item.settled))
  assert.deepEqual(order, [true, false, true])
})

test('两个不同习惯同时点击可以并行', async (t) => {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const started = []
  const ctx = await session(t, async (path, method, body, state) => {
    if (method === 'PUT' && path.includes('/api/v2/') && path.includes('/checkins/')) {
      started.push(habitFromUrl(path))
      await gate
    }
    return defaultHandler(path, method, body, state)
  })
  const a = click(ctx.queue, 'habit-a', false)
  const b = click(ctx.queue, 'habit-b', false)
  await waitFor(() => started.length === 2)
  assert.deepEqual(started.sort(), ['habit-a', 'habit-b'])
  release()
  assert.deepEqual(await Promise.all([a.settled, b.settled]), ['confirmed', 'confirmed'])
})

test('Habits 和 Dashboard 使用同一队列', async () => {
  const dashboard = await readFile(join(src, 'views/DashboardView.vue'), 'utf8')
  const habits = await readFile(join(src, 'views/HabitsView.vue'), 'utf8')
  const composable = await readFile(join(src, 'composables/useHabitCheckin.ts'), 'utf8')
  assert.match(dashboard, /useHabitCheckin\(/)
  assert.match(habits, /useHabitCheckin\(/)
  assert.match(composable, /useHabitDayQueue/)
  assert.match(habits, /queue\.enqueue/)
  assert.doesNotMatch(dashboard, /workspace\.checkin/)
  assert.doesNotMatch(habits, /workspace\.checkin/)
  assert.doesNotMatch(habits, /pendingCheckin\.value/)
  assert.doesNotMatch(habits, /recovery\.state\.kind === 'confirmed'/)
})

test('第一条失败后，后续操作仍保留', async (t) => {
  const ctx = await session(t, (path, method, body, state) => {
    if (method === 'PUT' && path.includes('/checkins/')) return Response.json({ detail: '冲突' }, { status: 409 })
    return defaultHandler(path, method, body, state)
  })
  const first = click(ctx.queue, 'habit-a', false)
  await waitFor(() => ctx.queue.ops.some((op) => op.operationId === first.operationId && ['failed', 'conflict'].includes(op.status)))
  const second = click(ctx.queue, 'habit-a', false)
  const third = click(ctx.queue, 'habit-a', false)
  await new Promise((resolve) => setTimeout(resolve, 30))
  const kept = ctx.queue.ops.filter((op) => op.habitId === 'habit-a').map((op) => op.operationId)
  assert.deepEqual(kept, [first.operationId, second.operationId, third.operationId])
  assert.equal(puts(ctx.calls).length, 1)
  assert.notEqual(await first.settled, 'confirmed')
})

test('localStorage 写入失败时不发送并提示', async (t) => {
  const ctx = await session(t, defaultHandler)
  const original = ctx.local.setItem
  ctx.local.setItem = () => { throw new Error('quota') }
  const result = click(ctx.queue, 'habit-a', false)
  ctx.local.setItem = original
  assert.equal(result.ok, false)
  assert.match(result.message, /没有排队|写入失败/)
  assert.equal(ctx.queue.ops.length, 0)
  await new Promise((resolve) => setTimeout(resolve, 30))
  assert.equal(puts(ctx.calls).length, 0)
})

test('刷新后恢复已持久化的 pending', async (t) => {
  const ctx = await session(t, defaultHandler)
  const saved = {
    version: 1,
    ops: [{
      operationId: '11111111-1111-4111-8111-111111111111',
      userId: 1, habitId: 'habit-a', day, seq: 1,
      intent: { kind: 'relative_set_completed', completed: true },
      habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
      sendSnapshot: null, status: 'queued', createdAt: 1,
    }],
  }
  ctx.storage.set('lifeos.web.habit-day-queue.v1.1', JSON.stringify(saved))
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const restored = useHabitDayQueue(pinia)
  await waitFor(() => restored.outcomeOf(saved.ops[0].operationId)?.status === 'confirmed'
    || puts(ctx.calls).some((call) => call.body?.operation_id === saved.ops[0].operationId))
  assert.equal(puts(ctx.calls).some((call) => call.body?.operation_id === saved.ops[0].operationId), true)
  disposePinia(pinia)
})

test('刷新时存在 sending，不会盲目重复执行', async (t) => {
  const ctx = await session(t, (path, method, body, state) => {
    if (path.includes('/operations/')) return Response.json({ detail: '操作不存在' }, { status: 404 })
    return defaultHandler(path, method, body, state)
  })
  const opId = '22222222-2222-4222-8222-222222222222'
  ctx.storage.set('lifeos.web.habit-day-queue.v1.1', JSON.stringify({
    version: 1,
    ops: [{
      operationId: opId, userId: 1, habitId: 'habit-a', day, seq: 1,
      intent: { kind: 'relative_set_completed', completed: true },
      habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
      sendSnapshot: {
        mode: 'core', targetCompleted: true, targetValue: null, localOnly: false,
        body: { completed: true, operation_id: opId }, expectedRevision: null,
      },
      status: 'sending', createdAt: 1,
    }],
  }))
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const restored = useHabitDayQueue(pinia)
  await waitFor(() => ctx.calls.some((call) => call.url.includes('/operations/' + opId)))
  await waitFor(() => puts(ctx.calls).length === 1)
  const replay = puts(ctx.calls)[0]
  assert.equal(replay.body.operation_id, opId)
  assert.equal(restored.ops.filter((op) => op.operationId === opId && op.status === 'queued').length, 0)
  disposePinia(pinia)
})

test('Core 迟到回执不会覆盖服务器当前状态', async (t) => {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const ctx = await session(t, async (path, method, body, state) => {
    if (method === 'PUT' && path.includes('/api/v2/') && path.includes('/checkins/')) {
      const habitId = habitFromUrl(path)
      const old = receipt(body.operation_id, habitId, body.completed)
      await gate
      state.server.set(habitId, false)
      return Response.json(old)
    }
    return defaultHandler(path, method, body, state)
  })
  const first = click(ctx.queue, 'habit-a', false)
  await waitFor(() => puts(ctx.calls).length === 1)
  ctx.server.set('habit-a', false)
  release()
  assert.equal(await first.settled, 'confirmed')
  assert.equal(ctx.queue.confirmed['1|habit-a|' + day]?.completed, false)
})

test('打卡到撤销再到打卡不能被折叠', async (t) => {
  const ctx = await session(t, defaultHandler)
  const a = click(ctx.queue, 'habit-a', false)
  const b = click(ctx.queue, 'habit-a', false)
  const c = click(ctx.queue, 'habit-a', false)
  await Promise.all([a.settled, b.settled, c.settled])
  assert.equal(puts(ctx.calls).length, 3)
  assert.equal(new Set(puts(ctx.calls).map((call) => call.body.operation_id)).size, 3)
})

test('未确认操作不计入正式完成统计', async (t) => {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const ctx = await session(t, async (path, method, body, state) => {
    if (method === 'PUT' && path.includes('/checkins/')) await gate
    return defaultHandler(path, method, body, state)
  })
  persistItemSettings('habit', 'habit-a', { progress: {} })
  const toasts = []
  const checkin = useHabitCheckin((msg) => toasts.push(msg), (msg) => toasts.push(msg))
  const pending = checkin.toggle({
    id: 'habit-a', name: '阅读', date: day, completed: false,
    derived: { state: 'none', offSchedule: false, recorded: false, todayVal: 0, streakText: '' },
  })
  await waitFor(() => ctx.queue.isSyncing('habit-a', day))
  assert.equal(itemSettings('habit', 'habit-a').progress[day], undefined)
  assert.equal(toasts.some((msg) => String(msg).includes('打卡成功')), false)
  release()
  await pending
  assert.equal(itemSettings('habit', 'habit-a').progress[day], 1)
})

test('快速连续点击期间界面保持即时反馈', async (t) => {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const ctx = await session(t, async (path, method, body, state) => {
    if (method === 'PUT' && path.includes('/checkins/')) await gate
    return defaultHandler(path, method, body, state)
  })
  const first = click(ctx.queue, 'habit-a', false)
  assert.equal(first.ok, true)
  assert.equal(ctx.queue.isSyncing('habit-a', day), true)
  const second = click(ctx.queue, 'habit-a', false)
  assert.equal(second.ok, true)
  assert.equal(ctx.queue.unresolved('habit-a', day).length, 2)
  release()
  await Promise.all([first.settled, second.settled])
})

test('无效队列数据不会导致用户操作被静默清空', async (t) => {
  const ctx = await session(t, defaultHandler)
  const raw = '{not-json'
  ctx.storage.set('lifeos.web.habit-day-queue.v1.1', raw)
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const restored = useHabitDayQueue(pinia)
  assert.match(restored.storageProblem, /没有清空/)
  const result = restored.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(result.ok, false)
  assert.equal(ctx.storage.get('lifeos.web.habit-day-queue.v1.1'), raw)
  assert.equal(puts(ctx.calls).length, 0)
  disposePinia(pinia)
})

test('相对操作超出范围时暂停并保留后续操作', async (t) => {
  const ctx = await session(t, defaultHandler)
  // B2：重算基准以服务器 value/revision 为准；本地 progress 只是展示缓存。
  ctx.server.set('habit-m', { completed: true, revision: 1, value: 3, state: 'actual' })
  persistItemSettings('habit', 'habit-m', { progress: { [day]: 3 }, habit_type: 'once', frequency: { type: 'daily', n: 3 } })
  ctx.queue.noteServerState('habit-m', day, true, { revision: 1, value: 3, state: 'actual', exists: true })
  const first = ctx.queue.enqueue({
    habitId: 'habit-m', day, intent: { kind: 'relative', delta: 1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: true,
  })
  const second = ctx.queue.enqueue({
    habitId: 'habit-m', day, intent: { kind: 'relative', delta: -1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: true,
  })
  assert.equal(await first.settled, 'paused')
  assert.equal(ctx.queue.outcomeOf(first.operationId)?.pauseReason, 'count_exceeds_target')
  const kept = ctx.queue.ops.filter((op) => op.habitId === 'habit-m')
  assert.equal(kept.length, 2)
  assert.equal(kept[0].status, 'paused')
  assert.equal(kept[1].operationId, second.operationId)
  assert.equal(itemSettings('habit', 'habit-m').progress[day], 3)
  assert.equal(puts(ctx.calls).length, 0)
})
