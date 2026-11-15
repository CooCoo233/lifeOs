<script setup lang="ts">
import { Button } from 'ant-design-vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { computed, ref, watch } from 'vue'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useHistorySnapshotsStore } from '@/stores/historySnapshots'
import { usePreferencesStore } from '@/stores/preferences'
import { useDailyRecord } from '@/composables/useDailyRecord'
import type { CalendarDayInfo, DateString } from '@/types'
import {
  addMonths,
  formatDisplayDate,
  formatWeekday,
  getMonthDays,
  getMonthWeekLayout,
  parseDateString,
  todayString,
  toDateString,
} from '@/utils/date'
import { getDailyCategoryCompletion, getDailyCompletion } from '@/utils/stats'
import MonthCalendar from '@/components/history/MonthCalendar.vue'
import DayDetailPanel from '@/components/history/DayDetailPanel.vue'

const snapshotTimeFormat = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', dateStyle: 'medium', timeStyle: 'medium',
})
const frozenCategories = [
  ['habits', '习惯'], ['plans', '计划'], ['tasks', '任务'],
] as const

const appStore = useAppStore()
const auth = useAuthStore()
const snapshots = useHistorySnapshotsStore()
const preferences = usePreferencesStore()
void preferences.load()
const { getDailyRecord, getLoadState, loadMonth, loadRecord } = useDailyRecord()

/** 月历显示游标（仅控制"看哪个月"，选中日期始终是 appStore.currentDate） */
const cursor = ref(toDateString(parseDateString(appStore.currentDate)))

const monthState = computed(() => getLoadState(cursor.value))
watch([cursor, () => auth.sessionId], ([date]) => { void loadMonth(date) }, { immediate: true })

const cursorYear = computed(() => parseDateString(cursor.value).getFullYear())
const cursorMonthIndex = computed(() => parseDateString(cursor.value).getMonth())
const monthDates = computed(() => getMonthDays(cursorYear.value, cursorMonthIndex.value))

const monthTitle = computed(
  () => `${cursorYear.value} 年 ${cursorMonthIndex.value + 1} 月`,
)

const weekLayout = computed(() => getMonthWeekLayout(monthDates.value[0], preferences.weekStartsOn))
const preferenceLoadError = computed(() => {
  if (preferences.loadState.kind !== 'error') return undefined
  return preferences.confirmed
    ? '无法读取日历偏好，暂沿用上次确认的设置。'
    : '无法读取日历偏好，暂按周一显示。'
})

const days = computed<CalendarDayInfo[]>(() => {
  const today = todayString()
  return monthDates.value.map((date) => {
    return {
      date,
      dayNumber: parseDateString(date).getDate(),
      rate: monthState.value.ready ? getDailyCompletion(getDailyRecord(date)).rate : null,
      isToday: date === today,
      isSelected: date === appStore.currentDate,
    }
  })
})

/** 当前选中日期的摘要（只读） */
const selectedDate = computed(() => appStore.currentDate)
const selectedState = computed(() => getLoadState(selectedDate.value))
const selectedInVisibleMonth = computed(() => selectedDate.value.slice(0, 7) === cursor.value.slice(0, 7))
const selectedDateText = computed(() => formatDisplayDate(selectedDate.value))
const selectedWeekday = computed(() => formatWeekday(selectedDate.value))
const selectedCategories = computed(() =>
  getDailyCategoryCompletion(getDailyRecord(selectedDate.value)),
)

/** 当日详情展开状态与选中日真实数据（随 store 响应式更新） */
const detailOpen = ref(false)
const detailMode = ref<'current' | 'snapshot'>('current')
const selectedRecord = computed(() => getDailyRecord(selectedDate.value))
const snapshotState = computed(() => snapshots.getState(selectedDate.value))
const selectedSnapshot = computed(() => snapshotState.value?.kind === 'saved' ? snapshotState.value.snapshot : undefined)
const snapshotError = computed(() => {
  const state = snapshotState.value
  return state?.kind === 'error' || state?.kind === 'missing' ? state.error : undefined
})
const snapshotNotice = computed(() => snapshotState.value?.kind === 'saved' ? snapshotState.value.notice : undefined)
const snapshotBusy = computed(() => !snapshotState.value
  || ['loading', 'saving', 'checking'].includes(snapshotState.value.kind))
const snapshotLabel = computed(() => {
  switch (snapshotState.value?.kind) {
    case 'saved': return '查看快照'
    case 'missing': return '保存快照'
    case 'saving': return '正在保存快照'
    case 'checking': return '正在核对快照'
    case 'error': return '重试查询快照'
    default: return '正在查询快照'
  }
})
const detailRecord = computed(() => detailMode.value === 'snapshot'
  ? selectedSnapshot.value?.record
  : selectedState.value.ready ? selectedRecord.value : undefined,
)
const detailTitle = computed(() =>
  `${detailMode.value === 'snapshot' ? '历史快照' : '当日详情'} · ${selectedDateText.value}`,
)

