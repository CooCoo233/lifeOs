<script setup lang="ts">
import { computed } from 'vue'
import { Tag } from 'ant-design-vue'
type Tone = 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'priority-high' | 'priority-medium' | 'priority-low' | 'todo' | 'doing' | 'done' | 'overdue'
const props = withDefaults(defineProps<{ tone?: Tone }>(), { tone: 'neutral' })
const tones: Record<Tone, string> = {
  success: 'success', warning: 'warning', danger: 'danger', info: 'info', neutral: 'neutral',
  'priority-high': 'danger', 'priority-medium': 'warning', 'priority-low': 'neutral',
  todo: 'neutral', doing: 'info', done: 'success', overdue: 'danger',
}
const palette = computed(() => {
  const colors: Record<string, [string, string]> = {
    success: ['--color-primary', '--color-primary-soft'], warning: ['--color-amber', '--color-amber-soft'],
    danger: ['--color-danger', '--color-danger-soft'], info: ['--color-blue', '--color-blue-soft'],
    neutral: ['--color-text-secondary', '--color-surface-3'],
  }
  const [text, background] = colors[tones[props.tone]]
  return { color: `var(${text})`, background: `var(${background})` }
})
</script>

<template><Tag class="base-badge" :bordered="false" :style="palette"><slot /></Tag></template>

<style scoped>
.base-badge {
  flex-shrink: 0;
  margin-inline-end: 0;
  padding: 1px var(--space-2);
  border-radius: var(--radius-pill);
  font-size: var(--font-size-xs);
  line-height: var(--line-height-base);
  white-space: nowrap;
}
</style>
