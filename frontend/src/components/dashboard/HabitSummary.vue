<script setup lang="ts">
import type { DailyHabit, HabitCompletion } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import HabitIconTile from '@/components/common/HabitIconTile.vue'
import { itemSettings, settingsVersion } from '@/stores/itemSettings'

function iconOf(id: string) { void settingsVersion.value; return itemSettings('habit', id).icon }
defineProps<{
  habits: DailyHabit[]
  isToday: boolean
  completion: HabitCompletion
}>()
</script>

<template>
  <SectionCard :title="isToday ? '今天的习惯' : '当天的习惯'">
    <template #action>
      <span class="habit-list__count">{{ completion.done }} / {{ completion.total }} 项已完成</span>
    </template>
    <p v-if="completion.rate !== null" class="habit-list__rate">当日习惯完成率 {{ completion.rate }}%</p>
    <EmptyState
      v-if="habits.length === 0"
      :title="isToday ? '今天没有应做的每日习惯' : '当日没有应做的每日习惯'"
      hint="每周目标可到「习惯」页面查看。"
    />
    <ul v-else class="habit-list lifeos-scroll">
      <li v-for="habit in habits" :key="habit.id" class="habit-row"
        :data-search-target="`habits:${habit.id}`" :class="{ 'habit-row--done': habit.completed }">
        <HabitIconTile :icon="iconOf(habit.id)" :size="40" />
        <span class="habit-row__body">
          <span class="habit-row__name-line">
            <strong class="habit-row__name">{{ habit.name }}</strong>
            <span class="habit-row__streak">连续 {{ habit.streak }} 天</span>
          </span>
          <small class="habit-row__note">{{ habit.note || '每日习惯' }}</small>
        </span>
        <span class="habit-row__tag" :class="{ 'habit-row__tag--done': habit.completed }">{{ habit.completed ? '已打卡' : '待打卡' }}</span>
        <RouterLink class="habit-row__check" :class="{ 'habit-row__check--done': habit.completed }"
          :to="{ path: '/habits', query: { focus: habit.id } }" :aria-label="`去习惯页打卡 ${habit.name}`">✓</RouterLink>
      </li>
    </ul>
    <RouterLink class="habit-list__more" to="/habits">查看全部习惯 →</RouterLink>
  </SectionCard>
</template>

<style scoped>
.habit-list__count {
  padding: 3px 10px; border-radius: var(--radius-pill);
  background: var(--color-surface-3); color: var(--color-text-secondary); font-size: var(--font-size-xs);
}
.habit-list__rate { margin-bottom: 10px; color: var(--color-text-secondary); font-size: 13px; }
.habit-list {
  display: grid; gap: 8px; align-content: start;
  flex: 1 1 auto; min-height: 0; max-height: 100%;
  overflow-y: auto; overscroll-behavior: contain;
  padding: 2px 6px 2px 2px; margin: 0; list-style: none;
}
.habit-row {
  display: flex; align-items: center; gap: 12px;
  padding: 10px 12px; border: 1px solid var(--color-line-soft);
  border-radius: 14px; background: var(--color-surface);
}
.habit-row:hover { border-color: var(--color-primary-border); }
.habit-row--done { background: var(--color-completed-surface); }
.habit-row__tile {
  display: grid; place-items: center; flex: 0 0 40px; width: 40px; height: 40px;
  border-radius: 12px; background: var(--color-primary-soft); color: var(--color-primary-deep);
  font-size: 16px; font-weight: 700;
}
.habit-row__body { display: grid; gap: 1px; flex: 1; min-width: 0; }
.habit-row__name { font-size: 14.5px; overflow-wrap: anywhere; }
.habit-row--done .habit-row__name { color: var(--color-text-secondary); }
.habit-row__note { color: var(--color-text-secondary); font-size: 12.5px; overflow-wrap: anywhere; }
.habit-row__tag {
  flex-shrink: 0; padding: 3px 9px; border-radius: var(--radius-pill);
  background: var(--color-amber-soft); color: var(--color-amber-deep); font-size: var(--font-size-xs);
}
.habit-row__tag--done { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.habit-row__check {
  display: grid; place-items: center; flex: 0 0 36px; width: 36px; height: 36px;
  border-radius: 50%; border: 1.5px solid var(--color-line-strong);
  color: var(--color-text-muted); background: var(--color-surface); font-weight: 700;
}
.habit-row__check:hover { border-color: var(--color-primary); color: var(--color-primary-deep); }
.habit-row__check--done { border-color: var(--color-success); background: var(--color-success); color: var(--color-on-primary); }
.habit-list__more { display: inline-block; margin-top: 10px; color: var(--color-primary-deep); font-size: 13.5px; font-weight: 600; }
.habit-list__more:hover { text-decoration: underline; }
@media (max-width: 860px) { .habit-list { max-height: 420px; } }

.habit-row { display: grid; grid-template-columns: 40px minmax(0, 1fr) auto auto; }
.habit-row__body { min-width: 0; }
.habit-row__name-line { display: flex; align-items: center; gap: 8px; min-width: 0; line-height: 22px; min-height: 22px; }
.habit-row__name {
  flex: 0 1 auto; min-width: 0; max-width: min(62%, 15em);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 22px;
}
.habit-row__streak {
  flex: 0 0 auto; line-height: 22px; font-size: 12px; font-weight: 600;
  padding: 0 9px; border-radius: var(--radius-pill);
  background: var(--color-amber-soft); color: var(--color-amber-deep);
}
.habit-row__note { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 18px; }
</style>
