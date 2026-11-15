import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createPinia, disposePinia } from 'pinia'
import { computed } from 'vue'
import { createServer } from 'vite'

const src = fileURLToPath(new URL('../src/', import.meta.url))
const vite = await createServer({
  configFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-test-')),
  resolve: { alias: { '@': src } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false },
  appType: 'custom',
})
after(() => vite.close())

const { useAppStore } = await vite.ssrLoadModule('/src/stores/app.ts')
const { useAuthStore } = await vite.ssrLoadModule('/src/stores/auth.ts')
const { useHabitsStore } = await vite.ssrLoadModule('/src/stores/habits.ts')
const { useHistorySnapshotsStore } = await vite.ssrLoadModule('/src/stores/historySnapshots.ts')
const { usePlansStore } = await vite.ssrLoadModule('/src/stores/plans.ts')
const { usePreferencesStore } = await vite.ssrLoadModule('/src/stores/preferences.ts')
const { useTasksStore } = await vite.ssrLoadModule('/src/stores/tasks.ts')
const { useDailyRecord } = await vite.ssrLoadModule('/src/composables/useDailyRecord.ts')
const { getMonthWeekLayout } = await vite.ssrLoadModule('/src/utils/date.ts')
const { setApiSessionProvider, tasksApi } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
const { guardWorkspaceRoute, safeWorkspaceRedirect } = await vite.ssrLoadModule('/src/router/workspaceGuard.ts')

function deferred() {
  let resolve
  const promise = new Promise((done) => { resolve = done })
  return { promise, resolve }
}

function loginResponse(username, cookie = false, serial = 0) {
  const id = username === 'first' ? 1 : 2
  return Response.json({
    token_type: 'bearer', access_token: testJwt(id, undefined, cookie ? String(id).repeat(32) : undefined, serial),
    user: { id, username, nickname: username },
  })
}

function testJwt(id, exp = Math.floor(Date.now() / 1000) + 60, sid, serial = 0) {
  const claims = Buffer.from(JSON.stringify({ sub: String(id), exp, sid, serial })).toString('base64url')
  return `header.${claims}.signature`
}

function workspace(t, handleRequest, { token, cookie = false, onLogin = loginResponse } = {}) {
  const storage = new Map(token ? [['lifeos.auth.session', JSON.stringify({ token })]] : [])
  const originalFetch = globalThis.fetch
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  const globals = new Map()
  function setGlobal(name, value) {
    globals.set(name, Object.getOwnPropertyDescriptor(globalThis, name))
    Object.defineProperty(globalThis, name, { configurable: true, value })
  }
  if (cookie) {
    let queue = Promise.resolve()
    setGlobal('window', {})
    setGlobal('navigator', { locks: {
      request: (_name, action) => {
        const next = queue.then(action)
        queue = next.catch(() => {})
        return next
      },
    } })
    setGlobal('BroadcastChannel', class { close() {} postMessage() {} })
  }
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value),
    removeItem: (key) => storage.delete(key),
  } })
  globalThis.fetch = (url, options) => {
    const body = options.body ? JSON.parse(options.body) : undefined
    if (url === '/api/auth/login') {
      return Promise.resolve(onLogin(body.username, cookie))
    }
    const token = options.headers.get('Authorization')?.split(' ')[1]
    const owner = token ? JSON.parse(Buffer.from(token.split('.')[1], 'base64url')).sub : null
    return Promise.resolve(handleRequest(url, options.method, body, owner))
  }
  const pinia = createPinia()
  const app = useAppStore(pinia)
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  t.after(() => {
    disposePinia(pinia)
    setApiSessionProvider(() => null)
    globalThis.fetch = originalFetch
    if (storageDescriptor) Object.defineProperty(globalThis, 'localStorage', storageDescriptor)
    else delete globalThis.localStorage
    for (const [name, descriptor] of globals) {
      if (descriptor) Object.defineProperty(globalThis, name, descriptor)
      else delete globalThis[name]
    }
  })
  return { app, auth, pinia }
}

