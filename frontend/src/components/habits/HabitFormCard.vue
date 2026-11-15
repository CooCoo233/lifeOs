<script setup lang="ts">
import { Input } from 'ant-design-vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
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
  <EditorFormCard
    class="habit-form"
    :title="mode === 'create' ? '新增习惯' : '编辑习惯'"
    :submit-text="mode === 'create' ? '添加习惯' : '保存修改'"
    :error="error"
    error-id="habit-form-error"
    :disabled="disabled"
    @submit="onSubmit"
    @cancel="emit('cancel')"
  >
    <label>
      <span>名称</span>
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
    <label>
      <span>备注（可选）</span>
      <Input
        v-model:value="note"
        type="text"
        placeholder="补充说明，帮助自己坚持"
        :maxlength="60"
        :disabled="disabled"
      />
    </label>
  </EditorFormCard>
</template>
