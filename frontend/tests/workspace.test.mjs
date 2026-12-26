import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createPinia, disposePinia } from 'pinia'
import { computed, effectScope, reactive, ref } from 'vue'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const src = join(root, 'src')
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-test-')),
  resolve: { alias: { '@': src } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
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
const { readDailyBrief } = await vite.ssrLoadModule('/src/utils/dailyBriefResponse.ts')
const { ApiError, CreateProtocolUnavailableError, habitsApi, habitHistoryApi, plansApi, setApiSessionProvider, tasksApi } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
const { createKeyedSubmitter } = await vite.ssrLoadModule('/src/stores/keyedCreate.ts')
const { useFormSubmission, validateFormName } = await vite.ssrLoadModule('/src/composables/useFormSubmission.ts')
const { editFieldChanges, useEditConflict } = await vite.ssrLoadModule('/src/composables/useEditConflict.ts')
const { guardWorkspaceRoute, safeWorkspaceRedirect } = await vite.ssrLoadModule('/src/router/workspaceGuard.ts')
const { resolveF3Mode } = await vite.ssrLoadModule('/src/config/api.ts')

test('F3 mode accepts only explicit core and read, with legacy as the safe default', () => {
  assert.equal(resolveF3Mode('core'), 'core')
  assert.equal(resolveF3Mode('read'), 'read')
  for (const value of [undefined, '', 'legacy', 'CORE', 'read?write=1']) {
    assert.equal(resolveF3Mode(value), 'legacy')
  }
})

test('F3 detail return links require a matched workspace route', async () => {
  const paths = new Set(['/tasks', '/goals'])
  const detail = (path) => path === '/tasks/task-one' || path === '/goals/goal-one'
  const auth = { isAuthenticated: false, restoreSession: async () => {} }
  const target = '/tasks/task-one?from=goal&sourceId=goal-one'
  assert.deepEqual(await guardWorkspaceRoute({ fullPath: target, meta: { access: 'private' } }, auth, paths, detail),
    { name: 'login', query: { redirect: target }, replace: true })
  for (const path of ['/tasks/task-two', '/goals/%2Fother', '//foreign.example/tasks/task-one', '/tasks/task-one?%ZZ']) {
    assert.equal(safeWorkspaceRedirect(path, paths, detail), undefined)
  }
})

function readyBrief(categories) {
  return {
    brief_date: '2026-11-17', timezone: 'Asia/Shanghai', status: 'ready',
    server_time: '2026-11-16T22:01:00Z', fetched_at: '2026-11-16T22:00:00Z',
    published_at: '2026-11-16T22:00:30Z', manual_retry_available: false, unavailable_reason: null,
    items: categories.map((category, index) => ({
      id: `11000000-0000-4000-8000-00000000000${index + 1}`,
      category, title: `知识 ${index + 1}`, summary: '摘要', content: '正文', source_name: '测试来源',
      source_url: index === 0 ? 'https://example.org/knowledge' : null,
      published_at: index === 0 ? '2026-11-16T21:00:00+00:00' : null, display_order: index + 1,
    })),
  }
}

test('日简报校验接受 1–4 条知识，保留所有不同条目并按 display_order 排序', () => {
  for (const count of [1, 2, 3, 4]) {
    const body = readyBrief(Array(count).fill('knowledge'))
    const ordered = body.items.map(({ id }) => id)
    const result = readDailyBrief({ ...body, items: body.items.toReversed() }, 200)
    assert.equal(result.status, 'ready')
    assert.deepEqual(result.items.map(({ id }) => id), ordered)
    assert.equal(result.items[0].url, 'https://example.org/knowledge')
    assert.equal(result.items[0].publishedAt, '2026-11-16T21:00:00+00:00')
    if (count > 1) assert.equal(result.items[1].url, undefined)
  }
})

test('日简报校验保留旧混合数据，仅在全知识形状允许放宽分类唯一和最少条数', () => {
  const legacy = ['joke', 'inspiration', 'knowledge']
  assert.deepEqual(readDailyBrief(readyBrief(legacy), 200).items.map(({ category }) => category), legacy)
  for (const categories of [[], ['joke'], ['joke', 'joke'], ['joke', 'knowledge', 'knowledge'], Array(5).fill('knowledge')]) {
    assert.throws(() => readDailyBrief(readyBrief(categories), 200), /每日简报响应无效/)
  }
})

test('日简报校验拒绝缺字段、错误日期时间、来源链接、文本长度以及重复标识和序号', () => {
  const body = readyBrief(['knowledge', 'knowledge'])
  const [first, second] = body.items
  const item = (fields) => ({ ...body, items: [{ ...first, ...fields }, second] })
  for (const invalid of [
    { ...body, brief_date: '2026-02-30' }, { ...body, brief_date: '2026-11-16' },
    { ...body, server_time: '2026-11-16T25:00:00Z' }, { ...body, published_at: '2026-11-16T22:10:00Z' },
    item({ title: undefined }), item({ summary: 15 }), item({ title: '知'.repeat(161) }),
    item({ source_name: ' ' }), item({ source_url: undefined }), item({ source_url: 'javascript:void(0)' }),
    item({ source_url: 'https://127.0.0.1/test' }), item({ published_at: '2026-02-30T10:00:00Z' }),
    item({ id: second.id }), item({ display_order: second.display_order }),
  ]) assert.throws(() => readDailyBrief(invalid, 200), /每日简报响应无效/)
})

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
  const intents = new Map()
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
    const channels = []
    setGlobal('BroadcastChannel', class {
      constructor(name) {
        this.name = name
        this.onmessage = null
        channels.push(this)
      }
      postMessage(data) {
        for (const channel of [...channels]) {
          if (channel !== this && channel.name === this.name && typeof channel.onmessage === 'function') {
            queueMicrotask(() => channel.onmessage({ data }))
          }
        }
      }
      close() {
        const index = channels.indexOf(this)
        if (index >= 0) channels.splice(index, 1)
      }
    })
  }
  setGlobal('sessionStorage', {
    getItem: (key) => intents.get(key) ?? null,
    setItem: (key, value) => intents.set(key, value),
    removeItem: (key) => intents.delete(key),
  })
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
    return Promise.resolve(handleRequest(url, options.method, body, owner, options.signal, options.headers))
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
  return { app, auth, pinia, intents }
}

function createReceipt(resource, status = 'created') {
  return Response.json(resource, { status: 201, headers: { 'Idempotency-Status': status } })
}

test('keyed create locks a pending form and replays only the original key and input on an explicit submit', async (t) => {
  const { intents } = workspace(t, () => { throw new Error('unexpected network') })
  const writer = createKeyedSubmitter()
  const hold = deferred()
  const requests = []
  const receiptKeys = []
  const command = {
    account: 1, route: 'plans/parent/phases', guard() {}, body: { name: 'original' },
    async send(body, key) {
      requests.push({ key, body })
      if (requests.length === 1) { await hold.promise; throw new Error('lost reply') }
      return { resource: { id: 'phase' }, replayed: true }
    },
    async receipt(key) {
      receiptKeys.push(key)
      throw new ApiError(404, '创建收据不存在', false, false, 'missing', '创建收据不存在')
    },
  }
  const first = writer.submit(command)
  assert.equal((await writer.submit(command)).kind, 'rejected')
  command.body.name = 'changed after submit'
  hold.resolve()
  assert.equal((await first).kind, 'unconfirmed')
  assert.equal(requests.length, 1)
  assert.equal(requests[0].body.name, 'original')
  assert.equal([...intents.values()][0].includes('original'), false)
  const afterReload = createKeyedSubmitter()
  assert.equal((await afterReload.submit(command)).kind, 'unconfirmed')
  assert.equal(requests.length, 1)
  command.body.name = 'original'
  assert.deepEqual(await afterReload.submit(command), { kind: 'confirmed', value: { id: 'phase' } })
  assert.deepEqual(requests, [requests[0], requests[0]])
  assert.deepEqual(receiptKeys, [requests[0].key, requests[0].key])
  assert.equal(intents.size, 0)
})

test('keyed create blocks unsafe replay, scopes recovery to its account and requires an expiry read-back', async (t) => {
  const { intents } = workspace(t, () => { throw new Error('unexpected network') })
  const writer = createKeyedSubmitter()
  const missing = new ApiError(404, '创建收据不存在', false, false, 'missing', '创建收据不存在')
  const expired = new ApiError(410, '幂等键已过期', false, false, 'expired', '幂等键已过期')
  let posts = 0
  let receiptFailure = missing
  const command = {
    account: 1, route: 'tasks', body: { title: 'draft' }, guard() {},
    async send() { posts++; throw new CreateProtocolUnavailableError() },
    async receipt() { throw receiptFailure },
  }
  assert.equal((await writer.submit(command)).kind, 'unconfirmed')
  assert.equal((await writer.submit(command)).kind, 'unconfirmed')
  assert.equal(posts, 1)
  assert.equal(await writer.acknowledgeExpiry(command, async () => assert.fail('not yet expired')), false)
  receiptFailure = expired
  assert.equal((await writer.submit(command)).expired, true)
  assert.equal(await writer.acknowledgeExpiry({ ...command, account: 2 }, async () => assert.fail('wrong owner')), false)
  assert.equal(await writer.acknowledgeExpiry({ ...command, route: 'plans' }, async () => assert.fail('wrong route')), false)
  await assert.rejects(writer.acknowledgeExpiry(command, async () => { throw new Error('read failure') }), /read failure/)
  assert.equal(intents.size, 1)
  let read = false
  assert.equal(await writer.acknowledgeExpiry(command, async () => { read = true }), true)
  assert.equal(read, true)
  assert.equal(intents.size, 0)
  assert.equal(posts, 1)
})

