<script setup lang="ts">
import type { PlanItem } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'

defineProps<{
  plans: PlanItem[]
}>()
</script>

<template>
  <SectionCard title="今日计划">
    <ol class="plan-list">
      <li v-for="plan in plans" :key="plan.id" class="plan-list__item">
        <time class="plan-list__time">{{ plan.time }}</time>
        <span class="plan-list__title" :class="{ 'plan-list__title--done': plan.done }">
          {{ plan.title }}
        </span>
        <span v-if="plan.done" class="tag green">已完成</span>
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
  width: 48px;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.plan-list__title {
  flex: 1;
}

.plan-list__title--done {
  color: var(--color-text-muted);
  text-decoration: line-through;
}

.tag {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  padding: 3px 8px;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-pill);
  color: var(--color-text-secondary);
  background: var(--color-surface-2);
  font-size: var(--font-size-xs);
  white-space: nowrap;
}

.tag.green {
  color: var(--color-primary);
  border-color: var(--color-primary-deep);
  background: var(--color-primary-soft);
}
</style>