<script setup lang="ts">
import { computed } from 'vue'
import { Progress } from 'ant-design-vue'
const props = withDefaults(defineProps<{
  percent: number
  label: string
  size?: 'default' | 'small'
  tone?: 'primary' | 'info' | 'warning'
  showInfo?: boolean
}>(), { size: 'default', tone: 'primary', showInfo: false })
const percent = computed(() => Math.min(100, Math.max(0, Number.isFinite(props.percent) ? props.percent : 0)))
const colors = { primary: 'var(--color-primary)', info: 'var(--color-blue)', warning: 'var(--color-amber)' }
</script>

<template>
  <div class="base-progress" role="progressbar" :aria-label="label" :aria-valuenow="percent" :aria-valuemin="0" :aria-valuemax="100">
    <Progress :percent="percent" :show-info="showInfo" :stroke-width="size === 'small' ? 6 : 8"
      :stroke-color="colors[tone]" trail-color="var(--color-surface-3)" status="normal" aria-hidden="true" />
  </div>
</template>

<style scoped>
.base-progress {
  width: 100%;
  min-width: 0;
  line-height: 1;
}
</style>
