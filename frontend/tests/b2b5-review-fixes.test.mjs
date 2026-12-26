import assert from 'node:assert/strict'
import { mkdtemp, readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createPinia, disposePinia } from 'pinia'
import { createServer } from 'vite'
import vue from '@vitejs/plugin-vue'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

process.env.VITE_LIFEOS_F3_MODE = 'core'

const root = fileURLToPath(new URL('../', import.meta.url))
const src = join(root, 'src')
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  plugins: [vue()],
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-review-')),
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
const {
  bindItemSettings, deriveHabitDay, persistItemSettings, settingsWithServerProgress,
} = await vite.ssrLoadModule('/src/stores/itemSettings.ts')
const {
  clearCelebrateTracking, consumeConfirmedCelebration, hasCelebrateBaseline, peekCelebrateEvents, reportConfirmedAllDone, resetCelebrateEvents, setCelebrateBaseline,
} = await vite.ssrLoadModule('/src/utils/celebrateEvents.ts')
const HabitDayDetails = (await vite.ssrLoadModule('/src/components/habits/HabitDayDetails.vue')).default

const day = '2026-12-23'

function jwt(id) {
  const claims = Buffer.from(JSON.stringify({ sub: String(id), exp: Math.floor(Date.now() / 1000) + 600, serial: 0 })).toString('base64url')
  return 'header.' + claims + '.signature'
}

function receipt(operationId, habitId, completed, extra = {}) {
  const revision = extra.revision ?? 1
  const value = extra.value ?? null
  const state = extra.state ?? (completed ? 'actual' : 'expected')
  const checkin = {
    habitId, date: day, completed, state, value, revision,
    created_at: null, updated_at: extra.updated_at ?? null,
  }
  return {
    operation_id: operationId, business_date: day, checkin, sources: [], released_source_ids: [],
    replayed: Boolean(extra.replayed),
    current: { habitId, date: day, completed: extra.currentCompleted ?? completed, state, value: extra.currentValue ?? value, revision, exists: true },
  }
}

async function session(t, handler) {
  const storage = new Map()
  const sessionStore = new Map()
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
    value: {
      getItem: (key) => sessionStore.get(key) ?? null,
      setItem: (key, value) => { sessionStore.set(key, String(value)) },
      removeItem: (key) => { sessionStore.delete(key) },
    },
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
  return { auth, pinia, queue, calls, server, storage, receipts, sessionStore }
}

