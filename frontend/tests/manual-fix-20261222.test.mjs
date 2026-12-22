import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')
const [base, editor, habitForm, planForm, taskForm, taskV2Editor, habitsView, plansView,
  tasksView, taskList, dashboard, layout, header, workspace, dateSwitcher, deleteDialog] =
  await Promise.all([
    read('../src/assets/styles/base.css'),
    read('../src/components/common/EditorFormCard.vue'),
    read('../src/components/habits/HabitFormCard.vue'),
    read('../src/components/plans/PlanFormCard.vue'),
    read('../src/components/tasks/TaskFormCard.vue'),
    read('../src/components/tasks/TaskV2Editor.vue'),
    read('../src/views/HabitsView.vue'),
    read('../src/views/PlansView.vue'),
    read('../src/views/TasksView.vue'),
    read('../src/views/TaskV2ListView.vue'),
    read('../src/views/DashboardView.vue'),
    read('../src/layouts/AppLayout.vue'),
    read('../src/components/layout/AppHeader.vue'),
    read('../src/components/tasks/TaskWorkspace.vue'),
    read('../src/components/common/DateSwitcher.vue'),
    read('../src/components/common/DeleteImpactDialog.vue'),
  ])

test('习惯页打卡不闪：主按钮禁用保留主题色，无下推状态行', () => {
  assert.match(base, /\.btn--primary:disabled \{[^}]*background: var\(--color-primary\)/)
  assert.doesNotMatch(habitsView, /habit-checkin-status/)
  assert.match(habitsView, /message\.success\(\{ key: 'habit-checkin'/)
})

test('编辑弹窗内有删除入口（习惯/计划/任务），走回收站确认', () => {
  assert.match(editor, /deleteText/)
  assert.match(editor, /editor-form__delete/)
  assert.match(habitForm, /delete-text=".*删除习惯/)
  assert.match(planForm, /delete-text=".*删除计划/)
  assert.match(taskForm, /delete-text=".*删除任务/)
  assert.match(taskV2Editor, /delete-text="删除任务"/)
  assert.match(habitsView, /DeleteImpactDialog[^>]*mode="delete"/)
  assert.match(taskList, /DeleteImpactDialog[^>]*mode="delete"/)
  assert.match(plansView, /@delete="askDeleteFromForm"/)
  assert.match(tasksView, /@delete="askDeleteFromForm"/)
  assert.match(deleteDialog, /kindLabels/)
  assert.doesNotMatch(deleteDialog, /任务已移入回收站/)
})

test('总览习惯模块含休息习惯，盒内滚动', () => {
  assert.doesNotMatch(dashboard, /visibleHabits[\s\S]{0,200}filter\(\(item\) => !habitDerived/)
  assert.match(dashboard, /habit-row--rest/)
  assert.match(dashboard, /\.habit-rows \{[^}]*min-height: 0; max-height: 100%;[^}]*overflow-y: auto/)
})

test('任务路由有顶部搜索与新建行，与其他页一致', () => {
  assert.match(layout, /<AppHeader v-if="!planningDetail" \/>/)
  assert.match(header, /\['dashboard','habits','plans','tasks','goals','long-term-plans'\]/)
  assert.match(workspace, /Teleport defer to="#workspace-actions"/)
  assert.doesNotMatch(workspace, /task-page/)
})

test('五路由顶部高度统一：日期切换器无幻影行，任务页无额外顶部留白', () => {
  assert.match(dateSwitcher, /\.date-switcher--compact \.date-switcher__picker,\s*\.date-switcher--compact \.date-switcher__arrow \{ grid-row: 1; \}/)
  assert.doesNotMatch(layout, /padding-block: 44px|padding-top: 35px/)
})
