<script setup lang="ts">
import { Button } from 'ant-design-vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import { computed, ref, watch } from 'vue'
import { useAppStore, useHabitsStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useDailyRecord } from '@/composables/useDailyRecord'
import type { CalendarDayInfo, DateString } from '@/types'
import {
  addMonths,
  formatDisplayDate,
  formatWeekday,
  getMonthDays,
  getWeekday,
  parseDateString,
  todayString,
  toDateString,
} from '@/utils/date'
import { getDailyCategoryCompletion, getDailyCompletion } from '@/utils/stats'
import MonthCalendar from '@/components/history/MonthCalendar.vue'
import DayDetailPanel from '@/components/history/DayDetailPanel.vue'

const WEEKDAY_NAMES = ['日', '一', '二', '三', '四', '五', '六']

const appStore = useAppStore()
const habitsStore = useHabitsStore()
const auth = useAuthStore()
const { getDailyRecord } = useDailyRecord()

/** 月历显示游标（仅控制"看哪个月"，选中日期始终是 appStore.currentDate） */
const cursor = ref(toDateString(parseDateString(appStore.currentDate)))

const monthLoadError = computed(() => habitsStore.getLoadError(cursor.value))
watch([cursor, () => auth.accessToken], ([date]) => { void habitsStore.loadMonth(date) }, { immediate: true })

const cursorYear = computed(() => parseDateString(cursor.value).getFullYear())
const cursorMonthIndex = computed(() => parseDateString(cursor.value).getMonth())
const monthDates = computed(() => getMonthDays(cursorYear.value, cursorMonthIndex.value))

const monthTitle = computed(
  () => `${cursorYear.value} 年 ${cursorMonthIndex.value + 1} 月`,
)

const weekdayLabels = computed(() => {
  const start = appStore.weekStartsOn
  return [...WEEKDAY_NAMES.slice(start), ...WEEKDAY_NAMES.slice(0, start)]
})

const leadingBlanks = computed(() => {
  const firstWeekday = getWeekday(monthDates.value[0])
  return (firstWeekday - appStore.weekStartsOn + 7) % 7
})

const days = computed<CalendarDayInfo[]>(() => {
  const today = todayString()
  return monthDates.value.map((date) => {
    const record = getDailyRecord(date)
    return {
      date,
      dayNumber: parseDateString(date).getDate(),
      rate: getDailyCompletion(record).rate,
      isToday: date === today,
      isSelected: date === appStore.currentDate,
    }
  })
})

/** 当前选中日期的摘要（只读） */
const selectedDate = computed(() => appStore.currentDate)
const selectedDateText = computed(() => formatDisplayDate(selectedDate.value))
const selectedWeekday = computed(() => formatWeekday(selectedDate.value))
const selectedCategories = computed(() =>
  getDailyCategoryCompletion(getDailyRecord(selectedDate.value)),
)

/** 当日详情展开状态与选中日真实数据（随 store 响应式更新） */
const detailOpen = ref(false)
const selectedRecord = computed(() => getDailyRecord(selectedDate.value))

function openDetail(): void {
  detailOpen.value = true
}

function closeDetail(): void {
  detailOpen.value = false
}

/** currentDate 变化时（如顶部日期切换），月历跟随到对应月份 */
watch(
  () => appStore.currentDate,
  (date) => {
    cursor.value = date
  },
)

function goPreviousMonth(): void {
  cursor.value = addMonths(cursor.value, -1)
}

function goNextMonth(): void {
  cursor.value = addMonths(cursor.value, 1)
}

function goToday(): void {
  appStore.goToToday()
  cursor.value = todayString()
}

function onSelectDate(date: DateString): void {
  appStore.setCurrentDate(date)
}
</script>

