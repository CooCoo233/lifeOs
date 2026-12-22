import assert from 'node:assert/strict'
import { mkdtemp, readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-mobile-')),
  resolve: { alias: { '@': join(root, 'src') } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
})
after(() => vite.close())

const logic = await vite.ssrLoadModule('/src/mobile/logic.ts')
const localDraft = await vite.ssrLoadModule('/src/utils/localDraft.ts')

test('问候按上海业务小时切换，12 点进入下午，18 点进入夜晚', () => {
  assert.equal(logic.skyForHour(4).period, 'night')
  assert.equal(logic.skyForHour(5).period, 'morning')
  assert.equal(logic.skyForHour(11).period, 'morning')
  assert.equal(logic.skyForHour(12).period, 'day')
  assert.equal(logic.skyForHour(17).period, 'day')
  assert.equal(logic.skyForHour(18).period, 'night')
  assert.match(logic.skyForHour(9).greet, /早上好/)
})

test('一周日期从周起始对齐且包含选中日', () => {
  const days = logic.weekDates('2026-12-15', 1)
  assert.equal(days.length, 7)
  assert.equal(days[0] <= '2026-12-15' && days[6] >= '2026-12-15', true)
  assert.equal(new Set(days).size, 7)
})

test('搜索匹配标题和备注并标出关键词', () => {
  assert.equal(logic.matchesQuery({ title: '晨跑', note: '' }, '晨'), true)
  assert.equal(logic.matchesQuery({ title: '读书', note: '晚上回顾' }, '回顾'), true)
  assert.equal(logic.matchesQuery({ title: '读书', note: '晚上' }, '计划'), false)
  assert.equal(logic.matchesQuery({ title: '读书', note: '' }, '  '), false)
  assert.deepEqual(logic.splitHighlight('晨跑打卡', '跑'), [
    { text: '晨', hit: false }, { text: '跑', hit: true }, { text: '打卡', hit: false },
  ])
})

test('账号和删除类操作不能进入离线队列', () => {
  for (const kind of ['delete', 'purge', 'restore', 'login', 'logout', 'register']) {
    assert.equal(logic.offlinePolicy(kind), 'refuse')
  }
  for (const kind of ['checkin', 'edit', 'create']) assert.equal(logic.offlinePolicy(kind), 'queue')
})

test('未开始且没有今天截止的任务仍留在进行中', () => {
  const groups = logic.groupTasks([
    { id: 'a', title: '任务验收A', due: null, done: false, life: 'not_started', status: 'not_started' },
    { id: 'b', title: '明天', due: '2026-12-16', done: false, life: 'not_started', status: 'not_started' },
    { id: 'c', title: '今天', due: '2026-12-15', done: false, life: 'not_started', status: 'not_started' },
    { id: 'd', title: '旧任务', due: null, done: false, status: 'todo' },
    { id: 'e', title: '完成', due: null, done: true, life: 'in_progress', status: 'completed' },
    { id: 'f', title: '归档', due: null, done: false, life: 'archived', status: 'archived' },
  ], '2026-12-15')
  assert.deepEqual(groups.doing.map((item) => item.id), ['a', 'b', 'd'])
  assert.deepEqual(groups.due.map((item) => item.id), ['c'])
  assert.deepEqual(groups.done.map((item) => item.id), ['e'])
})

test('回收保留天数和热力等级按已有数据计算', () => {
  const now = Date.parse('2026-12-15T00:00:00Z')
  assert.equal(logic.retentionDays('2026-12-20T00:00:00Z', now), 5)
  assert.equal(logic.retentionDays(null, now), null)
  assert.equal(logic.heatLevel(null), 0)
  assert.equal(logic.heatLevel(0), 0)
  assert.equal(logic.heatLevel(39), 1)
  assert.equal(logic.heatLevel(100), 4)
  assert.equal(logic.letterAvatar(' 小树 '), '小')
  assert.equal(logic.parseClock('07:30'), '07:30')
  assert.equal(logic.parseClock('7:30'), null)
})

/* 设计说明 38–43：频率四档 / 休息 / 配额分母 / 彩带防抖 */
const freqBase = { extraDates: [], actualLog: {}, weekStartsOn: 1, serverDoneOnDate: false }

