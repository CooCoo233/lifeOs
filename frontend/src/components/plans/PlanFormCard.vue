<script setup lang="ts">
import { Button, Input } from 'ant-design-vue'
import { ref, watch } from 'vue'
import type { PlanInput, PlanItem } from '@/types'

const props = defineProps<{
  mode: 'create' | 'edit'
  plan?: PlanItem | null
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
  <form class="plan-form" @submit.prevent="onSubmit">
    <h3 class="plan-form__title">{{ mode === 'create' ? '新增计划' : '编辑计划' }}</h3>
    <div class="plan-form__fields">
      <label class="plan-form__field">
        <span class="plan-form__label">标题 <em aria-hidden="true">*</em></span>
        <Input
          v-model:value="title"
          :status="error ? 'error' : undefined"
          :aria-invalid="Boolean(error)"
          :aria-describedby="error ? 'plan-form-error' : undefined"
          type="text"
          placeholder="例如：复习 Python 基础"
          :maxlength="40"
          required
          @input="error = ''"
        />
      </label>
      <label class="plan-form__field">
        <span class="plan-form__label">时间（可选）</span>
        <input v-model="time" class="form-input" type="time" />
      </label>
    </div>
    <p v-if="error" id="plan-form-error" class="plan-form__error" role="alert">{{ error }}</p>
    <div class="plan-form__actions">
      <Button type="primary" html-type="submit">
        {{ mode === 'create' ? '添加计划' : '保存修改' }}
      </Button>
      <Button html-type="button" @click="emit('cancel')">取消</Button>
    </div>
  </form>
</template>

<style scoped>
.plan-form {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
}

.plan-form__title {
  margin-bottom: var(--space-4);
  font-size: var(--font-size-lg);
}

.plan-form__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.plan-form__field {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.plan-form__label {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.plan-form__label em {
  color: var(--color-danger);
  font-style: normal;
}

.plan-form__error {
  margin-top: var(--space-2);
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

.plan-form__actions {
  display: flex;
  gap: var(--space-2);
  margin-top: var(--space-4);
}

@media (max-width: 640px) {
  .plan-form__fields {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>