import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { readFile } from 'node:fs/promises'
import { createPinia, disposePinia } from 'pinia'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const src = join(root, 'src')
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-dashboard-checkin-')),
  resolve: { alias: { '@': src } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
})
after(() => vite.close())

const { useAuthStore } = await vite.ssrLoadModule('/src/stores/auth.ts')
const { useOperationRecovery } = await vite.ssrLoadModule('/src/stores/operationRecovery.ts')
const { useVersionedWorkspace } = await vite.ssrLoadModule('/src/stores/versionedWorkspace.ts')
const { setApiSessionProvider } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
const { confirmedManualCheckin } = await vite.ssrLoadModule('/src/utils/checkinConfirmation.ts')
const { useHabitCheckin } = await vite.ssrLoadModule('/src/composables/useHabitCheckin.ts')
const { itemSettings, persistItemSettings } = await vite.ssrLoadModule('/src/stores/itemSettings.ts')

const day = '2026-11-19'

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

function session(t, handleRequest) {
  const storage = new Map()
  const intents = new Map()
  const originalFetch = globalThis.fetch
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value),
    removeItem: (key) => storage.delete(key),
  } })
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    getItem: (key) => intents.get(key) ?? null,
    setItem: (key, value) => intents.set(key, value),
    removeItem: (key) => intents.delete(key),
  } })
  const calls = []
  globalThis.fetch = (url, options = {}) => {
    const body = options.body ? JSON.parse(options.body) : undefined
    if (url === '/api/auth/login') {
      return Promise.resolve(Response.json({
        token_type: 'bearer', access_token: jwt(1), user: { id: 1, username: 'first', nickname: 'first' },
      }))
    }
    calls.push({ url: String(url), method: options.method, body })
    return Promise.resolve(handleRequest(String(url), options.method, body))
  }
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  t.after(() => {
    disposePinia(pinia)
    setApiSessionProvider(() => null)
    globalThis.fetch = originalFetch
    if (storageDescriptor) Object.defineProperty(globalThis, 'localStorage', storageDescriptor)
    else delete globalThis.localStorage
  })
  return { auth, pinia, calls }
}

async function dashboardResult(workspace, recovery, id, completed, operationId = crypto.randomUUID()) {
  await workspace.checkin(id, day, completed, operationId)
  return confirmedManualCheckin(recovery.state, operationId, id, day, completed)
}

