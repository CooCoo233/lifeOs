<script setup lang="ts">
import type { PlanItem } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'
import EmptyState from '@/components/common/EmptyState.vue'

defineProps<{
  plans: PlanItem[]
  isToday: boolean
}>()
</script>

<template>
  <SectionCard :title="isToday ? '接下来计划' : '当日计划'">
    <EmptyState
      v-if="plans.length === 0"
      :title="isToday ? '今天还没有计划' : '当日没有计划'"
      :hint="isToday ? '安排几件重要的事，给今天一个清晰的节奏' : undefined"
    />
    <ol v-else class="plan-list lifeos-scroll">
      <li v-for="plan in plans" :key="plan.id" class="plan-list__item">
        <time class="plan-list__time">{{ plan.time || '--:--' }}</time>
        <span class="plan-list__title" :class="{ 'plan-list__title--done': plan.done }">
          {{ plan.title }}
        </span>
        <span v-if="plan.done" class="plan-list__done">✓ 已完成</span>
      </li>
    </ol>
  </SectionCard>
</template>

<style scoped>
.plan-list { display: grid; gap: 4px; padding: 0; margin: 0; list-style: none; max-height: 300px; overflow-y: auto; }
.plan-list__item { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border-radius: 12px; }
.plan-list__item:hover { background: var(--color-surface-2); }
.plan-list__time {
  flex: 0 0 46px; color: var(--color-primary-deep);
  font-size: 13.5px; font-weight: 600; font-variant-numeric: tabular-nums;
}
.plan-list__title { flex: 1; min-width: 0; font-size: 14.5px; overflow-wrap: anywhere; }
.plan-list__title--done { color: var(--color-text-muted); text-decoration: line-through; }
.plan-list__done {
  flex-shrink: 0; padding: 3px 9px; border-radius: var(--radius-pill);
  background: var(--color-primary-soft); color: var(--color-primary-deep); font-size: var(--font-size-xs);
}
</style>
