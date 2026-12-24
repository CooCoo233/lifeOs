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
  assert.match(scene, /state: 'empty' \| 'done' \| 'rest' \| 'progress'/)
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

test('习惯页固定88横条四态，列表不收', () => {
  assert.match(habits, /variant="strip"/)
  assert.match(habits, /habitSceneState/)
  assert.match(habits, /没有符合条件的习惯/)
  assert.ok(habits.indexOf('variant="strip"') < habits.indexOf('<ul v-if="mainHabits.length"'))
})

test('总览小景固定标题行右侧112，副题今天x/y', () => {
  assert.match(dash, /variant="title"/)
  assert.match(dash, /:size="112"/)
  assert.match(dash, /create: '1'/)
})

test('休息灰卡区不重复小景', () => {
  const restSec = habits.indexOf('class="rest-sec"')
  assert.ok(!habits.slice(restSec).includes('HabitEmptyScene'))
  assert.doesNotMatch(dash, /habit-rows__rest-scene/)
})

test('三状态触发放宽：全休息含额外完成、总览无习惯不依赖打卡接口', () => {
  assert.match(dash, /habitCountsDerived\.total/)
  assert.match(dash, /habitSceneState/)
  assert.match(scene, /<script lang="ts">[\s\S]*?seenScenes/)
})
