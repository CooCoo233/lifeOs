import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createPinia, disposePinia } from 'pinia'
import { createServer } from 'vite'

process.env.VITE_LIFEOS_F3_MODE = 'core'

const root = fileURLToPath(new URL('../', import.meta.url))
const src = join(root, 'src')
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-b2b5-')),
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
const { bindItemSettings, persistItemSettings } = await vite.ssrLoadModule('/src/stores/itemSettings.ts')
const {
  clearCelebrateTracking, peekCelebrateEvents, reportConfirmedAllDone, setCelebrateBaseline, takeCelebrateEvent,
} = await vite.ssrLoadModule('/src/utils/celebrateEvents.ts')
const { nextCelebrateLevel, CELEBRATE_WINDOW_MS } = await vite.ssrLoadModule('/src/utils/celebrate.ts')

const day = '2026-12-23'

function jwt(id) {
  const claims = Buffer.from(JSON.stringify({ sub: String(id), exp: Math.floor(Date.now() / 1000) + 600, serial: 0 })).toString('base64url')
  return 'header.' + claims + '.signature'
}

function habitFromUrl(url) {
  const match = String(url).match(/habits\/([^/]+)\/checkins\//)
  return match ? decodeURIComponent(match[1]) : ''
}

function receipt(operationId, habitId, completed, extra = {}) {
  const revision = extra.revision ?? 1
  const value = extra.value ?? null
  const state = extra.state ?? (completed ? 'actual' : 'missed')
  const checkin = { habitId, date: day, completed, state, value, revision, created_at: null, updated_at: null }
  return {
    operation_id: operationId, business_date: day, checkin, sources: [], released_source_ids: [],
    replayed: Boolean(extra.replayed),
    current: { habitId, date: day, completed, state, value, revision, exists: true },
  }
}

async function session(t, handler) {
  const storage = new Map()
  const originalFetch = globalThis.fetch
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => { storage.set(key, String(value)) },
      removeItem: (key) => { storage.delete(key) },
    },
  })
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    value: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  })
  const calls = []
  const server = new Map()
  const receipts = new Map()
  globalThis.fetch = async (url, options = {}) => {
    const path = String(url)
    const body = options.body ? JSON.parse(options.body) : undefined
    if (path === '/api/auth/login') {
      return Response.json({
        token_type: 'bearer', access_token: jwt(1), user: { id: 1, username: 'first', nickname: 'first' },
      })
    }
    calls.push({ url: path, method: options.method ?? 'GET', body })
    return handler(path, options.method ?? 'GET', body, { calls, server, storage, receipts })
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
    clearCelebrateTracking()
  })
  return { auth, pinia, queue, calls, server, storage, receipts }
}

function defaultHandler(path, method, body, ctx) {
  if (path.includes('/operations/')) {
    const id = decodeURIComponent(path.split('/operations/')[1])
    const saved = ctx.receipts.get(id)
    if (saved) return Response.json(saved)
    return Response.json({ detail: '操作不存在' }, { status: 404 })
  }
  if (path.includes('/checkins') && method === 'GET' && !path.includes('/checkins/')) {
    return Response.json([...ctx.server.entries()].map(([habitId, row]) => ({
      habitId, date: day, completed: row.completed, state: row.state, value: row.value, revision: row.revision,
      created_at: null, updated_at: null,
    })))
  }
  if (path.includes('/checkins/') && method === 'PUT') {
    const habitId = habitFromUrl(path)
    if (body?.expected_revision === undefined || body?.expected_revision === null) {
      return Response.json({ detail: { code: 'expected_revision_required', current: { habitId, date: day, completed: false, state: null, value: null, revision: 0, exists: false } } }, { status: 422 })
    }
    const prev = ctx.server.get(habitId)
    const prevRev = prev ? prev.revision : 0
    if (body.expected_revision !== prevRev) {
      return Response.json({
        detail: {
          code: 'revision_conflict',
          message: '版本冲突',
          current: {
            habitId, date: day,
            completed: Boolean(prev?.completed),
            state: prev?.state ?? null,
            value: prev?.value ?? null,
            revision: prevRev,
            exists: Boolean(prev),
          },
        },
      }, { status: 409 })
    }
    const completed = Boolean(body.completed)
    const value = body.value ?? (completed ? 1 : 0)
    const state = body.state ?? (completed ? 'actual' : (value > 0 ? 'expected' : 'missed'))
    const revision = prevRev + 1
    ctx.server.set(habitId, { completed, revision, value, state })
    const payload = receipt(body.operation_id, habitId, completed, { revision, value, state })
    ctx.receipts.set(body.operation_id, payload)
    if (path.includes('/api/v2/')) return Response.json(payload)
    return Response.json({ habitId, date: day, completed, state, value, revision, created_at: null, updated_at: null })
  }
  return Response.json([])
}

