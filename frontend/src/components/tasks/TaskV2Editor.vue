<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { Button } from 'ant-design-vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import EditConflictReview from '@/components/common/EditConflictReview.vue'
import { editFieldChanges, useEditConflict } from '@/composables/useEditConflict'
import { canWriteF3 } from '@/config/api'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { useFormSubmission, validateFormName } from '@/composables/useFormSubmission'
import type { CategoryOption } from '@/types/planning'
import type { TaskEditV2, TaskResourceV2 } from '@/types/taskV2'
import { taskPriorityLabels } from '@/data/taskLabels'
import { useTaskV2Store } from '@/stores/taskV2'
import { workspaceError } from '@/stores/versionedWorkspace'
import { isValidDateString } from '@/utils/date'
import DraftNotice from '@/components/common/DraftNotice.vue'
import { clearDraft, loadDraft, saveDraft } from '@/utils/localDraft'

const props = defineProps<{ task: TaskResourceV2; categories?: CategoryOption[] }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useTaskV2Store()
const editFields = (task: TaskResourceV2) => ({
  title: task.title, priority: task.priority, description: task.description ?? '',
  note: task.note ?? '', due: task.due ?? '', scheduled_date: task.scheduled_date ?? '', category_id: task.category_id ?? '',
})
const base = shallowRef(props.task)
const draft = reactive(editFields(base.value))
const error = ref('')
const feedback = useFormFieldFeedback<'title' | 'scheduled' | 'due'>()
const { id, errors } = feedback
const shownError = computed(() => Object.values(errors.value).join(' ') || error.value)
const errorId = id('title') + '-error'
const latest = ref<TaskResourceV2>()
const blocked = ref(false)
const { busy, run } = useFormSubmission(() => props.task.id)
const conflict = useEditConflict(() => editFields(base.value), draft, () => latest.value && editFields(latest.value))
function formatConflict(field: string, value: string | number | null) {
  if (field === 'priority' && typeof value === 'string' && Object.hasOwn(taskPriorityLabels, value)) {
    return taskPriorityLabels[value as keyof typeof taskPriorityLabels]
  }
  if (field === 'category_id') return value === '' ? '无分类' : props.categories?.find(item => item.id === value)?.name ?? '原有分类'
  return value === '' || value === null ? '未设置' : String(value)
}
const draftKey = `taskv2:edit:${props.task.id}`
const baseline = { ...draft }
const savedDraft = loadDraft<typeof baseline>(draftKey)
const draftRestored = ref(Boolean(savedDraft && JSON.stringify(savedDraft) !== JSON.stringify(baseline)))
if (draftRestored.value && savedDraft) Object.assign(draft, savedDraft)
watch(draft, (v) => saveDraft(draftKey, { ...v }), { deep: true })
function discardDraft() { clearDraft(draftKey); draftRestored.value = false; Object.assign(draft, baseline) }
const titleField = ref<HTMLInputElement>()
onMounted(() => { void nextTick(() => titleField.value?.focus()) })

