<script setup lang="ts">
import { Input } from 'ant-design-vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import { computed, ref, watch } from 'vue'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import type { HabitDefinition, HabitFrequency, HabitRule, HabitRuleInput, HabitStatus } from '@/types'
import { addDays, isValidDateString, businessDate } from '@/utils/date'

const props = defineProps<{
  mode: 'create' | 'edit'
  habit?: HabitDefinition | null
  scheduled?: HabitRule
  disabled?: boolean
  recovering?: boolean
  embedded?: boolean
}>()

const emit = defineEmits<{
  submit: [input: HabitRuleInput]
  cancel: []
}>()

const name = ref('')
const note = ref('')
const feedback = useFormFieldFeedback<'name' | 'target' | 'effective'>()
const { id, errors } = feedback
const error = computed(() => Object.values(errors.value).join(' '))
const errorId = id('name') + '-error'
const frequency = ref<HabitFrequency>('daily')
const target = ref(3)
const status = ref<HabitStatus>('active')
const effective = ref('')
const tomorrow = () => addDays(businessDate(), 1)

watch(
  () => [props.mode, props.habit, props.scheduled] as const,
  () => {
    const rule = props.scheduled ?? props.habit?.current_rule ?? props.habit?.scheduled_rule
    name.value = rule?.name ?? ''
    note.value = rule?.note ?? ''
    frequency.value = rule?.frequency_kind ?? 'daily'
    target.value = rule?.weekly_target ?? 3
    status.value = rule?.status ?? 'active'
    effective.value = props.scheduled?.effective_from ?? tomorrow()
    feedback.reset()
  },
  { immediate: true },
)

function onSubmit(): void {
  const trimmed = name.value.trim()
  const invalidTarget = frequency.value === 'weekly' && (!Number.isInteger(target.value) || target.value < 1 || target.value > 7)
  const invalidDate = props.mode === 'edit' && (feedback.isInputInvalid('effective')
    || !isValidDateString(effective.value) || effective.value < tomorrow())
  if (!trimmed || invalidTarget || invalidDate) {
    feedback.show({
      ...(!trimmed && { name: '请输入习惯名称' }),
      ...(invalidTarget && { target: '每周目标需为 1–7 次整数' }),
      ...(invalidDate && { effective: '请选择北京时间次日或更晚的生效日期' }),
    })
    return
  }
  emit('submit', { name: trimmed, note: note.value.trim() || null, status: status.value,
    frequency_kind: frequency.value, weekly_target: frequency.value === 'weekly' ? target.value : null,
    effective_from: props.mode === 'edit' ? effective.value : undefined })
}
</script>

<template>
  <EditorFormCard
    class="habit-form"
    :title="scheduled ? '修改预约规则' : mode === 'edit' ? '编辑习惯' : recovering ? '重新输入原习惯内容' : '新增习惯'"
    :submit-text="mode === 'create' ? '添加习惯' : '保存修改'"
    :error="error"
    :error-id="errorId"
    novalidate
    :disabled="disabled"
    :embedded="embedded"
    @submit="onSubmit"
    @cancel="emit('cancel')"
  >
    <label>
      <span>名称</span>
      <Input
        :id="id('name')"
        :value="name"
        :status="errors.name ? 'error' : undefined"
        :aria-invalid="Boolean(errors.name)"
        :aria-describedby="errors.name ? errorId : undefined"
        type="text"
        placeholder="例如：阅读 30 分钟"
        :maxlength="30"
        :disabled="disabled"
        required
        @update:value="name = $event; $event.trim() && feedback.clear('name')"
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
    <BaseSelect show-label v-model="frequency" label="频率" :disabled="disabled"
        @update:model-value="feedback.clear('target')"
        :options="[{ value: 'daily', label: '每日' }, { value: 'weekly', label: '每周' }]" />
    <label v-if="frequency === 'weekly'">
      <span>每周目标次数</span>
      <input :id="id('target')" v-model.number="target" type="number" min="1" max="7" step="1" required :disabled="disabled"
        :aria-invalid="Boolean(errors.target)" :aria-describedby="errors.target ? errorId : undefined"
        @input="($event.target as HTMLInputElement).validity.valid && feedback.clear('target')" />
    </label>
    <template v-if="mode === 'edit'">
      <BaseSelect show-label v-model="status" label="状态" :disabled="disabled" :options="[
          { value: 'active', label: '启用' }, { value: 'paused', label: '暂停' },
          ...(scheduled?.status === 'archived' ? [{ value: 'archived', label: '已归档' }] : []),
        ]" />
      <BaseDatePicker :id="id('effective')" v-model="effective" label="生效日期（北京时间）" :min="tomorrow()" required
        :disabled="disabled || Boolean(scheduled)" :invalid="Boolean(errors.effective)" :described-by="errors.effective ? errorId : undefined"
        @input-validity="feedback.inputValidity('effective', $event)" />
      <p v-if="effective">本次修改将于 {{ effective }} 生效，之前的习惯记录和历史统计不会改变。</p>
    </template>
  </EditorFormCard>
</template>

<style scoped>
input {
  min-width: 0;
  width: 100%;
  min-height: var(--control-height);
  padding-inline: var(--space-2);
  border: var(--border-width) solid var(--color-line-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  color: inherit;
  font: inherit;
}
input[aria-invalid="true"] { border-color: var(--color-danger); }
</style>
