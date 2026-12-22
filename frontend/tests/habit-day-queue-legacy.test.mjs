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
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-habit-day-queue-legacy-')),
  resolve: { alias: { '@': join(root, 'src') } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
  define: { 'import.meta.env.VITE_LIFEOS_F3_MODE': JSON.stringify('legacy') },
})
after(() => vite.close())

const { useAuthStore } = await vite.ssrLoadModule('/src/stores/auth.ts')
const { setApiSessionProvider } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
const { useHabitDayQueue } = await vite.ssrLoadModule('/src/stores/habitDayQueue.ts')
const { canWriteF3 } = await vite.ssrLoadModule('/src/config/api.ts')

const day = '2026-12-22'

function jwt(id) {
  const claims = Buffer.from(JSON.stringify({ sub: String(id), exp: Math.floor(Date.now() / 1000) + 600, serial: 0 })).toString('base64url')
  return `header.${claims}.signature`
}

test('Legacy 超时不会盲目重发', async (t) => {
  assert.equal(canWriteF3, false)
  const storage = new Map()
  const originalFetch = globalThis.fetch
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
  } })
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    getItem: () => null, setItem: () => {}, removeItem: () => {},
  } })
  const calls = []
  globalThis.fetch = async (url, options = {}) => {
    const path = String(url)
    if (path === '/api/auth/login') {
      return Response.json({
        token_type: 'bearer', access_token: jwt(1), user: { id: 1, username: 'first', nickname: 'first' },
      })
    }
    calls.push({ url: path, method: options.method ?? 'GET', body: options.body ? JSON.parse(options.body) : undefined })
    if ((options.method ?? 'GET') === 'PUT' && path.includes('/checkins/')) {
      const error = new Error('The operation was aborted due to timeout')
      error.name = 'TimeoutError'
      throw error
    }
    if (path.includes('/checkins')) {
      return Response.json([{ habitId: 'habit-a', date: day, completed: true, created_at: null, updated_at: null }])
    }
    return Response.json([])
  }
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const queue = useHabitDayQueue(pinia)
  t.after(() => {
    disposePinia(pinia)
    setApiSessionProvider(() => null)
    globalThis.fetch = originalFetch
    if (storageDescriptor) Object.defineProperty(globalThis, 'localStorage', storageDescriptor)
    else delete globalThis.localStorage
  })

  const result = queue.enqueue({
    habitId: 'habit-a', day,
    intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(result.ok, true)
  const settledStatus = await result.settled
  assert.equal(settledStatus, 'unknown')
  const puts = () => calls.filter((call) => call.method === 'PUT' && call.url.includes('/checkins/'))
  assert.equal(puts().length, 1)
  assert.equal(puts()[0].url.includes('/api/v2/'), false)
  assert.equal(puts()[0].body.operation_id, result.operationId)
  // 夹具 GET audit 恒返回已有完成行且无 revision 字段，队列按约定读成 revision=1。
  assert.equal(puts()[0].body.expected_revision, 1)
  const kept = queue.ops.find((op) => op.operationId === result.operationId)
  assert.equal(kept?.status, 'unknown')
  await queue.recheck(result.operationId)
  assert.equal(puts().length, 1)
  assert.equal(queue.ops.find((op) => op.operationId === result.operationId)?.status, 'unknown')
})