async function save() {
  if (!canWriteF3 || busy.value || blocked.value) return
  const invalidTitle = validateFormName(draft.title, '任务标题')
  const invalidScheduled = feedback.isInputInvalid('scheduled') || (draft.scheduled_date && !isValidDateString(draft.scheduled_date))
  const invalidDue = feedback.isInputInvalid('due') || (draft.due && !isValidDateString(draft.due))
  if (invalidTitle || invalidScheduled || invalidDue) {
    feedback.show({
      ...(invalidTitle && { title: invalidTitle }),
      ...(invalidScheduled && { scheduled: '请输入有效的计划执行日。' }),
      ...(invalidDue && { due: '请输入有效的截止日。' }),
    })
    return
  }
  feedback.reset()
  await run(async (isCurrent) => {
    error.value = ''
    try {
      const changes = Object.entries(editFieldChanges(editFields(base.value), draft))
      if (!changes.length) { clearDraft(draftKey); emit('close'); return }
      const body: TaskEditV2 = {
        ...Object.fromEntries(changes.map(([key, value]) => [key, value || null])),
        expected_revision: base.value.revision,
      }
      const result = await store.edit(props.task.id, body)
      if (!isCurrent()) return
      if (result.kind === 'confirmed') { clearDraft(draftKey); emit('saved'); emit('close'); return }
      error.value = workspaceError(result.error)
      if (result.kind === 'unconfirmed') {
        blocked.value = true
        latest.value = result.observed
        if (result.reason === 'conflict') error.value = '任务已被更新。草稿已保留，请核对最新版本。'
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

async function review() {
  await run(async isCurrent => {
    try {
      const row = await store.detail(props.task.id)
      if (isCurrent()) latest.value = row
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

function confirmRevision(choice?: 'mine' | 'server') {
  if (!latest.value || !conflict.apply(choice)) return
  base.value = latest.value
  blocked.value = false
  latest.value = undefined
  error.value = ''
}
</script>

<template>
  <form v-if="canWriteF3" class="editor" novalidate @submit.prevent="save">
    <DraftNotice class="editor__wide" :show="draftRestored" @discard="discardDraft" />
    <label class="editor__wide">任务标题
      <input :id="id('title')" ref="titleField" v-model="draft.title" class="form-input" required maxlength="40" :disabled="busy || blocked"
        :aria-invalid="Boolean(errors.title)" :aria-describedby="errors.title ? errorId : undefined"
        @input="!validateFormName(($event.target as HTMLInputElement).value, '任务标题') && feedback.clear('title')" />
    </label>
    <BaseDatePicker :id="id('scheduled')" v-model="draft.scheduled_date" label="计划执行日" :disabled="busy || blocked"
      :invalid="Boolean(errors.scheduled)" :described-by="errors.scheduled ? errorId : undefined"
      @input-validity="feedback.inputValidity('scheduled', $event)" />
    <BaseDatePicker :id="id('due')" v-model="draft.due" label="截止日" :disabled="busy || blocked"
      :invalid="Boolean(errors.due)" :described-by="errors.due ? errorId : undefined"
      @input-validity="feedback.inputValidity('due', $event)" />
    <BaseSelect show-label v-model="draft.priority" label="优先级" :disabled="busy || blocked" :options="[
      { value: 'low', label: '低' }, { value: 'medium', label: '中' }, { value: 'high', label: '高' },
    ]" />
    <BaseSelect show-label v-model="draft.category_id" label="分类" :disabled="busy || blocked || !categories" :options="[
        { value: '', label: '无分类' },
        ...(draft.category_id && !categories?.some(item => item.id === draft.category_id) ? [{ value: draft.category_id, label: '原分类' }] : []),
        ...(categories ?? []).map(item => ({ value: item.id, label: item.name })),
      ]" />
    <label>描述 <textarea v-model="draft.description" class="form-input" rows="1" maxlength="60" :disabled="busy || blocked" /></label>
    <label>备注 <textarea v-model="draft.note" class="form-input" rows="1" maxlength="60" :disabled="busy || blocked" /></label>
    <p class="editor__wide editor__note">计划执行日与已存在的日程安排分别保存。</p>
    <p v-if="shownError" :id="errorId" class="editor__wide editor__error" role="alert">{{ shownError }}</p>
    <template v-if="blocked">
      <dl v-if="latest && !conflict.conflicts.value.length" class="editor__wide">
        <dt>服务端标题</dt><dd>{{ latest.title }}</dd>
        <dt>优先级</dt><dd>{{ latest.priority }}</dd>
        <dt>描述</dt><dd>{{ latest.description ?? '—' }}</dd>
        <dt>备注</dt><dd>{{ latest.note ?? '—' }}</dd>
        <dt>计划执行日／截止日</dt><dd>{{ latest.scheduled_date ?? '—' }}／{{ latest.due ?? '—' }}</dd>
        <dt>分类</dt><dd>{{ categories?.find(item => item.id === latest?.category_id)?.name ?? (latest.category_id ? '原分类' : '无分类') }}</dd>
      </dl>
      <EditConflictReview v-if="latest" class="editor__wide" :conflicts="conflict.conflicts.value" :labels="{
        title: '任务标题', priority: '优先级', description: '描述', note: '备注', due: '截止日',
        scheduled_date: '计划执行日', category_id: '分类',
      }" :format="formatConflict" @accept="confirmRevision" />
      <Button v-else class="editor__wide" :disabled="busy" @click="review">读取最新版本</Button>
    </template>
    <div class="editor__wide editor__actions">
      <Button :disabled="busy" @click="emit('close')">取消编辑</Button>
      <Button html-type="submit" type="primary" :disabled="busy || blocked">保存任务</Button>
    </div>
  </form>
</template>

<style scoped>
.editor { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.editor label { display: grid; gap: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 600; }
.editor__wide { grid-column: 1 / -1; }
.editor__note {
  padding: 10px 14px; border-radius: var(--radius-md); background: var(--color-surface-2);
  color: var(--color-text-secondary); font-size: var(--font-size-sm);
}
.editor__error { color: var(--color-danger-deep); }
.editor__actions { display: flex; justify-content: flex-end; gap: 8px; padding-top: 14px; border-top: 1px solid var(--color-line-soft); }
.editor :deep(.ant-btn) { min-height: 38px; padding-inline: 18px; border-radius: var(--radius-pill); font-weight: 600; }
input, textarea { width: 100%; min-width: 0; border-radius: var(--radius-md); }
textarea { min-height: 40px; resize: vertical; }
dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 8px 16px; padding: 14px 16px; border: 1px solid var(--color-line-soft); border-radius: 16px; background: var(--color-surface-2); }
dt { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
dd { margin: 0; font-weight: 550; overflow-wrap: anywhere; }
@media (max-width: 500px) { .editor { grid-template-columns: minmax(0, 1fr); } }
</style>
