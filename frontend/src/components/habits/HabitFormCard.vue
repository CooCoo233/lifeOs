<script setup lang="ts">
import { Button, Input } from 'ant-design-vue'
import { ref, watch } from 'vue'
import type { Habit, HabitInput } from '@/types'

const props = defineProps<{
  mode: 'create' | 'edit'
  habit?: Habit | null
  disabled?: boolean
}>()

const emit = defineEmits<{
  submit: [input: HabitInput]
  cancel: []
}>()

const name = ref('')
const note = ref('')
const error = ref('')

watch(
  () => [props.mode, props.habit] as const,
  () => {
    name.value = props.habit?.name ?? ''
    note.value = props.habit?.note ?? ''
    error.value = ''
  },
  { immediate: true },
)

function onSubmit(): void {
  const trimmed = name.value.trim()
  if (!trimmed) {
    error.value = '请输入习惯名称'
    return
  }
  emit('submit', { name: trimmed, note: note.value.trim() || undefined })
}
</script>

<template>
  <form class="habit-form" @submit.prevent="onSubmit">
    <h3 class="habit-form__title">{{ mode === 'create' ? '新增习惯' : '编辑习惯' }}</h3>
    <div class="habit-form__fields">
      <label class="habit-form__field">
        <span class="habit-form__label">名称 <em aria-hidden="true">*</em></span>
        <Input
          v-model:value="name"
          :status="error ? 'error' : undefined"
          :aria-invalid="Boolean(error)"
          :aria-describedby="error ? 'habit-form-error' : undefined"
          type="text"
          placeholder="例如：阅读 30 分钟"
          :maxlength="30"
          :disabled="disabled"
          required
          @input="error = ''"
        />
      </label>
      <label class="habit-form__field">
        <span class="habit-form__label">备注（可选）</span>
        <Input
          v-model:value="note"
          type="text"
          placeholder="补充说明，帮助自己坚持"
          :maxlength="60"
          :disabled="disabled"
        />
      </label>
    </div>
    <p v-if="error" id="habit-form-error" class="habit-form__error" role="alert">{{ error }}</p>
    <div class="habit-form__actions">
      <Button type="primary" html-type="submit" :disabled="disabled">{{ mode === 'create' ? '添加习惯' : '保存修改' }}</Button>
      <Button html-type="button" :disabled="disabled" @click="emit('cancel')">取消</Button>
    </div>
  </form>
</template>

<style scoped>
.habit-form {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
}

.habit-form__title {
  margin-bottom: var(--space-4);
  font-size: var(--font-size-lg);
}

.habit-form__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.habit-form__field {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.habit-form__label {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.habit-form__label em {
  color: var(--color-danger);
  font-style: normal;
}

.habit-form__error {
  margin-top: var(--space-2);
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

.habit-form__actions {
  display: flex;
  gap: var(--space-2);
  margin-top: var(--space-4);
}

@media (max-width: 640px) {
  .habit-form__fields {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