test('Legacy 刷新时 sending 不会盲目重发', async (t) => {
  const storage = new Map()
  const originalFetch = globalThis.fetch
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
  } })
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    getItem: () => null, setItem: () => {}, removeItem: () => {},
  } })
  const opId = '33333333-3333-4333-8333-333333333333'
  storage.set('lifeos.web.habit-day-queue.v1.1', JSON.stringify({
    version: 1,
    ops: [{
      operationId: opId, userId: 1, habitId: 'habit-a', day, seq: 1,
      intent: { kind: 'relative_set_completed', completed: true },
      habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
      sendSnapshot: {
        mode: 'legacy', targetCompleted: true, targetValue: null, localOnly: false,
        body: { completed: true }, expectedRevision: null,
      },
      status: 'sending', createdAt: 1,
    }],
  }))
  const calls = []
  globalThis.fetch = async (url, options = {}) => {
    const path = String(url)
    if (path === '/api/auth/login') {
      return Response.json({
        token_type: 'bearer', access_token: jwt(1), user: { id: 1, username: 'first', nickname: 'first' },
      })
    }
    calls.push({ url: path, method: options.method ?? 'GET' })
    if (path.includes('/checkins')) {
      return Response.json([{ habitId: 'habit-a', date: day, completed: false, created_at: null, updated_at: null }])
    }
    return Response.json([])
  }
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const queue = useHabitDayQueue(pinia)
  t.after(() => {
    disposePinia(pinia)
    setApiSessionProvider(() => null)
    globalThis.fetch = originalFetch
    if (storageDescriptor) Object.defineProperty(globalThis, 'localStorage', storageDescriptor)
    else delete globalThis.localStorage
  })
  const start = Date.now()
  while (Date.now() - start < 1000 && queue.ops.find((op) => op.operationId === opId)?.status !== 'unknown') {
    await new Promise((resolve) => setTimeout(resolve, 10))
  }
  assert.equal(queue.ops.find((op) => op.operationId === opId)?.status, 'unknown')
  assert.equal(calls.filter((call) => call.method === 'PUT').length, 0)
  assert.equal(storage.get('lifeos.web.habit-day-queue.v1.1').includes(opId), true)
})

test('Legacy 带 operation_id 时 PUT 响应损坏可通过操作查询确认', async (t) => {
  assert.equal(canWriteF3, false)
  const storage = new Map()
  const originalFetch = globalThis.fetch
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
  } })
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    getItem: () => null, setItem: () => {}, removeItem: () => {},
  } })
  const receipts = new Map()
  const calls = []
  globalThis.fetch = async (url, options = {}) => {
    const path = String(url)
    const method = options.method ?? 'GET'
    const body = options.body ? JSON.parse(options.body) : undefined
    if (path === '/api/auth/login') {
      return Response.json({
        token_type: 'bearer', access_token: jwt(1), user: { id: 1, username: 'first', nickname: 'first' },
      })
    }
    calls.push({ url: path, method, body })
    if (path.includes('/operations/')) {
      const id = decodeURIComponent(path.split('/operations/')[1])
      const saved = receipts.get(id)
      if (saved) return Response.json(saved)
      return Response.json({ detail: '操作不存在' }, { status: 404 })
    }
    if (method === 'PUT' && path.includes('/checkins/')) {
      const payload = {
        operation_id: body.operation_id,
        business_date: day,
        checkin: { habitId: 'habit-a', date: day, completed: true, state: 'actual', value: null, revision: 1 },
        sources: [],
        released_source_ids: [],
        current: { habitId: 'habit-a', date: day, completed: true, state: 'actual', value: null, revision: 1, exists: true },
      }
      receipts.set(body.operation_id, payload)
      return new Response('{ invalid JSON', { status: 200, headers: { 'Content-Type': 'application/json' } })
    }
    if (path.includes('/checkins')) {
      return Response.json([{
        habitId: 'habit-a', date: day, completed: true, state: 'actual', value: null, revision: 1,
        created_at: null, updated_at: null,
      }])
    }
    return Response.json([])
  }
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const queue = useHabitDayQueue(pinia)
  t.after(() => {
    disposePinia(pinia)
    setApiSessionProvider(() => null)
    globalThis.fetch = originalFetch
    if (storageDescriptor) Object.defineProperty(globalThis, 'localStorage', storageDescriptor)
    else delete globalThis.localStorage
  })

  const result = queue.enqueue({
    habitId: 'habit-a', day,
    intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
  })
  assert.equal(result.ok, true)
  assert.equal(await result.settled, 'confirmed')
  const puts = calls.filter((call) => call.method === 'PUT' && call.url.includes('/checkins/'))
  assert.equal(puts.length, 1)
  assert.equal(puts[0].body.operation_id, result.operationId)
  assert.equal(calls.some((call) => call.url.includes('/operations/' + result.operationId)), true)
  assert.equal(queue.ops.find((op) => op.operationId === result.operationId), undefined)
  assert.equal(queue.confirmed['1|habit-a|' + day]?.completed, true)
})

