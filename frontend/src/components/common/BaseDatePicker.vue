<script setup lang="ts">
import { computed, h, useId } from 'vue'
import type { Dayjs } from 'dayjs'
import zhCN from 'ant-design-vue/es/date-picker/locale/zh_CN'
import 'dayjs/locale/zh-cn'
import { businessDate, isValidDateString } from '@/utils/date'
import { BusinessDatePicker, calendarValue } from '@/utils/businessDatePicker'

const props = defineProps<{
  id?: string
  label: string
  hideLabel?: boolean
  min?: string
  max?: string
  required?: boolean
  disabled?: boolean
  readOnly?: boolean
  invalid?: boolean
  describedBy?: string
  popupClass?: string
  placeholder?: string
  todayLabel?: string
}>()
const emit = defineEmits<{ 'input-validity': [invalid: boolean] }>()
const model = defineModel<string>({ required: true })
const open = defineModel<boolean>('open', { default: false })
const autoId = useId()
const inputId = computed(() => props.id ?? autoId)
// null explicitly clears the controlled picker, while undefined relinquishes control.
const value = computed(() => (model.value ? calendarValue(model.value) : null) as Dayjs | undefined)
const locale = {
  ...zhCN,
  lang: { ...zhCN.lang, monthFormat: 'M', shortMonths: Array.from({ length: 12 }, (_, index) => String(index + 1)) },
}

function outOfRange(date: string) {
  return Boolean((props.min && date < props.min) || (props.max && date > props.max))
}

function update(date: unknown) {
  if (!date && !props.required) {
    model.value = ''
    emit('input-validity', false)
  }
  if (typeof date === 'string' && isValidDateString(date) && !outOfRange(date)) {
    model.value = date
    emit('input-validity', false)
  }
}

function onInput(event: Event) {
  if (!(event.target instanceof HTMLInputElement) || props.readOnly) return
  const input = event.target.value
  const invalid = input ? !isValidDateString(input) || outOfRange(input) : Boolean(props.required)
  if (invalid || input === model.value) emit('input-validity', invalid)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter') {
    event.preventDefault()
    if (open.value && !props.readOnly && event.target instanceof HTMLInputElement) {
      const input = event.target.value
      if ((!input && !props.required) || (isValidDateString(input) && !outOfRange(input))) {
        event.stopPropagation()
        update(input)
        open.value = false
      }
    }
  } else if (event.key === 'Escape' && open.value) {
    event.stopPropagation()
    open.value = false
  } else if (event.key === 'Delete' && props.readOnly && !props.required) {
    event.preventDefault()
    event.stopPropagation()
    model.value = ''
    open.value = false
  }
}

function renderInput(attributes: Record<string, unknown>) {
  return h('input', {
    ...attributes,
    ...(props.todayLabel && !open.value && model.value === businessDate() && { value: props.todayLabel }),
    'aria-required': props.required || undefined,
    'aria-invalid': props.invalid || undefined,
    'aria-describedby': props.describedBy,
    'aria-keyshortcuts': props.readOnly && !props.required ? 'Delete' : undefined,
  })
}
</script>

<template>
  <span class="base-date-picker" :class="{ 'base-date-picker--labelled': !hideLabel }"
    @keydown.capture="onKeydown" @input.capture="onInput">
    <label :for="inputId" :class="hideLabel ? 'form-control-label' : 'base-date-picker__label'">{{ label }}</label>
    <BusinessDatePicker :id="inputId" v-model:open="open" :value="value" :input-read-only="readOnly" :placeholder="placeholder"
      :popup-class-name="['lifeos-date-popup', popupClass].filter(Boolean).join(' ')" :locale="locale"
      :allow-clear="!required" :show-today="false" :disabled="disabled"
      :disabled-date="(date: Dayjs) => outOfRange(date.format('YYYY-MM-DD'))" :input-render="renderInput"
      format="YYYY-MM-DD" :status="invalid ? 'error' : undefined"
      @click="open = true" @change="(_value, date) => update(date)" @select="emit('input-validity', false)">
      <template #suffixIcon><span class="base-date-picker__arrow" aria-hidden="true">⌄</span></template>
    </BusinessDatePicker>
  </span>
</template>

<style scoped>
.base-date-picker { display: block; position: relative; min-width: 0; max-width: 100%; }
.base-date-picker--labelled { display: grid; align-content: start; gap: var(--space-1); }
.base-date-picker__label { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.base-date-picker :deep(.ant-picker) { width: 100%; height: var(--date-field-height, var(--control-height)); border-radius: var(--radius-md); }
.base-date-picker :deep(input[readonly]), .base-date-picker :deep(.ant-picker-suffix) { cursor: pointer; }
.base-date-picker__arrow { color: var(--color-text-secondary); }
.base-date-picker:focus-within :deep(.ant-picker-clear) { opacity: 1; }
@media (hover: none) {
  .base-date-picker :deep(.ant-picker-clear) { opacity: 1; }
}
</style>
