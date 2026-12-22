<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { computed, ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import TaskFormCard from './TaskFormCard.vue'
import { useFormSubmission } from '@/composables/useFormSubmission'
import { useAuthStore } from '@/stores/auth'
import { useTaskV2Store } from '@/stores/taskV2'
import { workspaceError } from '@/stores/versionedWorkspace'
import type { TaskInput } from '@/types'
import type { TaskCreateV2, TaskCreationOptions, TaskResourceV2 } from '@/types/taskV2'
import { ApiError } from '@/utils/apiClient'

type Habit = TaskCreationOptions['habits'][number]
const props = defineProps<{ open: boolean; options?: TaskCreationOptions; optionsError: string; creationUnavailable: boolean }>()
const emit = defineEmits<{ close: []; closed: []; created: [task: TaskResourceV2]; 'retry-options': [] }>()
const auth = useAuthStore()
const tasks = useTaskV2Store()
const { busy, run } = useFormSubmission(() => auth.sessionId)
const linked = ref<Habit[]>([])
const excluded = ref<string[]>([])
const error = ref('')
const pending = ref<ReturnType<typeof tasks.pendingCreate>>()
const confirmation = ref<{ body: TaskCreateV2; day: string; choices: Habit[] }>()
const available = computed(() => (props.options?.habits ?? []).filter(habit => !linked.value.some(item => item.habit_id === habit.habit_id)))
const recoveryMessage = computed(() => {
  if (pending.value?.block === 'conflict') return '原提交发生冲突，请核对任务清单。'
  if (pending.value?.block === 'expired') return '原提交已超过查回期限。请先核对任务清单。'
  if (pending.value?.block === 'unsupported') return '服务未确认支持安全重试，可以查询原结果。'
  return '有一笔任务创建待核对。可以查询原结果，或重新输入原内容后提交。'
})

function refreshPending() {
  try { pending.value = tasks.pendingCreate() }
  catch (failure) { error.value = workspaceError(failure) }
}
refreshPending()

function link(id: string) {
  if (props.optionsError) return
  const habit = available.value.find(item => item.habit_id === id)
  if (habit && !busy.value && linked.value.length < 100) linked.value.push(habit)
}
function unlink(id: string) {
  linked.value = linked.value.filter(habit => habit.habit_id !== id)
  excluded.value = excluded.value.filter(key => key !== id)
}
function toggle(id: string, event: Event) {
  if (!(event.target instanceof HTMLInputElement)) return
  if (event.target.checked) excluded.value = excluded.value.filter(key => key !== id)
  else excluded.value.push(id)
}
function close() { if (!busy.value) emit('close') }

async function handleWrite(write: () => ReturnType<typeof tasks.create>) {
  await run(async (isCurrent) => {
    error.value = ''
    try {
      const result = await write()
      if (!isCurrent()) return
      if (result.kind === 'confirmed') emit('created', result.value)
      else {
        const detail = result.error instanceof ApiError ? result.error.detail : undefined
        error.value = typeof detail === 'object' && typeof detail.message === 'string' ? detail.message : workspaceError(result.error)
        refreshPending()
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

async function prepare(input: TaskInput) {
  if (props.creationUnavailable) return
  const habitIds = linked.value.map(habit => habit.habit_id).sort()
  const body: TaskCreateV2 = { title: input.title, priority: input.priority, due: input.due || null, note: input.note || null }
  if (habitIds.length) body.habit_ids = habitIds
  if (input.status !== 'done') { await handleWrite(() => tasks.create(body)); return }
  await run(async (isCurrent) => {
    error.value = ''
    try {
      const fresh = await tasks.creationOptions()
      if (!isCurrent()) return
      const day = pending.value?.date ?? fresh.business_date
      const choices = linked.value.map(habit => fresh.habits.find(item => item.habit_id === habit.habit_id)
        ?? { ...habit, eligible: false })
      confirmation.value = { body, day, choices }
    } catch (failure) {
      if (isCurrent()) error.value = `无法核对即时完成所需信息。已保留表单，请重试创建。${workspaceError(failure)}`
    }
  })
}

async function confirm() {
  const draft = confirmation.value
  if (!draft || busy.value || props.creationUnavailable) return
  confirmation.value = undefined
  const selected = draft.choices.filter(habit => habit.eligible && !excluded.value.includes(habit.habit_id))
    .map(habit => habit.habit_id).sort()
  await handleWrite(() => tasks.create({ ...draft.body,
    completion: { business_date: draft.day, selected_habit_ids: selected },
  }))
}

async function acknowledgeExpiry() {
  await run(async (isCurrent) => {
    try {
      if (await tasks.acknowledgeCreateExpiry() && isCurrent()) {
        refreshPending()
        error.value = ''
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}
</script>

<template>
  <BaseModal :open="open" title="新建任务" :width="560" :mask-closable="!busy" :closable="!busy" :keyboard="!busy"
    body-max-height="min(76vh, 680px)" @after-close="emit('closed')" @update:open="!$event && close()">
    <div v-if="pending" class="create-recovery" role="status">
      <p>{{ recoveryMessage }}</p>
      <Button v-if="pending.block === 'expired'" :disabled="busy" @click="acknowledgeExpiry">已核对，结束原提交</Button>
      <Button v-else-if="pending.block !== 'conflict'" :disabled="busy" @click="handleWrite(tasks.checkCreate)">查询上次提交</Button>
    </div>
    <DataLoadNotice v-if="creationUnavailable"
      :error="optionsError ? '当前服务未确认支持安全创建，请检查服务后重试。' : undefined"
      loading-text="正在确认任务创建服务…" @retry="emit('retry-options')" />
    <TaskFormCard :task="null" v2-creation :disabled="busy || creationUnavailable || Boolean(pending?.block)"
      :save-error="error" @submit="prepare" @cancel="close">
      <template #advanced>
        <div class="create-habits">
          <BaseSelect show-label label="关联已有习惯（可选）" :model-value="''"
            :disabled="busy || Boolean(optionsError) || !available.length || linked.length >= 100"
            :options="[{ value: '', label: '选择习惯', disabled: true }, ...available.map(item => ({ value: item.habit_id, label: item.name }))]"
            @update:model-value="link" />
          <DataLoadNotice v-if="!creationUnavailable && (optionsError || !options)"
            :error="optionsError ? '无法读取可关联的习惯，仍可创建普通任务。' : undefined"
            loading-text="正在读取可关联的习惯…" @retry="emit('retry-options')" />
          <ul v-if="linked.length" aria-label="已选关联习惯">
            <li v-for="habit in linked" :key="habit.habit_id">
              <span>{{ habit.name }}</span>
              <Button type="text" size="small" :aria-label="'移除 ' + habit.name" :disabled="busy"
                @click="unlink(habit.habit_id)">移除</Button>
            </li>
          </ul>
        </div>
      </template>
    </TaskFormCard>
  </BaseModal>
  <BaseModal :open="Boolean(confirmation)" title="以已完成状态创建任务？" :width="520" :mask-closable="false"
    @update:open="!$event && (confirmation = undefined)">
    <div v-if="confirmation" class="create-completion">
      <p>确认后，任务会立即记为已完成。完成日期（北京时间）为 {{ confirmation.day }}。</p>
      <p v-if="confirmation.choices.length">可联动的习惯默认勾选，你可以逐项取消。</p>
      <label v-for="habit in confirmation.choices" :key="habit.habit_id" :class="{ 'completion-disabled': !habit.eligible }">
        <input type="checkbox" :disabled="!habit.eligible" :checked="habit.eligible && !excluded.includes(habit.habit_id)" @change="toggle(habit.habit_id, $event)" />
        <span>{{ habit.name }}<small v-if="!habit.eligible">当前不可联动，仍会建立关联</small></span>
      </label>
      <p v-if="confirmation.choices.length">任务完成记录和习惯打卡来源分别保存。</p>
    </div>
    <template #footer>
      <Button @click="confirmation = undefined">返回修改</Button>
      <Button type="primary" :disabled="busy || creationUnavailable" @click="confirm">确认创建</Button>
    </template>
  </BaseModal>
</template>

<style scoped>
.create-habits { grid-column: 1 / -1; min-width: 0; }
.create-habits ul { list-style: none; display: grid; gap: var(--space-1); margin: var(--space-2) 0 0; padding: 0; }
.create-habits li { display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); padding: 10px 14px; border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); background: var(--color-surface-2); overflow-wrap: anywhere; }
.create-habits li button { flex: none; }
.create-recovery { margin-bottom: var(--space-3); }
.create-completion { display: grid; gap: var(--space-2); }
.create-completion p { margin: 0; color: var(--color-text-secondary); }
.create-completion label { display: flex; align-items: start; gap: var(--space-2); padding: var(--space-2);
  border: 1px solid var(--color-primary-border); border-radius: 16px; background: var(--color-primary-soft); overflow-wrap: anywhere; }
.create-completion .completion-disabled { background: var(--color-surface-3); }
.create-completion input { margin-block-start: 4px; accent-color: var(--color-primary-deep); }
.create-completion small { display: block; color: var(--color-text-secondary); }
</style>