test('scoped forms retain their draft, reject invalid names and ignore responses after switching forms', async () => {
  const setup = effectScope()
  const owner = ref(1)
  const form = setup.run(() => useFormSubmission(() => owner.value))
  assert.equal(validateFormName('  ', '名称'), '请输入名称。')
  assert.equal(validateFormName('字'.repeat(41), '名称'), '名称须为 1～40 个有效字符。')
  assert.equal(validateFormName('  📝名称  ', '名称'), undefined)
  const old = deferred()
  const current = deferred()
  const draft = { text: 'original' }
  try {
    const first = form.run(async isCurrent => {
      await old.promise
      if (isCurrent()) draft.text = 'stale'
    })
    await form.run(async () => assert.fail('duplicate submission'))
    assert.equal(form.busy.value, true)
    owner.value = 2
    const next = form.run(async isCurrent => { await current.promise; assert.equal(isCurrent(), true) })
    old.resolve()
    await first
    assert.equal(draft.text, 'original')
    assert.equal(form.busy.value, true)
    current.resolve()
    await next
    assert.equal(form.busy.value, false)
  } finally { setup.stop() }
})

test('edit conflict review keeps explicit clears, presents divergent values and rebases after each review', () => {
  const base = ref({ name: '初始', description: '原描述', position: 2, kind: '长期' })
  const draft = reactive({ ...base.value, name: '我的名称', description: null, position: 0 })
  const latest = ref({ ...base.value, name: '服务器名称', position: 0, kind: '自定义' })
  const review = useEditConflict(() => base.value, draft, () => latest.value)
  assert.deepEqual(review.conflicts.value, [{ field: 'name', mine: '我的名称', server: '服务器名称' }])
  assert.equal(review.apply(), false)
  assert.equal(draft.name, '我的名称')
  assert.equal(review.apply('mine'), true)
  base.value = latest.value
  assert.deepEqual(editFieldChanges(base.value, draft), { name: '我的名称', description: null })

  latest.value = { ...base.value, name: '服务器再次改名', description: null, position: 3 }
  assert.deepEqual(review.conflicts.value, [{ field: 'name', mine: '我的名称', server: '服务器再次改名' }])
  assert.equal(review.apply('server'), true)
  assert.deepEqual(editFieldChanges(latest.value, draft), {})
})

test('daily plan writes send the loaded revision and keep the server revision', async (t) => {
  let date
  let plan
  let conflict = false
  const { app, auth, pinia } = workspace(t, (url, method, body) => {
    if (method === 'GET') return Response.json(plan && url.includes('start_date') ? [plan] : [])
    if (method === 'POST') {
      assert.deepEqual(body, { date, title: '计划', time: '08:30' })
      plan = { ...body, id: 'plan-rev', done: false, revision: 1 }
      return createReceipt(plan)
    }
    assert.equal(method, 'PATCH')
    assert.equal(url, '/api/plans/plan-rev')
    if (conflict) return Response.json({ detail: '资源版本已改变' }, { status: 409 })
    assert.equal(body.expected_revision, plan.revision)
    plan = { ...plan, ...body, revision: plan.revision + 1 }
    delete plan.expected_revision
    if (plan.time === null) delete plan.time
    return Response.json(plan)
  })
  date = app.currentDate
  const plans = usePlansStore(pinia)
  await auth.login('first', 'test', false)
  await plans.loadMonth(date)
  assert(await plans.addPlan(date, { title: '计划', time: '08:30' }))
  assert(await plans.updatePlan('plan-rev', { title: '改名' }))
  assert.equal(plans.getPlansByDate(date)[0].revision, 2)
  assert(await plans.togglePlan('plan-rev'))
  assert.equal(plans.getPlansByDate(date)[0].revision, 3)
  assert.equal(plans.getPlansByDate(date)[0].done, true)
  conflict = true
  plan = { ...plan, title: '另一端已保存', revision: 4 }
  await assert.rejects(plans.updatePlan('plan-rev', { title: '本端覆盖' }), /资源版本已改变/)
  assert.equal(plans.getPlansByDate(date)[0].title, '另一端已保存')
  assert.equal(plans.getPlansByDate(date)[0].revision, 4)
})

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
    return method === 'POST' ? createReceipt(plan) : Response.json(plan)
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

const readDate = '2024-11-15'
const readHabit = { id: 'habit-legacy', name: '阅读', createdAt: readDate }
const readCheckin = { habitId: readHabit.id, date: readDate, completed: true }

const ruleFor = (habit) => ({ effective_from: habit.createdAt, name: habit.name, note: habit.note ?? null,
  status: 'active', frequency_kind: 'daily', weekly_target: null, created_at: null })
const definitionFor = (habit) => ({ ...habit, status: 'active', current_rule: ruleFor(habit) })
const audited = (row) => ({ ...row, created_at: null, updated_at: null })

function habitStats(url, projection = () => []) {
  const query = new URL(url, 'http://test.invalid').searchParams
  const start = new Date(`${query.get('start_date')}T00:00:00Z`)
  const finish = new Date(`${query.get('end_date')}T00:00:00Z`)
  const days = []
  let done = 0
  let total = 0
  const completion = (done, total) => ({ done, total, rate: total ? Math.round(100 * done / total) : null })
  for (const cursor = start; cursor <= finish; cursor.setUTCDate(cursor.getUTCDate() + 1)) {
    const date = cursor.toISOString().slice(0, 10)
    const items = projection(date).map(([habit, completed]) => ({ habit_id: habit.id, createdAt: habit.createdAt,
      rule: ruleFor(habit), completed, streak: completed ? 1 : 0 }))
    const finished = items.filter(({ completed }) => completed === true).length
    days.push({ date, items, completion: completion(finished, items.length) })
    done += finished
    total += items.length
  }
  return { days, completion: completion(done, total) }
}

test('Habit v9 rejects malformed or out-of-scope statistics, rule versions, and audit fields', async (t) => {
  let mutation = (value) => value
  const { auth } = workspace(t, (url) => {
    if (url.startsWith('/api/habits/stats')) return Response.json(mutation(habitStats(url, () => [[readHabit, true]])))
    if (url.includes('/checkins?')) return Response.json(mutation([audited(readCheckin)]))
    return Response.json(mutation([ruleFor(readHabit)]))
  })
  await auth.login('first', 'test', false)
  assert.equal((await habitHistoryApi.stats(readDate, readDate)).completion.rate, 100)
  for (const bad of [
    (value) => { value.days = []; return value },
    (value) => { value.days[0].date = '2024-11-14'; return value },
    (value) => { value.days[0].items[0].completed = 'true'; return value },
    (value) => { value.days[0].items[0].rule.frequency_kind = 'weekly'; return value },
    (value) => { value.completion.total = 3; return value },
  ]) {
    mutation = bad
    await assert.rejects(habitHistoryApi.stats(readDate, readDate), /习惯服务响应无效/)
  }
  mutation = (rows) => [{ ...rows[0], created_at: '2024-02-30T01:00:00Z' }]
  await assert.rejects(habitHistoryApi.audit(readDate), /习惯服务响应无效/)
  mutation = (rows) => [...rows, rows[0]]
  await assert.rejects(habitHistoryApi.rules(readHabit.id), /习惯服务响应无效/)
})
const readPlan = { id: 'plan-legacy', title: '整理笔记', date: readDate, done: false }

test('business writes require contract status, valid JSON fields and matching targets', async (t) => {
  let reply
  const { auth } = workspace(t, () => reply)
  await auth.login('first', 'test', false)
  const habitInput = { name: readHabit.name }
  const planInput = { title: readPlan.title }
  const task = taskResource({ status: 'done' })
  const cases = [
    [() => habitsApi.create(habitInput, readDate), 201, readHabit, [{ ...readHabit, createdAt: '2024-02-30' }]],
    [() => habitsApi.update(readHabit.id, habitInput), 200, readHabit, [{ ...readHabit, id: 'another' }]],
    [() => habitsApi.setCheckin(readHabit.id, readDate, { completed: true, expected_revision: 0 }), 200, readCheckin,
      [{ ...readCheckin, completed: 'true' }, { ...readCheckin, date: '2024-11-16' }, { ...readCheckin, habitId: 'another' }]],
    [() => habitsApi.setCheckin(readHabit.id, readDate, { completed: false, expected_revision: 0 }), 200, { ...readCheckin, completed: false },
      [readCheckin, { ...readCheckin, completed: 0 }, { ...readCheckin, completed: null }]],
    [() => plansApi.create(readDate, planInput), 201, readPlan, [{ ...readPlan, done: true }]],
    [() => plansApi.update(readPlan.id, planInput, readDate), 200, readPlan, [{ ...readPlan, time: '24:00' }]],
    [() => plansApi.setDone(readPlan.id, true, readDate), 200, { ...readPlan, done: true },
      [readPlan, { ...readPlan, done: 'false' }, { ...readPlan, done: null }, { ...readPlan, done: undefined }]],
    [() => tasksApi.create({ title: '任务', priority: 'medium', status: 'todo' }), 201, taskResource(),
      [{ ...taskResource(), due: undefined }, { ...taskResource(), updated_at: '2024-02-30T08:00:00Z' }]],
    [() => tasksApi.update(task.id, { status: 'done', note: null }), 200, task,
      [taskResource(), { ...task, id: 'another' }, { ...task, note: undefined }, { ...task, status: true }, { ...task, due: 1 }]],
  ]
  for (const [write, status, valid, invalid] of cases) {
    reply = Response.json(valid, { status })
    assert(await write())
    for (const bad of [{}, [], null, ...invalid]) {
      reply = Response.json(bad, { status })
      await assert.rejects(write(), /响应无效/)
    }
    reply = new Response('{', { status })
    await assert.rejects(write(), /响应无效/)
    reply = Response.json(valid, { status: status === 200 ? 201 : 200 })
    await assert.rejects(write(), /响应无效/)
  }
  for (const remove of [habitsApi.remove, plansApi.remove, tasksApi.remove]) {
    reply = new Response(null, { status: 204 })
    assert.equal(await remove('id'), undefined)
    reply = new Response('{}', { status: 200 })
    await assert.rejects(remove('id'), /响应无效/)
    reply = new Response(null, { status: 204, headers: { 'Content-Length': '2' } })
    await assert.rejects(remove('id'), /响应无效/)
  }
})