function openDetail(mode: 'current' | 'snapshot'): void {
  if (mode === 'current') void snapshots.loadSnapshot(selectedDate.value, true)
  detailMode.value = mode
  detailOpen.value = true
}

function handleSnapshot(): void {
  if (selectedSnapshot.value) openDetail('snapshot')
  else if (snapshotState.value?.kind === 'error') void snapshots.loadSnapshot(selectedDate.value, true)
  else if (selectedState.value.ready) void snapshots.saveSnapshot(selectedDate.value)
}

function closeDetail(): void {
  detailOpen.value = false
}

/** currentDate 变化时（如顶部日期切换），月历跟随到对应月份 */
watch(
  () => appStore.currentDate,
  (date) => {
    cursor.value = date
    closeDetail()
  },
)
watch([selectedDate, () => auth.sessionId], ([date]) => {
  closeDetail()
  void snapshots.loadSnapshot(date, true)
}, { immediate: true })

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
      <DataLoadNotice v-if="!monthState.ready" :error="monthState.error" loading-text="正在加载本月记录…" @retry="loadRecord(cursor)" />
      <DataLoadNotice
        v-if="preferenceLoadError || !preferences.confirmed"
        :error="preferenceLoadError"
        loading-text="正在加载日历偏好…"
        @retry="preferences.reload()"
      />
      <MonthCalendar
        v-if="preferences.confirmed || preferenceLoadError"
        :weekday-labels="weekLayout.weekdayLabels"
        :leading-blanks="weekLayout.leadingBlanks"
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
          <p class="history__hint">{{ selectedWeekday }} · 当前选中日期 · 实时记录</p>
        </div>
        <div class="history__actions">
          <Button :disabled="!selectedState.ready" @click="openDetail('current')">查看当日详情</Button>
          <Button
            :type="snapshotState?.kind === 'missing' ? 'primary' : 'default'"
            :loading="snapshotBusy"
            :disabled="snapshotBusy || (snapshotState?.kind === 'missing' && !selectedState.ready)"
            @click="handleSnapshot"
          >
            {{ snapshotLabel }}
          </Button>
        </div>
      </header>
      <div class="history__snapshot-note">
        <div class="history__snapshot-status" role="status">
          <BaseBadge v-if="selectedSnapshot" tone="success">已保存快照</BaseBadge>
          <span v-if="snapshotNotice" class="history__hint">{{ snapshotNotice }}</span>
          <span v-else-if="snapshotState?.kind === 'missing'" class="history__hint">每个日期可保存一份快照，保存后不可修改。</span>
        </div>
        <p v-if="snapshotError" class="history__snapshot-error" role="alert">{{ snapshotError }}</p>
        <p class="history__hint">补存过去日期时，快照按保存时可查到的资料生成，不能还原当天的真实状态。</p>
      </div>
      <div v-if="selectedState.ready" class="history__summary-grid">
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
      <DataLoadNotice v-else-if="!selectedInVisibleMonth" :error="selectedState.error" loading-text="正在加载选中日期的记录…" @retry="loadRecord(selectedDate)" />
      <p v-if="selectedState.ready" class="history__hint history__hint--foot">
        在「习惯」页面完成打卡后，这里的完成率会立即更新。
      </p>
      <BaseModal v-model:open="detailOpen" :title="detailTitle">
        <div v-if="detailMode === 'snapshot' && selectedSnapshot" class="history__frozen">
          <BaseBadge tone="success">已保存快照 · 冻结记录</BaseBadge>
          <p class="history__hint">工作日期：{{ selectedSnapshot.date }} · 保存时间（北京时间）：{{ snapshotTimeFormat.format(new Date(selectedSnapshot.created_at)) }}</p>
          <p class="history__hint">内容按保存时可查到的资料生成，之后的修改不会改变此快照。</p>
          <p v-if="selectedSnapshot.summary.overall.total === 0" class="history__hint">已保存空快照：保存时没有可冻结的条目。</p>
          <div class="history__frozen-counts" aria-label="冻结统计">
            <strong>整体完成率 {{ selectedSnapshot.summary.overall.rate }}%</strong>
            <span v-for="[key, label] in frozenCategories" :key="key">
              {{ label }} {{ selectedSnapshot.summary[key].done }} / {{ selectedSnapshot.summary[key].total }}
            </span>
          </div>
        </div>
        <p v-else class="history__hint history__snapshot-note">实时记录 · 随源数据更新</p>
        <DayDetailPanel v-if="detailRecord" :record="detailRecord" :show-overdue="detailMode === 'current'" />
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

.history__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.history__snapshot-note {
  margin-bottom: var(--space-3);
}

.history__snapshot-status,
.history__frozen-counts {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-3);
}

.history__snapshot-error {
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

.history__frozen {
  margin-bottom: var(--space-4);
  padding: var(--space-3);
  background: var(--color-surface-2);
  border-radius: var(--radius-sm);
}

.history__frozen-counts {
  margin-top: var(--space-2);
  font-size: var(--font-size-sm);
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
