<script setup lang="ts">
import type { DailyHabit } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'
import EmptyState from '@/components/common/EmptyState.vue'

defineProps<{
  habits: DailyHabit[]
}>()
</script>

<template>
  <SectionCard title="今日习惯">
    <template #action>
      <RouterLink class="link" to="/habits">去打卡 →</RouterLink>
    </template>
    <EmptyState
      v-if="habits.length === 0"
      title="今天还没有习惯"
      hint="去「习惯」页面添加第一个习惯"
    />
    <ul v-else class="habit-list">
      <li v-for="habit in habits" :key="habit.id" class="habit-list__item">
        <span class="habit-list__name">
          <span class="habit-list__status" :class="{ 'habit-list__status--done': habit.completed }">
            {{ habit.completed ? '✓' : '○' }}
          </span>
          <span :class="{ 'habit-list__label--done': habit.completed }">{{ habit.name }}</span>
        </span>
        <span class="habit-list__streak">连续 {{ habit.streak }} 天</span>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.link {
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
}

.link:hover {
  text-decoration: underline;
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
  gap: var(--space-3);
}

.habit-list__name {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.habit-list__status {
  color: var(--color-text-muted);
}

.habit-list__status--done {
  color: var(--color-primary);
  font-weight: 700;
}

.habit-list__label--done {
  color: var(--color-text-muted);
  text-decoration: line-through;
}

.habit-list__streak {
  flex-shrink: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}
</style>