function defaultHandler(path, method, body, ctx) {
  if (path.includes('/operations/')) {
    const id = decodeURIComponent(path.split('/operations/')[1])
    const saved = ctx.receipts.get(id)
    if (saved) return Response.json(saved)
    return Response.json({ detail: '操作不存在' }, { status: 404 })
  }
  if (path.includes('/checkins') && method === 'GET' && !path.includes('/checkins/')) {
    if (ctx.receipts.get('failRead')) return Response.json({ detail: '读取失败' }, { status: 500 })
    return Response.json([...ctx.server.entries()].map(([habitId, row]) => ({
      habitId, date: day, completed: row.completed, state: row.state, value: row.value, revision: row.revision,
      created_at: null, updated_at: row.updated_at ?? null,
    })))
  }
  if (path.includes('/checkins/') && method === 'PUT') {
    const habitId = decodeURIComponent(String(path).match(/habits\/([^/]+)\/checkins\//)[1])
    const prev = ctx.server.get(habitId)
    const prevRev = prev ? prev.revision : 0
    const completed = Boolean(body.completed)
    const value = body.value ?? (completed ? 1 : 0)
    const state = body.state ?? (completed ? 'actual' : (value > 0 ? 'expected' : 'missed'))
    const revision = prevRev + 1
    ctx.server.set(habitId, { completed, revision, value, state, updated_at: '2026-12-23T01:02:03.000Z' })
    const payload = receipt(body.operation_id, habitId, completed, {
      revision, value, state, updated_at: '2026-12-23T01:02:03.000Z',
      currentCompleted: ctx.receipts.get('receiptCurrentCompleted'),
      currentValue: ctx.receipts.get('receiptCurrentValue'),
    })
    ctx.receipts.set(body.operation_id, payload)
    if (ctx.receipts.get('failReadAfterPut')) ctx.receipts.set('failRead', true)
    return Response.json(payload)
  }
  return Response.json([])
}

test('跨设备从服务器 value 恢复中间进度，本机缓存不能盖掉', () => {
  const local = {
    progress: { [day]: 1 }, frequency: { type: 'daily', n: 3 }, habit_type: 'once',
    dailyTarget: 3, marks: {}, skipDates: [],
  }
  const restored = settingsWithServerProgress(local, day, { known: true, completed: false, value: 2 })
  const derived = deriveHabitDay({
    settings: restored, completed: false, date: day, today: day, actualDates: new Set(), streak: 0,
  })
  assert.equal(derived.todayVal, 2)
  assert.notEqual(derived.state, 'done')

  const amountLocal = {
    progress: { [day]: 4 }, frequency: { type: 'daily', n: 1 }, habit_type: 'amount',
    dailyTarget: 5, marks: {}, skipDates: [], unit: '千米',
  }
  const amount = settingsWithServerProgress(amountLocal, day, { known: true, completed: false, value: 2.5 })
  const amountDerived = deriveHabitDay({
    settings: amount, completed: false, date: day, today: day, actualDates: new Set(), streak: 0,
  })
  assert.equal(amountDerived.todayVal, 2.5)
  assert.notEqual(amountDerived.state, 'done')
})

test('确认后回读失败时不把回执 current 当作当前 confirmed', async (t) => {
  const ctx = await session(t, (path, method, body, state) => defaultHandler(path, method, body, state))
  ctx.receipts.set('failReadAfterPut', true)
  ctx.receipts.set('receiptCurrentCompleted', true)
  ctx.receipts.set('receiptCurrentValue', 3)
  const result = ctx.queue.enqueue({
    habitId: 'habit-r', day, intent: { kind: 'relative', delta: 1 },
    habitKind: 'multi', dailyN: 3, dailyTarget: 3, observedCompleted: false, recordedVal: 0,
  })
  assert.equal(await result.settled, 'unknown')
  const op = ctx.queue.outcomeOf(result.operationId)
  assert.equal(op?.status, 'unknown')
  assert.match(op?.error ?? '', /已经提交，但读不到最新状态，请稍后核对。/)
  const confirmed = ctx.queue.confirmed['1|habit-r|' + day]
  assert.equal(confirmed?.completed === true && confirmed?.value === 3, false)
  assert.equal(ctx.queue.confirmedEvents.some((event) => event.operationId === result.operationId), false)
})

test('刷新恢复确认后上报全勤边沿，同一操作去重，首次已全勤不播放', async (t) => {
  const ctx = await session(t, defaultHandler)
  const opId = '33333333-3333-4333-8333-333333333333'
  ctx.server.set('habit-a', { completed: true, revision: 1, value: 1, state: 'actual' })
  ctx.receipts.set(opId, receipt(opId, 'habit-a', true, { revision: 1, value: 1, state: 'actual', updated_at: '2026-12-22T16:00:00.000Z' }))
  ctx.storage.set('lifeos.web.habit-day-queue.v1.1', JSON.stringify({
    version: 1,
    ops: [{
      operationId: opId, userId: 1, habitId: 'habit-a', day, seq: 1,
      intent: { kind: 'relative_set_completed', completed: true },
      habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false,
      sendSnapshot: {
        mode: 'core', targetCompleted: true, targetValue: null, localOnly: false,
        body: { completed: true, operation_id: opId, expected_revision: 0 }, expectedRevision: 0,
      },
      status: 'sending', createdAt: 1,
    }],
  }))
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  setApiSessionProvider(auth.getRequestSession)
  await auth.login('first', 'password')
  const restored = useHabitDayQueue(pinia)
  const started = Date.now()
  while (Date.now() - started < 3000 && !restored.confirmedEvents.some((event) => event.operationId === opId)) {
    await new Promise((resolve) => setTimeout(resolve, 20))
  }
  const event = restored.confirmedEvents.find((item) => item.operationId === opId)
  assert.ok(event)
  assert.equal(event.occurredAtSource, 'server')
  assert.equal(event.occurredAt, Date.parse('2026-12-22T16:00:00.000Z'))

  clearCelebrateTracking()
  setCelebrateBaseline(1, day, false)
  setCelebrateBaseline(1, day, true)
  reportConfirmedAllDone({ userId: 1, day, allDone: true, operationId: opId, occurredAt: event.occurredAt })
  reportConfirmedAllDone({ userId: 1, day, allDone: true, operationId: opId, occurredAt: event.occurredAt })
  assert.equal(peekCelebrateEvents().length, 1)
  assert.equal(peekCelebrateEvents()[0].occurredAt, Date.parse('2026-12-22T16:00:00.000Z'))

  clearCelebrateTracking()
  setCelebrateBaseline(1, day, true)
  reportConfirmedAllDone({ userId: 1, day, allDone: true, operationId: 'first-load', occurredAt: event.occurredAt })
  assert.equal(peekCelebrateEvents().length, 0)
  disposePinia(pinia)
})

test('历史页 missed/skipped 且 value>0 不显示进行中', async () => {
  const stamp = '2026-12-23T01:00:00Z'
  const html = await renderToString(createSSRApp(HabitDayDetails, {
    date: day,
    items: [
      { id: 'a', audit: { completed: false, state: 'missed', value: 2, created_at: stamp, updated_at: stamp } },
      { id: 'b', audit: { completed: false, state: 'skipped', value: 3, created_at: stamp, updated_at: stamp } },
      { id: 'c', audit: { completed: false, state: 'expected', value: 1, created_at: stamp, updated_at: stamp } },
    ],
  }))
  assert.match(html, /未完成/)
  assert.match(html, /已跳过/)
  assert.match(html, /进行中（进度 1）/)
  assert.equal(html.includes('进行中（进度 2）'), false)
  assert.equal(html.includes('进行中（进度 3）'), false)
})

test('页面派生接入服务器 value', async () => {
  const habits = await readFile(join(src, 'views/HabitsView.vue'), 'utf8')
  const dashboard = await readFile(join(src, 'views/DashboardView.vue'), 'utf8')
  assert.match(habits, /settingsWithServerProgress/)
  assert.match(dashboard, /settingsWithServerProgress/)
})

test('服务器状态未知时不把本机中间进度显示成已确认进度', () => {
  const local = {
    progress: { [day]: 1 }, frequency: { type: 'daily', n: 3 }, habit_type: 'once',
    dailyTarget: 3, marks: {}, skipDates: [],
  }
  const unknown = settingsWithServerProgress(local, day, { known: false, completed: false, value: null })
  const derived = deriveHabitDay({
    settings: unknown, completed: false, date: day, today: day, actualDates: new Set(), streak: 0,
  })
  assert.equal(derived.todayVal, 0)
  assert.notEqual(derived.state, 'partial')
  assert.equal(local.progress[day], 1)

  const amountLocal = {
    progress: { [day]: 4 }, frequency: { type: 'daily', n: 1 }, habit_type: 'amount',
    dailyTarget: 5, marks: {}, skipDates: [], unit: '千米',
  }
  const amount = settingsWithServerProgress(amountLocal, day, { known: false, completed: false, value: null })
  const amountDerived = deriveHabitDay({
    settings: amount, completed: false, date: day, today: day, actualDates: new Set(), streak: 0,
  })
  assert.notEqual(amountDerived.todayVal, 4)
  assert.notEqual(amountDerived.state, 'partial')
})

test('重新核对成功后的全勤边沿在服务器状态可靠前不消费，可靠后只计一次', async (t) => {
  const ctx = await session(t, defaultHandler)
  ctx.receipts.set('failReadAfterPut', true)
  const result = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false, recordedVal: 0,
  })
  assert.equal(await result.settled, 'unknown')
  assert.equal(ctx.queue.confirmedEvents.some((event) => event.operationId === result.operationId), false)

  ctx.receipts.set('failRead', false)
  ctx.receipts.set('failReadAfterPut', false)
  await ctx.queue.recheck(result.operationId)
  const started = Date.now()
  while (Date.now() - started < 3000 && !ctx.queue.confirmedEvents.some((event) => event.operationId === result.operationId)) {
    await new Promise((resolve) => setTimeout(resolve, 20))
  }
  const event = ctx.queue.confirmedEvents.find((item) => item.operationId === result.operationId)
  assert.ok(event, '重新核对成功后应产生确认事件')
  assert.equal(ctx.queue.outcomeOf(result.operationId)?.status, 'confirmed')

  const habits = await readFile(join(src, 'views/HabitsView.vue'), 'utf8')
  const dashboard = await readFile(join(src, 'views/DashboardView.vue'), 'utf8')
  for (const page of [habits, dashboard]) {
    assert.match(page, /consumeConfirmedCelebration/)
    assert.match(page, /if \(consumed\) seenConfirmedOps\.add\(event\.operationId\)/)
    assert.doesNotMatch(page, /seenConfirmedOps\.add\(event\.operationId\)\n\s+reportConfirmedAllDone/)
  }

  clearCelebrateTracking()
  setCelebrateBaseline(1, day, false)
  const seen = new Set()
  const consumeLikePage = (reliable, allDone) => {
    if (seen.has(event.operationId)) return
    const consumed = consumeConfirmedCelebration({
      userId: 1, day, allDone, reliable, operationId: event.operationId, occurredAt: event.occurredAt,
    })
    if (consumed) seen.add(event.operationId)
  }
  consumeLikePage(false, true)
  assert.equal(seen.has(event.operationId), false)
  assert.equal(peekCelebrateEvents().length, 0)

  consumeLikePage(true, true)
  assert.equal(seen.has(event.operationId), true)
  assert.equal(peekCelebrateEvents().length, 1)

  consumeLikePage(true, true)
  consumeConfirmedCelebration({
    userId: 1, day, allDone: true, reliable: true, operationId: event.operationId, occurredAt: event.occurredAt,
  })
  assert.equal(peekCelebrateEvents().length, 1)

  clearCelebrateTracking()
  setCelebrateBaseline(1, day, true)
  const firstSeen = new Set()
  const consumedFirst = consumeConfirmedCelebration({
    userId: 1, day, allDone: true, reliable: true, operationId: 'first-load-all-done',
  })
  if (consumedFirst) firstSeen.add('first-load-all-done')
  assert.equal(peekCelebrateEvents().length, 0)
})

