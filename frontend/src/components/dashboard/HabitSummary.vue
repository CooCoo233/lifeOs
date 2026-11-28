<script setup lang="ts">
import type { DailyHabit, HabitCompletion } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'
import EmptyState from '@/components/common/EmptyState.vue'

defineProps<{
  habits: DailyHabit[]
  isToday: boolean
  completion: HabitCompletion
}>()
</script>

<template>
  <SectionCard :title="isToday ? '今日习惯' : '当日习惯'">
    <template #action>
      <RouterLink class="link" to="/habits">去打卡 →</RouterLink>
    </template>
    <p v-if="completion.rate !== null" class="habit-list__rate">当日习惯完成率 {{ completion.rate }}%</p>
    <EmptyState
      v-if="habits.length === 0"
      :title="isToday ? '今天没有应做的每日习惯' : '当日没有应做的每日习惯'"
      hint="每周目标可到「习惯」页面查看。"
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

.habit-list__rate { margin-bottom: var(--space-2); color: var(--color-text-secondary); font-size: var(--font-size-sm); }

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
