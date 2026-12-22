<script setup lang="ts">
import { Button, Input } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { taskPriorityLabels, taskStatusLabels } from '@/data/taskLabels'
import type { Task, TaskInput } from '@/types'
import { isValidDateString } from '@/utils/date'
import DraftNotice from '@/components/common/DraftNotice.vue'
import { clearDraft, loadDraft, saveDraft } from '@/utils/localDraft'

const props = defineProps<{ task: Task | null; disabled?: boolean; saveError?: string; recovering?: boolean; v2Creation?: boolean }>()
const emit = defineEmits<{ submit: [input: TaskInput]; cancel: []; delete: [] }>()
const draft = ref<TaskInput>({ title: '', priority: 'medium', status: 'todo', due: '', note: '' })
const titleField = ref<HTMLLabelElement | null>(null)
const dateField = ref<HTMLElement | null>(null)
const datePickerOpen = ref(false)
const advancedOpen = ref(false)
const optionsVisible = computed(() => Boolean(props.task || props.recovering || advancedOpen.value))
const openSelect = ref<'priority' | 'status'>()
const priorityOptions = Object.entries(taskPriorityLabels).map(([value, label]) => ({ value, label }))
const statusOptions = computed(() => Object.entries(taskStatusLabels)
  .filter(([value]) => !props.v2Creation || value !== 'doing').map(([value, label]) => ({ value, label })))
const completedDraft = ref<TaskInput>()
const feedback = useFormFieldFeedback<'title' | 'due'>()
const { id, errors } = feedback

const draftKey = computed(() => props.task ? `task:edit:${props.task.id}` : 'task:create')
const draftRestored = ref(false)
let baseline: TaskInput | undefined
let submitted = false
function discardDraft() { clearDraft(draftKey.value); draftRestored.value = false; if (baseline) draft.value = { ...baseline } }
watch(draft, (v) => { if (!submitted) saveDraft(draftKey.value, { ...v }) }, { deep: true })
watch(() => props.disabled, (d) => { if (!d && submitted) { submitted = false; saveDraft(draftKey.value, { ...draft.value }) } })

watch(() => props.task, (task) => {
  draft.value = {
    title: task?.title ?? '',
    priority: task?.priority ?? 'medium',
    status: task?.status ?? 'todo',
    due: task?.due ?? '',
    note: task?.note ?? '',
  }
  baseline = { ...draft.value }
  const savedDraft = loadDraft<TaskInput>(draftKey.value)
  draftRestored.value = Boolean(savedDraft && JSON.stringify(savedDraft) !== JSON.stringify(baseline))
  if (draftRestored.value && savedDraft) draft.value = { ...baseline, ...savedDraft }
  feedback.reset()
  void nextTick(focusTitle)
}, { immediate: true })

function focusTitle(): void {
  titleField.value?.querySelector('input')?.focus()
}

function changeDue(value: string): void {
  draft.value.due = value
  feedback.clear('due')
}

function setSelectOpen(field: 'priority' | 'status', open: boolean) {
  if (open || openSelect.value === field) openSelect.value = open ? field : undefined
}

function toggleAdvanced() {
  if (advancedOpen.value) {
    datePickerOpen.value = false
    openSelect.value = undefined
  }
  advancedOpen.value = !advancedOpen.value
}

function onFormKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    event.stopPropagation()
    if (datePickerOpen.value) datePickerOpen.value = false
    else if (openSelect.value) openSelect.value = undefined
    else emit('cancel')
    return
  }
  if (!(event.target instanceof Node) || !dateField.value?.contains(event.target)) return
  if (event.key === 'Enter') {
    event.preventDefault()
    if (!datePickerOpen.value) datePickerOpen.value = true
  } else if (event.key === 'Delete') {
    event.preventDefault()
    event.stopPropagation()
    changeDue('')
    datePickerOpen.value = false
  }
}

function submit(): void {
  if (completedDraft.value) return
  const { title, due } = draft.value
  const invalidTitle = !title.trim()
  const invalidDue = due && !isValidDateString(due)
  if (invalidTitle || invalidDue) {
    if (invalidDue) advancedOpen.value = true
    feedback.show({
      ...(invalidTitle && { title: '请输入任务名称' }),
      ...(invalidDue && { due: '请输入有效的截止日期' }),
    })
    return
  }
  submitted = true; clearDraft(draftKey.value); draftRestored.value = false
  const input = { ...draft.value, title: title.trim() }
  if (!props.v2Creation && !props.task && !props.recovering && input.status === 'done') completedDraft.value = input
  else emit('submit', input)
}

function confirmCompleted(): void {
  const input = completedDraft.value
  if (!input || props.disabled) return
  completedDraft.value = undefined
  emit('submit', input)
}
</script>