test('点击确认在基线未建立或状态不可靠时不改基线，可靠后边沿只播放一次', async (t) => {
  const ctx = await session(t, defaultHandler)
  clearCelebrateTracking()
  let reliable = false
  const checkin = useHabitCheckin(() => {}, () => {}, {
    isServerAllDone: () => true,
    isServerAllDoneReliable: () => reliable,
  })
  await checkin.toggle({
    id: 'habit-a', name: '阅读', date: day, completed: false,
    derived: { state: 'none', offSchedule: false, recorded: false, todayVal: 0, streakText: '' },
  })
  const event = ctx.queue.confirmedEvents.at(-1)
  assert.ok(event, '点击确认后应留下 confirmedEvents')
  assert.equal(hasCelebrateBaseline(1, day), false)
  assert.equal(peekCelebrateEvents().length, 0)

  setCelebrateBaseline(1, day, false)
  consumeConfirmedCelebration({
    userId: 1, day, allDone: true, reliable: false,
    operationId: event.operationId, occurredAt: event.occurredAt,
  })
  assert.equal(peekCelebrateEvents().length, 0)

  reliable = true
  const seen = new Set()
  const consumeLikeWatch = () => {
    if (seen.has(event.operationId)) return
    const consumed = consumeConfirmedCelebration({
      userId: 1, day, allDone: true, reliable: true,
      operationId: event.operationId, occurredAt: event.occurredAt,
    })
    if (consumed) seen.add(event.operationId)
  }
  consumeLikeWatch()
  assert.equal(peekCelebrateEvents().length, 1)
  consumeLikeWatch()
  consumeConfirmedCelebration({
    userId: 1, day, allDone: true, reliable: true,
    operationId: event.operationId, occurredAt: event.occurredAt,
  })
  assert.equal(peekCelebrateEvents().length, 1)

  const composable = await readFile(join(src, 'composables/useHabitCheckin.ts'), 'utf8')
  assert.match(composable, /consumeConfirmedCelebration/)
  assert.doesNotMatch(composable, /reportConfirmedAllDone/)
})