test('plans use the authenticated API and PATCH explicitly clears a time', async (t) => {
  let date
  let plan
  const { app, auth, pinia } = workspace(t, (url, method, body, owner) => {
    assert.equal(owner, '1')
    if (method === 'GET') {
      assert.match(url, /^\/api\/plans\?start_date=.*-01&end_date=/)
      return Response.json([])
    }
    if (method === 'POST') {
      assert.deepEqual(body, { date, title: '计划', time: '08:30' })
      plan = { ...body, id: 'plan-1', done: false }
    } else if (method === 'PATCH') {
      assert.equal(url, '/api/plans/plan-1')
      if ('title' in body) assert.deepEqual(body, { title: '改名', time: null })
      else assert.deepEqual(body, { done: true })
      plan = { ...plan, ...body }
      if (plan.time === null) delete plan.time
    } else {
      assert.equal(method, 'DELETE')
      assert.equal(url, '/api/plans/plan-1')
      return new Response(null, { status: 204 })
    }
    return Response.json(plan)
  })
  date = app.currentDate
  const plans = usePlansStore(pinia)
  await auth.login('first', 'test', false)
  await plans.loadMonth(date)
  assert(await plans.addPlan(date, { title: '计划', time: '08:30' }))
  assert(await plans.updatePlan('plan-1', { title: '改名' }))
  assert(await plans.togglePlan('plan-1'))
  assert.deepEqual(plans.getPlansByDate(date), [{ id: 'plan-1', date, title: '改名', done: true }])
  assert(await plans.removePlan('plan-1'))
  assert.deepEqual(plans.getPlansByDate(date), [])
})

function taskResource(fields = {}) {
  const timestamp = '2026-11-11T01:00:00Z'
  return {
    id: 'task-1', title: '任务', due: null, note: null, priority: 'medium', status: 'todo',
    created_at: timestamp, updated_at: timestamp, ...fields,
  }
}

test('changing accounts discards old plan and task responses', async (t) => {
  const oldPlans = deferred()
  const oldTasks = deferred()
  const { app, auth, pinia } = workspace(t, (url, _method, _body, owner) => {
    if (owner !== '1') return Response.json([])
    return url === '/api/tasks' ? oldTasks.promise : oldPlans.promise
  })
  const plans = usePlansStore(pinia)
  const tasks = useTasksStore(pinia)
  await auth.login('first', 'test', false)
  const oldPlanLoad = plans.loadMonth(app.currentDate)
  const oldTaskLoad = tasks.fetchTasks()
  auth.logout()
  await auth.login('second', 'test', false)
  await Promise.all([plans.loadMonth(app.currentDate), tasks.fetchTasks()])
  oldPlans.resolve(Response.json([{ id: 'old', date: app.currentDate, title: '旧账号计划', done: false }]))
  oldTasks.resolve(Response.json([taskResource({ title: '账号一的任务' })]))
  await Promise.all([oldPlanLoad, oldTaskLoad])
  assert.deepEqual(plans.getPlansByDate(app.currentDate), [])
  assert.deepEqual(tasks.tasks, [])
  assert.equal(tasks.ready, true)
})

test('task edits, completion and deletion update daily records without changing a saved snapshot', async (t) => {
  let stored
  const { app, auth, pinia } = workspace(t, (url, method, body, owner) => {
    if (url.startsWith('/api/history/snapshots')) {
      if (method === 'GET') return Response.json({ detail: '没有快照' }, { status: 404 })
      assert.equal(owner, '1')
      assert.deepEqual(body, { date })
      const { id, title, due, priority, status } = stored
      return Response.json(snapshotResource(date, { tasks: [{ id, title, due, priority, status }] }), { status: 201 })
    }
    if (owner !== '1' || !url.startsWith('/api/tasks')) return Response.json([])
    if (method === 'GET') return Response.json(stored ? [stored] : [])
    if (method === 'POST') {
      assert.deepEqual(body, { title: '快照中的任务', due: date, note: null, priority: 'medium', status: 'todo' })
      stored = taskResource(body)
      return Response.json(stored, { status: 201 })
    }
    assert.equal(url, `/api/tasks/${stored.id}`)
    if (method === 'PATCH') {
      assert.deepEqual(body, [
        { title: '修改后的任务', note: '新备注' }, { status: 'done' }, { status: 'todo' }, { due: null, note: null },
      ][patchCount++])
      stored = { ...stored, ...body }
      return Response.json(stored)
    }
    assert.equal(method, 'DELETE')
    stored = undefined
    return new Response(null, { status: 204 })
  })
  let patchCount = 0
  const tasks = useTasksStore(pinia)
  const snapshots = useHistorySnapshotsStore(pinia)
  const daily = useDailyRecord()
  const date = app.currentDate
  const input = { title: '快照中的任务', due: date, priority: 'medium', status: 'todo' }

  await auth.login('first', 'test', false)
  await daily.loadRecord(date)
  assert(await tasks.addTask(input))
  const [task] = tasks.getTasksByDate(date)
  await snapshots.loadSnapshot(date)
  await snapshots.saveSnapshot(date)

  assert(await tasks.updateTask(task.id, { title: '修改后的任务', note: '新备注' }))
  assert(await tasks.toggleTask(task.id))
  assert.equal(daily.getDailyRecord(date).tasks[0].title, '修改后的任务')
  assert.equal(tasks.getDailySummary(date).done, 1)
  assert(await tasks.toggleTask(task.id))
  assert.equal(tasks.getDailySummary(date).done, 0)
  assert(await tasks.updateTask(task.id, { due: '', note: '' }))
  assert.equal(tasks.getDailySummary(date).total, 0)
  assert.equal(tasks.tasks[0].note, undefined)
  assert(await tasks.removeTask(task.id))
  assert.deepEqual(daily.getDailyRecord(date).tasks, [])

  await snapshots.saveSnapshot(date)
  assert.deepEqual(snapshots.getState(date).snapshot.record.tasks, [{ ...input, id: task.id }])
  app.setWeekStartsOn(0)
  assert.equal(app.weekStartsOn, 0)
  auth.logout()
  await auth.login('second', 'test', false)
  assert.equal(app.weekStartsOn, 1)
  assert.equal(snapshots.getState(date), undefined)
})

