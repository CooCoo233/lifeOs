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

const reco = await vite.ssrLoadModule('/src/utils/recommendations.ts')
const { FALLBACK_RECOMMENDATIONS, readRecommendations } = reco

/* 后端 services/recommendations.py 的全部模板 id，兜底目录必须与之一致，
 * 否则后端恢复后来源标识对不上、已添加判定失效。 */
const BACKEND_IDS = [
  'habit-run', 'habit-strength', 'habit-stretch', 'habit-steps',
  'habit-early-sleep', 'habit-early-rise', 'habit-water', 'habit-meditate',
  'plan-morning', 'plan-focus', 'plan-evening',
  'longterm-english', 'longterm-reading', 'longterm-coding',
  'task-daily-plan', 'task-weekly-review', 'task-inbox-zero', 'task-monthly-summary',
  'goal-emergency-fund', 'goal-monthly-saving',
]

test('兜底目录与后端模板 id 一一对应', () => {
  const ids = Object.values(FALLBACK_RECOMMENDATIONS)
    .flatMap((groups) => groups.flatMap((group) => group.items.map((item) => item.id)))
  assert.deepEqual([...ids].sort(), [...BACKEND_IDS].sort())
})

test('后端目标模板：两个关联习惯与两个里程碑阈值全部保留', () => {
  const parsed = readRecommendations({
    scope: 'goal',
    items: [{
      id: 'goal-monthly-saving', category_label: '财务管理', title: '每月定存',
      description: '发薪先存，剩下的再花', icon: 'money',
      associated_habits: [
        { title: '每日记账', icon: 'money', frequency: { type: 'daily', count: 1, interval_days: null }, habit_type: 'one_step' },
        { title: '每周核对支出', icon: 'money', frequency: { type: 'weekly', count: 1, interval_days: null }, habit_type: 'one_step' },
      ],
      milestones: [
        { name: '累计定存 6 次', threshold_kind: 'count', threshold_value: 6, threshold_unit: '次', cumulative: true },
        { name: '累计定存 12 次', threshold_kind: 'count', threshold_value: 12, threshold_unit: '次', cumulative: true },
      ],
    }],
  })
  const item = parsed.goals[0].items[0]
  assert.deepEqual(item.derived.map((habit) => habit.name), ['每日记账', '每周核对支出'])
  assert.deepEqual(item.derived[1].freq, { type: 'weekly', n: 1 })
  assert.deepEqual(item.thresholds, [
    { name: '累计定存 6 次', kind: 'count', value: 6, unit: '次' },
    { name: '累计定存 12 次', kind: 'count', value: 12, unit: '次' },
  ])
})

test('后端长期模板：派生习惯频率与阶段阈值按模板保留', () => {
  const parsed = readRecommendations({
    scope: 'longterm',
    items: [{
      id: 'longterm-english', category_label: '学习成长', title: '英语学习',
      description: '单词与听力双线推进', icon: 'study',
      derived_habits: [
        { title: '背单词', icon: 'read', frequency: { type: 'daily', count: 1, interval_days: null }, habit_type: 'continuous', daily_target: 20, unit: '个' },
        { title: '听力练习', icon: 'music', frequency: { type: 'weekly', count: 5, interval_days: null }, habit_type: 'continuous', daily_target: 15, unit: '分钟' },
      ],
      stage_thresholds: [
        { name: '累计学习 30 天', threshold_kind: 'count', threshold_value: 30, threshold_unit: '天', cumulative: true },
        { name: '累计学习 60 天', threshold_kind: 'count', threshold_value: 60, threshold_unit: '天', cumulative: true },
      ],
    }],
  })
  const item = parsed.longterm[0].items[0]
  assert.deepEqual(item.derived.map((habit) => habit.name), ['背单词', '听力练习'])
  assert.deepEqual(item.derived[1].freq, { type: 'weekly', n: 5 })
  assert.deepEqual(item.thresholds.map((row) => row.name), ['累计学习 30 天', '累计学习 60 天'])
})

test('已添加只认现存条目的来源标识：删后可再加，同名无标识不误判', () => {
  const markerOf = (id) => ({ 'g1': 'goal-monthly-saving', 'h1': 'reco-derived:每日记账' })[id]
  assert.equal(reco.recoIsAdded('goal-monthly-saving', ['g1', 'x'], markerOf), true)
  // 目标已删：现存列表里没有 g1，哪怕本地标识残留也不算已添加
  assert.equal(reco.recoIsAdded('goal-monthly-saving', ['x'], markerOf), false)
  // 用户自己建的同名条目没有标识，不误判
  assert.equal(reco.recoIsAdded('goal-monthly-saving', ['mine'], markerOf), false)
  assert.equal(reco.recoIsAdded('goal-monthly-saving', [], markerOf), false)
})

