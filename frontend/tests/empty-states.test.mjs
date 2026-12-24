import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
const read = (p) => readFile(new URL(p, import.meta.url), 'utf8')
const [scene, habits, dash] = await Promise.all([
  read('../src/components/common/HabitEmptyScene.vue').catch(() => ''),
  read('../src/views/HabitsView.vue'),
  read('../src/views/DashboardView.vue'),
])

test('空状态组件：state+尺寸、四主题线描、首次画一遍', () => {
  assert.match(scene, /state: 'empty' \| 'done' \| 'rest'/)
  assert.match(scene, /size: number/)
  assert.match(scene, /themeId/)
  for (const t of ['fresh', 'night', 'warm', 'sea']) assert.match(scene, new RegExp(t + ':'))
  assert.match(scene, /seenScenes/)
  assert.match(scene, /prefers-reduced-motion/)
  assert.match(scene, /@media \(max-width: 640px\)[\s\S]*?width: 80px/)
  assert.match(scene, /从第一件小事开始/)
  assert.match(scene, /今天的都做完了/)
  assert.match(scene, /今天是休息日/)
})

test('习惯页三状态：无习惯280、全做完横幅120不收列表、休息240保留灰卡', () => {
  assert.match(habits, /HabitEmptyScene[\s\S]{0,200}?state="empty"[\s\S]{0,200}?:size="280"/)
  assert.match(habits, /HabitEmptyScene[\s\S]{0,200}?state="done"[\s\S]{0,200}?:size="120"/)
  assert.match(habits, /HabitEmptyScene[\s\S]{0,200}?state="rest"[\s\S]{0,200}?:size="240"/)
  assert.match(habits, /没有符合条件的习惯/)
  // 横幅在列表之前，列表不因全做完收掉
  assert.ok(habits.indexOf('state="done"') < habits.indexOf('<ul v-if="mainHabits.length"'))
})

test('总览习惯卡三状态：200/88/180，带新建按钮', () => {
  assert.match(dash, /HabitEmptyScene[\s\S]{0,200}?state="empty"[\s\S]{0,200}?:size="200"/)
  assert.match(dash, /HabitEmptyScene[\s\S]{0,200}?state="done"[\s\S]{0,200}?:size="88"/)
  assert.match(dash, /HabitEmptyScene[\s\S]{0,200}?state="rest"[\s\S]{0,200}?:size="180"/)
  assert.match(dash, /create: '1'/)
})

test('有应做习惯时休息小景也进休息区：习惯页灰卡区内、总览第一条休息行前', () => {
  // 习惯页：休息区 section 内、灰卡网格之前有横幅版 rest 小景（不再只在主列表为空时）
  const restSec = habits.indexOf('class="rest-sec"')
  const restScene = habits.indexOf('state="rest"', restSec)
  assert.ok(restSec > -1 && restScene > restSec && restScene < habits.indexOf('class="rest-grid"'))
  assert.match(habits.slice(restSec, restScene + 200), /mainHabits\.length/)
  // 总览：列表内第一条 offSchedule 行之前插入 rest 小景，且应做总数>0 时才插（全休息用大图不重复）
  assert.match(dash, /habitCountsDerived\.total > 0[\s\S]{0,300}?state="rest"/)
  assert.match(dash, /visibleHabits\[index - 1\]/)
  // 横幅版文案不宣称「没有要打卡的」
  assert.match(scene, /banner/)
  assert.match(habits, /今天休息的习惯/)
})

test('三状态触发放宽：全休息含额外完成、总览无习惯不依赖打卡接口', () => {
  assert.match(dash, /habitCountsDerived\.rest \+ habitCountsDerived\.extra > 0/)
  assert.doesNotMatch(dash, /state="empty"[\s\S]{0,80}dayEntries !== undefined/)
  assert.match(scene, /<script lang="ts">[\s\S]*?seenScenes/)
})
