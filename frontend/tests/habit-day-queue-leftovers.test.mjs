import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createPinia, disposePinia } from 'pinia'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-habit-day-queue-leftovers-')),
  resolve: { alias: { '@': join(root, 'src') } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
  define: { 'import.meta.env.VITE_LIFEOS_F3_MODE': JSON.stringify('core') },
})
after(() => vite.close())

const { useAuthStore } = await vite.ssrLoadModule('/src/stores/auth.ts')
const { setApiSessionProvider } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
const { useHabitDayQueue } = await vite.ssrLoadModule('/src/stores/habitDayQueue.ts')
const { itemSettings, persistItemSettings, bindItemSettings } = await vite.ssrLoadModule('/src/stores/itemSettings.ts')

const day = '2026-12-22'

function jwt(id) {
  const claims = Buffer.from(JSON.stringify({ sub: String(id), exp: Math.floor(Date.now() / 1000) + 600, serial: 0 })).toString('base64url')
  return `header.${claims}.signature`
}

function receipt(operationId, habitId, completed, extra = {}) {
  const revision = extra.revision ?? 1
  const value = extra.value ?? null
  const state = extra.state ?? (completed ? 'actual' : 'missed')
  const checkin = { habitId, date: day, completed, state, value, revision, created_at: null, updated_at: null }
  return {
    operation_id: operationId,
    business_date: day,
    checkin,
    sources: extra.sources ?? [{ source_event_id: 'src-1', kind: 'manual', effect: 'complete' }],
    released_source_ids: extra.released ?? ['src-old'],
    replayed: Boolean(extra.replayed),
    current: { habitId, date: day, completed, state, value, revision, exists: true },
  }
}

function habitFromUrl(url) {
  const match = String(url).match(/habits\/([^/]+)\/checkins\//)
  return match ? decodeURIComponent(match[1]) : ''
}

async function session(t, handler, userId = 1) {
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
  let loginId = userId
  globalThis.fetch = async (url, options = {}) => {
    const path = String(url)
    const body = options.body ? JSON.parse(options.body) : undefined
    if (path === '/api/auth/login') {
      const id = body?.username === 'second' ? 2 : loginId
      return Response.json({
        token_type: 'bearer', access_token: jwt(id), user: { id, username: body?.username ?? 'first', nickname: 'user' },
      })
    }
    if (path.includes('/auth/logout')) return Response.json({})
    calls.push({ url: path, method: options.method ?? 'GET', body })
    return handler(path, options.method ?? 'GET', body, { calls, server, storage })
  }
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  bindItemSettings(auth.user?.id)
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
  if (ctx.failAudit && path.includes('/checkins') && method === 'GET') throw new TypeError('audit unavailable')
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
      if (!completed && !revision && value == null && !state) return null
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
    ctx.server.set(habitId, { completed, revision, value, state })
    if (!ctx.receipts) ctx.receipts = new Map()
    const payload = receipt(body.operation_id, habitId, completed, { revision, value, state })
    if (body.operation_id) ctx.receipts.set(body.operation_id, payload)
    if (path.includes('/api/v2/')) return Response.json(payload)
    return Response.json({ habitId, date: day, completed, state, value, revision, created_at: null, updated_at: null })
  }
  return Response.json([])
}

function puts(calls) {
  return calls.filter((call) => call.method === 'PUT' && call.url.includes('/checkins/'))
}

test('发送前读取服务器状态失败时暂停，不退回旧状态发送', async (t) => {
  const state = { failAudit: true }
  const ctx = await session(t, (path, method, body, ctx) => defaultHandler(path, method, body, { ...ctx, failAudit: state.failAudit }))
  const first = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  const second = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: false },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(await first.settled, 'paused')
  const kept = ctx.queue.ops.filter((op) => op.habitId === 'habit-a')
  assert.equal(kept[0].status, 'paused')
  assert.equal(kept[0].pauseReason, 'baseline_unknown')
  assert.equal(kept.some((op) => op.operationId === second.operationId), true)
  assert.equal(puts(ctx.calls).length, 0)
  state.failAudit = false
  await ctx.queue.recheck(first.operationId)
  assert.equal(ctx.queue.outcomeOf(first.operationId)?.status, 'confirmed')
  assert.equal(puts(ctx.calls).length, 2)
})