test('每月配额未满时今天没打也欠着进分母，打满进休息', () => {
  const input = {
    ...freqBase,
    frequency: { type: 'monthly', count: 4, interval_days: null },
    actualLog: { '2026-12-03': 1, '2026-12-10': 1, '2026-12-17': 1 },
    date: '2026-12-20', today: '2026-12-20',
  }
  const owing = logic.frequencyState(input)
  assert.equal(owing.due, true)
  assert.equal(owing.resting, false)
  assert.equal(owing.quotaDone, 3)
  assert.equal(owing.periodLabel, '本月')
  assert.equal(owing.expectToday, true)
  const full = logic.frequencyState({
    ...input, actualLog: { ...input.actualLog, '2026-12-20': 1 }, serverDoneOnDate: true,
  })
  assert.equal(full.resting, true)
  assert.equal(full.due, false)
  assert.equal(full.quotaDone, 4)
  assert.equal(full.expectToday, false)
})

test('每周配额只认实际，预期不计；行显示本周进度与连续周', () => {
  const state = logic.frequencyState({
    ...freqBase,
    frequency: { type: 'weekly', count: 3, interval_days: null },
    actualLog: {
      '2026-12-07': 1, '2026-12-09': 1, '2026-12-11': 1,
      '2026-12-14': 1, '2026-12-16': 1, '2026-12-18': 1,
      '2026-12-21': 1,
    },
    date: '2026-12-22', today: '2026-12-22',
  })
  assert.equal(state.quotaDone, 1)
  assert.equal(state.due, true)
  assert.equal(state.streakCycles, 2)
  assert.equal(state.streakUnit, '周')
  assert.match(logic.frequencyLabel(state, { type: 'weekly', count: 3, interval_days: null }), /本周 1 \/ 3/)
})

test('自定义间隔休息日不进分母，额外完成不计配额也不增连续', () => {
  const input = {
    ...freqBase,
    frequency: { type: 'interval', count: 1, interval_days: 2 },
    frequencyAnchor: '2026-12-19',
    actualLog: { '2026-12-15': 1, '2026-12-17': 1, '2026-12-19': 1 },
    date: '2026-12-20', today: '2026-12-20',
  }
  const rest = logic.frequencyState(input)
  assert.equal(rest.resting, true)
  assert.equal(rest.due, false)
  assert.equal(rest.nextDue, '2026-12-21')
  assert.equal(rest.streakCycles, 3)
  assert.equal(rest.expectToday, false)
  const extra = logic.frequencyState({
    ...input, extraDates: ['2026-12-20'],
    actualLog: { ...input.actualLog, '2026-12-20': 1 }, serverDoneOnDate: true,
  })
  assert.equal(extra.extraDone, true)
  assert.equal(extra.resting, true)
  assert.equal(extra.streakCycles, 3)
  const dueDay = logic.frequencyState({ ...input, date: '2026-12-21', today: '2026-12-21' })
  assert.equal(dueDay.due, true)
  assert.equal(dueDay.expectToday, true)
})

test('每日多次与连续月；全完成彩带只在补满那一下且播放中防抖', () => {
  const daily = logic.frequencyState({
    ...freqBase,
    frequency: { type: 'daily', count: 2, interval_days: null },
    actualLog: { '2026-12-20': 1 },
    date: '2026-12-20', today: '2026-12-20',
  })
  assert.equal(daily.due, true)
  assert.equal(daily.quotaDone, 1)
  assert.equal(daily.streakCycles, null)
  assert.equal(logic.shouldCelebrate({ done: 2, total: 3 }, { done: 3, total: 3 }, false, true), true)
  assert.equal(logic.shouldCelebrate({ done: 3, total: 3 }, { done: 3, total: 3 }, false, true), false)
  assert.equal(logic.shouldCelebrate({ done: 2, total: 3 }, { done: 3, total: 3 }, true, true), false)
  assert.equal(logic.shouldCelebrate({ done: 2, total: 3 }, { done: 3, total: 3 }, false, false), false)
  assert.equal(logic.shouldCelebrate(null, { done: 3, total: 3 }, false, true), false)
  assert.equal(logic.shouldCelebrate({ done: 0, total: 0 }, { done: 3, total: 3 }, false, true), false)
  assert.equal(logic.shouldCelebrate({ done: 2, total: 3 }, { done: 2, total: 2 }, false, true), true)
  let egg = logic.nextCelebrateLevel(0, 0, 1000)
  assert.deepEqual(egg, { level: 1, count: 1, lastAt: 1000 })
  for (let i = 2; i <= 5; i++) egg = logic.nextCelebrateLevel(egg.count, egg.lastAt, 1000 + i * 1000)
  assert.deepEqual(egg, { level: 5, count: 0, lastAt: 0 })
  assert.equal(logic.nextCelebrateLevel(3, 1000, 1000 + logic.CELEBRATE_WINDOW_MS + 1).level, 1)
  assert.deepEqual([...logic.CELEBRATE_PIECES], [36, 72, 120, 180, 320])
})