function puts(calls) {
  return calls.filter((call) => call.method === 'PUT' && call.url.includes('/checkins/'))
}

test('B2/B3 发送时绑定 expected_revision，中间进度带 value', async (t) => {
  const ctx = await session(t, defaultHandler)
  persistItemSettings('habit', 'habit-m', { progress: {}, frequency: { type: 'daily', n: 3 } })
  const first = ctx.queue.enqueue({
    habitId: 'habit-m', day, intent: { kind: 'relative', delta: 1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: false,
  })
  assert.equal(await first.settled, 'confirmed')
  assert.equal(puts(ctx.calls)[0].body.expected_revision, 0)
  assert.equal(puts(ctx.calls)[0].body.value, 1)
  assert.equal(puts(ctx.calls)[0].body.completed, false)
  assert.equal(ctx.queue.confirmed['1|habit-m|' + day].revision, 1)
})

test('B3 revision 冲突后按服务器状态重算并保留后续操作', async (t) => {
  let forceConflict = true
  const ctx = await session(t, (path, method, body, state) => {
    if (forceConflict && method === 'PUT' && path.includes('/checkins/') && body?.expected_revision === 0) {
      forceConflict = false
      state.server.set('habit-a', { completed: false, revision: 2, value: 0, state: 'missed' })
      return Response.json({
        detail: {
          code: 'revision_conflict',
          message: '版本冲突',
          current: { habitId: 'habit-a', date: day, completed: false, state: 'missed', value: 0, revision: 2, exists: true },
        },
      }, { status: 409 })
    }
    return defaultHandler(path, method, body, state)
  })
  const first = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  const second = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: false },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(await first.settled, 'confirmed')
  assert.equal(await second.settled, 'confirmed')
  const bodies = puts(ctx.calls).map((call) => call.body)
  assert.equal(bodies[0].expected_revision, 0)
  assert.ok(bodies.some((body) => body.expected_revision === 2 && body.completed === true))
})

