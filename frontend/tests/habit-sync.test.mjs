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
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-test-')),
  resolve: { alias: { '@': join(root, 'src') } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
})
after(() => vite.close())

const {
  clampFrequency, defaultItemSettings, deriveHabitDay, habitCounts,
} = await vite.ssrLoadModule('/src/stores/itemSettings.ts')
const { HABIT_ICONS, normalizeHabitIcon } = await vite.ssrLoadModule('/src/utils/habitIcons.ts')
const { FALLBACK_RECOMMENDATIONS, readRecommendations } =
  await vite.ssrLoadModule('/src/utils/recommendations.ts')

const settings = (patch = {}) => ({ ...defaultItemSettings(), ...patch })
const derive = (patch, input = {}) => deriveHabitDay({
  settings: settings(patch), completed: false, date: '2026-12-20', today: '2026-12-20',
  actualDates: new Set(), streak: 0, weekStartsOn: 1, ...input,
})

test('频率四档范围与间隔 1 切每日', () => {
  assert.deepEqual(clampFrequency({ type: 'daily', n: 9 }), { type: 'daily', n: 3 })
  assert.deepEqual(clampFrequency({ type: 'weekly', n: 99 }), { type: 'weekly', n: 7 }) // 一天最多记一次，周上限 7
  assert.deepEqual(clampFrequency({ type: 'monthly', n: 99 }), { type: 'monthly', n: 31 })
  assert.deepEqual(clampFrequency({ type: 'monthly', n: 0 }), { type: 'monthly', n: 1 })
  assert.deepEqual(clampFrequency({ type: 'interval', n: 1 }), { type: 'daily', n: 1 })
  assert.deepEqual(clampFrequency({ type: 'interval', n: 2 }), { type: 'interval', n: 2 })
})

test('图标集 16 个与旧标识归一', () => {
  assert.equal(HABIT_ICONS.length, 16)
  assert.equal(HABIT_ICONS[0].id, 'default')
  assert.equal(normalizeHabitIcon('star'), 'default')
  assert.equal(normalizeHabitIcon('read'), 'reading')
  assert.equal(normalizeHabitIcon('不存在'), 'default')
})

test('每周配额未满计入分母，打满后休息不进分母', () => {
  const freq = { frequency: { type: 'weekly', n: 3 } }
  const owing = derive(freq, { actualDates: new Set(['2026-12-14', '2026-12-16']) })
  assert.equal(owing.offSchedule, false)
  assert.deepEqual(owing.period, { done: 2, total: 3, label: '本周' })
  const full = derive(freq, {
    actualDates: new Set(['2026-12-14', '2026-12-16', '2026-12-18']),
  })
  assert.equal(full.state, 'rest')
  assert.equal(full.offSchedule, true)
  const extra = derive(freq, {
    completed: true,
    actualDates: new Set(['2026-12-14', '2026-12-16', '2026-12-18', '2026-12-20']),
  })
  assert.equal(extra.state, 'extra')
  const counts = habitCounts([owing, full, extra])
  assert.equal(counts.total, 1)
  assert.equal(counts.rest, 1)
  assert.equal(counts.extra, 1)
})

test('每月配额按自然月，预期不计入配额', () => {
  const row = derive(
    { frequency: { type: 'monthly', n: 4 }, expectMode: 'long' },
    { actualDates: new Set(['2026-12-02', '2026-12-09', '2026-12-15']) },
  )
  assert.deepEqual(row.period, { done: 3, total: 4, label: '本月' })
  assert.equal(row.state, 'expected')
})

test('隔天一次：昨天打卡今天休息，额外完成下次顺延', () => {
  const freq = { frequency: { type: 'interval', n: 2 } }
  const rest = derive(freq, { actualDates: new Set(['2026-12-19']) })
  assert.equal(rest.state, 'rest')
  assert.match(rest.meta, /今天休息，下次 明天/)
  const extra = derive(freq, {
    completed: true, actualDates: new Set(['2026-12-19', '2026-12-20']),
  })
  assert.equal(extra.state, 'extra')
  const due = derive(freq, { actualDates: new Set(['2026-12-18']) })
  assert.equal(due.offSchedule, false)
  assert.match(due.meta, /今天打卡/)
})

test('每日多次逐次记，持续量预期只先记一步', () => {
  const multi = derive(
    { frequency: { type: 'daily', n: 3 }, progress: { '2026-12-20': 2 } },
  )
  assert.equal(multi.state, 'partial')
  assert.equal(multi.todayVal, 2)
  const amount = derive({
    habit_type: 'amount', multi: true, dailyTarget: 3.2, unit: '千米', expectMode: 'long',
  })
  assert.equal(amount.state, 'expected')
  assert.equal(amount.todayVal, 1)
  assert.match(amount.meta, /预期先记 1 千米，点勾确认记满 3\.2 千米/)
})

test('跳过不进分母，未完成计入分母', () => {
  const skipped = derive({ marks: { '2026-12-20': 'skipped' } })
  const missed = derive({ marks: { '2026-12-20': 'missed' } })
  const counts = habitCounts([skipped, missed])
  assert.equal(counts.total, 1)
  assert.equal(counts.done, 0)
  assert.equal(counts.skipped, 1)
})

test('推荐目录按页分组与后端形状解析', () => {
  assert.deepEqual(
    FALLBACK_RECOMMENDATIONS.habits.map((group) => group.module),
    ['运动健康', '生活作息'],
  )
  assert.equal(FALLBACK_RECOMMENDATIONS.longterm[0].module, '学习成长')
  assert.equal(FALLBACK_RECOMMENDATIONS.tasks[0].module, '工作效率')
  assert.equal(FALLBACK_RECOMMENDATIONS.goals[0].module, '财务管理')
  const parsed = readRecommendations({
    habits: [{ module: '运动健康', items: [{ id: 'x', name: '晨跑', icon: 'run' }] }],
  })
  assert.equal(parsed.habits[0].items[0].name, '晨跑')
  assert.equal(readRecommendations({ nope: true }), undefined)
  const scoped = readRecommendations({
    scope: 'habit',
    items: [{
      id: 'run', category_label: '运动健康', title: '晨跑', description: '隔天',
      icon: 'run', frequency: { type: 'interval', count: 1, interval_days: 2 },
      habit_type: 'continuous', daily_target: 20, unit: '分钟',
    }],
  })
  assert.equal(scoped.habits[0].module, '运动健康')
  assert.deepEqual(scoped.habits[0].items[0].habit.freq, { type: 'interval', n: 2 })
  assert.equal(scoped.habits[0].items[0].habit.kind, 'amount')
})