test('unknown creation cannot be acknowledged after GET; matching input reuses the original key', async (t) => {
  const keys = []
  let failReads = false
  const { app, auth, pinia } = workspace(t, (url, method, _body, _owner, _signal, headers) => {
    if (url !== '/api/tasks') return Response.json([])
    if (method === 'POST') {
      keys.push(headers.get('Idempotency-Key'))
      if (keys.length === 2) return createReceipt(taskResource({ due: app.currentDate }), 'replayed')
      failReads = true
      throw new TypeError('connection lost after commit')
    }
    if (failReads) return new Response(null, { status: 503 })
    return Response.json(keys.length ? [taskResource({ due: app.currentDate })] : [])
  })
  const store = useTasksStore(pinia)
  const daily = useDailyRecord()
  await auth.login('first', 'test', false)
  await daily.loadRecord(app.currentDate)
  const input = { title: '任务', priority: 'medium', status: 'todo', due: app.currentDate }
  assert.equal(await store.addTask(input), false)
  assert.equal(store.ready, false)
  assert.equal(store.recordsReady, true, 'a failed creation check does not invalidate confirmed records for editing')
  assert.match(daily.getLoadState(app.currentDate).error, /写入结果未确认/)
  assert.deepEqual(store.tasks, [])
  store.acknowledgeExpiredCreate()
  assert.equal(await store.addTask(input), false)
  failReads = false
  await store.retryCreateRecovery()
  assert.equal(store.createRecovery.checked, true)
  assert.equal(daily.getDailyRecord(app.currentDate).tasks.length, 1)
  store.acknowledgeExpiredCreate()
  assert.equal(store.createRecovery.checked, true)
  await assert.rejects(store.addTask({ ...input, title: '不同内容' }), /原提交不同/)
  assert.equal(keys.length, 1)
  assert.equal(await store.addTask(input), true)
  assert.match(keys[0], /^[0-9a-f-]{36}$/)
  assert.equal(keys[1], keys[0])
  assert.equal(store.createRecovery, undefined)
})

test('record recovery and pending creation must be resolved independently', async (t) => {
  const held = deferred()
  const started = deferred()
  const keys = []
  let updates = 0
  let deletes = 0
  const original = taskResource({ title: '已有任务' })
  const { auth, pinia, intents } = workspace(t, (_url, method, _body, _owner, _signal, headers) => {
    if (method === 'GET') return Response.json([original])
    if (method === 'POST') {
      keys.push(headers.get('Idempotency-Key'))
      if (keys.length === 1) {
        started.resolve()
        return held.promise
      }
      return createReceipt(taskResource({ id: 'task-2', title: '待确认任务' }))
    }
    if (method === 'PATCH') {
      updates++
      return new Response(null, { status: 503 })
    }
    deletes++
    return new Response(null, { status: 204 })
  })
  const tasks = useTasksStore(pinia)
  await auth.login('first', 'test', false)
  await tasks.fetchTasks()
  const input = { title: '待确认任务', priority: 'medium', status: 'todo' }
  const first = tasks.addTask(input)
  await started.promise
  assert.equal(await tasks.addTask(input), false)
  held.resolve(new Response(null, { status: 503 }))
  assert.equal(await first, false)
  assert.equal(await tasks.updateTask(original.id, { title: '改名' }), false)
  assert.equal(updates, 1)
  assert.equal(tasks.writeRecovery.checked, true)
  assert.equal(tasks.createRecovery.checked, true)
  await tasks.retryCreateRecovery()
  assert.equal(tasks.writeRecovery.checked, true)
  assert.equal(await tasks.removeTask(original.id), false)
  assert.equal(deletes, 0)
  tasks.acknowledgeWriteRecovery()
  assert.equal(tasks.writeRecovery, undefined)
  assert.equal(await tasks.removeTask(original.id), true)
  assert.equal(deletes, 1)
  assert.equal(JSON.parse([...intents.values()][0]).key, keys[0])
  assert.equal(await tasks.addTask(input), true)
  assert.deepEqual(keys, [keys[0], keys[0]])
})

test('a temporary refresh failure during creation retains the original key for manual recovery', async (t) => {
  let online = false
  let refreshes = 0
  const keys = []
  const { auth, pinia, intents } = workspace(t, (url, method, _body, _owner, _signal, headers) => {
    if (url === '/api/auth/refresh') {
      refreshes++
      return online ? loginResponse('first', true, refreshes) : new Response(null, { status: 503 })
    }
    if (method === 'GET') return Response.json([])
    keys.push(headers.get('Idempotency-Key'))
    if (keys.length === 1) return new Response(null, { status: 401, headers: { 'WWW-Authenticate': 'Bearer' } })
    return createReceipt(taskResource())
  }, { cookie: true })
  const tasks = useTasksStore(pinia)
  await auth.login('first', 'test', false)
  const session = auth.sessionId
  await tasks.fetchTasks()
  const input = { title: '任务', priority: 'medium', status: 'todo' }
  assert.equal(await tasks.addTask(input), false)
  assert.equal(auth.sessionId, session)
  assert.equal(refreshes, 1)
  assert.equal(keys.length, 1)
  assert.equal(JSON.parse([...intents.values()][0]).key, keys[0])
  online = true
  await new Promise((resolve) => setTimeout(resolve, 1020))
  await tasks.retryCreateRecovery()
  assert.equal(tasks.createRecovery.checked, true)
  assert.equal(keys.length, 1, 'reading a list must not retry the POST')
  assert.equal(await tasks.addTask(input), true)
  assert.equal(auth.sessionId, session)
  assert.equal(refreshes, 2)
  assert.deepEqual(keys, [keys[0], keys[0]])
})

test('late recovery GET cannot replace the new session data or release its write lock', async (t) => {
  const oldRead = deferred()
  const checking = deferred()
  const newWrite = deferred()
  let oldPosts = 0
  const { auth, pinia } = workspace(t, (url, method, _body, owner) => {
    assert.equal(url, '/api/tasks')
    if (method === 'POST') {
      if (owner === '2') return newWrite.promise
      oldPosts += 1
      return new Response(null, { status: 500 })
    }
    if (owner === '1' && oldPosts) {
      checking.resolve()
      return oldRead.promise
    }
    return Response.json(owner === '2' ? [taskResource({ title: '新账号原有任务' })] : [])
  })
  const tasks = useTasksStore(pinia)
  const input = { title: '任务', priority: 'medium', status: 'todo' }
  await auth.login('first', 'test', false)
  await tasks.fetchTasks()
  const previous = tasks.addTask(input)
  await checking.promise
  assert(tasks.createRecovery)
  auth.logout()
  await auth.login('second', 'test', false)
  await tasks.fetchTasks()
  const current = tasks.addTask(input)
  oldRead.resolve(Response.json([taskResource({ title: '旧账号任务' })]))
  assert.equal(await previous, false)
  assert.equal(tasks.createRecovery, undefined)
  assert.equal(tasks.writing, true)
  assert.deepEqual(tasks.tasks.map((task) => task.title), ['新账号原有任务'])
  newWrite.resolve(createReceipt(taskResource({ id: 'task-2' })))
  assert.equal(await current, true)
  assert.deepEqual(tasks.tasks.map((task) => task.title), ['新账号原有任务', '任务'])
  auth.logout()
  await auth.login('first', 'test', false)
  assert.equal(tasks.canRetryCreate, true)
})

for (const [label, result, state] of [
  ['expired', () => new Response(null, { status: 410 }), 'expired'],
  ['conflict', () => new Response(null, { status: 409 }), 'blocked'],
  ['missing receipt', () => Response.json(taskResource(), { status: 201 }), 'blocked'],
]) {
  test(`creation ${label} suppresses retries and preserves the recovery marker`, async (t) => {
    const keys = []
    const { auth, pinia, intents } = workspace(t, (_url, method, _body, _owner, _signal, headers) => {
      if (method === 'GET') return Response.json([])
      keys.push(headers.get('Idempotency-Key'))
      return keys.length === 1 ? result() : createReceipt(taskResource())
    })
    const tasks = useTasksStore(pinia)
    const input = { title: '任务', priority: 'medium', status: 'todo' }
    await auth.login('first', 'test', false)
    await tasks.fetchTasks()
    assert.equal(await tasks.addTask(input), false)
    assert.equal(tasks.createRecovery.create, state)
    assert.equal(await tasks.addTask(input), false)
    auth.logout()
    await auth.login('first', 'test', false)
    await tasks.fetchTasks()
    assert.equal(tasks.createRecovery.create, state)
    assert.equal(await tasks.addTask(input), false)
    assert.equal(keys.length, 1)
    assert.equal(intents.size, 1)
    await tasks.retryCreateRecovery()
    tasks.acknowledgeExpiredCreate()
    if (state === 'expired') {
      assert.equal(await tasks.addTask(input), true)
      assert.notEqual(keys[1], keys[0])
      assert.equal(intents.size, 0)
    } else {
      assert.equal(await tasks.addTask(input), false)
      assert.equal(keys.length, 1)
      assert.equal(intents.size, 1)
    }
  })
}