test('总览 core 打卡只在本次回执确认后返回成功', async () => {
  // B1 后总览不再直接调用 workspace.checkin，而是经共用队列按本次操作回执判定。
  const source = await readFile(join(src, 'views/DashboardView.vue'), 'utf8')
  const queue = await readFile(join(src, 'stores/habitDayQueue.ts'), 'utf8')
  assert.match(source, /useHabitCheckin\(/)
  assert.doesNotMatch(source, /workspace\.checkin/)
  assert.doesNotMatch(source, /recovery\.state/)
  assert.match(queue, /confirmedManualCheckin\(receipt, snapshot\.body\.operation_id \?\? op\.operationId, op\.habitId, op\.day,/)
})

test('正常打卡成功', async (t) => {
  const { auth, pinia } = session(t, (_url, _method, body) => Response.json(receipt(body.operation_id, 'habit-a', body.completed)))
  await auth.login('first', 'password')
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  assert.equal(await dashboardResult(workspace, recovery, 'habit-a', true), true)
  assert.equal(recovery.state.kind, 'confirmed')
})

test('重复打卡在后端确认时成功，冲突时不成功', async (t) => {
  let count = 0
  const { auth, pinia } = session(t, (_url, _method, body) => {
    count += 1
    if (count === 1) return Response.json(receipt(body.operation_id, 'habit-a', true))
    return Response.json({ detail: '已经打卡' }, { status: 409 })
  })
  await auth.login('first', 'password')
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  assert.equal(await dashboardResult(workspace, recovery, 'habit-a', true), true)
  assert.equal(await dashboardResult(workspace, recovery, 'habit-a', true), false)
  assert.equal(recovery.state.kind, 'rejected')
})

test('409 冲突不得伪装为成功', async (t) => {
  const { auth, pinia } = session(t, () => Response.json({ detail: '冲突' }, { status: 409 }))
  await auth.login('first', 'password')
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  assert.equal(await dashboardResult(workspace, recovery, 'habit-a', true), false)
  assert.equal(recovery.state.kind, 'rejected')
})

test('网络异常不得伪装为成功', async (t) => {
  const { auth, pinia } = session(t, (url) => {
    if (url.includes('/operations/')) return Response.json({ detail: '操作不存在' }, { status: 404 })
    throw new TypeError('offline')
  })
  await auth.login('first', 'password')
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  assert.equal(await dashboardResult(workspace, recovery, 'habit-a', true), false)
  assert.notEqual(recovery.state.kind, 'confirmed')
})

test('请求尚未发出时不得沿用上一次成功回执', async (t) => {
  const { auth, pinia, calls } = session(t, (_url, _method, body) => Response.json(receipt(body.operation_id, 'habit-a', true)))
  await auth.login('first', 'password')
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  const firstId = crypto.randomUUID()
  assert.equal(await dashboardResult(workspace, recovery, 'habit-a', true, firstId), true)
  const sent = calls.filter((call) => call.url.includes('/checkins/')).length
  await auth.logout?.()
  const nextId = crypto.randomUUID()
  await workspace.checkin('habit-a', day, true, nextId)
  assert.equal(calls.filter((call) => call.url.includes('/checkins/')).length, sent)
  assert.equal(confirmedManualCheckin(recovery.state, nextId, 'habit-a', day, true), false)
})

test('连续操作多个习惯时，未发出的后一次不算成功', async (t) => {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const { auth, pinia, calls } = session(t, async (_url, _method, body) => {
    await gate
    return Response.json(receipt(body.operation_id, body && 'habit'))
  })
  await auth.login('first', 'password')
  globalThis.fetch = ((original) => async (url, options = {}) => {
    const body = options.body ? JSON.parse(options.body) : undefined
    if (url === '/api/auth/login') return original(url, options)
    if (String(url).includes('/checkins/')) {
      calls.push({ url: String(url), method: options.method, body })
      await gate
      const habitId = String(url).includes('habit-b') ? 'habit-b' : 'habit-a'
      return Response.json(receipt(body.operation_id, habitId, body.completed))
    }
    return original(url, options)
  })(globalThis.fetch)
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  const firstId = crypto.randomUUID()
  const first = workspace.checkin('habit-a', day, true, firstId)
  await new Promise((resolve) => setTimeout(resolve, 20))
  const secondId = crypto.randomUUID()
  await workspace.checkin('habit-b', day, true, secondId)
  assert.equal(calls.filter((call) => call.url.includes('/checkins/')).length, 1)
  assert.equal(confirmedManualCheckin(recovery.state, secondId, 'habit-b', day, true), false)
  release()
  await first
  assert.equal(confirmedManualCheckin(recovery.state, firstId, 'habit-a', day, true), true)
  assert.equal(confirmedManualCheckin(recovery.state, secondId, 'habit-b', day, true), false)
})

test('后端失败后本地统计不发生错误增长', async (t) => {
  const { auth, pinia } = session(t, () => Response.json({ detail: '冲突' }, { status: 409 }))
  await auth.login('first', 'password')
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  persistItemSettings('habit', 'habit-a', { progress: {} })
  const toasts = []
  const checkin = useHabitCheckin(
    (id, _date, completed) => dashboardResult(workspace, recovery, id, completed),
    (msg) => toasts.push(msg),
  )
  await checkin.toggle({
    id: 'habit-a',
    name: '晨间阅读',
    date: day,
    completed: false,
    derived: { state: 'pending', offSchedule: false, recorded: false, todayVal: 0, streakText: '' },
  })
  assert.equal(itemSettings('habit', 'habit-a').progress[day], undefined)
  assert.equal(toasts.some((msg) => String(msg).includes('打卡成功')), false)
})

test('请求超时不得伪装为成功', async (t) => {
  const { auth, pinia } = session(t, (url) => {
    if (url.includes('/operations/')) return Response.json({ detail: '操作不存在' }, { status: 404 })
    const error = new Error('The operation was aborted due to timeout')
    error.name = 'TimeoutError'
    throw error
  })
  await auth.login('first', 'password')
  const workspace = useVersionedWorkspace(pinia)
  const recovery = useOperationRecovery(pinia)
  assert.equal(await dashboardResult(workspace, recovery, 'habit-a', true), false)
  assert.notEqual(recovery.state.kind, 'confirmed')
})