test('编辑弹窗确认在基线未建立或状态不可靠时留给 confirmedEvents，可靠后只播放一次', async (t) => {
  const ctx = await session(t, defaultHandler)
  clearCelebrateTracking()
  const result = ctx.queue.enqueue({
    habitId: 'habit-a', day, intent: { kind: 'relative_set_completed', completed: true },
    habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: false, recordedVal: 0,
  })
  assert.equal(await result.settled, 'confirmed')
  const event = ctx.queue.confirmedEvents.find((item) => item.operationId === result.operationId)
  assert.ok(event)

  const habits = await readFile(join(src, 'views/HabitsView.vue'), 'utf8')
  const edit = habits.slice(habits.indexOf('function reportEditConfirmed'), habits.indexOf('function reportEditConfirmed') + 900)
  assert.match(edit, /consumeConfirmedCelebration/)
  assert.match(edit, /reliable: isServerAllDoneReliable\(day\)/)
  assert.match(edit, /if \(consumed\) seenConfirmedOps\.add\(operationId\)/)
  assert.doesNotMatch(edit, /reportConfirmedAllDone/)

  const seen = new Set()
  const reportEditLikePage = (reliable) => {
    const consumed = consumeConfirmedCelebration({
      userId: 1, day, allDone: true, reliable,
      operationId: event.operationId, occurredAt: event.occurredAt,
    })
    if (consumed) seen.add(event.operationId)
    return consumed
  }
  assert.equal(reportEditLikePage(true), false)
  assert.equal(hasCelebrateBaseline(1, day), false)
  assert.equal(seen.has(event.operationId), false)

  setCelebrateBaseline(1, day, false)
  assert.equal(reportEditLikePage(false), false)
  assert.equal(seen.has(event.operationId), false)
  assert.equal(peekCelebrateEvents().length, 0)

  assert.equal(reportEditLikePage(true), true)
  assert.equal(peekCelebrateEvents().length, 1)
  if (!seen.has(event.operationId)) reportEditLikePage(true)
  consumeConfirmedCelebration({
    userId: 1, day, allDone: true, reliable: true,
    operationId: event.operationId, occurredAt: event.occurredAt,
  })
  assert.equal(peekCelebrateEvents().length, 1)

  clearCelebrateTracking()
  setCelebrateBaseline(1, day, true)
  consumeConfirmedCelebration({
    userId: 1, day, allDone: true, reliable: true, operationId: 'first-load-edit',
  })
  assert.equal(peekCelebrateEvents().length, 0)
})

