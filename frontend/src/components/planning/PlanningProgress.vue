<script setup lang="ts">
import SectionCard from '@/components/common/SectionCard.vue'
import type { ProgressResource } from '@/types/historyV14'

defineProps<{ progress: ProgressResource; inline?: boolean }>()
</script>

<template>
  <component :is="inline ? 'div' : SectionCard" :title="inline ? undefined : '进度'" class="planning-progress">
    <p v-if="progress.completion.total === 0">暂无可统计事项</p>
    <p v-else data-testid="progress-count">{{ progress.completion.done }}/{{ progress.completion.total }}</p>
    <progress v-if="progress.completion.rate != null" :value="progress.completion.rate" max="100" aria-label="完成率" />
    <details v-if="progress.contributions.length">
      <summary>进度明细</summary>
      <ul>
        <li v-for="(item, index) in progress.contributions" :key="index">
          {{ item.name ?? item.id ?? item.kind }} · {{ item.done ?? '—' }}/{{ item.total ?? '—' }}
        </li>
      </ul>
    </details>
  </component>
</template>

<style scoped>
.planning-progress { display: grid; gap: 9px; color: var(--color-text-secondary); }
progress { width: 100%; height: 9px; accent-color: var(--color-success); }
summary { cursor: pointer; color: var(--color-primary-deep); }
</style>