function snapshotResource(date, record = {}) {
  const empty = { done: 0, total: 0, rate: 0 }
  return {
    id: 'snapshot', date, created_at: '2026-11-12T04:00:00Z', schema_version: 1,
    record: { date, habits: [], plans: [], tasks: [], ...record },
    summary: { habits: empty, plans: empty, tasks: empty, overall: empty },
  }
}

test('snapshot reads stay scoped to date and session when the previous account responds late', async (t) => {
  const previous = deferred()
  const { auth, pinia } = workspace(t, (url, method, _body, owner) => {
    assert.equal(method, 'GET')
    if (owner === '1' && url.endsWith(firstDate)) return previous.promise
    return Response.json({}, { status: 404 })
  })
  const firstDate = '2024-11-15'
  const secondDate = '2024-11-16'
  const snapshots = useHistorySnapshotsStore(pinia)
  await auth.login('first', 'test', false)
  const old = snapshots.loadSnapshot(firstDate)
  await snapshots.loadSnapshot(secondDate)
  assert.equal(snapshots.getState(firstDate).kind, 'loading')
  assert.equal(snapshots.getState(secondDate).kind, 'missing')
  await auth.login('second', 'test', false)
  await snapshots.loadSnapshot(firstDate)
  previous.resolve(Response.json(snapshotResource(firstDate)))
  await old
  assert.equal(snapshots.getState(firstDate).kind, 'missing')
  assert.equal(snapshots.getState(secondDate), undefined)
})

test('a late successful task write cannot repopulate the next session or release its write lock', async (t) => {
  const old = deferred()
  const next = deferred()
  const { auth, pinia } = workspace(t, (url, method, _body, owner) => {
    assert.equal(url, '/api/tasks')
    return method === 'GET' ? Response.json([]) : owner === '1' ? old.promise : next.promise
  })
  const tasks = useTasksStore(pinia)
  const input = { title: '任务', priority: 'medium', status: 'todo' }
  await auth.login('first', 'test', false)
  await tasks.fetchTasks()
  const oldWrite = tasks.addTask(input)
  assert(tasks.writing)
  auth.logout()
  await auth.login('second', 'test', false)
  await tasks.fetchTasks()
  const nextWrite = tasks.addTask(input)
  old.resolve(Response.json(taskResource({ title: '旧账号的任务' }), { status: 201 }))
  assert.equal(await oldWrite, false)
  assert(tasks.writing)
  assert.deepEqual(tasks.tasks, [])
  next.resolve(Response.json(taskResource({ title: '当前账号的任务' }), { status: 201 }))
  assert(await nextWrite)
  assert.equal(tasks.tasks[0].title, '当前账号的任务')
  assert.equal(tasks.writing, false)
})

test('habit writes stay locked across callers and a later cancellation wins', async (t) => {
  const first = deferred()
  const writes = []
  const { app, auth, pinia } = workspace(t, (url, method, body) => {
    if (method === 'GET') return Response.json(url === '/api/habits'
      ? [{ id: 'habit-1', name: '习惯', createdAt: app.currentDate }]
      : [])
    writes.push(body.completed)
    if (writes.length === 1) return first.promise
    return Response.json({ habitId: 'habit-1', date: app.currentDate, completed: body.completed })
  })
  const habits = useHabitsStore(pinia)
  await auth.login('first', 'test', false)
  await habits.loadMonth(app.currentDate)
  const write = habits.toggleHabit('habit-1', app.currentDate)
  const anotherCaller = useHabitsStore(pinia)
  assert(anotherCaller.writing)
  assert.equal(await anotherCaller.toggleHabit('habit-1', app.currentDate), false)
  assert.deepEqual(writes, [true])
  first.resolve(Response.json({ habitId: 'habit-1', date: app.currentDate, completed: true }))
  assert(await write)
  assert(await anotherCaller.toggleHabit('habit-1', app.currentDate))
  assert.deepEqual(writes, [true, false])
  assert.equal(habits.isHabitCompletedOn('habit-1', app.currentDate), false)
})

