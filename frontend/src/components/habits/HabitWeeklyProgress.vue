<script setup lang="ts">
import type { HabitWeekSegment } from '@/types'
import { formatWeekday } from '@/utils/date'
import EmptyState from '@/components/common/EmptyState.vue'

defineProps<{ segments: HabitWeekSegment[] }>()
</script>

<template>
  <EmptyState v-if="!segments.length" title="该周没有每周目标" hint="按天打卡的习惯在上面慢慢积累就好。" />
  <div v-else class="weekly-targets">
    <p>周一至周日，按不同日期计数，不计入每日完成率。</p>
    <article v-for="segment in segments" :key="`${segment.habit_id}:${segment.start_date}`">
      <h4>{{ segment.rule.name }} · 每周 {{ segment.target }} 次</h4>
      <p>{{ segment.start_date }} 至 {{ segment.end_date }}</p>
      <p v-if="segment.partial">部分周期{{ segment.rule_changed ? ' · 周内规则变更' : '' }}，目标不折算</p>
      <p>进度：{{ segment.done }} / {{ segment.target }} · 还需 {{ segment.target - segment.done }} 次</p>
      <span class="weekly-targets__track" aria-hidden="true">
        <span class="weekly-targets__fill" :style="{ width: `${Math.min(100, segment.target ? segment.done / segment.target * 100 : 0)}%` }" />
      </span>
      <p>完成日期：{{ segment.completed_dates.map(formatWeekday).join('、') || '暂无' }}</p>
    </article>
  </div>
</template>

<style scoped>
.weekly-targets { display: grid; gap: var(--space-2); overflow-wrap: anywhere; }
article { display: grid; gap: 2px; padding: 12px 14px; background: var(--color-surface-2); border: 1px solid var(--color-line-soft); border-radius: 16px; }
.weekly-targets__track { display: block; height: 7px; margin-top: 6px; border-radius: var(--radius-pill); background: var(--color-surface-3); overflow: hidden; }
.weekly-targets__fill { display: block; height: 100%; border-radius: var(--radius-pill); background: var(--color-primary); transition: width var(--motion-standard) var(--motion-ease); }
h4 { font-size: 14.5px; margin-bottom: 2px; }
p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
</style>
