<script setup lang="ts">
import { DatePicker, Input } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import { icons } from '@/assets/icons'
import BaseIcon from '@/components/common/BaseIcon.vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import { taskPriorityLabels, taskStatusLabels } from '@/data/taskLabels'
import type { Task, TaskInput } from '@/types'
import { isValidDateString } from '@/utils/date'

const props = defineProps<{ task: Task | null; disabled?: boolean; saveError?: string }>()
const emit = defineEmits<{ submit: [input: TaskInput]; cancel: [] }>()
const draft = ref<TaskInput>({ title: '', priority: 'medium', status: 'todo', due: '', note: '' })
const titleField = ref<HTMLLabelElement | null>(null)
const dateField = ref<HTMLLabelElement | null>(null)
const datePickerOpen = ref(false)
// Ant Design Vue 4.2 的声明遗漏了 null；运行时用 null 表示受控清空，undefined 会沿用内部值。
const pickerValue = computed(() => (draft.value.due || null) as string | undefined)
const errorField = ref<'title' | 'due' | null>(null)
const error = computed(() => errorField.value === 'title' ? '请输入任务标题'
  : errorField.value === 'due' ? '请输入有效的截止日期' : '')

watch(() => props.task, (task) => {
  draft.value = {
    title: task?.title ?? '',
    priority: task?.priority ?? 'medium',
    status: task?.status ?? 'todo',
    due: task?.due ?? '',
    note: task?.note ?? '',
  }
  errorField.value = null
  void nextTick(focusTitle)
}, { immediate: true })

function focusTitle(): void {
  titleField.value?.querySelector('input')?.focus()
}

function changeDue(value: unknown): void {
  draft.value.due = typeof value === 'string' ? value : ''
  if (errorField.value === 'due') errorField.value = null
}

function onFormKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    event.stopPropagation()
    if (datePickerOpen.value) datePickerOpen.value = false
    else if (!props.disabled) emit('cancel')
    return
  }
  if (!(event.target instanceof Node) || !dateField.value?.contains(event.target)) return
  if (event.key === 'Enter') {
    // 日期框里的 Enter 只操作日历，不能触发表单保存。
    event.preventDefault()
    if (!datePickerOpen.value) {
      event.stopPropagation()
      datePickerOpen.value = true
    }
  } else if (event.key === 'Delete') {
    event.preventDefault()
    event.stopPropagation()
    changeDue(null)
    datePickerOpen.value = false
  }
}

function submit(): void {
  const { title, due } = draft.value
  if (!title.trim()) {
    errorField.value = 'title'
    focusTitle()
    return
  }
  if (due && !isValidDateString(due)) {
    errorField.value = 'due'
    dateField.value?.querySelector('input')?.focus()
    return
  }
  emit('submit', { ...draft.value, title: title.trim() })
}
</script>

<template>
  <EditorFormCard
    class="task-form"
    :title="task ? '编辑任务' : '新增任务'"
    :submit-text="task ? '保存修改' : '添加任务'"
    :error="error || saveError"
    error-id="task-form-error"
    :disabled="disabled"
    novalidate
    @keydown.capture="onFormKeydown"
    @submit="submit"
    @cancel="emit('cancel')"
  >
    <label ref="titleField">
      <span>标题</span>
      <Input
        v-model:value="draft.title"
        required
        :disabled="disabled"
        :maxlength="40"
        :aria-invalid="errorField === 'title'"
        :aria-describedby="errorField === 'title' ? 'task-form-error' : undefined"
        @input="errorField === 'title' && (errorField = null)"
      />
    </label>
    <label ref="dateField" for="task-due">
      <span>截止日期（可选）</span>
      <DatePicker
        id="task-due"
        v-model:open="datePickerOpen"
        class="task-form__date"
        popup-class-name="lifeos-date-popup task-due-popup"
        :value="pickerValue"
        format="YYYY-MM-DD"
        value-format="YYYY-MM-DD"
        :input-read-only="true"
        :allow-clear="true"
        :disabled="disabled"
        :status="errorField === 'due' ? 'error' : undefined"
        aria-keyshortcuts="Delete"
        :aria-invalid="errorField === 'due'"
        :aria-describedby="errorField === 'due' ? 'task-form-error' : undefined"
        @change="changeDue"
      >
        <template #suffixIcon><BaseIcon :symbol-id="icons.calendar" /></template>
      </DatePicker>
    </label>
    <label>
      <span id="task-priority-label">优先级</span>
      <select v-model="draft.priority" class="form-input" aria-labelledby="task-priority-label" :disabled="disabled">
        <option v-for="(label, value) in taskPriorityLabels" :key="value" :value="value">{{ label }}</option>
      </select>
    </label>
    <label>
      <span id="task-status-label">状态</span>
      <select v-model="draft.status" class="form-input" aria-labelledby="task-status-label" :disabled="disabled">
        <option v-for="(label, value) in taskStatusLabels" :key="value" :value="value">{{ label }}</option>
      </select>
    </label>
    <label class="task-form__note">
      <span>备注（可选）</span>
      <Input v-model:value="draft.note" :maxlength="60" :disabled="disabled" />
    </label>
  </EditorFormCard>
</template>

<style scoped>
.task-form__date {
  width: 100%;
  min-width: 0;
}

.task-form__date:focus-within :deep(.ant-picker-clear) {
  opacity: 1;
}

@media (hover: none) {
  .task-form__date :deep(.ant-picker-clear) {
    opacity: 1;
  }
}

.task-form__note {
  grid-column: 1 / -1;
}
</style>
