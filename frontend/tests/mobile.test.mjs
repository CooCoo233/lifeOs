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