test('每日多次中间进度独立发送到服务器且未达目标不算正式完成', async (t) => {
  const ctx = await session(t, defaultHandler)
  persistItemSettings('habit', 'habit-m', { progress: {}, frequency: { type: 'daily', n: 3 } })
  const first = ctx.queue.enqueue({
    habitId: 'habit-m', day, intent: { kind: 'relative', delta: 1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: false,
  })
  assert.equal(await first.settled, 'confirmed')
  assert.equal(puts(ctx.calls).length, 1)
  assert.equal(puts(ctx.calls)[0].body.completed, false)
  assert.equal(puts(ctx.calls)[0].body.value, 1)
  assert.equal(puts(ctx.calls)[0].body.expected_revision, 0)
  assert.equal(ctx.queue.confirmed['1|habit-m|' + day]?.completed, false)
  assert.equal(itemSettings('habit', 'habit-m').progress[day], 1)
  const second = ctx.queue.enqueue({
    habitId: 'habit-m', day, intent: { kind: 'relative', delta: 1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: false,
  })
  assert.equal(await second.settled, 'confirmed')
  assert.equal(puts(ctx.calls)[1].body.value, 2)
  assert.equal(puts(ctx.calls)[1].body.expected_revision, 1)
  const third = ctx.queue.enqueue({
    habitId: 'habit-m', day, intent: { kind: 'relative', delta: 1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: false,
  })
  assert.equal(await third.settled, 'confirmed')
  assert.equal(puts(ctx.calls).length, 3)
  assert.equal(puts(ctx.calls)[2].body.completed, true)
  assert.equal(puts(ctx.calls)[2].body.value, 3)
  assert.equal(ctx.queue.confirmed['1|habit-m|' + day]?.completed, true)
})

test('持续量撤销前值在刷新后仍能恢复', async (t) => {
  const ctx = await session(t, defaultHandler)
  persistItemSettings('habit', 'habit-amt', {
    habit_type: 'amount', dailyTarget: 10, progress: { [day]: 4 },
  })
  const done = ctx.queue.enqueue({
    habitId: 'habit-amt', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'amount', dailyN: 1, dailyTarget: 10, observedCompleted: false, recordedVal: 4,
  })
  assert.equal(await done.settled, 'confirmed')
  assert.equal(itemSettings('habit', 'habit-amt').progress[day], 10)
  const saved = ctx.storage.get('lifeos.web.habit-day-queue.v1.1')
  assert.match(saved, /"habit-amt\|2026-12-22":4/)

  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  bindItemSettings(1)
  const restored = useHabitDayQueue(pinia)
  const undo = restored.enqueue({
    habitId: 'habit-amt', day, intent: { kind: 'relative_set_completed', completed: false },
    habitKind: 'amount', dailyN: 1, dailyTarget: 10, observedCompleted: true,
  })
  assert.equal(await undo.settled, 'confirmed')
  assert.equal(itemSettings('habit', 'habit-amt').progress[day], 4)
  disposePinia(pinia)
})

test('Core 打卡回执可供管理弹窗展示，刷新后仍在', async (t) => {
  const ctx = await session(t, defaultHandler)
  const first = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(await first.settled, 'confirmed')
  const shown = ctx.queue.lastReceipt('habit-a', day)
  assert.equal(shown?.operation_id, first.operationId)
  assert.equal(shown?.released_source_ids.length, 1)
  assert.equal(shown?.sources[0].kind, 'manual')

  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const restored = useHabitDayQueue(pinia)
  assert.equal(restored.lastReceipt('habit-a', day)?.operation_id, first.operationId)
  disposePinia(pinia)
})

test('切换账号后不混用其他账号的队列', async (t) => {
  const ctx = await session(t, defaultHandler)
  const first = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(first.ok, true)
  await first.settled
  const userOne = ctx.storage.get('lifeos.web.habit-day-queue.v1.1')
  await ctx.auth.logout()
  await ctx.auth.login('second', 'password')
  assert.equal(ctx.auth.user?.id, 2)
  assert.equal(ctx.queue.ops.some((op) => op.userId === 1), false)
  assert.equal(ctx.queue.lastReceipt('habit-a', day), undefined)
  const other = ctx.queue.enqueue({
    habitId: 'habit-b', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(other.ok, true)
  await other.settled
  assert.equal(ctx.storage.get('lifeos.web.habit-day-queue.v1.1'), userOne)
  const userTwo = ctx.storage.get('lifeos.web.habit-day-queue.v1.2')
  assert.equal(typeof userTwo, 'string')
  assert.equal(userTwo.includes('habit-a') && !userTwo.includes('habit-b'), false)
  assert.match(userTwo, /habit-b/)
  assert.doesNotMatch(userTwo, /habit-a/)
})

test('损坏队列保留原文，写盘失败不发送', async (t) => {
  const ctx = await session(t, defaultHandler)
  const raw = '{"version":1,"ops":"bad"}'
  ctx.storage.set('lifeos.web.habit-day-queue.v1.1', raw)
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const restored = useHabitDayQueue(pinia)
  assert.match(restored.storageProblem, /没有清空/)
  const blocked = restored.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(blocked.ok, false)
  assert.equal(ctx.storage.get('lifeos.web.habit-day-queue.v1.1'), raw)
  disposePinia(pinia)

  const fresh = await session(t, defaultHandler)
  const originalSet = fresh.local.setItem
  fresh.local.setItem = () => { throw new Error('quota') }
  const failed = fresh.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  fresh.local.setItem = originalSet
  assert.equal(failed.ok, false)
  assert.match(failed.message, /没有排队，也没有发送/)
  assert.equal(fresh.queue.ops.length, 0)
  assert.equal(puts(fresh.calls).length, 0)
})

test('发送中切换账号，迟到结果不写入新账号队列', async (t) => {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const ctx = await session(t, async (path, method, body, state) => {
    if (method === 'PUT' && path.includes('/checkins/')) await gate
    return defaultHandler(path, method, body, state)
  })
  const first = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(first.ok, true)
  const start = Date.now()
  while (Date.now() - start < 1000 && !puts(ctx.calls).length) await new Promise((resolve) => setTimeout(resolve, 10))
  assert.equal(puts(ctx.calls).length, 1)
  const before = ctx.storage.get('lifeos.web.habit-day-queue.v1.1')
  assert.match(before, /sending/)
  await ctx.auth.logout()
  await ctx.auth.login('second', 'password')
  assert.equal(ctx.auth.user?.id, 2)
  release()
  await new Promise((resolve) => setTimeout(resolve, 40))
  assert.equal(ctx.storage.get('lifeos.web.habit-day-queue.v1.1'), before)
  const secondStore = ctx.storage.get('lifeos.web.habit-day-queue.v1.2')
  assert.equal(secondStore == null || !secondStore.includes(first.operationId), true)
  assert.equal(ctx.queue.ops.some((op) => op.operationId === first.operationId), false)
  assert.equal(ctx.queue.lastReceipt('habit-a', day), undefined)
})
