<script setup lang="ts">
import { computed } from 'vue'
import { useAppStore } from '@/stores'
import { useDailyRecord } from '@/composables/useDailyRecord'
import type { DailyRecord } from '@/types'
import { getDailyCategoryCompletion, getDailyCompletion } from '@/utils/stats'
import { formatWeekday } from '@/utils/date'
import WelcomeBanner from '@/components/dashboard/WelcomeBanner.vue'
import HabitSummary from '@/components/dashboard/HabitSummary.vue'
import PlanSummary from '@/components/dashboard/PlanSummary.vue'
import TaskSummary from '@/components/dashboard/TaskSummary.vue'

const appStore = useAppStore()
const { getDailyRecord } = useDailyRecord()

/** 当前工作日期的聚合数据，后续 API 替换时只需更换各 store 的数据来源 */
const dailyRecord = computed<DailyRecord>(() => getDailyRecord(appStore.currentDate))

const overall = computed(() => getDailyCompletion(dailyRecord.value))
const categories = computed(() => getDailyCategoryCompletion(dailyRecord.value))
const weekday = computed(() => formatWeekday(appStore.currentDate))
</script>

<template>
  <div class="dashboard">
    <div class="dashboard__hero">
      <WelcomeBanner
        :user-name="appStore.displayName"
        :date="appStore.currentDate"
        :weekday="weekday"
      />
      <section class="overall">
        <p class="overall__label">今日整体完成率</p>
        <div class="overall__row">
          <strong class="overall__value">{{ overall.rate }}%</strong>
          <div class="overall__detail">
            <div
              class="progress"
              role="progressbar"
              :aria-valuenow="overall.rate"
              aria-valuemin="0"
              aria-valuemax="100"
            >
              <i :style="{ width: `${overall.rate}%` }" />
            </div>
            <p class="overall__sub">{{ overall.done }} / {{ overall.total }} 项已完成</p>
          </div>
        </div>
        <ul class="overall__cats">
          <li><span class="dot dot--green" />习惯 {{ categories.habits.done }}/{{ categories.habits.total }}</li>
          <li><span class="dot dot--blue" />计划 {{ categories.plans.done }}/{{ categories.plans.total }}</li>
          <li><span class="dot dot--amber" />任务 {{ categories.tasks.done }}/{{ categories.tasks.total }}</li>
        </ul>
      </section>
    </div>

    <div class="dashboard__grid">
      <HabitSummary :habits="dailyRecord.habits" />
      <PlanSummary :plans="dailyRecord.plans" />
      <TaskSummary :tasks="dailyRecord.tasks" />
    </div>
  </div>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  max-width: 1120px;
  margin: 0 auto;
}

.dashboard__hero {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr);
  gap: var(--space-4);
}

.overall {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: var(--space-3);
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
}

.overall__label {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.overall__row {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

.overall__value {
  font-size: 40px;
  line-height: 1;
}

.overall__detail {
  flex: 1;
  min-width: 0;
}

.progress {
  height: 8px;
  overflow: hidden;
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

.overall__sub {
  margin-top: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}

.overall__cats {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3) var(--space-4);
  padding: 0;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  list-style: none;
}

.overall__cats li {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.dot--green {
  background: var(--color-primary);
}

.dot--blue {
  background: var(--color-blue);
}

.dot--amber {
  background: var(--color-amber);
}

.dashboard__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.dashboard__grid > :last-child {
  grid-column: 1 / -1;
}

@media (max-width: 900px) {
  .dashboard__hero {
    grid-template-columns: minmax(0, 1fr);
  }

  .dashboard__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>