<template>
  <div class="history">
    <section class="panel">
      <header class="history__calendar-head">
        <div>
          <h3 class="history__month">{{ monthTitle }}</h3>
          <p class="history__hint">点击日期查看当天记录，颜色深浅表示整体完成度。</p>
        </div>
        <div class="history__nav">
          <Button aria-label="上个月" @click="goPreviousMonth">‹</Button>
          <Button @click="goToday">回到今天</Button>
          <Button aria-label="下个月" @click="goNextMonth">›</Button>
        </div>
      </header>
      <div v-if="monthLoadError" class="history__habit-status">
        <span role="alert">{{ monthLoadError }}</span>
        <Button size="small" @click="habitsStore.loadMonth(cursor)">重试</Button>
      </div>
      <p v-else-if="auth.accessToken && !habitsStore.isMonthReady(cursor)" class="history__habit-status" role="status">正在加载习惯打卡…</p>
      <MonthCalendar
        :weekday-labels="weekdayLabels"
        :leading-blanks="leadingBlanks"
        :days="days"
        @select="onSelectDate"
      />
      <footer class="history__legend">
        <span class="legend-item"><i class="legend-swatch legend-swatch--zero" />0%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--low" />1–49%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--mid" />50–99%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--full" />100%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--today" />今天</span>
      </footer>
    </section>

    <section class="panel">
      <header class="history__summary-head">
        <div>
          <h3 class="history__summary-title">{{ selectedDateText }}</h3>
          <p class="history__hint">{{ selectedWeekday }} · 当前选中日期</p>
        </div>
        <Button @click="openDetail">查看当日详情</Button>
      </header>
      <div class="history__summary-grid">
        <div class="summary-item">
          <div class="summary-item__head">
            <span class="summary-item__label">习惯</span>
            <strong class="summary-item__value">
              {{ selectedCategories.habits.done }} / {{ selectedCategories.habits.total }}
            </strong>
          </div>
          <BaseProgress :percent="selectedCategories.habits.rate" label="习惯完成率" size="small" tone="primary" />
        </div>
        <div class="summary-item">
          <div class="summary-item__head">
            <span class="summary-item__label">计划</span>
            <strong class="summary-item__value">
              {{ selectedCategories.plans.done }} / {{ selectedCategories.plans.total }}
            </strong>
          </div>
          <BaseProgress :percent="selectedCategories.plans.rate" label="计划完成率" size="small" tone="info" />
        </div>
        <div class="summary-item">
          <div class="summary-item__head">
            <span class="summary-item__label">任务</span>
            <strong class="summary-item__value">
              {{ selectedCategories.tasks.done }} / {{ selectedCategories.tasks.total }}
            </strong>
          </div>
          <BaseProgress :percent="selectedCategories.tasks.rate" label="任务完成率" size="small" tone="warning" />
        </div>
      </div>
      <p class="history__hint history__hint--foot">
        在「习惯」页面完成打卡后，这里的完成率会立即更新。
      </p>
      <BaseModal v-model:open="detailOpen" :title="`当日详情 · ${selectedDateText}`">
        <DayDetailPanel :record="selectedRecord" />
        <template #footer><Button @click="closeDetail">关闭</Button></template>
      </BaseModal>
    </section>
  </div>
</template>

<style scoped>
.history {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  max-width: 960px;
  margin: 0 auto;
}

.panel {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
}

.history__calendar-head,
.history__summary-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  margin-bottom: var(--space-4);
}

.history__summary-head .ant-btn {
  flex-shrink: 0;
}

.history__month,
.history__summary-title {
  font-size: var(--font-size-lg);
}

.history__hint {
  margin-top: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.history__habit-status {
  margin-bottom: var(--space-3);
  color: var(--color-text-secondary);
}

.history__hint--foot {
  margin-top: var(--space-4);
}

.history__nav {
  display: flex;
  gap: var(--space-2);
  flex-shrink: 0;
}

.history__legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3) var(--space-4);
  margin-top: var(--space-4);
  padding-top: var(--space-3);
  border-top: 1px solid var(--color-line-soft);
  color: var(--color-text-secondary);
  font-size: var(--font-size-xs);
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
}

.legend-swatch {
  display: inline-block;
  width: 12px;
  height: 12px;
  border: 1px solid var(--color-line);
  border-radius: 3px;
}

.legend-swatch--zero {
  background: var(--color-surface-2);
}

.legend-swatch--low {
  background: var(--color-amber-soft);
  border-color: var(--color-amber);
}

.legend-swatch--mid {
  background: var(--color-primary-soft);
  border-color: var(--color-primary);
}

.legend-swatch--full {
  background: var(--color-primary);
  border-color: var(--color-primary);
}

.legend-swatch--today {
  background: var(--color-surface);
  border-color: var(--color-amber);
  border-radius: 50%;
}

.history__summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
}

.summary-item {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-4);
  background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-sm);
}

.summary-item__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-2);
}

.summary-item__label {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.summary-item__value {
  font-size: var(--font-size-lg);
}

@media (max-width: 768px) {
  .history__calendar-head,
  .history__summary-head {
    flex-direction: column;
  }

  .history__nav {
    width: 100%;
  }

  .history__nav .ant-btn {
    flex: 1;
  }

  .history__summary-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