test('daily data distinguishes request failure from an empty successful result and retries', async (t) => {
  let fail = true
  let planRequests = 0
  const { app, auth } = workspace(t, (url) => {
    if (url.startsWith('/api/plans')) planRequests += 1
    if (url.startsWith('/api/habits/checkins') && fail) return new Response(null, { status: 502 })
    return Response.json([])
  })
  const daily = useDailyRecord()
  await auth.login('first', 'test', false)
  assert.equal(daily.getLoadState(app.currentDate).ready, false)
  await daily.loadRecord(app.currentDate)
  assert.match(daily.getLoadState(app.currentDate).error, /习惯/)
  assert.equal(daily.getLoadState(app.currentDate).ready, false)
  fail = false
  await daily.loadRecord(app.currentDate)
  assert.deepEqual(daily.getLoadState(app.currentDate), { ready: true, error: undefined })
  assert.deepEqual(daily.getDailyRecord(app.currentDate).habits, [])
  assert.equal(planRequests, 1)
})

test('route guard waits for session verification and redirects guests', async () => {
  const restore = deferred()
  let active = false
  let decided = false
  const auth = {
    restoreSession: () => restore.promise,
    get isAuthenticated() { return active },
  }
  const workspacePaths = new Set(['/plans', '/dashboard'])
  const guard = (fullPath, access) => guardWorkspaceRoute({ fullPath, meta: { access } }, auth, workspacePaths)
  const access = guard('/plans?date=2026-11-11#detail', 'private').then((result) => { decided = true; return result })
  await Promise.resolve()
  assert.equal(decided, false)
  restore.resolve()
  assert.deepEqual(await access, { name: 'login', query: { redirect: '/plans?date=2026-11-11#detail' }, replace: true })
  assert.equal(await guard('/login', 'guest'), true)
  assert.equal(await guard('/register', 'guest'), true)
  active = true
  assert.equal(await guard('/plans', 'private'), undefined)
  assert.deepEqual(await guard('/login', 'guest'), { name: 'dashboard', replace: true })
  assert.deepEqual(await guard('/register', 'guest'), { name: 'dashboard', replace: true })
})

test('post-login targets only use an allowlisted workspace route', () => {
  const paths = new Set(['/tasks', '/history'])
  const target = '/tasks?search=note%20one#items'
  assert.equal(safeWorkspaceRedirect(target, paths), target)
  for (const input of [
    undefined, null, ['/tasks', '/history'], 'https://example.com/tasks', '//example.com', '/\\example.com',
    '/%2Fexample.com', '/login?redirect=/tasks', '/register', '/tasks/../login', '/tasks-extra',
    '/tasks?value=%GG', '/tasks\n#items',
  ]) {
    assert.equal(safeWorkspaceRedirect(input, paths), undefined, String(input))
  }
})

test('concurrent navigation shares the initial cookie refresh', async (t) => {
  const restore = deferred()
  let calls = 0
  const { auth } = workspace(t, (url) => {
    assert.equal(url, '/api/auth/refresh')
    calls += 1
    return restore.promise
  }, { cookie: true })
  const paths = new Set(['/tasks'])
  const inFlight = auth.restoreSession()
  const privateRoute = guardWorkspaceRoute({ fullPath: '/tasks', meta: { access: 'private' } }, auth, paths)
  const guestRoute = guardWorkspaceRoute({ fullPath: '/login', meta: { access: 'guest' } }, auth, paths)
  await Promise.resolve()
  assert.equal(calls, 1)
  assert.equal(auth.sessionId, null)
  assert.equal(auth.restoreStatus, 'checking')
  restore.resolve(loginResponse('first', true))
  await inFlight
  assert.equal(await privateRoute, undefined)
  assert.deepEqual(await guestRoute, { name: 'dashboard', replace: true })
  assert.equal(auth.username, 'first')
  assert.equal(calls, 1)
})

test('an unrelated 401 keeps the current session; a Bearer rejection clears it', async (t) => {
  let attempts = 0
  const { auth } = workspace(t, (url, method, _body, owner) => {
    assert.equal(url, '/api/tasks')
    assert.equal(method, 'GET')
    assert.equal(owner, '1')
    const headers = ++attempts === 1 ? {} : { 'WWW-Authenticate': 'Bearer' }
    return new Response(null, { status: 401, headers })
  })
  assert(await auth.login('first', 'test', true))
  const sessionId = auth.sessionId
  assert.equal(auth.user.id, 1)
  await assert.rejects(tasksApi.list(), { status: 401 })
  assert.equal(auth.sessionId, sessionId)
  assert.equal(auth.isAuthenticated, true)
  await assert.rejects(tasksApi.list(), { status: 401 })
  assert.equal(auth.isAuthenticated, false)
  assert.equal(auth.user, null)
  assert.equal(localStorage.getItem('lifeos.auth.session'), null)
})