test('手机草稿：基线相同不存、改一半可恢复、跨天/基线变/旧格式丢弃、按账号隔离', async () => {
  const store = new Map()
  globalThis.localStorage = {
    getItem: (key) => store.get(key) ?? null,
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  }
  const baseline = { name: '跑步', amountTarget: 3 }
  const edited = { ...baseline, name: '晨跑' }
  localDraft.saveDraft('u1:mobile:habit:edit:h1', edited)
  assert.equal(localDraft.syncScopedDraft('u1:mobile:habit:edit:h1', { ...baseline }, baseline, '2026-12-22'), false)
  assert.equal(store.size, 0)
  assert.equal(localDraft.syncScopedDraft('u1:mobile:habit:edit:h1', edited, baseline, '2026-12-22'), true)
  assert.deepEqual(localDraft.loadScopedDraft('u1:mobile:habit:edit:h1', baseline, '2026-12-22'), edited)
  assert.equal(localDraft.loadScopedDraft('u2:mobile:habit:edit:h1', baseline, '2026-12-22'), undefined)
  assert.equal(localDraft.loadScopedDraft('u1:mobile:habit:edit:h1', baseline, '2026-12-23'), undefined)
  assert.equal(store.size, 0)
  localDraft.syncScopedDraft('u1:mobile:habit:edit:h1', edited, baseline, '2026-12-22')
  assert.equal(localDraft.loadScopedDraft('u1:mobile:habit:edit:h1', { ...baseline, amountTarget: 5 }, '2026-12-22'), undefined)
  localDraft.saveDraft('u1:mobile:habit:edit:h1', { ...edited, todayAmount: 3, dayMark: 'missed' })
  assert.equal(localDraft.loadScopedDraft('u1:mobile:habit:edit:h1', baseline, '2026-12-22'), undefined)
  assert.equal(store.size, 0)

  const sheet = await readFile(join(root, 'src/mobile/parts/RecordSheet.vue'), 'utf8')
  assert.match(sheet, /auth\.user\?\.id/)
  assert.match(sheet, /syncScopedDraft/)
  assert.match(sheet, /loadScopedDraft/)
  const snapshotBody = sheet.slice(sheet.indexOf('function snapshot()'), sheet.indexOf('function applySnapshot'))
  assert.equal(/todayAmount|dayMark/.test(snapshotBody), false, snapshotBody)
})

test('手机改今日量：打卡请求失败时本地进度不先落账', async (t) => {
  const store = new Map()
  globalThis.localStorage = {
    getItem: (key) => store.get(key) ?? null,
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  }
  globalThis.sessionStorage = globalThis.localStorage
  const originalFetch = globalThis.fetch
  const requests = []
  globalThis.fetch = async (url, options = {}) => {
    requests.push(`${options.method ?? 'GET'} ${url}`)
    if (String(url).endsWith('/api/auth/login')) {
      const claims = Buffer.from(JSON.stringify({
        sub: '1', exp: Math.floor(Date.now() / 1000) + 3600,
      })).toString('base64url')
      return Response.json({
        token_type: 'bearer', access_token: `header.${claims}.signature`,
        user: { id: 1, username: 'first', nickname: 'first' },
      })
    }
    if (String(url).includes('/checkins/')) {
      return Response.json({ detail: '打卡服务暂不可用' }, { status: 503 })
    }
    return Response.json([])
  }
  t.after(() => { globalThis.fetch = originalFetch })
  const { createPinia, setActivePinia } = await import('pinia')
  setActivePinia(createPinia())
  const offline = await vite.ssrLoadModule('/src/mobile/offline.ts')
  offline.online.value = true
  const { useAuthStore } = await vite.ssrLoadModule('/src/stores/auth.ts')
  const { setApiSessionProvider } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
  const auth = useAuthStore()
  setApiSessionProvider(auth.getRequestSession)
  t.after(() => setApiSessionProvider(() => null))
  await auth.login('first', 'test', false)
  const actions = await vite.ssrLoadModule('/src/mobile/actions.ts')
  const profile = await vite.ssrLoadModule('/src/mobile/profile.ts')
  await assert.rejects(
    actions.recordTodayAmount('h-amount', '2026-12-22', 3, 3, false),
    /打卡|没有保存|暂不可用/,
  )
  assert.ok(requests.some((row) => row.startsWith('PUT ') && row.includes('/checkins/')),
    `应发出打卡请求，实际 ${requests}`)
  assert.equal(profile.itemSettings('habit', 'h-amount').progress['2026-12-22'], undefined,
    '打卡失败不能把今日量写成本地已完成')
})