test('Habit and Plan GETs accept complete, optional-field omitted and empty responses', async (t) => {
  const responses = new Map()
  const { auth } = workspace(t, (url) => Response.json(responses.get(url.split('?')[0])))
  await auth.login('first', 'test', false)
  const reads = [
    ['/api/habits', () => habitsApi.list(), [{ ...readHabit, note: '每天十页' }, readHabit]],
    ['/api/habits/checkins', () => habitsApi.listCheckins(readDate, readDate), [readCheckin]],
    ['/api/plans', () => plansApi.list(readDate, readDate), [{ ...readPlan, time: '00:00', done: true }, readPlan]],
  ]
  for (const [path, read, items] of reads) {
    responses.set(path, items)
    assert.deepEqual(await read(), items, path)
    responses.set(path, [])
    assert.deepEqual(await read(), [], path)
  }
})

test('Habit and Plan GETs reject malformed responses and never coerce completion fields', async (t) => {
  let response
  const { auth } = workspace(t, () => Response.json(response))
  await auth.login('first', 'test', false)
  for (const [read, valid, message, invalid] of [
    [() => habitsApi.list(), readHabit, /习惯服务响应无效/, [
      { ...readHabit, createdAt: undefined }, { ...readHabit, createdAt: '2024-02-30' },
      { ...readHabit, id: 27 }, { ...readHabit, name: ' ' }, { ...readHabit, note: null },
      { ...readHabit, note: 10 }, { ...readHabit, note: '字'.repeat(61) },
    ]],
    [() => habitsApi.listCheckins(readDate, readDate), readCheckin, /习惯服务响应无效/, [
      { ...readCheckin, completed: undefined }, { ...readCheckin, completed: false },
      { ...readCheckin, completed: 'true' }, { ...readCheckin, completed: 1 },
      { ...readCheckin, habitId: undefined }, { ...readCheckin, date: '2024-1-01' },
    ]],
    [() => plansApi.list(readDate, readDate), readPlan, /计划服务响应无效/, [
      ...['false', 0, null, undefined].map((done) => ({ ...readPlan, done })),
      { ...readPlan, date: '2024-13-01' }, { ...readPlan, date: 20241115 },
      { ...readPlan, title: undefined }, { ...readPlan, title: '字'.repeat(41) },
      { ...readPlan, time: null }, { ...readPlan, time: '24:00' }, { ...readPlan, time: '09:30\n' },
    ]],
  ]) {
    for (const bad of [{ items: [valid] }, null, [valid, []], [valid, 8], [valid, null], ...invalid.map((item) => [valid, item])]) {
      response = bad
      await assert.rejects(read, message, JSON.stringify(bad))
    }
  }
})

test('malformed GETs leave prior Store data intact and keep aggregate statistics unavailable until retry', async (t) => {
  let badFirstMonth = true
  let badMonth = true
  const next = '2024-12-01'
  const { app, auth, pinia } = workspace(t, (url) => {
    if (url.startsWith('/api/habits/stats')) {
      if (badFirstMonth) return Response.json([])
      return Response.json(habitStats(url, (date) => date >= readDate ? [[readHabit, date === next && badMonth ? 'true' : true]] : []))
    }
    if (url.startsWith('/api/plans')) {
      const plans = url.includes('start_date=2024-12-01') ? [{ ...readPlan, date: next, done: badMonth ? 'false' : false }] : [readPlan]
      return Response.json(plans)
    }
    return Response.json([])
  })
  app.setCurrentDate(readDate)
  const habits = useHabitsStore(pinia)
  const plans = usePlansStore(pinia)
  const daily = useDailyRecord()
  await auth.login('first', 'test', false)
  await daily.loadRecord(readDate)
  assert.deepEqual(habits.getDailyHabits(readDate), [])
  assert.equal(habits.isMonthReady(readDate), false)
  assert.match(daily.getLoadState(readDate).error, /习惯服务响应无效/)

  badFirstMonth = false
  await daily.loadRecord(readDate)
  assert.deepEqual(daily.getLoadState(readDate), { ready: true, error: undefined })
  await daily.loadRecord(next)
  const failed = daily.getLoadState(next)
  assert.equal(failed.ready, false)
  assert.match(failed.error, /习惯服务响应无效.*计划服务响应无效/)
  assert.deepEqual(habits.getDailyHabits(readDate).map(({ id, completed }) => ({ id, completed })), [{ id: readHabit.id, completed: true }])
  assert.deepEqual(plans.plans, [readPlan])
  assert.equal(daily.getLoadState(readDate).ready, true)

  badMonth = false
  await daily.loadRecord(next)
  assert.deepEqual(daily.getLoadState(next), { ready: true, error: undefined })
  assert.equal(daily.getDailyRecord(next).habits[0].completed, true)
  assert.equal(daily.getDailyRecord(next).plans[0].done, false)
})

test('late old-account Habit and Plan GETs cannot replace the new account data or errors', async (t) => {
  const oldHabits = deferred()
  const oldPlans = deferred()
  const newHabit = { ...readHabit, id: 'other-habit', name: '第二账号的习惯' }
  const newPlan = { ...readPlan, id: 'other-plan', title: '第二账号的计划' }
  const { app, auth, pinia } = workspace(t, (url, _method, _body, owner) => {
    if (url.startsWith('/api/habits/stats')) return owner === '1' ? oldHabits.promise
      : Response.json(habitStats(url, (date) => date >= readDate ? [[newHabit, false]] : []))
    if (url.startsWith('/api/plans')) return owner === '1' ? oldPlans.promise : Response.json([newPlan])
    return Response.json([])
  })
  app.setCurrentDate(readDate)
  const habits = useHabitsStore(pinia)
  const plans = usePlansStore(pinia)
  const daily = useDailyRecord()
  await auth.login('first', 'test', false)
  const oldLoad = daily.loadRecord(readDate)
  await auth.logout()
  await auth.login('second', 'test', false)
  await daily.loadRecord(readDate)
  oldHabits.resolve(Response.json([]))
  oldPlans.resolve(Response.json([{ ...readPlan, done: 'false' }]))
  await oldLoad
  assert.deepEqual(habits.getDailyHabits(readDate).map(({ id, completed }) => ({ id, completed })), [{ id: newHabit.id, completed: false }])
  assert.deepEqual(plans.plans, [newPlan])
  assert.deepEqual(daily.getLoadState(readDate), { ready: true, error: undefined })
})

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
      return createReceipt(stored)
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
  const data = { date, habits: [], plans: [], tasks: [], ...record }
  const count = (done, total) => ({ done, total, rate: total ? Math.floor((200 * done + total) / (2 * total)) : 0 })
  const habits = count(data.habits.filter(habit => habit.completed).length, data.habits.length)
  const plans = count(data.plans.filter(plan => plan.done).length, data.plans.length)
  const tasks = count(data.tasks.filter(task => task.status === 'done').length, data.tasks.length)
  return {
    id: '1e763468-0fc3-43b2-82d2-3a09d5accdad', date, created_at: '2026-11-12T04:00:00Z', schema_version: 1,
    record: data,
    summary: { habits, plans, tasks, overall: count(habits.done + plans.done + tasks.done, habits.total + plans.total + tasks.total) },
  }
}

test('snapshot v1 validates entries, dates, frozen statistics and retry before storing', async (t) => {
  const date = '2024-11-15'
  const emptyDate = '2024-11-16'
  const valid = snapshotResource(date, {
    habits: [{ id: 'h', name: '阅读', createdAt: date, completed: true, streak: 1 }],
    plans: [{ id: 'p', title: '计划', date, done: false, time: '10:30' }],
    tasks: [{ id: 't', title: '任务', due: date, priority: 'high', status: 'doing' }],
  })
  let response
  const { auth, pinia } = workspace(t, (url) => Response.json(url.endsWith(emptyDate) ? snapshotResource(emptyDate) : response))
  const snapshots = useHistorySnapshotsStore(pinia)
  await auth.login('first', 'test', false)
  const corrupt = [
    (s) => { s.record.plans[0].done = 'false' },
    (s) => { s.record.plans[0].done = null },
    (s) => { s.record.habits[0] = null },
    (s) => { s.record.plans[0] = null },
    (s) => { delete s.record.tasks[0].priority },
    (s) => { s.date = emptyDate },
    (s) => { s.record.date = emptyDate },
    (s) => { s.record.plans[0].date = '2024-02-30' },
    (s) => { s.record.tasks[0].due = emptyDate },
    (s) => { s.created_at = '2024-02-30T00:00:00Z' },
    (s) => { s.id = 'invalid-id' },
    (s) => { s.record.habits[0].streak = 366 },
    (s) => { s.summary.overall.rate = '33' },
    (s) => { s.summary.overall.rate = 67 },
    (s) => { s.schema_version = 2 },
  ]
  for (const change of corrupt) {
    response = structuredClone(valid)
    change(response)
    await snapshots.loadSnapshot(date, true)
    const state = snapshots.getState(date)
    assert.equal(state.kind, 'error')
    assert.equal(state.snapshot, undefined)
    assert.match(state.error, /历史快照响应无效/)
  }
  response = valid
  await snapshots.loadSnapshot(date, true)
  assert.deepEqual(snapshots.getState(date).snapshot, valid)
  await snapshots.loadSnapshot(emptyDate)
  assert.deepEqual(snapshots.getState(emptyDate).snapshot, snapshotResource(emptyDate))

  const boundaryDate = '2024-11-17'
  response = snapshotResource(boundaryDate, {
    plans: Array.from({ length: 40 }, (_, index) => ({
      id: 'plan-' + index, title: '计划', date: boundaryDate, done: index < 23,
    })),
  })
  await snapshots.loadSnapshot(boundaryDate)
  assert.equal(snapshots.getState(boundaryDate).snapshot.summary.overall.rate, 58)
})