function pageWatch(events, seen, reliable, allDone) {
  for (const event of events) {
    if (event.userId !== 1 || seen.has(event.operationId)) continue
    const consumed = consumeConfirmedCelebration({
      userId: 1,
      day: event.day,
      allDone,
      reliable,
      operationId: event.operationId,
      occurredAt: event.occurredAt,
    })
    if (consumed) seen.add(event.operationId)
  }
}

test('切页后旧点击确认再次进入不改写基线，之后等待可靠状态的全勤边沿仍播放一次', async (t) => {
  const ctx = await session(t, defaultHandler)
  clearCelebrateTracking()
  setCelebrateBaseline(1, day, false)

  let reliable = true
  let allDone = false
  const checkin = useHabitCheckin(() => {}, () => {}, {
    isServerAllDone: () => allDone,
    isServerAllDoneReliable: () => reliable,
  })
  const target = (completed) => ({
    id: 'habit-a', name: '阅读', date: day, completed,
    derived: { state: completed ? 'done' : 'none', offSchedule: false, recorded: completed, todayVal: completed ? 1 : 0, streakText: '' },
  })

  allDone = true
  await checkin.toggle(target(false))
  const first = ctx.queue.confirmedEvents.at(-1)
  assert.ok(first, '点击 A 应产生确认事件')
  assert.equal(peekCelebrateEvents().length, 1)
  assert.equal(peekCelebrateEvents()[0].sourceOperationId, first.operationId)

  allDone = false
  await checkin.toggle(target(true))
  const undo = ctx.queue.confirmedEvents.at(-1)
  assert.ok(undo && undo.operationId !== first.operationId, '点击 U 应产生撤销确认')
  assert.equal(ctx.server.get('habit-a')?.completed, false)
  assert.equal(peekCelebrateEvents().length, 1)

  // 路由切换只清 pending，不清基线和已判断操作；新页面的局部 seenConfirmedOps 为空。
  resetCelebrateEvents()
  assert.equal(peekCelebrateEvents().length, 0)
  const remounted = new Set()

  pageWatch(ctx.queue.confirmedEvents, remounted, false, false)
  assert.equal(remounted.size, 0)

  reliable = false
  allDone = true
  await checkin.toggle(target(false))
  const again = ctx.queue.confirmedEvents.at(-1)
  assert.ok(again && again.operationId !== first.operationId && again.operationId !== undo.operationId)
  assert.equal(ctx.server.get('habit-a')?.completed, true)
  assert.equal(peekCelebrateEvents().length, 0)
  assert.equal(remounted.has(again.operationId), false)

  // 状态变可靠。读到全勤时不覆盖已保存的未全勤。
  setCelebrateBaseline(1, day, true)
  pageWatch(ctx.queue.confirmedEvents, remounted, true, true)
  const played = peekCelebrateEvents()
  assert.equal(played.length, 1)
  assert.equal(played[0].sourceOperationId, again.operationId)
  assert.equal(played.some((event) => event.sourceOperationId === first.operationId), false)

  pageWatch(ctx.queue.confirmedEvents, remounted, true, true)
  pageWatch(ctx.queue.confirmedEvents, new Set(), true, true)
  assert.equal(peekCelebrateEvents().length, 1)
  assert.equal(peekCelebrateEvents()[0].sourceOperationId, again.operationId)
})

