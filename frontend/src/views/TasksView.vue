<script setup lang="ts">
import { App, Button, RadioButton, RadioGroup } from 'ant-design-vue'
import { computed, h, nextTick, ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import TaskFormCard from '@/components/tasks/TaskFormCard.vue'
import TaskList from '@/components/tasks/TaskList.vue'
import TaskWorkspace from '@/components/tasks/TaskWorkspace.vue'
import TaskWriteNotices from '@/components/tasks/TaskWriteNotices.vue'
import CreateMenu from '@/components/common/CreateMenu.vue'
import { useRoute } from 'vue-router'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useAppStore, useTasksStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { Task, TaskInput } from '@/types'
import { compareTasks, isTaskOverdue } from '@/utils/tasks'
import { addDays, getWeekday } from '@/utils/date'

type TaskFilter = 'all' | 'pending' | 'done'

const filters = [
  { label: '全部', value: 'all' },
  { label: '待处理', value: 'pending' },
  { label: '已完成', value: 'done' },
] as const

const tasksStore = useTasksStore()
const route = useRoute()
const auth = useAuthStore()
const { message } = App.useApp()
const notify = (text: string) => message.success({ key: 'tasks-change', content: h('span', { role: 'status' }, text) })
const locked = computed(() => !tasksStore.recordsReady || tasksStore.writing || Boolean(tasksStore.writeRecovery))
const createLocked = computed(() => locked.value || tasksStore.creationBlocked)
const { actionError, runAction } = useWriteFeedback(locked)
const filter = ref<TaskFilter>('all')
const app = useAppStore()
const today = computed(() => app.today)
const addButton = ref<InstanceType<typeof Button> | null>(null)
const createMenu = ref<{ focus: () => void } | null>(null)
const formOpen = ref(false)
const editingTask = ref<Task | null>(null)
const formLocked = computed(() => editingTask.value ? locked.value : createLocked.value)
const { actionError: formError, runAction: runFormAction } = useWriteFeedback(formLocked)
const pendingDelete = ref<Task | null>(null)
watch(() => Boolean(tasksStore.writeRecovery && !tasksStore.writing), (needsReview) => {
  if (needsReview) pendingDelete.value = null
})
let formTrigger: HTMLElement | null = null
let deleted = false

const visibleTasks = computed(() => tasksStore.tasks.filter((task) => {
  if (filter.value === 'all') return true
  return (task.status === 'done') === (filter.value === 'done')
}))

const metrics = computed(() => {
  if (!tasksStore.recordsReady) return
  const total = tasksStore.tasks.length
  const completed = tasksStore.tasks.filter(task => task.status === 'done').length
  return { total, completed, pending: total - completed }
})
const filterCounts = computed(() => ({
  all: metrics.value?.total,
  pending: metrics.value?.pending,
  done: metrics.value?.completed,
}))
// 仅按已加载任务做展示分组：逾期置顶，再按今天 / 本周（周一至周日）/ 以后 / 无截止日期。
const groups = computed(() => {
  const weekEnd = addDays(today.value, (7 - getWeekday(today.value)) % 7)
  const bucket = (task: Task) => {
    if (isTaskOverdue(task, today.value)) return 'overdue'
    if (!task.due) return 'unscheduled'
    if (task.due === today.value) return 'today'
    return task.due <= weekEnd ? 'week' : 'later'
  }
  const defs = [
    { key: 'overdue', title: '已逾期', hint: '先处理这些，一件件来就好。' },
    { key: 'today', title: '今天', hint: '今天想推进的，都在这里。' },
    { key: 'week', title: '本周', hint: '本周内慢慢安排，不用赶。' },
    { key: 'later', title: '以后', hint: '不急，到了时候再说。' },
    { key: 'unscheduled', title: '无截止日期', hint: '还没定日子，先放着也安心。' },
  ]
  return defs.map(def => ({
    ...def,
    tasks: visibleTasks.value.filter(task => bucket(task) === def.key).sort(compareTasks),
  })).filter(group => group.tasks.length)
})
const completionRate = computed(() => metrics.value?.total
  ? Math.round((metrics.value.completed / metrics.value.total) * 100) : 0)

function restoreFocus(trigger: HTMLElement | null): void {
  if (trigger?.isConnected) trigger.focus()
  else if (addButton.value) addButton.value.$el.focus()
  else createMenu.value?.focus()
}

function openForm(task: Task | null, event?: MouseEvent): void {
  formTrigger = (event?.currentTarget as HTMLElement) ?? null
  editingTask.value = task
  formError.value = ''
  formOpen.value = true
}

/* 总新建菜单跨页过来：?create=1 直接打开新建任务 */
watch(() => route.query.create, (create) => {
  if (create === '1') void nextTick(() => openForm(null))
}, { immediate: true })
function closeForm(): void {
  formOpen.value = false
  editingTask.value = null
  formError.value = ''
}

function afterFormClose(): void {
  if (formOpen.value) return
  if (auth.sessionId) restoreFocus(formTrigger)
  formTrigger = null
}

function save(input: TaskInput): void {
  const id = editingTask.value?.id
  void runFormAction(() => id ? tasksStore.updateTask(id, input) : tasksStore.addTask(input), () => {
    notify(id ? '任务已更新' : '任务已新增')
    closeForm()
  })
}

function toggle(task: Task, event: MouseEvent): void {
  const trigger = event.currentTarget as HTMLElement
  const result = task.status === 'done' ? '已取消完成' : '任务已完成'
  void runAction(() => tasksStore.toggleTask(task.id), () => {
    notify(result)
    void nextTick(() => { if (!trigger.isConnected) restoreFocus(null) })
  })
}

function askDelete(task: Task): void {
  actionError.value = ''
  pendingDelete.value = task
}

function cancelDelete(): void {
  pendingDelete.value = null
  actionError.value = ''
}

function askDeleteFromForm(): void {
  const task = editingTask.value
  if (!task) return
  formOpen.value = false
  editingTask.value = null
  askDelete(task)
}

function confirmDelete(): void {
  const id = pendingDelete.value?.id
  if (!id) return
  void runAction(() => tasksStore.removeTask(id), () => {
    if (editingTask.value?.id === id) closeForm()
    notify('任务已删除')
    deleted = true
    cancelDelete()
  })
}

function afterDeleteClose(): void {
  if (!deleted) return
  deleted = false
  restoreFocus(null)
}

watch(() => auth.sessionId, () => {
  formOpen.value = false
  editingTask.value = null
  formTrigger = null
  formError.value = ''
  filter.value = 'all'
  deleted = false
  cancelDelete()
}, { flush: 'sync' })
</script>

<template>
  <TaskWorkspace compatibility>
    <template #action>
      <Button v-if="tasksStore.canRetryCreate" ref="addButton" class="tasks__add" type="primary"
        aria-label="恢复任务创建" :disabled="createLocked" @click="openForm(null, $event)">
        恢复任务创建
      </Button>
      <CreateMenu v-else ref="createMenu" label="新建任务" aria-label="新建任务" title="新建任务"
        :disabled="createLocked" :reco-pages="['tasks']"
        :items="[{ label: '新建任务 — 记下来，做完划掉', action: () => openForm(null) }]" />
    </template>
    <template #notices>
      <TaskWriteNotices v-if="!formOpen" />
    </template>

    <template #filters>
      <RadioGroup
        v-if="tasksStore.recordsReady"
        class="tasks__filters"
        v-model:value="filter"
        name="task-filter"
        role="radiogroup"
        aria-label="筛选任务状态"
      >
        <RadioButton v-for="option in filters" :key="option.value" :value="option.value">
          <span>{{ option.label }}</span>
          <span class="tasks__filter-count" aria-hidden="true">{{ filterCounts[option.value] }}</span>
        </RadioButton>
      </RadioGroup>
    </template>
    <DataLoadNotice v-if="!tasksStore.recordsReady" :error="tasksStore.loadError" loading-text="正在加载任务…" @retry="tasksStore.fetchTasks" />
    <p v-if="actionError && !pendingDelete" class="tasks__error" role="alert">{{ actionError }}</p>
    <div v-if="groups.length" class="tasks__groups">
      <section v-for="group in groups" :key="group.key" class="tasks__group"
        :class="{ 'tasks__group--overdue': group.key === 'overdue' }" :aria-labelledby="'tasks-' + group.key">
        <h4 :id="'tasks-' + group.key" class="tasks__group-label">
          <span>{{ group.title }}</span>
          <span class="tasks__group-count">{{ group.tasks.length }}</span>
          <span class="tasks__group-hint">{{ group.hint }}</span>
        </h4>
        <TaskList
          :tasks="group.tasks"
          :today="today"
          :disabled="locked"
          @edit="openForm"
          @toggle="toggle"
          @remove="askDelete"
        />
      </section>
    </div>
    <EmptyState v-else-if="tasksStore.recordsReady" :title="tasksStore.tasks.length ? '没有符合条件的任务' : '还没有任务'"
      :hint="tasksStore.tasks.length ? undefined : '点击「新建任务」，记录下一件要做的事。'" />
    <template #aside>
      <SectionCard title="快速记一笔" class="tasks__quick">
        <p>想到什么，先记下来，再慢慢安排。</p>
        <Button type="primary" :disabled="createLocked" @click="openForm(null, $event)">＋ 快速记一笔</Button>
      </SectionCard>
      <SectionCard v-if="metrics" title="任务进度" class="tasks__progress-card">
        <div class="tasks__progress-head">
          <span>已完成 {{ metrics.completed }} / {{ metrics.total }}</span>
          <strong>{{ completionRate }}<span>%</span></strong>
        </div>
        <BaseProgress :percent="completionRate" label="任务完成率" />
        <p>还有 {{ metrics.pending }} 项待处理。</p>
      </SectionCard>
    </template>
    <template #dialogs>
      <BaseModal :open="formOpen" :title="editingTask ? '编辑任务' : tasksStore.canRetryCreate ? '重新输入原任务内容' : '新建任务'"
        :width="560"
        :mask-closable="!formLocked"
        @update:open="!$event && closeForm()" @after-close="afterFormClose">
        <TaskWriteNotices v-if="formOpen" />
        <p v-if="!editingTask && !tasksStore.canRetryCreate" class="tasks__form-note">填写任务名称即可创建。</p>
        <TaskFormCard v-if="formOpen" :task="editingTask" :recovering="tasksStore.canRetryCreate" :disabled="formLocked"
          :save-error="formError" @submit="save" @cancel="closeForm" @delete="askDeleteFromForm" />
      </BaseModal>

      <BaseModal
        :open="Boolean(pendingDelete)"
        title="删除任务"
        :width="440"
        :closable="!locked"
        :keyboard="!locked"
        :mask-closable="false"
        :after-close="afterDeleteClose"
        @update:open="!$event && cancelDelete()"
      >
        <p v-if="pendingDelete" class="tasks__delete-copy">
          确认删除「{{ pendingDelete.title }}」？删除后移入回收站，可在回收站恢复。
        </p>
        <p v-if="actionError" class="tasks__error" role="alert">{{ actionError }}</p>
        <template #footer>
          <Button :disabled="locked" @click="cancelDelete">取消</Button>
          <Button danger type="primary" :disabled="locked" @click="confirmDelete">确认删除</Button>
        </template>
      </BaseModal>
    </template>
  </TaskWorkspace>
</template>

<style scoped>
.tasks__error { color: var(--color-danger-deep); }
.tasks__groups { display: grid; gap: 20px; }
.tasks__group-label {
  display: flex; align-items: center; gap: 8px; margin: 0 0 10px 2px;
  color: var(--color-text-secondary); font-size: 13px; font-weight: 650;
}
.tasks__group-label::before { content: ''; width: 3px; height: 14px; border-radius: 3px; background: var(--color-primary); }
.tasks__group--overdue .tasks__group-label { color: var(--color-danger-deep); }
.tasks__group--overdue .tasks__group-label::before { background: var(--color-danger); }
.tasks__group-hint { color: var(--color-text-muted); font-size: var(--font-size-xs); font-weight: 400; }
.tasks__group-count {
  min-width: 22px; padding: 0 7px; border-radius: var(--radius-pill); text-align: center;
  background: var(--color-surface-3); color: var(--color-text-secondary); font-size: var(--font-size-xs); font-variant-numeric: tabular-nums;
}
.tasks__group--overdue .tasks__group-count { background: var(--color-danger-soft); color: var(--color-danger-deep); }
.tasks__group--overdue :deep(.task-row) { border-color: color-mix(in srgb, var(--color-danger) 34%, var(--color-line)); background: color-mix(in srgb, var(--color-danger-soft) 55%, var(--color-surface)); }
.tasks__groups :deep(.task-row) { min-height: 60px; }
.tasks__form-note { margin-bottom: 22px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.tasks__filters { display: flex; flex-wrap: wrap; gap: 7px; }
.tasks__filters :deep(.ant-radio-button-wrapper) {
  min-width: 75px; height: 28px; padding-inline: 11px; line-height: 28px;
  border: 0; border-radius: var(--radius-pill); background: var(--color-surface-3);
  color: var(--color-text-secondary); text-align: center; font-size: var(--font-size-xs);
}
.tasks__filter-count { margin-inline-start: 3px; font-variant-numeric: tabular-nums; }
.tasks__filters :deep(.ant-radio-button-wrapper::before) { display: none; }
.tasks__filters :deep(.ant-radio-button-wrapper-checked) { background: var(--color-primary-soft); color: var(--color-primary-deep); font-weight: 650; }
.tasks__add { min-width: 172px; height: 40px; border-radius: var(--radius-md); box-shadow: none; }
.tasks__delete-copy { overflow-wrap: anywhere; }
.tasks__quick p, .tasks__progress-card p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.tasks__quick :deep(.ant-btn) { width: 100%; min-height: 40px; margin-top: 14px; border-radius: var(--radius-md); }
.tasks__progress-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 12px; color: var(--color-text-secondary); }
.tasks__progress-head strong { color: var(--color-primary-deep); font-size: 36px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.tasks__progress-head strong span { font-size: 16px; font-weight: 600; }
.tasks__progress-card p { margin-top: 12px; }
@media (max-width: 600px) {
  .tasks__add { min-width: 0; }
  .tasks__filters :deep(.ant-radio-button-wrapper) { min-width: 64px; }
}
</style>