test('late habit projections cannot overwrite a post-write refresh', async (t) => {
  const old = deferred()
  const date = '2024-11-15'
  const habit = { id: 'h', name: '阅读', createdAt: date }
  const record = { habitId: 'h', date, completed: true }
  let firstRead
  let completed = false
  const { app, auth, pinia } = workspace(t, (url, method) => {
    const verb = method ?? 'GET'
    if (verb === 'PUT') { completed = true; return Response.json(audited(record)) }
    if (String(url).includes('/checkins?')) {
      return Response.json(completed ? [audited(record)] : [])
    }
    if (!firstRead) { firstRead = url; return old.promise }
    return Response.json(habitStats(url, (day) => day >= date ? [[habit, completed]] : []))
  })
  app.setCurrentDate(date)
  const habits = useHabitsStore(pinia)
  await auth.login('first', 'test', false)
  const november = habits.loadMonth(date)
  assert(await habits.checkin('h', date, true))
  await habits.loadMonth(date)
  assert.equal(habits.isHabitCompletedOn('h', date), true)
  old.resolve(Response.json(habitStats(firstRead, (day) => day >= date ? [[habit, false]] : [])))
  await november
  assert.equal(habits.isHabitCompletedOn('h', date), true)
})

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
  const oldWrite = tasks.addTask({ ...input, title: '旧账号的任务' })
  assert(tasks.writing)
  auth.logout()
  await auth.login('second', 'test', false)
  await tasks.fetchTasks()
  const nextWrite = tasks.addTask({ ...input, title: '当前账号的任务' })
  old.resolve(createReceipt(taskResource({ title: '旧账号的任务' })))
  assert.equal(await oldWrite, false)
  assert(tasks.writing)
  assert.deepEqual(tasks.tasks, [])
  next.resolve(createReceipt(taskResource({ title: '当前账号的任务' })))
  assert(await nextWrite)
  assert.equal(tasks.tasks[0].title, '当前账号的任务')
  assert.equal(tasks.writing, false)
})

test('habit writes stay locked across callers and a later cancellation wins', async (t) => {
  const first = deferred()
  const writes = []
  const { app, auth, pinia } = workspace(t, (url, method, body) => {
    const verb = method ?? 'GET'
    if (verb === 'GET') {
      if (String(url).includes('/checkins?')) {
        const completed = writes.at(-1) ?? false
        return Response.json(completed
          ? [audited({ habitId: 'habit-1', date: app.currentDate, completed: true })]
          : [])
      }
      return Response.json(habitStats(url, (day) => day >= app.currentDate
        ? [[{ id: 'habit-1', name: '习惯', createdAt: app.currentDate }, writes.at(-1) ?? false]] : []))
    }
    writes.push(body.completed)
    if (writes.length === 1) return first.promise
    return Response.json(audited({ habitId: 'habit-1', date: app.currentDate, completed: body.completed }))
  })
  const habits = useHabitsStore(pinia)
  await auth.login('first', 'test', false)
  await habits.loadMonth(app.currentDate)
  const write = habits.toggleHabit('habit-1', app.currentDate)
  const anotherCaller = useHabitsStore(pinia)
  assert(anotherCaller.writing)
  assert.equal(await anotherCaller.toggleHabit('habit-1', app.currentDate), false)
  // checkin 现在先读 revision 再 PUT；等到第一次 PUT 进入夹具即可，不断言放宽。
  const start = Date.now()
  while (writes.length < 1 && Date.now() - start < 1000) await new Promise((r) => setTimeout(r, 5))
  assert.deepEqual(writes, [true])
  first.resolve(Response.json(audited({ habitId: 'habit-1', date: app.currentDate, completed: true })))
  assert(await write)
  await habits.loadMonth(app.currentDate)
  assert(await anotherCaller.toggleHabit('habit-1', app.currentDate))
  assert.deepEqual(writes, [true, false])
  await habits.loadMonth(app.currentDate)
  assert.equal(habits.isHabitCompletedOn('habit-1', app.currentDate), false)
})

