<script setup lang="ts" generic="T extends string">
import { computed, useId, watchPostEffect } from 'vue'
import { Select } from 'ant-design-vue'

type Option = { value: string; label: string; disabled?: boolean }
const props = defineProps<{
  id?: string
  label: string
  showLabel?: boolean
  options: readonly Option[]
  disabled?: boolean
  placeholder?: string
  name?: string
  required?: boolean
  invalid?: boolean
  describedBy?: string
}>()
const model = defineModel<T>({ required: true })
const open = defineModel<boolean>('open', { default: false })
const labelId = useId()
const autoId = useId()
const inputId = computed(() => props.id ?? autoId)

watchPostEffect(() => {
  const { required, invalid, describedBy } = props
  if (required === undefined && invalid === undefined && !describedBy) return
  // Ant places attributes passed to Select on its wrapper. Keep field errors on the focusable combobox.
  const input = document.getElementById(inputId.value)
  if (!input) return
  if (required) input.setAttribute('aria-required', 'true')
  else input.removeAttribute('aria-required')
  if (invalid) input.setAttribute('aria-invalid', 'true')
  else input.removeAttribute('aria-invalid')
  if (describedBy) input.setAttribute('aria-describedby', describedBy)
  else input.removeAttribute('aria-describedby')
})

function choose(value: unknown) {
  if (typeof value === 'string' && props.options.some(option => option.value === value && !option.disabled)) {
    model.value = value as T
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter') {
    event.preventDefault()
  } else if (event.key === 'Escape' && open.value) {
    event.stopPropagation()
    open.value = false
  }
}
</script>

<template>
  <span class="base-select" :class="{ 'base-select--labelled': showLabel }" @keydown.capture="onKeydown">
    <label :id="labelId" :for="inputId" :class="showLabel ? 'base-select__label' : 'form-control-label'">{{ label }}</label>
    <input v-if="name" type="hidden" :name="name" :value="model" :disabled="disabled" />
    <Select :id="inputId" class="base-select__control" popup-class-name="lifeos-select-popup" :value="model" :open="open"
      :options="[...options]" :disabled="disabled" :placeholder="placeholder" :virtual="false"
      :aria-labelledby="labelId"
      :status="invalid ? 'error' : undefined" @dropdown-visible-change="open = $event" @update:value="choose">
      <template #option="option"><slot name="option" v-bind="option">{{ option.label }}</slot></template>
    </Select>
  </span>
</template>

<style scoped>
.base-select { display: block; position: relative; min-width: 0; max-width: 100%; }
.base-select--labelled { display: grid; align-content: start; gap: var(--space-1); }
.base-select__label { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.base-select__control { display: block; width: 100%; min-width: 0; }
.base-select :deep(.ant-select-selector) { border-radius: var(--radius-md); }
</style>