test('B2 超目标暂停且不封顶', async (t) => {
  const ctx = await session(t, defaultHandler)
  ctx.server.set('habit-m', { completed: true, revision: 1, value: 3, state: 'actual' })
  persistItemSettings('habit', 'habit-m', { progress: { [day]: 3 }, frequency: { type: 'daily', n: 3 } })
  ctx.queue.noteServerState('habit-m', day, true, { revision: 1, value: 3, state: 'actual', exists: true })
  const over = ctx.queue.enqueue({
    habitId: 'habit-m', day, intent: { kind: 'relative', delta: 1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: true,
  })
  assert.equal(await over.settled, 'paused')
  assert.equal(ctx.queue.outcomeOf(over.operationId)?.pauseReason, 'count_exceeds_target')
  assert.equal(puts(ctx.calls).length, 0)
})

test('B5 彩蛋只在确认全勤边沿触发，同操作不重复计数', () => {
  clearCelebrateTracking()
  setCelebrateBaseline(1, day, false)
  reportConfirmedAllDone({ userId: 1, day, allDone: true, operationId: 'op-1' })
  reportConfirmedAllDone({ userId: 1, day, allDone: true, operationId: 'op-1' })
  assert.equal(peekCelebrateEvents().length, 1)
  assert.equal(takeCelebrateEvent()?.sourceOperationId, 'op-1')
  assert.equal(peekCelebrateEvents().length, 0)
  reportConfirmedAllDone({ userId: 1, day, allDone: false, operationId: 'op-2' })
  reportConfirmedAllDone({ userId: 1, day, allDone: true, operationId: 'op-3' })
  assert.equal(peekCelebrateEvents().length, 1)
  assert.equal(peekCelebrateEvents()[0].sourceOperationId, 'op-3')
})

test('B5 首次加载已是全勤不播放', () => {
  clearCelebrateTracking()
  setCelebrateBaseline(1, day, true)
  reportConfirmedAllDone({ userId: 1, day, allDone: true, operationId: 'op-x' })
  assert.equal(peekCelebrateEvents().length, 0)
})

test('B5 120 秒窗口按事件发生时间计算', () => {
  const first = nextCelebrateLevel(0, 0, 1000)
  assert.equal(first.level, 1)
  const second = nextCelebrateLevel(first.count, first.lastAt, first.lastAt + CELEBRATE_WINDOW_MS - 1)
  assert.equal(second.level, 2)
  const reset = nextCelebrateLevel(second.count, second.lastAt, second.lastAt + CELEBRATE_WINDOW_MS + 1)
  assert.equal(reset.level, 1)
})

test('B5 occurredAt 倒退时不计入同一 120 秒窗口', () => {
  const first = nextCelebrateLevel(0, 0, 5_000)
  assert.equal(first.level, 1)
  const backward = nextCelebrateLevel(first.count, first.lastAt, first.lastAt - 1)
  assert.equal(backward.level, 1)
  assert.equal(backward.count, 1)
  assert.equal(backward.lastAt, first.lastAt - 1)
})

test('B2 持续量精确编辑以绝对数值提交服务器，部分进度不改成完成', async (t) => {
  const ctx = await session(t, defaultHandler)
  persistItemSettings('habit', 'habit-amt', { progress: { [day]: 1 }, habit_type: 'amount', dailyTarget: 5 })
  const saved = ctx.queue.recordAbsoluteIntent({
    habitId: 'habit-amt', day, value: 2.5,
    habitKind: 'amount', dailyN: 1, dailyTarget: 5, observedCompleted: false,
  })
  assert.equal(await saved.settled, 'confirmed')
  const body = puts(ctx.calls)[0].body
  assert.equal(body.value, 2.5)
  assert.equal(body.completed, false)
  assert.equal(body.state, 'expected')
  assert.equal(typeof body.expected_revision, 'number')
  assert.equal(typeof body.operation_id, 'string')
  assert.equal(ctx.queue.confirmed['1|habit-amt|' + day].value, 2.5)
})

test('B2 编辑保存今日完成量时提交绝对数值，完成状态不变也发送', async () => {
  const { applyHabitFormExtras } = await vite.ssrLoadModule('/src/composables/habitFormExtras.ts')
  const calls = []
  const ok = await applyHabitFormExtras({
    date: day,
    completed: false,
    current: {
      expectMode: 'long', skipDates: [], multi: true, dailyTarget: 5, unit: '千米',
      remind: '', icon: 'default', note: '', marks: {}, progress: { [day]: 1 },
      frequency: { type: 'daily', n: 1 }, habit_type: 'amount',
    },
    extras: {
      settings: { dailyTarget: 5, habit_type: 'amount' },
      todayVal: 2.5, todayTouched: true, markTouched: false,
    },
    waitFresh: async () => { calls.push('waitFresh'); return true },
    checkin: async (completed) => { calls.push('checkin:' + completed); return true },
    absolute: async (value) => { calls.push('absolute:' + value); return true },
    persist: () => {},
    notify: { success: () => {}, error: () => {} },
  })
  assert.equal(ok, true)
  assert.deepEqual(calls, ['waitFresh', 'absolute:2.5'])
})