test('a legacy stored JWT is removed without exchanging it for a session', async (t) => {
  const { auth } = workspace(t, () => assert.fail('unexpected API request'), { token: testJwt(1) })
  await auth.restoreSession()
  assert.equal(auth.isAuthenticated, false)
  assert.equal(localStorage.getItem('lifeos.auth.session'), null)
})

test('a temporary cookie restore failure avoids a navigation loop', async (t) => {
  let calls = 0
  const { auth } = workspace(t, () => {
    calls += 1
    return new Response(null, { status: 503 })
  }, { cookie: true })
  await auth.restoreSession()
  await auth.restoreSession()
  assert.equal(calls, 1)
  assert.equal(auth.restoreStatus, 'unavailable')
  assert.equal(auth.isAuthenticated, false)
  assert.equal(localStorage.getItem('lifeos.auth.session'), null)
})

test('an old restore completing first cannot establish an identity during an explicit login', async (t) => {
  const restore = deferred()
  const login = deferred()
  const { auth } = workspace(t, () => restore.promise, {
    cookie: true, onLogin: () => login.promise,
  })
  const restoring = auth.restoreSession()
  await Promise.resolve()
  const signingIn = auth.login('second', 'test', false)
  restore.resolve(loginResponse('first', true))
  await restoring
  assert.equal(auth.sessionId, null)
  assert.equal(localStorage.getItem('lifeos.auth.session'), null)
  login.resolve(loginResponse('second', true))
  assert(await signingIn)
  assert.equal(auth.username, 'second')
})

test('logout invalidates pending login and an old 401 cannot clear a later session', async (t) => {
  const oldLogin = deferred()
  let calls = 0
  const { auth } = workspace(t, () => assert.fail('unexpected API request'), {
    onLogin: (username) => ++calls === 1 ? oldLogin.promise : loginResponse(username),
  })
  const pending = auth.login('first', 'test', true)
  auth.logout()
  oldLogin.resolve(loginResponse('first'))
  assert.equal(await pending, false)
  assert.equal(auth.sessionId, null)
  assert.equal(localStorage.getItem('lifeos.auth.session'), null)
  assert(await auth.login('second', 'test', false))
  const previous = auth.sessionId
  const staleRequest = auth.getRequestSession()
  auth.logout()
  assert(await auth.login('second', 'test', true))
  assert.notEqual(auth.sessionId, previous)
  assert.equal(await staleRequest.renew(), null)
  staleRequest.invalidate()
  assert.equal(auth.username, 'second')
  assert.equal(localStorage.getItem('lifeos.auth.session'), null)
})

test('Bearer rejection retries once after refresh and keeps the business session identity', async (t) => {
  let requests = 0
  let refreshes = 0
  const { auth } = workspace(t, (url, method, body, owner) => {
    if (url === '/api/auth/refresh') {
      refreshes += 1
      assert.equal(method, 'POST')
      assert.equal(body.session_id, '1'.repeat(32))
      return loginResponse('first', true, refreshes)
    }
    assert.equal(owner, '1')
    requests += 1
    return requests === 2 ? Response.json([])
      : new Response(null, { status: 401, headers: { 'WWW-Authenticate': 'Bearer' } })
  }, { cookie: true })
  assert(await auth.login('first', 'test', false))
  const id = auth.sessionId
  const original = auth.accessToken
  await tasksApi.list()
  assert.equal(auth.sessionId, id)
  assert.notEqual(auth.accessToken, original)
  assert.equal(requests, 2)
  assert.equal(refreshes, 1)
  await assert.rejects(tasksApi.list(), { status: 401 })
  assert.equal(requests, 4)
  assert.equal(refreshes, 2)
  assert.equal(auth.isAuthenticated, false)
})

const preferencesPath = '/api/me/preferences'
const preferenceSavedAt = '2026-11-12T04:00:00Z'

function preferenceResponse(weekStart, updatedAt = null) {
  return Response.json({ week_start: weekStart, updated_at: updatedAt })
}

