<script setup lang="ts">
import SectionCard from '@/components/common/SectionCard.vue'
import type { ProgressResource } from '@/types/historyV14'

defineProps<{ progress: ProgressResource; inline?: boolean; note?: string }>()
</script>

<template>
  <component :is="inline ? 'div' : SectionCard" :title="inline ? undefined : '进度'" class="planning-progress">
    <div class="planning-progress__head">
      <p v-if="progress.completion.total === 0" class="planning-progress__empty">暂无可统计事项</p>
      <template v-else>
        <p class="planning-progress__count" data-testid="progress-count">{{ progress.completion.done }}/{{ progress.completion.total }}</p>
        <p v-if="progress.completion.rate != null" class="planning-progress__rate">{{ progress.completion.rate }}<span>%</span></p>
      </template>
    </div>
    <progress v-if="progress.completion.rate != null" class="planning-progress__bar" :value="progress.completion.rate" max="100" aria-label="完成率" />
    <p v-if="note" class="planning-progress__note">{{ note }}</p>
    <details v-if="progress.contributions.length" class="planning-progress__details">
      <summary>进度明细</summary>
      <ul>
        <li v-for="(item, index) in progress.contributions" :key="index">
          <span class="planning-progress__name">{{ item.name ?? item.id ?? item.kind }}</span>
          <span class="planning-progress__value">{{ item.done ?? '—' }}/{{ item.total ?? '—' }}</span>
        </li>
      </ul>
    </details>
  </component>
</template>

<style scoped>
.planning-progress { display: grid; gap: 12px; color: var(--color-text-secondary); }
.planning-progress__head { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; }
.planning-progress__count { color: var(--color-text); font-size: 28px; font-weight: 650; line-height: 1.1; font-variant-numeric: tabular-nums; }
.planning-progress__rate { color: var(--color-primary-deep); font-size: 40px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.planning-progress__rate span { font-size: 18px; font-weight: 600; }
.planning-progress__empty { padding: 6px 0 2px; }
.planning-progress__bar {
  width: 100%; height: 10px; appearance: none; border: 0; border-radius: var(--radius-pill);
  background: var(--color-surface-3); overflow: hidden;
}
.planning-progress__bar::-webkit-progress-bar { background: var(--color-surface-3); border-radius: var(--radius-pill); }
.planning-progress__bar::-webkit-progress-value {
  background: linear-gradient(90deg, var(--color-primary), color-mix(in srgb, var(--color-primary) 62%, var(--color-amber)));
  border-radius: var(--radius-pill);
}
.planning-progress__bar::-moz-progress-bar {
  background: linear-gradient(90deg, var(--color-primary), color-mix(in srgb, var(--color-primary) 62%, var(--color-amber)));
  border-radius: var(--radius-pill);
}
.planning-progress__note { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.planning-progress__details summary { cursor: pointer; color: var(--color-primary-deep); font-size: var(--font-size-sm); font-weight: 600; }
.planning-progress__details ul { display: grid; gap: 6px; margin: 10px 0 0; padding: 0; list-style: none; }
.planning-progress__details li {
  display: flex; justify-content: space-between; gap: 16px; padding: 8px 12px;
  background: var(--color-surface-2); border: 1px solid var(--color-line-soft); border-radius: 16px;
  font-size: var(--font-size-sm); overflow-wrap: anywhere;
}
.planning-progress__value { flex: none; color: var(--color-primary-deep); font-weight: 650; font-variant-numeric: tabular-nums; }
</style>
