<script setup lang="ts">
import { computed } from 'vue'
import type { Habit } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'

const props = defineProps<{
  habits: Habit[]
}>()

const progress = computed(() => {
  if (props.habits.length === 0) return 0
  const done = props.habits.filter((habit) => habit.completed).length
  return Math.round((done / props.habits.length) * 100)
})
</script>

<template>
  <SectionCard title="今日习惯">
    <template #action>
      <span class="tag green">完成度 {{ progress }}%</span>
    </template>
    <div class="progress" role="progressbar" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
      <i :style="{ width: `${progress}%` }" />
    </div>
    <ul class="habit-list">
      <li v-for="habit in habits" :key="habit.id" class="habit-list__item">
        <span class="habit-list__name">
          <span class="habit-list__status" :class="{ 'habit-list__status--done': habit.completed }">
            {{ habit.completed ? '✓' : '○' }}
          </span>
          {{ habit.name }}
        </span>
        <span class="habit-list__streak">连续 {{ habit.streak }} 天</span>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.progress {
  height: 6px;
  overflow: hidden;
  margin-bottom: var(--space-4);
  background: var(--color-surface-3);
  border-radius: var(--radius-pill);
}

.progress > i {
  display: block;
  height: 100%;
  background: var(--color-primary);
  border-radius: inherit;
  transition: width 0.22s ease;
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

.habit-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: 0;
  margin: 0;
  list-style: none;
}

.habit-list__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.habit-list__name {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.habit-list__status {
  color: var(--color-text-muted);
}

.habit-list__status--done {
  color: var(--color-success);
}

.habit-list__streak {
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}
</style>