test('preferences waits for session restoration and distinguishes the server default from local fallback', async (t) => {
  const restore = deferred()
  const settings = deferred()
  let reads = 0
  const { auth, pinia } = workspace(t, (url, method, _body, owner) => {
    if (url === '/api/auth/refresh') return restore.promise
    assert.equal(url, preferencesPath)
    assert.equal(method, 'GET')
    assert.equal(owner, '1')
    reads += 1
    return settings.promise
  }, { cookie: true })
  const preferences = usePreferencesStore(pinia)
  const restoring = auth.restoreSession()
  assert.equal(await preferences.load(), false)
  assert.equal(reads, 0)
  assert.equal(preferences.weekStartsOn, 1)
  assert.equal(preferences.confirmed, null)
  assert.equal(preferences.loadState.kind, 'idle')

  restore.resolve(loginResponse('first', true))
  await restoring
  const first = preferences.load()
  const joined = preferences.reload()
  assert.equal(reads, 1)
  assert.equal(preferences.loadState.kind, 'loading')
  assert.equal(preferences.confirmed, null)
  settings.resolve(preferenceResponse(1))
  assert.deepEqual(await Promise.all([first, joined]), [true, true])
  assert.equal(preferences.loadState.kind, 'ready')
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 1, updatedAt: null })
  assert.equal(await preferences.load(), true)
  assert.equal(reads, 1)
})

test('preferences reads saved Sunday and applies only the server-confirmed PATCH result', async (t) => {
  const patch = deferred()
  let writes = 0
  const updatedAt = '2026-11-12T04:00:01.123456Z'
  const { auth, pinia } = workspace(t, (url, method, body, owner) => {
    assert.equal(url, preferencesPath)
    assert.equal(owner, '1')
    if (method === 'GET') return preferenceResponse(0, preferenceSavedAt)
    assert.equal(method, 'PATCH')
    assert.deepEqual(body, { week_start: 1 })
    writes += 1
    return patch.promise
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  await preferences.load()
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 0, updatedAt: preferenceSavedAt })

  const saving = preferences.saveWeekStart(1)
  assert.equal(preferences.saveState.kind, 'saving')
  assert.equal(preferences.weekStartsOn, 0)
  assert.equal(await preferences.saveWeekStart(0), false)
  assert.equal(await preferences.reload(), false)
  assert.equal(writes, 1)
  patch.resolve(preferenceResponse(1, updatedAt))
  assert.equal(await saving, true)
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 1, updatedAt })
  assert.equal(preferences.saveState.kind, 'saved')
})

