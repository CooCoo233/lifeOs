<script setup lang="ts">
import { Button, RadioGroup } from 'ant-design-vue'
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import TaskFormCard from '@/components/tasks/TaskFormCard.vue'
import TaskList from '@/components/tasks/TaskList.vue'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useTasksStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { Task, TaskInput } from '@/types'
import { todayString } from '@/utils/date'
import { compareTasks } from '@/utils/tasks'

type TaskFilter = 'all' | 'pending' | 'done'

const filters = [
  { label: '全部', value: 'all' },
  { label: '待完成', value: 'pending' },
  { label: '已完成', value: 'done' },
]

const tasksStore = useTasksStore()
const auth = useAuthStore()
const locked = computed(() => !tasksStore.ready || tasksStore.writing)
const { actionError, runAction } = useWriteFeedback(locked)
const { actionError: formError, runAction: runFormAction } = useWriteFeedback(locked)
const filter = ref<TaskFilter>('all')
const today = ref(todayString())
const addButton = ref<InstanceType<typeof Button> | null>(null)
const formOpen = ref(false)
const editingTask = ref<Task | null>(null)
const pendingDelete = ref<Task | null>(null)
const feedback = ref('')
let formTrigger: HTMLElement | null = null
let deleted = false

const visibleTasks = computed(() => tasksStore.tasks.filter((task) => {
  if (filter.value === 'all') return true
  return (task.status === 'done') === (filter.value === 'done')
}))

const groups = computed(() => [
  {
    key: 'scheduled',
    title: '已安排',
    description: '按截止日期归入总览与历史记录。',
    emptyTitle: '没有符合条件的已安排任务',
    tasks: visibleTasks.value.filter((task) => task.due).sort(compareTasks),
  },
  {
    key: 'unscheduled',
    title: '未安排',
    description: '暂未设置截止日期，可编辑任务来安排日期。',
    emptyTitle: '没有符合条件的未安排任务',
    tasks: visibleTasks.value.filter((task) => !task.due).sort(compareTasks),
  },
])

function refreshToday(): void {
  today.value = todayString()
}

let clock: number | undefined
onMounted(() => {
  clock = window.setInterval(refreshToday, 60_000)
  window.addEventListener('focus', refreshToday)
})
onUnmounted(() => {
  window.clearInterval(clock)
  window.removeEventListener('focus', refreshToday)
})

function restoreFocus(trigger: HTMLElement | null): void {
  if (trigger?.isConnected) trigger.focus()
  else addButton.value?.$el.focus()
}

function openForm(task: Task | null, event: MouseEvent): void {
  formTrigger = event.currentTarget as HTMLElement
  editingTask.value = task
  feedback.value = ''
  formError.value = ''
  formOpen.value = true
}

function closeForm(): void {
  formOpen.value = false
  editingTask.value = null
  formError.value = ''
  void nextTick(() => restoreFocus(formTrigger))
}

function save(input: TaskInput): void {
  const id = editingTask.value?.id
  feedback.value = ''
  void runFormAction(() => id ? tasksStore.updateTask(id, input) : tasksStore.addTask(input), () => {
    feedback.value = id ? '任务已更新' : '任务已新增'
    closeForm()
  })
}

function toggle(task: Task, event: MouseEvent): void {
  const trigger = event.currentTarget as HTMLElement
  const message = task.status === 'done' ? '已取消完成' : '任务已完成'
  feedback.value = ''
  void runAction(() => tasksStore.toggleTask(task.id), () => {
    feedback.value = message
    void nextTick(() => { if (!trigger.isConnected) restoreFocus(null) })
  })
}

function askDelete(task: Task): void {
  feedback.value = ''
  actionError.value = ''
  pendingDelete.value = task
}

function cancelDelete(): void {
  pendingDelete.value = null
  actionError.value = ''
}

function confirmDelete(): void {
  const id = pendingDelete.value?.id
  if (!id) return
  void runAction(() => tasksStore.removeTask(id), () => {
    if (editingTask.value?.id === id) closeForm()
    feedback.value = '任务已删除'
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
  feedback.value = ''
  filter.value = 'all'
  deleted = false
  cancelDelete()
}, { flush: 'sync' })
</script>

<template>
  <div class="tasks">
    <SectionCard title="任务清单">
      <template #action>
        <Button ref="addButton" type="primary" :disabled="locked" @click="openForm(null, $event)">
          <span class="tasks__add-label"><BaseIcon symbol-id="icon-plus" />新增任务</span>
        </Button>
      </template>
      <p class="tasks__hint">任务保存在当前账号，重新登录后仍可查看。</p>
      <div v-if="tasksStore.ready" class="tasks__toolbar">
        <RadioGroup
          v-model:value="filter"
          name="task-filter"
          role="radiogroup"
          aria-label="筛选任务状态"
          :options="filters"
          option-type="button"
          @change="feedback = ''"
        />
        <p class="tasks__hint" role="status">
          显示 {{ visibleTasks.length }} / {{ tasksStore.tasks.length }} 项<span v-if="feedback"> · {{ feedback }}</span>
        </p>
      </div>
      <DataLoadNotice v-else :error="tasksStore.loadError" loading-text="正在加载任务…" @retry="tasksStore.fetchTasks" />
      <p v-if="actionError && !pendingDelete" class="tasks__error" role="alert">{{ actionError }}</p>
    </SectionCard>

    <div v-if="formOpen">
      <TaskFormCard :task="editingTask" :disabled="locked" :save-error="formError" @submit="save" @cancel="closeForm" />
    </div>

    <div v-if="tasksStore.tasks.length" class="tasks__groups">
      <SectionCard v-for="group in groups" :key="group.key" :title="group.title">
        <template #action><BaseBadge>{{ group.tasks.length }} 项</BaseBadge></template>
        <p class="tasks__hint">{{ group.description }}</p>
        <TaskList
          v-if="group.tasks.length"
          :tasks="group.tasks"
          :today="today"
          :disabled="locked"
          @edit="openForm"
          @toggle="toggle"
          @remove="askDelete"
        />
        <EmptyState v-else :title="group.emptyTitle" />
      </SectionCard>
    </div>
    <SectionCard v-else-if="tasksStore.ready" title="任务列表">
      <EmptyState title="还没有任务" hint="点击「新增任务」，记录下一件要做的事。" />
    </SectionCard>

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
        确认删除「{{ pendingDelete.title }}」？删除后无法恢复。
      </p>
      <p v-if="actionError" class="tasks__error" role="alert">{{ actionError }}</p>
      <template #footer>
        <Button :disabled="locked" @click="cancelDelete">取消</Button>
        <Button danger type="primary" :disabled="locked" @click="confirmDelete">确认删除</Button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.tasks__error {
  color: var(--color-danger-deep);
}

.tasks,
.tasks__groups {
  display: grid;
  gap: var(--space-4);
}

.tasks {
  container-type: inline-size;
}

.tasks__groups {
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  align-items: start;
}

.tasks__hint {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.tasks__add-label {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
}

.tasks__groups .tasks__hint {
  margin-bottom: var(--space-4);
}

.tasks__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-top: var(--space-4);
}

.tasks__delete-copy {
  overflow-wrap: anywhere;
}

@container (max-width: 760px) {
  .tasks__groups {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
