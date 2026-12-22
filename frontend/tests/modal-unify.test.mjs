import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')
const [menu, editor, habit, plan, task, taskV2, habitsView, plansView, tasksView, creator, listView, detailView, fab, record] =
  await Promise.all([
    read('../src/components/common/CreateMenu.vue'),
    read('../src/components/common/EditorFormCard.vue'),
    read('../src/components/habits/HabitFormCard.vue'),
    read('../src/components/plans/PlanFormCard.vue'),
    read('../src/components/tasks/TaskFormCard.vue'),
    read('../src/components/tasks/TaskV2Editor.vue'),
    read('../src/views/HabitsView.vue'),
    read('../src/views/PlansView.vue'),
    read('../src/views/TasksView.vue'),
    read('../src/components/tasks/TaskV2Creator.vue'),
    read('../src/views/TaskV2ListView.vue'),
    read('../src/views/TaskDetailView.vue'),
    read('../../mobile/src/mobile/parts/FabButton.vue'),
    read('../../mobile/src/mobile/parts/RecordSheet.vue'),
  ])

test('新建菜单选项自带边框背景，不靠透明 ghost', () => {
  const rule = menu.match(/\.create-menu__item \{([^}]*)\}/)?.[1] ?? ''
  assert.match(rule, /border:/)
  assert.match(rule, /background:/)
  assert.doesNotMatch(rule, /transparent/)
})

test('底部按钮取消在左主按钮在右（DOM 与视觉同序）', () => {
  const actions = editor.slice(editor.indexOf('editor-form__actions'))
  assert.ok(actions.indexOf('取消') < actions.indexOf('submitText'), '取消应在主按钮之前')
  assert.doesNotMatch(editor, /row-reverse/)
  assert.match(editor, /\.editor-form__actions \{[^}]*justify-content: flex-end/)
})

test('习惯/计划/任务表单 embedded 单标题，新建文案与编辑保存统一', () => {
  assert.match(habit, /:submit-text="mode === 'create' \? '新建习惯' : '保存'"/)
  assert.match(plan, /embedded/)
  assert.match(plan, /:submit-text="mode === 'create' \? '新建计划' : '保存'"/)
  assert.doesNotMatch(plan, /保存独立日程|show-cancel/)
  assert.match(task, /:submit-text="task \? '保存' : '新建任务'"/)
})

test('TaskV2Editor 走 EditorFormCard embedded，取消/保存', () => {
  assert.match(taskV2, /<EditorFormCard[^>]*embedded/)
  assert.match(taskV2, /submit-text="保存"/)
  assert.doesNotMatch(taskV2, /取消编辑|保存任务|editor__actions/)
})

test('习惯/计划/任务弹窗宽度统一 560', () => {
  assert.match(habitsView, /editingHabit \? '编辑习惯'[^>]*:width="560"/s)
  assert.match(plansView, /editingPlan \? '编辑计划'[^>]*:width="560"/s)
  assert.match(tasksView, /editingTask \? '编辑任务'[^>]*:width="560"/s)
  assert.match(creator, /title="新建任务" :width="560"/)
  assert.match(listView, /title="编辑任务" :width="560"/)
  assert.match(detailView, /title="编辑任务" :width="560"/)
})

test('mobile 同类：菜单选项有边框背景，新建文案按种类', () => {
  const opt = fab.match(/\.opt \{([^}]*)\}/)?.[1] ?? ''
  assert.match(opt, /border:/)
  assert.match(opt, /background:/)
  assert.match(record, /新建\$\{kindLabels\[targetKind\.value\]\}/)
})
