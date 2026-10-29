<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAppStore } from '@/stores'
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
const { getDailyRecord } = useDailyRecord()

/** 月历显示游标（仅控制"看哪个月"，选中日期始终是 appStore.currentDate） */
const cursor = ref(toDateString(parseDateString(appStore.currentDate)))

const cursorYear = computed(() => parseDateString(cursor.value).getFullYear())
const cursorMonthIndex = computed(() => parseDateString(cursor.value).getMonth())

const monthTitle = computed(
  () => `${cursorYear.value} 年 ${cursorMonthIndex.value + 1} 月`,
)

const weekdayLabels = computed(() => {
  const start = appStore.weekStartsOn
  return [...WEEKDAY_NAMES.slice(start), ...WEEKDAY_NAMES.slice(0, start)]
})

const leadingBlanks = computed(() => {
  const firstWeekday = getWeekday(toDateString(new Date(cursorYear.value, cursorMonthIndex.value, 1)))
  return (firstWeekday - appStore.weekStartsOn + 7) % 7
})

const days = computed<CalendarDayInfo[]>(() => {
  const today = todayString()
  return getMonthDays(cursorYear.value, cursorMonthIndex.value).map((date) => {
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

/** Escape 关闭弹窗 */
watch(detailOpen, (open) => {
  if (!open) return
  const onKeydown = (event: KeyboardEvent): void => {
    if (event.key === 'Escape') {
      closeDetail()
    }
  }
  window.addEventListener('keydown', onKeydown)
  // 弹窗关闭后移除监听
  const stop = watch(detailOpen, (next) => {
    if (!next) {
      window.removeEventListener('keydown', onKeydown)
      stop()
    }
  })
})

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
          <button class="btn" type="button" aria-label="上个月" @click="goPreviousMonth">‹</button>
          <button class="btn" type="button" @click="goToday">回到今天</button>
          <button class="btn" type="button" aria-label="下个月" @click="goNextMonth">›</button>
        </div>
      </header>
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
        <button class="btn" type="button" @click="openDetail">查看当日详情</button>
      </header>
      <div class="history__summary-grid">
        <div class="summary-item">
          <div class="summary-item__head">
            <span class="summary-item__label">习惯</span>
            <strong class="summary-item__value">
              {{ selectedCategories.habits.done }} / {{ selectedCategories.habits.total }}
            </strong>
          </div>
          <div class="progress">
            <i class="progress__bar--green" :style="{ width: `${selectedCategories.habits.rate}%` }" />
          </div>
        </div>
        <div class="summary-item">
          <div class="summary-item__head">
            <span class="summary-item__label">计划</span>
            <strong class="summary-item__value">
              {{ selectedCategories.plans.done }} / {{ selectedCategories.plans.total }}
            </strong>
          </div>
          <div class="progress">
            <i class="progress__bar--blue" :style="{ width: `${selectedCategories.plans.rate}%` }" />
          </div>
        </div>
        <div class="summary-item">
          <div class="summary-item__head">
            <span class="summary-item__label">任务</span>
            <strong class="summary-item__value">
              {{ selectedCategories.tasks.done }} / {{ selectedCategories.tasks.total }}
            </strong>
          </div>
          <div class="progress">
            <i class="progress__bar--amber" :style="{ width: `${selectedCategories.tasks.rate}%` }" />
          </div>
        </div>
      </div>
      <p class="history__hint history__hint--foot">
        在「习惯」页面完成打卡后，这里的完成率会立即更新。
      </p>
      <Teleport to="body">
        <div
          v-if="detailOpen"
          class="modal-overlay"
          role="presentation"
          @click.self="closeDetail"
        >
          <div
            class="modal"
            role="dialog"
            aria-modal="true"
            :aria-label="`当日详情 - ${selectedDateText}`"
          >
            <header class="modal__head">
              <h3 class="modal__title">当日详情 · {{ selectedDateText }}</h3>
              <button class="modal__close" type="button" aria-label="关闭弹窗" @click="closeDetail">✕</button>
            </header>
            <div class="modal__body">
              <DayDetailPanel :record="selectedRecord" />
            </div>
            <footer class="modal__foot">
              <button class="btn" type="button" @click="closeDetail">关闭</button>
            </footer>
          </div>
        </div>
      </Teleport>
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

.history__summary-head .btn {
  flex-shrink: 0;
}

.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  background: rgba(var(--color-overlay-rgb), 0.45);
}

.modal {
  display: flex;
  flex-direction: column;
  width: min(640px, 100%);
  max-height: min(80vh, 720px);
  background: var(--color-surface);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-md);
}

.modal__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-4) var(--space-5);
  border-bottom: 1px solid var(--color-line-soft);
}

.modal__title {
  font-size: var(--font-size-lg);
}

.modal__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  color: var(--color-text-secondary);
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.modal__close:hover {
  color: var(--color-text);
  background: var(--color-surface-2);
}

.modal__body {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-5);
}

.modal__foot {
  display: flex;
  justify-content: flex-end;
  padding: var(--space-4) var(--space-5);
  border-top: 1px solid var(--color-line-soft);
}

@media (max-width: 640px) {
  .modal-overlay {
    align-items: flex-end;
    padding: 0;
  }

  .modal {
    width: 100%;
    max-height: 85vh;
    border-radius: var(--radius-lg) var(--radius-lg) 0 0;
  }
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

.progress {
  height: 6px;
  overflow: hidden;
  background: var(--color-surface-3);
  border-radius: var(--radius-pill);
}

.progress > i {
  display: block;
  height: 100%;
  border-radius: inherit;
  transition: width 0.22s ease;
}

.progress__bar--green {
  background: var(--color-primary);
}

.progress__bar--blue {
  background: var(--color-blue);
}

.progress__bar--amber {
  background: var(--color-amber);
}

@media (max-width: 768px) {
  .history__calendar-head,
  .history__summary-head {
    flex-direction: column;
  }

  .history__nav {
    width: 100%;
  }

  .history__nav .btn {
    flex: 1;
  }

  .history__summary-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>