<template>
  <EditorFormCard
    class="task-form"
    :title="task ? '编辑任务' : recovering ? '重新输入原任务内容' : '新增任务'"
    :submit-text="task ? '保存' : '新建任务'"
    :error="errors.due || saveError"
    :error-id="id('due') + '-error'"
    :disabled="disabled"
    novalidate embedded
    @keydown.capture="onFormKeydown"
    :delete-text="task ? '删除任务' : undefined"
    @submit="submit"
    @cancel="emit('cancel')"
    @delete="emit('delete')"
  >
    <DraftNotice :show="draftRestored" @discard="discardDraft" />
    <p v-if="v2Creation" class="task-form__optional">填写任务名称即可创建。</p>
    <label ref="titleField" class="task-form__title-field">
      <span>任务名称 <span aria-hidden="true">*</span></span>
      <Input
        :id="id('title')"
        :value="draft.title"
        aria-label="任务名称"
        required
        :disabled="disabled"
        :maxlength="40"
        :placeholder="errors.title || '例如：整理本周学习笔记'"
        :status="errors.title ? 'error' : undefined"
        :aria-invalid="Boolean(errors.title)"
        :aria-describedby="errors.title ? id('title') + '-error' : undefined"
        @update:value="draft.title = $event; $event.trim() && feedback.clear('title')"
      />
      <span v-if="errors.title" :id="id('title') + '-error'" class="task-form__visually-hidden" role="alert">{{ errors.title }}</span>
    </label>
    <button v-if="!task && !recovering" type="button" class="task-form__advanced"
      :aria-expanded="advancedOpen" aria-controls="task-form-options" :aria-label="advancedOpen ? '收起高级设置' : '高级设置'"
      @click="toggleAdvanced">
      <span class="task-form__advanced-mark" aria-hidden="true">☷</span>
      高级设置
      <span class="task-form__advanced-arrow" aria-hidden="true">▾</span>
    </button>
    <Transition name="disclosure">
      <div v-show="optionsVisible" id="task-form-options" class="motion-disclosure task-form__disclosure" :inert="!optionsVisible">
        <div class="motion-disclosure__content task-form__options">
          <div ref="dateField">
            <BaseDatePicker :id="id('due')" v-model:open="datePickerOpen" :model-value="draft.due ?? ''" label="截止日期（可选）"
              class="task-form__date" popup-class="task-due-popup" read-only :disabled="disabled"
              :invalid="Boolean(errors.due)" :described-by="errors.due ? id('due') + '-error' : undefined"
              @update:model-value="changeDue" />
          </div>
            <BaseSelect v-model="draft.priority" label="优先级" show-label class="task-form__select"
              :class="{ 'task-form__priority--high': draft.priority === 'high' }" :options="priorityOptions"
              :disabled="disabled" :open="openSelect === 'priority'" @update:open="setSelectOpen('priority', $event)">
              <template #option="{ value, label }">
                <span :class="{ 'task-form__priority-dot': value === 'high' }">{{ label }}</span>
              </template>
            </BaseSelect>
            <BaseSelect v-model="draft.status" label="状态" show-label class="task-form__select"
              :class="`task-form__status--${draft.status}`" :options="statusOptions"
              :disabled="disabled" :open="openSelect === 'status'" @update:open="setSelectOpen('status', $event)">
              <template #option="{ value, label }">
                <span class="task-form__status-label" :class="`task-form__status--${value}`">{{ label }}</span>
              </template>
            </BaseSelect>
          <label class="task-form__note">
            <span>备注（可选）</span>
            <Input v-model:value="draft.note" :maxlength="60" :disabled="disabled" placeholder="添加备注" />
          </label>
          <slot name="advanced" />
          <p v-if="!task && !recovering" class="task-form__optional">高级字段按需填写，收起后保留已填写的内容。</p>
        </div>
      </div>
    </Transition>
  </EditorFormCard>
  <BaseModal :open="Boolean(completedDraft)" title="以已完成状态创建任务？" :width="400" :mask-closable="false"
    @update:open="!$event && (completedDraft = undefined)">
    <p class="task-form__completion-copy">确认后，这项任务会直接记为已完成。</p>
    <template #footer>
      <Button @click="completedDraft = undefined">返回修改</Button>
      <Button type="primary" :disabled="disabled" @click="confirmCompleted">确认创建</Button>
    </template>
  </BaseModal>
</template>

<style scoped>
.task-form__date {
  width: 100%;
  min-width: 0;
}

.task-form__advanced, .task-form__disclosure, .task-form__title-field { grid-column: 1 / -1; }
.task-form__advanced {
  display: flex; align-items: center; gap: 10px; min-height: 38px; padding: 0 12px;
  border: 1px solid var(--color-line); border-radius: var(--radius-md); color: var(--color-text);
  background: var(--color-surface-3); cursor: pointer; font-size: var(--font-size-sm); font-weight: 600;
}
.task-form__advanced-mark, .task-form__advanced-arrow { color: var(--color-primary-deep); }
.task-form__advanced-arrow { margin-inline-start: auto; transition: transform var(--motion-standard) var(--motion-ease); }
.task-form__advanced[aria-expanded='true'] .task-form__advanced-arrow { transform: rotate(180deg); }
.task-form__optional { grid-column: 1 / -1; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.task-form__visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.task-form__options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-3); }
.task-form__options label { display: grid; gap: 4px; font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.task-form__select { width: 100%; }
.task-form__status--todo { --task-status-bg: var(--color-blue-soft); --task-status-text: var(--color-blue-deep); }
.task-form__status--doing { --task-status-bg: var(--color-amber-soft); --task-status-text: var(--color-amber-deep); }
.task-form__status--done { --task-status-bg: var(--color-primary-soft); --task-status-text: var(--color-primary-deep); }
.task-form__status-label {
  display: inline-block; padding: 0 9px; border-radius: var(--radius-pill);
  background: var(--task-status-bg); color: var(--task-status-text);
}
.task-form__select :deep(.ant-select:not(.ant-select-disabled) .ant-select-selector) {
  background: var(--task-status-bg, var(--color-surface)); color: var(--task-status-text, var(--color-text));
}
.task-form__priority-dot::before, .task-form__priority--high :deep(.ant-select-selection-item)::before {
  content: ''; display: inline-block; width: 6px; height: 6px; margin-inline-end: 7px;
  border-radius: 50%; background: var(--color-amber-deep); opacity: .65; vertical-align: .12em;
}
:global(.lifeos-modal:has(.task-form__completion-copy) .ant-modal) { animation-duration: var(--motion-standard); }
@media (max-width: 500px) { .task-form__options { grid-template-columns: minmax(0, 1fr); } }
</style>
