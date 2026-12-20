<script setup lang="ts">
import { Input } from 'ant-design-vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import { computed, ref, watch } from 'vue'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import type { DateString, PlanInput, PlanItem } from '@/types'

const props = defineProps<{
  mode: 'create' | 'edit'
  plan?: PlanItem | null
  targetDate: DateString
  disabled?: boolean
  saveError?: string
  recovering?: boolean
  independent?: boolean
  summary?: string
}>()

const emit = defineEmits<{
  submit: [input: PlanInput]
  cancel: []
}>()

const title = ref('')
const time = ref('')
const timeField = ref<HTMLInputElement>()
const feedback = useFormFieldFeedback<'title' | 'time'>()
const { id, errors } = feedback
const error = computed(() => [errors.value.title, errors.value.time].filter(Boolean).join(' '))
const errorId = id('title') + '-error'
const dateId = id('title') + '-date'

watch(
  () => [props.mode, props.plan] as const,
  () => {
    title.value = props.plan?.title ?? ''
    time.value = props.plan?.time ?? ''
    feedback.reset()
  },
  { immediate: true },
)

function onSubmit(): void {
  const trimmed = title.value.trim()
  const invalidTime = timeField.value?.validity.badInput
  if (!trimmed || invalidTime) {
    feedback.show({
      ...(!trimmed && { title: '请输入计划标题' }),
      ...(invalidTime && { time: timeField.value?.validationMessage || '请输入有效的时间' }),
    })
    return
  }
  emit('submit', { title: trimmed, time: time.value.trim() || undefined })
}
</script>

<template>
  <EditorFormCard
    class="plan-form"
    :title="mode === 'edit' ? (independent ? '编辑独立日程' : '编辑计划')
      : recovering ? '重新输入原计划内容' : independent ? '新建独立日程' : '安排一个新计划'"
    :submit-text="mode === 'create' ? (independent ? '保存独立日程' : '保存计划') : '保存修改'"
    :error="error || saveError"
    :error-id="errorId"
    :disabled="disabled"
    stacked novalidate
    :show-cancel="mode === 'edit'"
    @submit="onSubmit"
    @cancel="emit('cancel')"
  >
    <p :id="dateId" class="plan-form__date" aria-live="polite">
      {{ mode === 'edit' ? '计划日期' : recovering ? '原计划日期' : '将保存到' }}
      <time :datetime="targetDate">{{ targetDate }}</time>
    </p>
    <label>
      <span>标题</span>
      <Input
        :id="id('title')"
        :value="title"
        name="plan-title"
        :status="errors.title ? 'error' : undefined"
        :aria-invalid="Boolean(errors.title)"
        :aria-describedby="errors.title ? dateId + ' ' + errorId : dateId"
        type="text"
        placeholder="例如：复习 Python 基础"
        :maxlength="40"
        :disabled="disabled"
        required
        @update:value="title = $event; $event.trim() && feedback.clear('title')"
      />
    </label>
    <label>
      <span>时间（可选）</span>
      <input :id="id('time')" ref="timeField" v-model="time" class="form-input" name="plan-time" type="time" :disabled="disabled"
        :aria-invalid="Boolean(errors.time)" :aria-describedby="errors.time ? errorId : undefined"
        @input="!timeField?.validity.badInput && feedback.clear('time')" />
    </label>
    <p v-if="independent && summary" class="plan-form__date">独立日程已完成 {{ summary }}</p>
  </EditorFormCard>
</template>

<style scoped>
.plan-form__date {
  justify-self: start; padding: 5px 12px; border: 1px solid var(--color-primary-border); border-radius: var(--radius-pill);
  background: var(--color-completed-surface); color: var(--color-text-secondary); font-size: var(--font-size-sm);
}
.plan-form__date time { color: var(--color-primary-deep); font-weight: 650; font-variant-numeric: tabular-nums; }
</style>
