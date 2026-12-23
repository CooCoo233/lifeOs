import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')
const [editor, dialog, dashboard, overlay, layout, search, management, tasks] = await Promise.all([
  read('../src/components/common/EditorFormCard.vue'),
  read('../src/components/common/DeleteImpactDialog.vue'),
  read('../src/views/DashboardView.vue'),
  read('../src/components/common/CelebrateOverlay.vue'),
  read('../src/layouts/AppLayout.vue'),
  read('../src/components/layout/GlobalSearch.vue'),
  read('../src/components/habits/HabitManagement.vue'),
  read('../src/views/TaskV2ListView.vue'),
])

test('删除按钮虚线边框包裹，删除/恢复弹窗不显示实体 ID 且有样式', () => {
  assert.match(editor, /editor-form__delete\) \{[^}]*border: 1px dashed/)
  assert.doesNotMatch(dialog, /原实体 ID/)
  assert.doesNotMatch(dialog, /\{\{ item\.id \}\}/)
  assert.match(dialog, /delete-impact__refs/)
  assert.match(dialog, /btn btn--danger/)
})

test('总览习惯与习惯页同源：当日审计含周频，恢复后今日状态保留', () => {
  assert.match(dashboard, /habitsStore\.loadDay\)/)
  assert.match(dashboard, /habitsStore\.loadWeek/)
  assert.match(dashboard, /audit\?\.completed/)
})

test('彩带五次计数切换路由归零', () => {
  assert.match(overlay, /function resetStreak\(\)/)
  assert.match(layout, /watch\(\(\) => route\.fullPath[\s\S]{0,160}resetStreak\(\)/)
  assert.doesNotMatch(layout, /resetCelebrateEvents\(\)/)
})

test('搜索框与预览下拉同宽', () => {
  assert.match(search, /\.global-search__panel \{[^}]*left: 0; right: 0;[^}]*width: auto/)
})

test('已关联计划详情与解除关联一行，筛选真过滤', () => {
  assert.match(management, /habit-management__link-row/)
  assert.match(management, /visibleLinks/)
  assert.match(management, /没有符合筛选的计划/)
})

test('/tasks 任务行悬浮编辑旁有删除', () => {
  assert.match(tasks, /records__delete/)
  assert.match(tasks, /删除任务：' \+ row\.title/)
})