test('切页后旧编辑确认再次进入不改写基线，之后等待可靠状态的全勤边沿仍播放一次', async (t) => {
  const ctx = await session(t, defaultHandler)
  clearCelebrateTracking()
  setCelebrateBaseline(1, day, false)

  const confirmEdit = async (completed) => {
    const result = ctx.queue.enqueue({
      habitId: 'habit-a', day,
      intent: { kind: 'relative_set_completed', completed },
      habitKind: 'once', dailyN: 1, dailyTarget: 1, observedCompleted: !completed, recordedVal: completed ? 0 : 1,
    })
    assert.equal(await result.settled, 'confirmed')
    const event = ctx.queue.confirmedEvents.find((item) => item.operationId === result.operationId)
    assert.ok(event)
    return event
  }
  const reportEditLikePage = (event, reliable, allDone, seen) => {
    const consumed = consumeConfirmedCelebration({
      userId: 1, day, allDone, reliable, operationId: event.operationId, occurredAt: event.occurredAt,
    })
    if (consumed) seen.add(event.operationId)
    return consumed
  }

  const seen = new Set()
  const first = await confirmEdit(true)
  assert.equal(reportEditLikePage(first, true, true, seen), true)
  assert.equal(peekCelebrateEvents().length, 1)

  const undo = await confirmEdit(false)
  assert.equal(reportEditLikePage(undo, true, false, seen), true)
  assert.equal(peekCelebrateEvents().length, 1)

  resetCelebrateEvents()
  const remounted = new Set()
  pageWatch(ctx.queue.confirmedEvents, remounted, false, false)
  assert.equal(remounted.size, 0)

  const again = await confirmEdit(true)
  assert.equal(reportEditLikePage(again, false, true, remounted), false)
  assert.equal(peekCelebrateEvents().length, 0)

  setCelebrateBaseline(1, day, true)
  pageWatch(ctx.queue.confirmedEvents, remounted, true, true)
  assert.equal(peekCelebrateEvents().length, 1)
  assert.equal(peekCelebrateEvents()[0].sourceOperationId, again.operationId)

  pageWatch(ctx.queue.confirmedEvents, new Set(), true, true)
  reportEditLikePage(first, true, true, new Set())
  assert.equal(peekCelebrateEvents().length, 1)

  clearCelebrateTracking()
  setCelebrateBaseline(1, day, true)
  consumeConfirmedCelebration({
    userId: 1, day, allDone: true, reliable: true, operationId: 'first-load-after-switch',
  })
  assert.equal(peekCelebrateEvents().length, 0)
})
