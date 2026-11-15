<script setup lang="ts">
import BaseProgress from '@/components/common/BaseProgress.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { computed } from 'vue'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useDailyRecord } from '@/composables/useDailyRecord'
import type { DailyRecord } from '@/types'
import { getDailyCategoryCompletion, getDailyCompletion } from '@/utils/stats'
import { formatWeekday } from '@/utils/date'
import WelcomeBanner from '@/components/dashboard/WelcomeBanner.vue'
import HabitSummary from '@/components/dashboard/HabitSummary.vue'
import PlanSummary from '@/components/dashboard/PlanSummary.vue'
import TaskSummary from '@/components/dashboard/TaskSummary.vue'
import DailyBriefCard from '@/components/dashboard/DailyBriefCard.vue'

const appStore = useAppStore()
const auth = useAuthStore()
const { getDailyRecord, getLoadState, loadRecord } = useDailyRecord()
const loadState = computed(() => getLoadState(appStore.currentDate))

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
        :user-name="auth.nickname || appStore.displayName"
        :date="appStore.currentDate"
        :weekday="weekday"
      />
      <section v-if="loadState.ready" class="overall">
        <p class="overall__label">今日整体完成率</p>
        <div class="overall__row">
          <strong class="overall__value">{{ overall.rate }}%</strong>
          <div class="overall__detail">
            <BaseProgress :percent="overall.rate" label="今日整体完成率" />
            <p class="overall__sub">{{ overall.done }} / {{ overall.total }} 项已完成</p>
          </div>
        </div>
        <ul class="overall__cats">
          <li><span class="dot dot--green" />习惯 {{ categories.habits.done }}/{{ categories.habits.total }}</li>
          <li><span class="dot dot--blue" />计划 {{ categories.plans.done }}/{{ categories.plans.total }}</li>
          <li><span class="dot dot--amber" />任务 {{ categories.tasks.done }}/{{ categories.tasks.total }}</li>
        </ul>
      </section>
      <DataLoadNotice v-else :error="loadState.error" loading-text="正在加载当日记录…" @retry="loadRecord(appStore.currentDate)" />
    </div>

    <div class="dashboard__grid">
      <template v-if="loadState.ready">
        <HabitSummary :habits="dailyRecord.habits" />
        <PlanSummary :plans="dailyRecord.plans" />
        <TaskSummary :tasks="dailyRecord.tasks" />
      </template>
      <DailyBriefCard class="dashboard__brief" />
    </div>
  </div>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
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

.dashboard__brief {
  grid-column: -2 / -1;
  align-self: start;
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