test('daily data distinguishes request failure from an empty successful result and retries', async (t) => {
  let fail = true
  let planRequests = 0
  const { app, auth } = workspace(t, (url) => {
    if (url.startsWith('/api/plans')) planRequests += 1
    if (url.startsWith('/api/habits/stats')) return fail ? new Response(null, { status: 502 }) : Response.json(habitStats(url))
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
  assert.deepEqual(daily.getLiveCategories(app.currentDate).habits, { done: 0, total: 0, rate: null })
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
      if (refreshes === 3) return Response.json({}, { status: 401 })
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
  assert.equal(auth.sessionId, id, 'a rejected Access Token is not a terminal Refresh response')
  await new Promise(resolve => setTimeout(resolve, 1020))
  await assert.rejects(tasksApi.list(), { status: 401 })
  assert.equal(requests, 4, 'do not send another request with the rejected Access Token')
  assert.equal(refreshes, 3)
  assert.equal(auth.isAuthenticated, false)
})

for (const fault of ['503', 'offline', 'timeout']) {
  test(`temporary renewal ${fault} keeps the session and concurrent callers can recover`, async (t) => {
    let failure = true
    let refreshes = 0
    let businessCalls = 0
    const authFailure = () => Response.json({ detail: 'expired access' }, {
      status: 401, headers: { 'WWW-Authenticate': 'Bearer' },
    })
    const { auth } = workspace(t, (url, _method, _body, _owner, signal) => {
      if (url === '/api/auth/refresh') {
        refreshes += 1
        if (!failure) return loginResponse('first', true, 2)
        if (fault === '503') return Response.json({}, { status: 503 })
        if (fault === 'offline') throw new TypeError('offline')
        return new Promise((_resolve, reject) => {
          signal.addEventListener('abort', () => reject(signal.reason), { once: true })
          setTimeout(() => {}, 35)
        })
      }
      if (url === '/api/tasks') {
        businessCalls += 1
        return failure ? authFailure() : Response.json([])
      }
      throw new Error('Unexpected request')
    }, { cookie: true })
    if (fault === 'timeout') {
      const original = AbortSignal.timeout
      AbortSignal.timeout = () => original.call(AbortSignal, 20)
      t.after(() => { AbortSignal.timeout = original })
    }
    await auth.login('first', 'test', false)
    const session = auth.sessionId
    const failed = await Promise.allSettled([tasksApi.list(), tasksApi.list(), tasksApi.list()])
    assert(failed.every(result => result.status === 'rejected' && /暂时无法续期/.test(result.reason.message)))
    const failedRefreshes = fault === '503' ? 1 : 2
    assert.equal(refreshes, failedRefreshes)
    assert.equal(auth.sessionId, session)
    assert.equal(auth.username, 'first')
    const count = businessCalls
    await assert.rejects(tasksApi.list(), /暂时无法续期/)
    assert.equal(businessCalls, count, 'the rejected Access Token must not be resent')
    assert.equal(refreshes, failedRefreshes, 'the cooldown prevents another immediate refresh')
    await new Promise(resolve => setTimeout(resolve, 1020))
    failure = false
    assert.deepEqual(await tasksApi.list(), [])
    assert.equal(refreshes, failedRefreshes + 1)
    assert.equal(auth.sessionId, session)
  })
}

function refreshConflict() {
  return Response.json({ detail: '登录会话已变更，请重试' }, { status: 409 })
}

function bearerChallenge() {
  return new Response(null, { status: 401, headers: { 'WWW-Authenticate': 'Bearer' } })
}

test('服务端已轮换、客户端请求被中止', async (t) => {
  let refreshes = 0
  let retryDepth = 0
  const sessionIds = []
  const credentials = []
  let depth = 0
  const { auth } = workspace(t, (url, _method, body) => {
    if (url !== '/api/auth/refresh') throw new Error('unexpected ' + url)
    refreshes += 1
    sessionIds.push(body.session_id)
    if (refreshes === 1) throw Object.assign(new Error('The operation was aborted.'), { name: 'AbortError' })
    retryDepth = depth
    // 模拟 ADR 0003：前序摘要在宽限内重放返回 200，以及服务端已经轮换出的当前 Cookie 所对应的访问令牌。
    return loginResponse('first', true, 9)
  }, { cookie: true })
  const locks = navigator.locks
  const request = locks.request.bind(locks)
  locks.request = (name, action) => request(name, async () => {
    depth += 1
    try { return await action() } finally { depth -= 1 }
  })
  const inner = globalThis.fetch
  globalThis.fetch = (url, options) => {
    if (url === '/api/auth/refresh') credentials.push(options.credentials)
    return inner(url, options)
  }
  assert(await auth.login('first', 'test', false))
  const current = auth.getRequestSession()
  const previous = auth.accessToken
  const id = auth.sessionId
  const [left, right] = await Promise.all([current.renew(), current.renew()])
  assert.equal(refreshes, 2)
  assert.deepEqual(sessionIds, ['1'.repeat(32), '1'.repeat(32)])
  assert.deepEqual(credentials, ['same-origin', 'same-origin'])
  assert.equal(retryDepth, 1)
  assert.equal(depth, 0)
  assert.notEqual(auth.accessToken, previous)
  assert.equal(left.token, auth.accessToken)
  assert.equal(right.token, auth.accessToken)
  assert.equal(auth.username, 'first')
  assert.equal(auth.sessionId, id)
})

test('a lost refresh at the end of the grace window is not replayed', async (t) => {
  const realNow = performance.now.bind(performance)
  let extra = 0
  performance.now = () => realNow() + extra
  t.after(() => { performance.now = realNow })
  let refreshes = 0
  const { auth } = workspace(t, (url) => {
    if (url !== '/api/auth/refresh') return bearerChallenge()
    refreshes += 1
    extra += 5_000
    throw Object.assign(new Error('timed out'), { name: 'TimeoutError' })
  }, { cookie: true })
  assert(await auth.login('first', 'test', false))
  const session = auth.sessionId
  await assert.rejects(auth.getRequestSession().renew(), /暂时无法续期/)
  assert.equal(refreshes, 1)
  assert.equal(auth.sessionId, session)
  assert.equal(auth.isAuthenticated, true)
})

test('显式 409 等到跨标签页会话更新后只重试一次', async (t) => {
  const conflict = deferred()
  const adopted = deferred()
  let refreshes = 0
  const bodies = []
  const started = []
  const { auth } = workspace(t, (url, _method, body) => {
    if (url === '/api/auth/refresh') {
      refreshes += 1
      bodies.push(body.session_id ?? null)
      started.push(performance.now())
      return refreshes === 1 ? conflict.promise : adopted.promise
    }
    return refreshes >= 2 ? Response.json([]) : bearerChallenge()
  }, { cookie: true })
  assert(await auth.login('first', 'test', false))
  const session = auth.sessionId
  const pending = tasksApi.list()
  await new Promise((resolve) => setTimeout(resolve, 0))
  assert.equal(refreshes, 1)
  conflict.resolve(refreshConflict())
  await new Promise((resolve) => setTimeout(resolve, 200))
  assert.equal(refreshes, 1, 'a 409 must not replay the old cookie after a short delay')
  const peer = new BroadcastChannel('lifeos.auth.session.v3')
  peer.postMessage('session-changed')
  await new Promise((resolve) => setTimeout(resolve, 20))
  assert.equal(refreshes, 2)
  assert.equal(bodies[1], null)
  adopted.resolve(loginResponse('first', true, 4))
  assert.deepEqual(await pending, [])
  assert.equal(refreshes, 2)
  assert.equal(auth.sessionId, session)
  assert.ok(started[1] - started[0] >= 150)
  peer.close()
})

test('显式 409 未等到 Cookie 更新则结束会话，且不再重放旧 Cookie', { timeout: 15_000 }, async (t) => {
  let refreshes = 0
  const bodies = []
  const { auth } = workspace(t, (url, _method, body) => {
    if (url === '/api/auth/refresh') {
      refreshes += 1
      bodies.push(body.session_id ?? null)
      return refreshConflict()
    }
    return bearerChallenge()
  }, { cookie: true })
  assert(await auth.login('first', 'test', false))
  const started = performance.now()
  await assert.rejects(tasksApi.list(), (error) => error.status === 401 && /请重新登录/.test(error.message))
  const elapsed = performance.now() - started
  assert.equal(refreshes, 1)
  assert.deepEqual(bodies, ['1'.repeat(32)])
  assert.ok(elapsed >= 4_500, 'the client waits for a cookie update instead of retrying in about 100ms')
  assert.equal(auth.isAuthenticated, false)
  assert.equal(auth.restoreStatus, 'expired')
  assert.equal(auth.accessToken, null)
  await new Promise((resolve) => setTimeout(resolve, 150))
  assert.equal(refreshes, 1)
}, { timeout: 15_000 })

test('显式 409 在会话更新后的一次重试仍冲突时结束会话', async (t) => {
  const conflict = deferred()
  let refreshes = 0
  const bodies = []
  const { auth } = workspace(t, (url, _method, body) => {
    if (url === '/api/auth/refresh') {
      refreshes += 1
      bodies.push(body.session_id ?? null)
      return refreshes === 1 ? conflict.promise : refreshConflict()
    }
    return bearerChallenge()
  }, { cookie: true })
  assert(await auth.login('first', 'test', false))
  const pending = tasksApi.list()
  await new Promise((resolve) => setTimeout(resolve, 0))
  conflict.resolve(refreshConflict())
  await new Promise((resolve) => setTimeout(resolve, 120))
  assert.equal(refreshes, 1)
  const peer = new BroadcastChannel('lifeos.auth.session.v3')
  peer.postMessage('session-changed')
  await assert.rejects(pending, (error) => error.status === 401 && /请重新登录/.test(error.message))
  assert.deepEqual(bodies, ['1'.repeat(32), null])
  assert.equal(refreshes, 2)
  assert.equal(auth.restoreStatus, 'expired')
  assert.equal(auth.isAuthenticated, false)
  await new Promise((resolve) => setTimeout(resolve, 150))
  assert.equal(refreshes, 2)
  peer.close()
})

test('terminal refresh 401 clears the active session', async (t) => {
  const { auth } = workspace(t, () => Response.json({}, {
    status: 401, headers: { 'WWW-Authenticate': 'Bearer' },
  }), { cookie: true })
  await auth.login('first', 'test', false)
  await assert.rejects(tasksApi.list(), { status: 401 })
  assert.equal(auth.sessionId, null)
  assert.equal(auth.restoreStatus, 'expired')
})

test('a late renewal does not replace an explicitly selected account', async (t) => {
  const renewal = deferred()
  const requested = deferred()
  const { auth } = workspace(t, (url) => {
    if (url === '/api/auth/refresh') {
      requested.resolve()
      return renewal.promise
    }
    return Response.json({}, { status: 401, headers: { 'WWW-Authenticate': 'Bearer' } })
  }, { cookie: true })
  await auth.login('first', 'test', false)
  const action = tasksApi.list().catch(error => error)
  await requested.promise
  const login = auth.login('second', 'test', false)
  renewal.resolve(loginResponse('first', true, 2))
  assert.equal((await action).status, 401)
  assert(await login)
  assert.equal(auth.username, 'second')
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

test('F2 HTTP classifies known rejections by endpoint and preserves structured detail', async (t) => {
  const { requestJson, ApiError, requestNoContent } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
  let reply
  const { auth } = workspace(t, () => reply())
  await auth.login('first', 'password')
  const cases = [
    ['/api/v2/tasks', 'GET', 401, '会话失效', 'authentication'],
    ['/api/v3/history/snapshots/2026-01-01', 'GET', 404, '当天没有已保存的历史快照', 'missing'],
    ['/api/v3/history/snapshots/2026-01-01', 'GET', 404, 'Not Found', 'rejected'],
    ['/api/history/snapshots/2026-01-01', 'GET', 406, '此历史快照需要新版客户端读取', 'incompatible'],
    ['/api/history/snapshots', 'POST', 406, '此日期需要新版客户端保存快照', 'incompatible'],
    ['/api/v3/history/snapshots', 'POST', 409, '当天已保存历史快照', 'duplicate-snapshot'],
    ['/api/v3/history/snapshots', 'POST', 409, '未知冲突', 'conflict'],
    ['/api/tasks', 'GET', 409, '此任务状态需要新版客户端处理', 'upgrade'],
    ['/api/tasks/a', 'PATCH', 409, '该任务须在新版客户端确认联动习惯', 'upgrade'],
    ['/api/tasks/a', 'PATCH', 409, '类似此任务状态需要新版客户端处理', 'conflict'],
    ['/api/tasks', 'POST', 410, '幂等键已过期', 'expired'],
    ['/api/v2/tasks/a/actions', 'POST', 422, { message: '选项无效', habit_results: [] }, 'validation'],
    ['/api/v2/tasks', 'GET', 503, '暂时繁忙', 'unavailable'],
    ['/api/v2/tasks', 'GET', 502, '代理异常', 'server'],
  ]
  for (const [path, method, status, detail, kind] of cases) {
    reply = () => Response.json({ detail }, { status, headers: { 'Retry-After': '2' } })
    await assert.rejects(requestJson(path, { method }), (error) => {
      assert.ok(error instanceof ApiError)
      assert.equal(error.status, status)
      assert.equal(error.kind, kind)
      assert.deepEqual(error.detail, detail)
      assert.equal(error.retryAfter, '2')
      return true
    })
  }
  reply = () => new Response(null, { status: 204, headers: { 'Content-Length': '1' } })
  await assert.rejects(requestNoContent('/api/v2/tasks/a', { method: 'DELETE' }), { kind: 'protocol' })
  reply = () => Response.json({ detail: '忙' }, { status: 503, headers: { 'Retry-After': '???' } })
  await assert.rejects(requestJson('/api/v2/tasks'), { kind: 'unavailable', retryAfter: undefined })
})

test('F2 transport distinguishes network loss, timeout, malformed JSON and unexpected status', async (t) => {
  const { requestJson, tasksApi } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
  let reply
  const { auth } = workspace(t, () => reply())
  await auth.login('first', 'password')
  reply = () => Promise.reject(new TypeError('offline'))
  await assert.rejects(requestJson('/api/v2/tasks'), { kind: 'network' })
  reply = () => Promise.reject(new DOMException('deadline', 'TimeoutError'))
  await assert.rejects(requestJson('/api/v2/tasks'), { kind: 'timeout' })
  reply = () => new Response('{!', { status: 200 })
  await assert.rejects(requestJson('/api/v2/tasks'), { kind: 'protocol' })
  reply = () => Response.json([], { status: 201 })
  await assert.rejects(requestJson('/api/v2/tasks', { expectedStatus: 200 }), { kind: 'protocol' })
  reply = () => Response.json(taskResource(), { status: 201, headers: { 'Idempotency-Status': 'invented' } })
  await assert.rejects(tasksApi.createOnce({ title: '任务', priority: 'medium', status: 'todo' }, crypto.randomUUID()),
    { message: /为避免重复创建，现在不能重试。/ })
})

test('F3-D restore accepts an empty 204 stream and still rejects unexpected bytes', async (t) => {
  const { requestNoContent } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
  let body = ''
  const { auth } = workspace(t, () => {
    const response = new Response(body)
    Object.defineProperty(response, 'status', { value: 204 })
    return response
  })
  await auth.login('first', 'password')
  const path = '/api/v2/recycle-bin/tasks/example/restore'
  await requestNoContent(path, { method: 'POST' })
  body = 'unexpected'
  await assert.rejects(requestNoContent(path, { method: 'POST' }), { kind: 'protocol' })
})

test('F2 D1 never treats upgrade as a missing snapshot or an unknown submission', async (t) => {
  const date = '2026-01-01'
  let gets = 0
  let posts = 0
  let oldReadBlocked = false
  const { auth, pinia } = workspace(t, (_url, method) => {
    if (method === 'POST') {
      posts += 1
      return Response.json({ detail: '此日期需要新版客户端保存快照' }, { status: 406 })
    }
    gets += 1
    if (oldReadBlocked) return Response.json({ detail: '此历史快照需要新版客户端读取' }, { status: 406 })
    return Response.json({ detail: '当天没有已保存的历史快照' }, { status: 404 })
  })
  const store = useHistorySnapshotsStore(pinia)
  await auth.login('first', 'password')
  await store.loadSnapshot(date)
  await store.saveSnapshot(date)
  assert.equal(store.getState(date).kind, 'incompatible')
  await store.saveSnapshot(date)
  assert.equal(gets, 1)
  assert.equal(posts, 1)
  oldReadBlocked = true
  await store.loadSnapshot('2026-01-02')
  assert.equal(store.getState('2026-01-02').kind, 'incompatible')
})

test('F2 Shanghai date changes at 16:00 UTC while date-only arithmetic is stable', async () => {
  const { businessDate, addDays } = await vite.ssrLoadModule('/src/utils/date.ts')
  assert.equal(businessDate(new Date('2026-11-22T15:59:59Z')), '2026-11-22')
  assert.equal(businessDate(new Date('2026-11-22T16:00:00Z')), '2026-11-23')
  assert.equal(businessDate(new Date('2026-11-22T08:00:00-08:00')), '2026-11-23')
  assert.equal(addDays('2024-02-28', 1), '2024-02-29')
  assert.equal(addDays('2024-03-01', -1), '2024-02-29')
})

test('F2 query keys deduplicate and invalidate old/new arrangement days without touching frozen values', async (t) => {
  const { useVersionedCache, ObsoleteReadError } = await vite.ssrLoadModule('/src/stores/versionedCache.ts')
  const { auth, pinia } = workspace(t, () => Response.json({}))
  await auth.login('first', 'password')
  const cache = useVersionedCache(pinia)
  const oldDay = '2026-11-22'
  const newDay = '2026-11-23'
  const untouchedDay = '2026-11-24'
  const delayed = deferred()
  const key = ['daily-summary', oldDay]
  const stale = cache.read(key, () => delayed.promise)
  let extraRead = false
  const duplicate = cache.read(key, async () => { extraRead = true; return 99 })
  const staleDuplicate = assert.rejects(duplicate, ObsoleteReadError)
  await Promise.resolve()
  await cache.read(['daily-plan', newDay], async () => 2)
  await cache.read(['daily-summary', untouchedDay], async () => 3)
  await cache.read(['frozen', oldDay], async () => 4)
  cache.invalidate({ kind: 'arrangement', days: [oldDay, newDay], datesComplete: true })
  assert.equal(await cache.read(key, async () => 6), 6)
  delayed.resolve(1)
  await assert.rejects(stale, ObsoleteReadError)
  await staleDuplicate
  assert.equal(extraRead, false)
  assert.equal(await cache.read(['daily-plan', newDay], async () => 8), 8)
  assert.equal(await cache.read(['daily-summary', untouchedDay], async () => 9), 3)
  assert.equal(await cache.read(['frozen', oldDay], async () => 10), 4)
  const previous = deferred()
  const previousRead = cache.read(['goal', 'detail', 'shared'], () => previous.promise)
  await auth.login('second', 'password')
  assert.equal(await cache.read(['goal', 'detail', 'shared'], async () => 11), 11)
  previous.resolve(12)
  await assert.rejects(previousRead, ObsoleteReadError)
  assert.equal(await cache.read(['frozen', oldDay], async () => 13), 13)
})

test('history completion marks include later audit pages and invalidate after task writes', async (t) => {
  const { useLiveHistoryStore } = await vite.ssrLoadModule('/src/stores/liveHistory.ts')
  const { useVersionedCache } = await vite.ssrLoadModule('/src/stores/versionedCache.ts')
  const { historyV14Api } = await vite.ssrLoadModule('/src/utils/historyV14Api.ts')
  const { auth, pinia } = workspace(t, () => Response.json({}))
  await auth.login('first', 'password')
  const start = '2026-11-01'
  const end = '2026-11-30'
  const event = (business_date) => ({ subject_kind: 'task', event_type: 'task.complete', business_date })
  const events = t.mock.method(historyV14Api, 'events', async (from, through, filters) => {
    assert.equal(from, start)
    assert.equal(through, end)
    assert.deepEqual(filters, { subject_kind: 'task', event_type: 'task.complete', limit: 100, cursor: filters.cursor })
    return filters.cursor === 'page-two'
      ? { items: [event(end), event(start)], next_cursor: null }
      : { items: [event(end), event(end)], next_cursor: 'page-two' }
  })
  const history = useLiveHistoryStore(pinia)
  assert.deepEqual(await history.completionDays(start, end), new Set([end, start]))
  assert.deepEqual(events.mock.calls.map(call => call.arguments[2].cursor), [undefined, 'page-two'])
  assert.deepEqual(await history.completionDays(start, end), new Set([end, start]))
  assert.equal(events.mock.callCount(), 2)
  useVersionedCache(pinia).invalidate({ kind: 'task' })
  assert.deepEqual(await history.completionDays(start, end), new Set([end, start]))
  assert.equal(events.mock.callCount(), 4)
})

test('F2 command recovery queries the original receipt and only replays on explicit action', async (t) => {
  const { useOperationRecovery } = await vite.ssrLoadModule('/src/stores/operationRecovery.ts')
  const { useVersionedWorkspace } = await vite.ssrLoadModule('/src/stores/versionedWorkspace.ts')
  const operationId = crypto.randomUUID()
  const postBodies = []
  let checks = 0
  const receipt = { event_id: operationId, task_revision: 2, business_date: '2026-11-19',
    habit_results: [{ habit_id: 'habit', business_date: '2026-11-18', status: 'reverted' }] }
  const { auth, pinia } = workspace(t, (url, method, body) => {
    if (method === 'POST') {
      postBodies.push(body)
      if (postBodies.length === 1) return Promise.reject(new TypeError('offline'))
      return Response.json(receipt)
    }
    assert.equal(url, '/api/v2/operations/' + operationId)
    checks += 1
    return Response.json({ detail: '操作不存在' }, { status: 404 })
  })
  await auth.login('first', 'password')
  const recovery = useOperationRecovery(pinia)
  const store = useVersionedWorkspace(pinia)
  const body = { action: 'reopen', operation_id: operationId, expected_revision: 1,
    target_completion_id: crypto.randomUUID(), undo_habit_ids: ['habit'] }
  await store.taskAction('task', body)
  assert.equal(recovery.state.kind, 'replayable')
  assert.equal(postBodies.length, 1)
  body.undo_habit_ids.push('unexpected')
  await recovery.replay()
  assert.equal(recovery.state.kind, 'confirmed')
  assert.equal(checks, 2)
  assert.deepEqual(postBodies[0], postBodies[1])
  assert.deepEqual(postBodies[1].undo_habit_ids, ['habit'])
})

test('F2 successful mutations invalidate relationship, task, Habit and date queries without replacing frozen data', async (t) => {
  const { useVersionedCache } = await vite.ssrLoadModule('/src/stores/versionedCache.ts')
  const { useVersionedWorkspace } = await vite.ssrLoadModule('/src/stores/versionedWorkspace.ts')
  const day = '2026-11-19'
  const nextDay = '2026-11-20'
  const calls = []
  const { auth, pinia } = workspace(t, (path, method, body) => {
    calls.push([method, path, body])
    if (path.endsWith('/actions')) return Response.json({ event_id: body.operation_id,
      task_revision: body.expected_revision + 1, business_date: day,
      habit_results: [{ habit_id: 'habit', business_date: day, status: body.action === 'complete' ? 'generated' : 'reverted' }] })
    if (path.includes('/checkins/')) return Response.json({ operation_id: body.operation_id, business_date: day,
      checkin: { habitId: 'habit', date: day, completed: body.completed, created_at: null, updated_at: null },
      sources: [], released_source_ids: [] })
    if (method === 'PATCH') return Response.json({ id: 'arr', task_id: 't', arrangement_date: nextDay, time: null, revision: 2 })
    return new Response(null, { status: 204 })
  })
  await auth.login('first', 'password')
  const cache = useVersionedCache(pinia)
  const store = useVersionedWorkspace(pinia)
  const keys = {
    task: ['task', 'detail', 't'], habit: ['habit', day], plan: ['plan', 'detail', 'p'],
    goal: ['goal', 'detail', 'g'], edge: ['edges', 'plan-tasks', 'p'],
    oldDay: ['daily-plan', day], newDay: ['daily-plan', nextDay],
    arrangement: ['arrangement', day], live: ['daily-summary', day],
  }
  let generation = 0
  await cache.read(['frozen', day], async () => 'frozen')
  async function changes(action, affected) {
    const before = ++generation
    const after = before + 1
    for (const key of Object.values(keys)) await cache.read(key, async () => before)
    await action()
    for (const name of affected) assert.equal(await cache.read(keys[name], async () => after), after, name)
    assert.equal(await cache.read(['frozen', day], async () => 'replacement'), 'frozen')
    cache.invalidate({ kind: 'recycle' })
  }
  const completion = crypto.randomUUID()
  await changes(() => store.taskAction('t', { action: 'complete', expected_revision: 1,
    operation_id: completion, selected_habit_ids: ['habit'] }), ['task', 'habit', 'plan', 'goal', 'live'])
  await changes(() => store.taskAction('t', { action: 'reopen', expected_revision: 2,
    operation_id: crypto.randomUUID(), target_completion_id: completion, undo_habit_ids: ['habit'] }), ['task', 'habit', 'live'])
  await changes(() => store.checkin('habit', day, false, crypto.randomUUID()), ['habit', 'task', 'live'])
  await changes(() => store.setPlanTask('p', 't', { phase_id: 'phase', expected_phase_id: null }), ['edge', 'plan', 'goal', 'live'])
  await changes(() => store.editArrangement('arr', day, { expected_revision: 1, arrangement_date: nextDay }),
    ['arrangement', 'oldDay', 'newDay', 'live'])
  await changes(() => store.remove('arrangements', 'arr'), ['arrangement', 'oldDay'])
  const { canWriteF3 } = await vite.ssrLoadModule('/src/config/api.ts')
  const restore = () => store.restore('arrangements', 'arr', { operation_id: crypto.randomUUID(), expected_revision: 3 })
  if (canWriteF3) {
    await changes(restore, ['arrangement', 'newDay'])
    assert.equal(calls.length, 7)
  } else {
    assert.throws(restore, /当前模式只读/)
    assert.equal(calls.length, 6)
  }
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

test('习惯写入后保留旧月份数据标过期并全部重取，换账号才清空', async (t) => {
  let habit = { id: 'h-cache', name: '跑步', createdAt: '2026-11-01' }
  const completedDates = new Set(['2026-11-30', '2026-12-01'])
  let holdStats = false
  const held = []
  const { app, auth, pinia } = workspace(t, (url, method, body, owner) => {
    if (url.startsWith('/api/habits/stats')) {
      if (holdStats) {
        const gate = deferred()
        held.push({ url, resolve: gate.resolve })
        return gate.promise
      }
      return Response.json(habitStats(url, (date) => owner === '1' && date >= habit.createdAt
        ? [[habit, completedDates.has(date)]] : []))
    }
    if (method === 'POST' && url === '/api/habits/h-cache/rules') {
      return Response.json({
        effective_from: body.effective_from, name: body.name, note: body.note ?? null,
        status: body.status, frequency_kind: body.frequency_kind,
        weekly_target: body.weekly_target, created_at: null,
      }, { status: 201 })
    }
    return Response.json([])
  })
  app.setCurrentDate('2026-12-22')
  const habits = useHabitsStore(pinia)
  await auth.login('first', 'test', false)
  await habits.loadMonth('2026-12-22')
  await habits.loadMonth('2026-11-15')
  assert.equal(habits.isMonthReady('2026-12-22'), true)
  assert.equal(habits.isMonthReady('2026-11-15'), true)
  assert.deepEqual([...habits.getActualDates('h-cache', '2026-11-29', '2026-12-02')],
    ['2026-11-30', '2026-12-01'])

  /* 慢速网络：规则保存成功、月份重取还没回来时，卡片与上月记录不能消失，
   * 但数据已过期，写操作仍被挡住。 */
  holdStats = true
  assert.equal(await habits.updateHabit('h-cache', {
    name: '晨跑', note: null, status: 'active', frequency_kind: 'daily',
    weekly_target: null, effective_from: '2026-12-23',
  }), true)
  assert.deepEqual(habits.getDailyHabits('2026-12-22').map((row) => row.id), ['h-cache'],
    '重取未回时今日卡片不消失')
  assert.deepEqual([...habits.getActualDates('h-cache', '2026-11-29', '2026-12-02')],
    ['2026-11-30', '2026-12-01'], '上月记录保留，跨月连续口径不变')
  assert.equal(habits.hasMonthData('2026-11-15'), true)
  assert.equal(habits.isMonthReady('2026-12-22'), false, '过期数据不能写')
  assert.equal(habits.isMonthReady('2026-11-15'), false)
  assert.equal(await habits.addHabit({
    name: '新习惯', note: null, status: 'active', frequency_kind: 'daily', weekly_target: null,
  }), false, '过期期间新建被挡住')
  const heldEnds = held.map(({ url }) => new URL(url, 'http://test.invalid').searchParams.get('end_date'))
  assert.ok(heldEnds.includes('2026-11-30'), `已加载的 11 月也要重取，实际请求 ${heldEnds}`)
  assert.ok(heldEnds.includes('2026-12-31'), `12 月要重取，实际请求 ${heldEnds}`)

  /* 新数据回来后替换旧数据并恢复可写。 */
  habit = { ...habit, name: '晨跑' }
  completedDates.add('2026-12-22')
  holdStats = false
  for (const { url, resolve } of held.splice(0)) {
    resolve(Response.json(habitStats(url, (date) => date >= habit.createdAt
      ? [[habit, completedDates.has(date)]] : [])))
  }
  await Promise.all([habits.loadMonth('2026-12-22'), habits.loadMonth('2026-11-15')])
  assert.equal(habits.isMonthReady('2026-12-22'), true)
  assert.equal(habits.isMonthReady('2026-11-15'), true)
  assert.deepEqual(habits.getDailyHabits('2026-12-22').map(({ name, completed }) => ({ name, completed })),
    [{ name: '晨跑', completed: true }])

  /* 只有换账号才清空旧数据。 */
  holdStats = true
  await auth.logout()
  await auth.login('second', 'test', false)
  assert.deepEqual(habits.getDailyHabits('2026-12-22'), [], '换账号立即清掉上一账号数据')
  assert.equal(habits.hasMonthData('2026-12-22'), false)
  holdStats = false
  for (const { url, resolve } of held.splice(0)) resolve(Response.json(habitStats(url, () => [])))
  await habits.loadMonth('2026-12-22')
})

test('改今日量保存：等数据变新后才打卡，打卡失败不写进度不报已保存', async () => {
  const { applyHabitFormExtras } = await vite.ssrLoadModule('/src/composables/habitFormExtras.ts')
  const current = {
    expectMode: 'long', skipDates: [], multi: true, dailyTarget: 3, unit: '千米',
    remind: '', icon: 'default', note: '', marks: {}, progress: {},
    frequency: { type: 'daily', n: 1 }, habit_type: 'amount',
  }
  const extras = {
    settings: { dailyTarget: 3, habit_type: 'amount' },
    todayVal: 3, todayTouched: true, markTouched: false,
  }
  const run = async ({ fresh, checkinOk }) => {
    const calls = []
    const persisted = []
    const notices = []
    const ok = await applyHabitFormExtras({
      date: '2026-12-22', completed: false, current, extras,
      waitFresh: async () => { calls.push('waitFresh'); return fresh },
      checkin: async (completed) => { calls.push(`checkin:${completed}`); return checkinOk },
      persist: (patch) => persisted.push(patch),
      notify: {
        success: (msg) => notices.push(['success', msg]),
        error: (msg) => notices.push(['error', msg]),
      },
    })
    return { ok, calls, persisted, notices }
  }

  /* 慢速网络：先等月份重取变新，再发打卡，成功才写进度报已保存。 */
  const slow = await run({ fresh: true, checkinOk: true })
  assert.equal(slow.ok, true)
  assert.deepEqual(slow.calls, ['waitFresh', 'checkin:true'])
  assert.deepEqual(slow.persisted[0].progress, { '2026-12-22': 3 })
  assert.deepEqual(slow.notices, [['success', '已保存']])

  /* 断网：数据变不新就不发打卡、不写进度、不出现已保存，文案分开说。 */
  const offline = await run({ fresh: false, checkinOk: true })
  assert.equal(offline.ok, false)
  assert.deepEqual(offline.calls, ['waitFresh'])
  assert.equal(offline.persisted[0].progress, undefined)
  assert.equal(offline.notices.length, 1)
  assert.equal(offline.notices[0][0], 'error')
  assert.match(offline.notices[0][1], /规则已保存.*打卡没有保存/)

  /* 打卡请求本身失败：同样不写进度、不报成功。 */
  const rejected = await run({ fresh: true, checkinOk: false })
  assert.equal(rejected.ok, false)
  assert.deepEqual(rejected.calls, ['waitFresh', 'checkin:true'])
  assert.equal(rejected.persisted[0].progress, undefined)
  assert.match(rejected.notices[0][1], /规则已保存.*打卡没有保存/)
})