test('preferences read failures retain a separate error state and can be reloaded', async (t) => {
  let reads = 0
  const { auth, pinia } = workspace(t, (url, method) => {
    assert.equal(url, preferencesPath)
    assert.equal(method, 'GET')
    if (++reads === 1) throw new TypeError('offline')
    return preferenceResponse(0, preferenceSavedAt)
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  assert.equal(await preferences.load(), false)
  assert.equal(preferences.loadState.kind, 'error')
  assert.match(preferences.loadState.message, /无法连接偏好服务/)
  assert.equal(preferences.confirmed, null)
  assert.equal(preferences.weekStartsOn, 1)
  assert.equal(await preferences.saveWeekStart(0), false)

  assert.equal(await preferences.reload(), true)
  assert.equal(preferences.loadState.kind, 'ready')
  assert.equal(preferences.weekStartsOn, 0)
  assert.equal(reads, 2)
})

test('preferences rejects malformed resource fields and a false default', async (t) => {
  const invalid = [
    { weekStartsOn: 1, updatedAt: null },
    { week_start: '1', updated_at: null },
    { week_start: 0, updated_at: null },
    { week_start: 1 },
    { week_start: 1, updated_at: '2026-11-12T12:00:00+08:00' },
    { week_start: 1, updated_at: '2026-11-12Z' },
    { week_start: 1, updated_at: '2026-02-30T04:00:00Z' },
  ]
  const { auth, pinia } = workspace(t, () => Response.json(invalid.shift()))
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  assert.equal(await preferences.load(), false)
  while (invalid.length > 0) {
    assert.equal(await preferences.reload(), false)
    assert.equal(preferences.loadState.kind, 'error')
    assert.equal(preferences.confirmed, null)
  }
})

test('preferences PATCH 422 preserves the previous value and error detail', async (t) => {
  let reads = 0
  const { auth, pinia } = workspace(t, (url, method) => {
    assert.equal(url, preferencesPath)
    if (method === 'GET') {
      reads += 1
      return preferenceResponse(0, preferenceSavedAt)
    }
    assert.equal(method, 'PATCH')
    return Response.json({ detail: '无效偏好' }, { status: 422 })
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  await preferences.load()
  assert.equal(await preferences.saveWeekStart(1), false)
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 0, updatedAt: preferenceSavedAt })
  assert.deepEqual(preferences.saveState, { kind: 'error', message: '无效偏好' })
  assert.equal(reads, 1)
})

test('preferences reads back an unknown PATCH result without replaying it', async (t) => {
  const verify = deferred()
  const checking = deferred()
  const calls = []
  const { auth, pinia } = workspace(t, (url, method, body) => {
    assert.equal(url, preferencesPath)
    calls.push(method)
    if (calls.length === 1) return preferenceResponse(1)
    if (method === 'PATCH') {
      assert.deepEqual(body, { week_start: 0 })
      throw new DOMException('timed out', 'TimeoutError')
    }
    checking.resolve()
    return verify.promise
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  await preferences.load()
  const saving = preferences.saveWeekStart(0)
  await checking.promise
  assert.equal(preferences.saveState.kind, 'checking')
  assert.equal(preferences.weekStartsOn, 1)
  assert.equal(await preferences.saveWeekStart(0), false)
  const reloading = preferences.reload()
  verify.resolve(preferenceResponse(0, preferenceSavedAt))
  assert.equal(await reloading, true)
  assert.equal(await saving, false)
  assert.deepEqual(calls, ['GET', 'PATCH', 'GET'])
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 0, updatedAt: preferenceSavedAt })
  assert.deepEqual(preferences.saveState, { kind: 'verified', requested: 0, matchesRequested: true })
})

test('preferences failed verification blocks retry until GET succeeds, and defaults are not saved writes', async (t) => {
  let reads = 0
  let writes = 0
  const { auth, pinia } = workspace(t, (_url, method) => {
    if (method === 'GET') {
      reads += 1
      if (reads === 1) return preferenceResponse(0, preferenceSavedAt)
      if (reads === 2) return Response.json({ detail: '读取暂不可用' }, { status: 503 })
      return preferenceResponse(1)
    }
    if (++writes === 1) throw new DOMException('timed out', 'TimeoutError')
    return preferenceResponse(1, preferenceSavedAt)
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  await preferences.load()
  assert.equal(await preferences.saveWeekStart(1), false)
  assert.equal(preferences.saveState.kind, 'unknown')
  assert.match(preferences.saveState.message, /读取暂不可用/)
  assert.equal(preferences.weekStartsOn, 0)
  assert.equal(await preferences.saveWeekStart(1), false)
  assert.equal(writes, 1)
  assert.equal(await preferences.reload(), true)
  assert.deepEqual(preferences.saveState, { kind: 'verified', requested: 1, matchesRequested: false })
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 1, updatedAt: null })
  assert.equal(await preferences.saveWeekStart(1), true)
  assert.equal(writes, 2)
})

test('preferences ignores an old account GET and its completion keeps the new GET deduplicated', async (t) => {
  const old = deferred()
  const current = deferred()
  let reads = 0
  const { auth, pinia } = workspace(t, (_url, method, _body, owner) => {
    assert.equal(method, 'GET')
    reads += 1
    return owner === '1' ? old.promise : current.promise
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  const firstRead = preferences.load()
  await auth.login('second', 'test', false)
  const secondRead = preferences.load()
  assert.equal(preferences.confirmed, null)
  old.resolve(preferenceResponse(0, preferenceSavedAt))
  assert.equal(await firstRead, false)
  assert.equal(preferences.confirmed, null)
  assert.equal(preferences.loadState.kind, 'loading')
  const joined = preferences.reload()
  assert.equal(reads, 2)
  current.resolve(preferenceResponse(1))
  assert.deepEqual(await Promise.all([secondRead, joined]), [true, true])
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 1, updatedAt: null })
})

test('preferences ignores a stale PATCH and serializes consecutive saves for the new account', async (t) => {
  const old = deferred()
  const current = deferred()
  const writes = []
  const { auth, pinia } = workspace(t, (_url, method, body, owner) => {
    if (method === 'GET') return preferenceResponse(1)
    writes.push([owner, body.week_start])
    if (owner === '1') return old.promise
    return writes.length === 2 ? current.promise : preferenceResponse(1, '2026-11-12T05:00:00Z')
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  await preferences.load()
  const firstSave = preferences.saveWeekStart(0)
  await auth.login('second', 'test', false)
  await preferences.load()
  const secondSave = preferences.saveWeekStart(0)
  old.resolve(preferenceResponse(0, '2026-11-12T03:00:00Z'))
  assert.equal(await firstSave, false)
  assert.equal(preferences.saveState.kind, 'saving')
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 1, updatedAt: null })
  assert.equal(await preferences.saveWeekStart(1), false)
  current.resolve(preferenceResponse(0, preferenceSavedAt))
  assert.equal(await secondSave, true)
  assert.equal(await preferences.saveWeekStart(1), true)
  assert.deepEqual(writes, [['1', 0], ['2', 0], ['2', 1]])
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 1, updatedAt: '2026-11-12T05:00:00Z' })
})

