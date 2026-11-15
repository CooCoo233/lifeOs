<script setup lang="ts">
import { Input } from 'ant-design-vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import { ref, watch } from 'vue'
import type { PlanInput, PlanItem } from '@/types'

const props = defineProps<{
  mode: 'create' | 'edit'
  plan?: PlanItem | null
  disabled?: boolean
  saveError?: string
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
    :title="mode === 'create' ? '安排一个新计划' : '编辑计划'"
    :submit-text="mode === 'create' ? '保存计划' : '保存修改'"
    :error="error || saveError"
    error-id="plan-form-error"
    :disabled="disabled"
    stacked
    :show-cancel="mode === 'edit'"
    @submit="onSubmit"
    @cancel="emit('cancel')"
  >
    <label>
      <span>标题</span>
      <Input
        v-model:value="title"
        name="plan-title"
        :status="error ? 'error' : undefined"
        :aria-invalid="Boolean(error)"
        :aria-describedby="error ? 'plan-form-error' : undefined"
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
  </EditorFormCard>
</template>
