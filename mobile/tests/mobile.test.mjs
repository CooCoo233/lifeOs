import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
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
