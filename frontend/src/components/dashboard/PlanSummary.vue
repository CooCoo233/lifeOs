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
  <SectionCard :title="isToday ? '今日计划' : '当日计划'">
    <EmptyState
      v-if="plans.length === 0"
      :title="isToday ? '今天还没有计划' : '当日没有计划'"
      :hint="isToday ? '安排几件重要的事，给今天一个清晰的节奏' : undefined"
    />
    <ol v-else class="plan-list">
      <li v-for="plan in plans" :key="plan.id" class="plan-list__item">
        <time v-if="plan.time" class="plan-list__time">{{ plan.time }}</time>
        <span class="plan-list__title" :class="{ 'plan-list__title--done': plan.done }">
          {{ plan.title }}
        </span>
        <span v-if="plan.done" class="plan-list__done">✓ 已完成</span>
      </li>
    </ol>
  </SectionCard>
</template>

<style scoped>
.plan-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: 0;
  margin: 0;
  list-style: none;
}

.plan-list__item {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.plan-list__time {
  flex-shrink: 0;
  width: 44px;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.plan-list__title {
  flex: 1;
  min-width: 0;
}

.plan-list__title--done {
  color: var(--color-text-muted);
  text-decoration: line-through;
}

.plan-list__done {
  flex-shrink: 0;
  color: var(--color-primary);
  font-size: var(--font-size-xs);
}
</style>