function fakeDeps(overrides = {}) {
  const calls = []
  const deps = {
    calls,
    findHabitByRecoId: async () => '',
    createHabit: async (spec) => { calls.push(['habit', spec.name, spec.recoId]); return `habit-${spec.name}` },
    createPlan: async () => 'plan-1',
    createTask: async () => 'task-1',
    createGoal: async () => { calls.push(['goal']); return 'goal-1' },
    createLongterm: async () => { calls.push(['longterm']); return 'long-1' },
    createMilestone: async (goalId, threshold, habitIds) => { calls.push(['milestone', threshold.name, habitIds]) },
    createPhase: async (planId, threshold, habitIds, position) => { calls.push(['phase', threshold.name, habitIds, position]) },
    linkGoalHabit: async (goalId, habitId) => { calls.push(['link-goal', habitId]) },
    linkPlanHabit: async (planId, habitId) => { calls.push(['link-plan', habitId]) },
    saveMarker: (page, id, recoId) => { calls.push(['marker', page, id, recoId]) },
    ...overrides,
  }
  return deps
}

const goalItem = () => FALLBACK_RECOMMENDATIONS.goals
  .flatMap((group) => group.items).find((item) => item.id === 'goal-monthly-saving')

test('目标推荐：关联习惯全建、里程碑按模板、逐个关联', async () => {
  const deps = fakeDeps()
  const result = await reco.addRecommendationFlow('goals', goalItem(), deps)
  assert.deepEqual(result.failures, [])
  assert.equal(result.id, 'goal-1')
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'habit').map(([, name]) => name),
    ['每日记账', '每周核对支出'])
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'milestone').map(([, name]) => name),
    ['累计定存 6 次', '累计定存 12 次'])
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'link-goal').map(([, id]) => id),
    ['habit-每日记账', 'habit-每周核对支出'])
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'marker'),
    [['marker', 'goals', 'goal-1', 'goal-monthly-saving']])
})

test('部分失败如实列出且不挡其他步骤', async () => {
  const deps = fakeDeps({
    createHabit: async (spec) => {
      if (spec.name === '每周核对支出') throw new Error('习惯没有创建成功')
      return `habit-${spec.name}`
    },
    createMilestone: async (goalId, threshold) => {
      if (threshold.name === '累计定存 12 次') throw new Error('结果未确认')
    },
    linkGoalHabit: async () => { throw new Error('关联被拒绝') },
  })
  const result = await reco.addRecommendationFlow('goals', goalItem(), deps)
  assert.equal(result.id, 'goal-1')
  assert.equal(result.failures.length, 3)
  assert.match(result.failures.join('；'), /每周核对支出/)
  assert.match(result.failures.join('；'), /累计定存 12 次/)
  assert.match(result.failures.join('；'), /关联/)
})

test('已存在的派生习惯按来源标识复用，不重复建', async () => {
  const deps = fakeDeps({
    findHabitByRecoId: async (recoId) => recoId === 'reco-derived:每日记账' ? 'habit-old' : '',
  })
  const result = await reco.addRecommendationFlow('goals', goalItem(), deps)
  assert.deepEqual(result.failures, [])
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'habit').map(([, name]) => name),
    ['每周核对支出'])
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'link-goal').map(([, id]) => id),
    ['habit-old', 'habit-每周核对支出'])
})

test('任务结果未确认不当成功、不记来源标识', async () => {
  const item = FALLBACK_RECOMMENDATIONS.tasks[0].items[0]
  const deps = fakeDeps({
    createTask: async () => { throw new reco.RecoUnconfirmedError('任务创建结果未确认') },
  })
  await assert.rejects(reco.addRecommendationFlow('tasks', item, deps), /未确认/)
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'marker'), [])
})

test('长期推荐：阶段按模板顺序建并带阈值', async () => {
  const item = FALLBACK_RECOMMENDATIONS.longterm
    .flatMap((group) => group.items).find((row) => row.id === 'longterm-english')
  const deps = fakeDeps()
  const result = await reco.addRecommendationFlow('longterm', item, deps)
  assert.deepEqual(result.failures, [])
  assert.deepEqual(deps.calls.filter(([kind]) => kind === 'phase'),
    [
      ['phase', '累计学习 30 天', ['habit-背单词', 'habit-听力练习'], 0],
      ['phase', '累计学习 60 天', ['habit-背单词', 'habit-听力练习'], 1],
    ])
})

test('旧版无标识条目按精确同名一次性补标识，之后改名仍认属性', () => {
  const templates = [{ id: 'task-daily-plan', name: '整理今日待办' }, { id: 'habit-water', name: '喝水' }]
  const existing = [{ id: 't1', name: '整理今日待办' }, { id: 'h1', name: '喝水了' }, { id: 't2', name: '整理今日待办' }]
  assert.deepEqual(reco.legacyRecoMarkers(templates, existing, () => undefined),
    [{ id: 't1', recoId: 'task-daily-plan' }])
  // 已有标识的模板不重复补；已有其他标识的条目不抢
  assert.deepEqual(reco.legacyRecoMarkers(templates, existing,
    (id) => (id === 't2' ? 'task-daily-plan' : id === 't1' ? 'other' : undefined)), [])
})