/* 系统推荐：模板解析、已添加判定、添加编排（与网页端同一口径） */
const recoFlow = await vite.ssrLoadModule('/src/mobile/recoFlow.ts')

test('推荐兜底模板与后端 id 一一对应，目标模板关联习惯与阈值齐全', () => {
  const ids = recoFlow.localTemplates.map((item) => item.id)
  assert.deepEqual([...ids].sort(), [
    'goal-emergency-fund', 'goal-monthly-saving', 'habit-early-rise', 'habit-early-sleep',
    'habit-meditate', 'habit-run', 'habit-steps', 'habit-strength', 'habit-stretch',
    'habit-water', 'longterm-coding', 'longterm-english', 'longterm-reading',
    'plan-evening', 'plan-focus', 'plan-morning', 'task-daily-plan', 'task-inbox-zero',
    'task-monthly-summary', 'task-weekly-review',
  ])
  const parsed = recoFlow.parseRecoTemplate({
    id: 'goal-monthly-saving', category_label: '财务管理', title: '每月定存', description: 'x', icon: 'money',
    associated_habits: [
      { title: '每日记账', icon: 'money', frequency: { type: 'daily', count: 1, interval_days: null }, habit_type: 'one_step' },
      { title: '每周核对支出', icon: 'money', frequency: { type: 'weekly', count: 1, interval_days: null }, habit_type: 'one_step' },
    ],
    milestones: [
      { name: '累计定存 6 次', threshold_kind: 'count', threshold_value: 6, threshold_unit: '次' },
      { name: '累计定存 12 次', threshold_kind: 'count', threshold_value: 12, threshold_unit: '次' },
    ],
  }, 'goal')
  assert.deepEqual(parsed.derivedHabits.map((habit) => habit.title), ['每日记账', '每周核对支出'])
  assert.deepEqual(parsed.thresholds.map((row) => [row.name, row.kind, row.value]),
    [['累计定存 6 次', 'count', 6], ['累计定存 12 次', 'count', 12]])
})

test('推荐已添加只认现存条目的来源标识：删后可再加', () => {
  const markerOf = (id) => ({ g1: 'goal-monthly-saving' })[id]
  assert.equal(recoFlow.recoIsAdded('goal-monthly-saving', ['g1'], markerOf), true)
  assert.equal(recoFlow.recoIsAdded('goal-monthly-saving', [], markerOf), false)
  assert.equal(recoFlow.recoIsAdded('goal-monthly-saving', ['mine'], markerOf), false)
})

test('推荐编排：关联习惯全建、部分失败如实列出、未确认不当成功', async () => {
  const template = recoFlow.localTemplates.find((item) => item.id === 'longterm-english')
  const calls = []
  const deps = {
    findHabitByRecoId: async () => '',
    createHabit: async (tpl, habit) => { calls.push(['habit', habit.title]); return `h-${habit.title}` },
    createPlan: async () => 'p1',
    createTask: async () => 't1',
    createGoal: async () => 'g1',
    createLongterm: async () => { calls.push(['long']); return 'l1' },
    createMilestone: async () => {},
    createPhase: async (planId, threshold) => {
      calls.push(['phase', threshold.name])
      if (threshold.value === 60) throw new Error('结果未确认')
    },
    linkGoalHabit: async () => {},
    linkPlanHabit: async (planId, habitId) => {
      calls.push(['link', habitId])
      if (habitId === 'h-听力练习') throw new Error('关联被拒绝')
    },
    saveMarker: (scope, id, recoId) => { calls.push(['marker', scope, id, recoId]) },
  }
  const result = await recoFlow.addRecommendationFlow(template, deps)
  assert.equal(result.id, 'l1')
  assert.deepEqual(calls.filter(([kind]) => kind === 'habit').map(([, name]) => name), ['背单词', '听力练习'])
  assert.deepEqual(calls.filter(([kind]) => kind === 'phase').map(([, name]) => name),
    ['累计学习 30 天', '累计学习 60 天'])
  assert.equal(result.failures.length, 2)
  assert.match(result.failures.join('；'), /听力练习/)
  assert.match(result.failures.join('；'), /累计学习 60 天/)

  const task = recoFlow.localTemplates.find((item) => item.id === 'task-daily-plan')
  await assert.rejects(
    recoFlow.addRecommendationFlow(task, {
      ...deps,
      createTask: async () => { throw new Error('任务创建结果未确认') },
    }),
    /未确认/,
  )
})
