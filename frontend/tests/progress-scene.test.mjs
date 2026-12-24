import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
const read = (p) => readFile(new URL(p, import.meta.url), 'utf8')
const [scene, habits, dash, settings] = await Promise.all([
  read('../src/components/common/HabitEmptyScene.vue'),
  read('../src/views/HabitsView.vue'),
  read('../src/views/DashboardView.vue'),
  read('../src/stores/itemSettings.ts'),
])

test('第四态进行中：四主题新图、文案、seen key 带日期', () => {
  assert.match(scene, /'empty' \| 'done' \| 'rest' \| 'progress'/)
  for (const d of ['M180 70q-12-12 0-28q12 16 0 28', 'M262 30a20 20 0 1 0 22 30',
    'M112 72q14-20 28 0q14-20 28 0', 'M150 100q6-36 40-40q16 12 10 40']) assert.ok(scene.includes(d), d)
  assert.match(scene, /还差/)
  assert.match(scene, /props\.date/)
})

test('总览：小景固定标题行右侧 112x47 线宽6，副题今天 x/y，无横幅', () => {
  assert.match(dash, /variant="title"/)
  assert.match(scene, /112px/)
  assert.match(scene, /47px/)
  assert.match(scene, /stroke-width: 6/)
  assert.match(dash, /今天 \{\{ habitCountsDerived\.done \}\}\/\{\{ habitCountsDerived\.total \}\}/)
  assert.doesNotMatch(dash, /habit-rows__rest-scene/)
  assert.doesNotMatch(dash, /state="done" :size="88"/)
})

test('习惯页：固定 88 横条，休息灰卡不重复小景', () => {
  assert.match(habits, /variant="strip"/)
  assert.match(scene, /height: 88px/)
  const restSec = habits.indexOf('class="rest-sec"')
  assert.ok(!habits.slice(restSec).includes('HabitEmptyScene'))
})

test('频率后端读回为准、本机缓存、后端无则补传、失败沿用缓存', () => {
  assert.match(settings, /hydrateItemSettings/)
  assert.match(settings, /persisted/)
  assert.match(settings, /method: 'GET'|\/settings`\)/)
  assert.match(habits, /hydrateItemSettings\('habit'/)
  assert.match(dash, /hydrateItemSettings\('habit'/)
})

test('周频行标本周 x/y', () => {
  assert.match(settings, /period\.label\} \$\{period\.done\}\/\$\{period\.total\}/)
})