test('preferences logout clears data and same-account re-login starts a new read', async (t) => {
  const old = deferred()
  let reads = 0
  const { auth, pinia } = workspace(t, (_url, method, _body, owner) => {
    assert.equal(method, 'GET')
    assert.equal(owner, '1')
    reads += 1
    if (reads === 2) return old.promise
    return reads === 1 ? preferenceResponse(0, preferenceSavedAt) : preferenceResponse(1, preferenceSavedAt)
  })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  await preferences.load()
  assert.equal(preferences.weekStartsOn, 0)
  const oldRead = preferences.reload()
  await auth.logout()
  assert.equal(preferences.confirmed, null)
  assert.equal(preferences.loadState.kind, 'idle')
  assert.equal(preferences.saveState.kind, 'idle')
  assert.equal(await preferences.reload(), false)
  await auth.login('first', 'test', false)
  await preferences.load()
  old.resolve(preferenceResponse(0, preferenceSavedAt))
  assert.equal(await oldRead, false)
  assert.equal(preferences.weekStartsOn, 1)
  assert.equal(reads, 3)
})

test('preferences survives an Access Token renewal without another preference GET', async (t) => {
  let reads = 0
  let taskReads = 0
  const { auth, pinia } = workspace(t, (url, method, _body, owner) => {
    if (url === '/api/auth/refresh') return loginResponse('first', true, 1)
    assert.equal(owner, '1')
    assert.equal(method, 'GET')
    if (url === preferencesPath) {
      reads += 1
      return preferenceResponse(0, preferenceSavedAt)
    }
    assert.equal(url, '/api/tasks')
    if (++taskReads === 1) return new Response(null, { status: 401, headers: { 'WWW-Authenticate': 'Bearer' } })
    return Response.json([])
  }, { cookie: true })
  const preferences = usePreferencesStore(pinia)
  await auth.login('first', 'test', false)
  await preferences.load()
  const id = auth.sessionId
  const token = auth.accessToken
  await tasksApi.list()
  assert.equal(auth.sessionId, id)
  assert.notEqual(auth.accessToken, token)
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 0, updatedAt: preferenceSavedAt })
  assert.equal(await preferences.load(), true)
  assert.equal(reads, 1)
})

test('History places month starts under the correct weekday for Sunday and Monday layouts', () => {
  const headers = [
    ['日', '一', '二', '三', '四', '五', '六'],
    ['一', '二', '三', '四', '五', '六', '日'],
  ]
  const months = [
    ['2024-09-01', 0, 6, '日'],
    ['2024-04-01', 1, 0, '一'],
    ['2024-11-01', 5, 4, '五'],
    ['2024-06-01', 6, 5, '六'],
  ]
  for (const [firstDay, sundayBlankCount, mondayBlankCount, expectedLabel] of months) {
    for (const [weekStart, blanks] of [[0, sundayBlankCount], [1, mondayBlankCount]]) {
      const layout = getMonthWeekLayout(firstDay, weekStart)
      assert.deepEqual(layout.weekdayLabels, headers[weekStart])
      assert.equal(layout.leadingBlanks, blanks)
      assert.equal(layout.weekdayLabels[blanks], expectedLabel)
    }
  }
})

test('History reacts only to confirmed preferences and uses Monday if the first read fails', async (t) => {
  const save = deferred()
  let reads = 0
  let writes = 0
  const { auth, pinia } = workspace(t, (url, method, body) => {
    assert.equal(url, preferencesPath)
    if (method === 'GET') {
      if (++reads === 1) throw new TypeError('offline')
      return preferenceResponse(1)
    }
    assert.deepEqual(body, { week_start: 0 })
    if (++writes === 1) return Response.json({ detail: '无效偏好' }, { status: 422 })
    return save.promise
  })
  const preferences = usePreferencesStore(pinia)
  const weekLayout = computed(() => getMonthWeekLayout('2024-11-01', preferences.weekStartsOn))
  await auth.login('first', 'test', false)
  assert.equal(await preferences.load(), false)
  assert.equal(preferences.confirmed, null)
  assert.equal(weekLayout.value.weekdayLabels[0], '一')
  assert.equal(weekLayout.value.leadingBlanks, 4)

  await preferences.reload()
  assert.equal(await preferences.saveWeekStart(0), false)
  assert.deepEqual(preferences.confirmed, { weekStartsOn: 1, updatedAt: null })
  assert.equal(weekLayout.value.leadingBlanks, 4)

  const pendingSave = preferences.saveWeekStart(0)
  assert.equal(weekLayout.value.weekdayLabels[0], '一')
  save.resolve(preferenceResponse(0, preferenceSavedAt))
  assert.equal(await pendingSave, true)
  assert.equal(weekLayout.value.weekdayLabels[0], '日')
  assert.equal(weekLayout.value.leadingBlanks, 5)
  assert.equal(reads, 2)
})
