<script setup lang="ts">
import BaseSelect from '@/components/common/BaseSelect.vue'
import { computed, onMounted, ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { canWriteF3 } from '@/config/api'
import { useTaskV2Store } from '@/stores/taskV2'
import { useOperationRecovery } from '@/stores/operationRecovery'
import { workspaceError } from '@/stores/versionedWorkspace'
import { useVersionedCache } from '@/stores/versionedCache'
import type { CompletionOptions, TaskAction, TaskResourceV2 } from '@/types/taskV2'
import TaskCompletionPanel from '@/components/tasks/TaskCompletionPanel.vue'

const props = defineProps<{ task: TaskResourceV2; openCompletion?: boolean }>()
const tasks = useTaskV2Store()
const recovery = useOperationRecovery()
const cache = useVersionedCache()
const labels: Record<TaskAction['action'], string> = {
  start: '开始任务', hold: '暂停任务', archive: '归档任务', resume: '继续任务',
  complete: '完成任务', reopen: '重开任务', skip: '跳过任务', 'restore-skip': '恢复跳过的任务',
}
type Action = TaskAction['action']
const allowed = computed(() => props.task.available_actions.filter((action): action is Action => Object.hasOwn(labels, action)))
const action = ref<Action>()
const options = ref<CompletionOptions>()
const selected = ref<string[]>([])
const undo = ref<string[]>([])
const operationId = ref('')
const restoredLife = ref<'not_started' | 'in_progress'>('not_started')
const error = ref('')
const modal = ref(false)
const busy = ref(false)
const actionArea = ref<HTMLElement>()
let trigger: HTMLElement | undefined
const pending = computed(() => ['sending', 'checking', 'unknown', 'replayable'].includes(recovery.state.kind))

async function choose(next: Action, event?: MouseEvent) {
  if (!canWriteF3 || !allowed.value.includes(next) || pending.value || busy.value) return
  action.value = next
  trigger = event?.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  error.value = ''
  options.value = undefined
  selected.value = []
  undo.value = []
  modal.value = true
  if (next !== 'complete' && next !== 'reopen') return
  busy.value = true
  try {
    options.value = await tasks.options(props.task.id)
    selected.value = options.value.candidates.filter(item => item.selected && item.eligible).map(item => item.habit_id)
  } catch (failure) { error.value = workspaceError(failure) }
  finally { busy.value = false }
}
onMounted(() => { if (props.openCompletion) void choose('complete') })

async function submit() {
  const next = action.value
  if (!canWriteF3 || !next || !allowed.value.includes(next) || busy.value || pending.value) return
  if ((next === 'complete' || next === 'reopen') && options.value?.task_revision !== props.task.revision) {
    error.value = '任务版本已变化，请关闭后重新选择操作。'
    cache.invalidate({ kind: 'task' })
    return
  }
  const base = { operation_id: crypto.randomUUID(), expected_revision: props.task.revision }
  let body: TaskAction
  if (next === 'complete') body = { ...base, action: next, selected_habit_ids: [...selected.value] }
  else if (next === 'reopen') {
    if (!options.value?.target_completion_id) return
    body = { ...base, action: next, target_completion_id: options.value.target_completion_id,
      ...(undo.value.length ? { undo_habit_ids: [...undo.value] } : {}) }
  } else if (next === 'restore-skip') body = { ...base, action: next, restored_life: restoredLife.value }
  else body = { ...base, action: next }
  operationId.value = base.operation_id
  await tasks.action(props.task.id, body)
  if ((recovery.state.kind as string) === 'rejected' && 'error' in recovery.state) {
    error.value = workspaceError(recovery.state.error)
    modal.value = false
    cache.invalidate({ kind: 'task' })
  } else modal.value = false
}
</script>

<template>
  <div v-if="canWriteF3">
    <div ref="actionArea" class="actions" tabindex="-1">
      <button v-for="item in allowed" :key="item" type="button" :data-action="item"
        :disabled="pending || busy" @click="choose(item, $event)">{{ labels[item] }}</button>
    </div>
    <p v-if="error && !modal" role="alert">{{ error }}</p>
    <p v-if="recovery.matches('tasks', task.id) && recovery.state.kind === 'checking'" role="status">正在核对原操作收据…</p>
    <div v-if="recovery.matches('tasks', task.id) && ['unknown', 'replayable'].includes(recovery.state.kind)" role="status">
      操作结果待核对
      <button type="button" @click="recovery.recheck()">查看提交结果</button>
      <button v-if="recovery.state.kind === 'replayable'" type="button" @click="recovery.replay()">重试原操作</button>
    </div>
    <p v-if="recovery.matches('tasks', task.id) && recovery.state.kind === 'confirmed' && !operationId"
      role="status">已核对原操作收据。</p>
    <TaskCompletionPanel v-if="!modal && operationId" :operation-id="operationId" :options="options" />
    <BaseModal v-if="action" v-model:open="modal" :title="labels[action]" :closable="!pending" :keyboard="!pending"
      :mask-closable="false" :after-close="() => (trigger?.isConnected ? trigger : actionArea)?.focus()">
      <p v-if="busy">正在读取操作选项</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <fieldset v-if="action === 'complete' && options?.candidates.length">
        <legend>同时记录关联习惯</legend>
        <label v-for="candidate in options.candidates" :key="candidate.habit_id" class="candidate">
          <input v-model="selected" type="checkbox" :value="candidate.habit_id" :disabled="!candidate.eligible" />
          {{ candidate.name }} <span v-if="candidate.reason">{{ candidate.reason }}</span>
        </label>
      </fieldset>
      <TaskCompletionPanel v-if="action === 'reopen'" v-model="undo" :options="options" />
      <BaseSelect v-if="action === 'restore-skip'" show-label v-model="restoredLife" label="恢复为" :options="[{ value: 'not_started', label: '未开始' }, { value: 'in_progress', label: '进行中' }]" />
      <button type="button" :disabled="busy || pending || !allowed.includes(action) ||
        (action === 'complete' && !options) || (action === 'reopen' && !options?.target_completion_id)" @click="submit">
        确认操作
      </button>
    </BaseModal>
  </div>
</template>

<style scoped>
.actions { display: flex; flex-wrap: wrap; gap: 8px; }
.actions button, button {
  min-height: 38px; padding: 7px 18px; color: var(--color-text); background: var(--color-surface);
  border: 1px solid var(--color-line); border-radius: var(--radius-pill); font-weight: 600; cursor: pointer;
  transition: background-color var(--motion-fast) var(--motion-ease), border-color var(--motion-fast) var(--motion-ease);
}
.actions button:hover:not(:disabled), button:hover:not(:disabled) {
  border-color: var(--color-primary-border); background: var(--color-primary-soft); color: var(--color-primary-deep);
}
.actions [data-action='complete'] { color: var(--color-on-primary); background: var(--color-primary); border-color: var(--color-primary); }
.actions [data-action='complete']:hover:not(:disabled) { background: var(--color-primary-deep); color: var(--color-on-primary); }
button:disabled { opacity: .6; cursor: default; }
fieldset { display: grid; gap: 8px; margin: 0 0 16px; padding: 14px 16px; border: 1px solid var(--color-line-soft); border-radius: 16px; background: var(--color-surface-2); }
legend { padding-inline: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 650; }
.candidate {
  display: flex; align-items: center; gap: 10px; padding: 10px 12px;
  border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); background: var(--color-surface);
  overflow-wrap: anywhere; cursor: pointer;
}
.candidate:has(input:checked) { border-color: var(--color-primary-border); background: var(--color-primary-soft); }
.candidate input { flex: none; accent-color: var(--color-primary-deep); }
.candidate span { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
[role="alert"] { color: var(--color-danger-deep); }
[role="status"] {
  margin-top: 12px; padding: 12px 16px; border: 1px solid var(--color-amber); border-radius: 16px;
  background: var(--color-amber-soft); color: var(--color-amber-deep);
}
</style>
