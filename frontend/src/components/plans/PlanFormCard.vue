<script setup lang="ts">
import { Input } from 'ant-design-vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import { ref, watch } from 'vue'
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
const error = ref('')

watch(
  () => [props.mode, props.plan] as const,
  () => {
    title.value = props.plan?.title ?? ''
    time.value = props.plan?.time ?? ''
    error.value = ''
  },
  { immediate: true },
)

function onSubmit(): void {
  const trimmed = title.value.trim()
  if (!trimmed) {
    error.value = '请输入计划标题'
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
    error-id="plan-form-error"
    :disabled="disabled"
    stacked
    :show-cancel="mode === 'edit'"
    @submit="onSubmit"
    @cancel="emit('cancel')"
  >
    <p id="plan-form-target-date" class="plan-form__date" aria-live="polite">
      {{ mode === 'edit' ? '计划日期' : recovering ? '原计划日期' : '将保存到' }}
      <time :datetime="targetDate">{{ targetDate }}</time>
    </p>
    <label>
      <span>标题</span>
      <Input
        v-model:value="title"
        name="plan-title"
        :status="error ? 'error' : undefined"
        :aria-invalid="Boolean(error)"
        :aria-describedby="error ? 'plan-form-target-date plan-form-error' : 'plan-form-target-date'"
        type="text"
        placeholder="例如：复习 Python 基础"
        :maxlength="40"
        :disabled="disabled"
        required
        @input="error = ''"
      />
    </label>
    <label>
      <span>时间（可选）</span>
      <input v-model="time" class="form-input" name="plan-time" type="time" :disabled="disabled" />
    </label>
    <p v-if="independent && summary" class="plan-form__date">独立日程已完成 {{ summary }}</p>
  </EditorFormCard>
</template>

<style scoped>
.plan-form__date {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.plan-form__date time {
  color: var(--color-text);
  font-weight: var(--font-weight-medium);
}
</style>
