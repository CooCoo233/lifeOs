<script setup lang="ts">
import { Button } from 'ant-design-vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppStore, usePlansStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useHistorySnapshotsStore } from '@/stores/historySnapshots'
import { f3Mode, snapshotCapability } from '@/config/api'
import AuditTimeline from '@/components/history/AuditTimeline.vue'
import ProgressTrend from '@/components/history/ProgressTrend.vue'
import SnapshotDetail from '@/components/history/SnapshotDetail.vue'
import { useLiveHistoryStore } from '@/stores/liveHistory'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'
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
  isValidDateString,
  formatBusinessTimestamp,
} from '@/utils/date'
import MonthCalendar from '@/components/history/MonthCalendar.vue'
import DayDetailPanel from '@/components/history/DayDetailPanel.vue'
import HabitDayDetails from '@/components/habits/HabitDayDetails.vue'
import HabitWeeklyProgress from '@/components/habits/HabitWeeklyProgress.vue'
import { useHabitRead } from '@/composables/useHabitRead'
import { useHabitsStore } from '@/stores/habits'

const frozenCategories = [
  ['habits', '习惯'], ['plans', '计划'], ['tasks', '任务'],
] as const

const appStore = useAppStore()
const f3History = f3Mode !== 'legacy'
const wantsV14 = f3History || snapshotCapability === 3
const route = useRoute()
const router = useRouter()
watch(() => route.query.date, (date, previous) => {
  if (route.name !== 'history') return
  if (typeof date === 'string' && isValidDateString(date)) appStore.setCurrentDate(date)
  else if (typeof previous === 'string' && isValidDateString(previous)) appStore.goToToday()
}, { immediate: true })

function storeSelectedDate(date?: DateString) {
  if (route.query.date === date) return
  void router.replace({ query: { ...route.query, date } })
}
const oldPlans = usePlansStore()
const auth = useAuthStore()
const showAudit = ref(false)
const chosenTrend = ref<{ kind: 'goals' | 'plans'; id: string }>()
const routeTrend = computed<{ kind: 'goals' | 'plans'; id: string } | undefined>(() => {
  const { kind, id } = route.query
  return (kind === 'goals' || kind === 'plans') && typeof id === 'string' && /^[\w-]+$/u.test(id) ? { kind, id } : undefined
})
const trend = computed(() => chosenTrend.value ?? routeTrend.value)
watch(() => auth.sessionId, () => { chosenTrend.value = undefined; showAudit.value = false }, { flush: 'sync' })
const snapshots = useHistorySnapshotsStore()
const preferences = usePreferencesStore()
void preferences.load()
const { getDailyRecord, getLiveCategories, getLiveCompletion, getLoadState, loadMonth, loadRecord, monthCacheVersion } = useDailyRecord()

/** 月历显示游标（仅控制"看哪个月"，选中日期始终是 appStore.currentDate） */
const cursor = ref(appStore.currentDate)

const monthState = computed(() => getLoadState(cursor.value))
watch([cursor, () => auth.sessionId, monthCacheVersion], ([date]) => { void loadMonth(date) }, { immediate: true })

const cursorYear = computed(() => parseDateString(cursor.value).getUTCFullYear())
const cursorMonthIndex = computed(() => parseDateString(cursor.value).getUTCMonth())
const monthDates = computed(() => getMonthDays(cursorYear.value, cursorMonthIndex.value))
const liveHistory = useLiveHistoryStore()
const completionDays = useWorkspaceQuery(
  () => f3History ? cursor.value.slice(0, 7) : '',
  () => liveHistory.completionDays(monthDates.value[0], monthDates.value[monthDates.value.length - 1]),
)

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
  const today = appStore.today
  return monthDates.value.map((date) => {
    return {
      date,
      dayNumber: parseDateString(date).getUTCDate(),
      rate: monthState.value.ready ? getLiveCompletion(date).rate : null,
      recorded: completionDays.data.value?.has(date) || (monthState.value.ready && getLiveCompletion(date).total > 0),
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
  getLiveCategories(selectedDate.value),
)

/** 当日详情展开状态与选中日真实数据（随 store 响应式更新） */
const detailOpen = ref(false)
const detailMode = ref<'current' | 'snapshot'>('current')
const habits = useHabitsStore()
const liveDetailDate = () => detailOpen.value && detailMode.value === 'current' ? selectedDate.value : undefined
const { data: v14Day, error: v14DayError, retry: reloadV14Day } = useWorkspaceQuery(
  () => wantsV14 && selectedDate.value <= appStore.today
    ? (f3History ? selectedDate.value : liveDetailDate()) ?? '' : '', () => liveHistory.day(selectedDate.value),
)
const currentPlans = computed(() => oldPlans.isRecordMonthReady(selectedDate.value) ? oldPlans.getPlansByDate(selectedDate.value) : undefined)
const currentPlanDone = computed(() => currentPlans.value?.filter(row => row.done).length)
const selectedShort = computed(() => {
  const value = parseDateString(selectedDate.value)
  return `${value.getUTCMonth() + 1} 月 ${value.getUTCDate()} 日 · ${selectedWeekday.value}`
})
const actual = computed(() => v14Day.value?.actual_completion_count.value)
function uniqueRows(rows?: Array<Record<string, unknown>> | null) {
  return rows?.filter((row, index) => typeof row.id === 'string' && rows.findIndex(item => item.id === row.id) === index)
}
const scheduled = computed(() => uniqueRows(v14Day.value?.planned_tasks))
const dueRows = computed(() => uniqueRows(v14Day.value?.due_tasks))
const arranged = computed(() => uniqueRows(v14Day.value?.arrangements))
const completed = computed(() => v14Day.value?.completions.filter((row, index, rows) =>
  typeof row.event_id === 'string' && rows.findIndex(item => item.event_id === row.event_id) === index))
const { data: liveHabits, error: habitError, reload: reloadHabits } = useHabitRead(liveDetailDate, habits.loadDay)
const { data: liveWeek, error: weekError, reload: reloadWeek } = useHabitRead(liveDetailDate, habits.loadWeek)
const selectedRecord = computed(() => getDailyRecord(selectedDate.value))
const snapshotState = computed(() => snapshots.getState(selectedDate.value))
const selectedSnapshot = computed(() => snapshotState.value?.kind === 'saved' ? snapshotState.value.snapshot : undefined)
const legacySnapshot = computed(() => selectedSnapshot.value?.schema_version === 1 ? selectedSnapshot.value : undefined)
const canSaveSnapshot = computed(() => f3Mode !== 'read' && (!f3History || selectedDate.value <= appStore.today)
  && (snapshotCapability === 3 || selectedState.value.ready))
const snapshotError = computed(() => {
  const state = snapshotState.value
  return state?.kind === 'error' || state?.kind === 'missing' || state?.kind === 'incompatible' ? state.error : undefined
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
    case 'incompatible': return '快照需要新版客户端'
    default: return '正在查询快照'
  }
})
const detailRecord = computed(() => detailMode.value === 'snapshot'
  ? legacySnapshot.value?.record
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
  else if (canSaveSnapshot.value) void snapshots.saveSnapshot(selectedDate.value)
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
    if (!f3History && route.name === 'history') storeSelectedDate(date === appStore.today ? undefined : date)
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
  cursor.value = appStore.currentDate
  storeSelectedDate()
}

function onSelectDate(date: DateString): void {
  appStore.setCurrentDate(date)
  if (f3History) storeSelectedDate(date)
}
</script>

<template>
  <div class="history" :class="{ 'history--daily': f3History }">
    <Teleport v-if="f3History" defer to="#workspace-actions">
      <Button class="history__audit-trigger" @click="showAudit = !showAudit">{{ showAudit ? '收起审计时间线' : '查看审计时间线' }}</Button>
    </Teleport>
    <section class="panel history__calendar">
      <header class="history__calendar-head">
        <div>
          <h3 class="history__month">{{ monthTitle }}</h3>
          <p v-if="!f3History || !selectedInVisibleMonth" class="history__hint" aria-live="polite">
            <span v-if="selectedInVisibleMonth">点击日期查看当天记录，颜色深浅表示整体完成度。</span>
            <strong v-else class="history__selection-note">
              正在浏览其他月份，下方摘要与详情仍对应 {{ selectedDateText }}。
            </strong>
          </p>
        </div>
        <div class="history__nav">
          <Button class="history__nav-arrow" aria-label="上个月" @click="goPreviousMonth"><BaseIcon :icon="icons.previous" :size="20" /></Button>
          <Button v-if="!appStore.isToday || cursor.slice(0, 7) !== appStore.today.slice(0, 7)" aria-label="回到今天" @click="goToday">回到今天</Button>
          <Button class="history__nav-arrow" aria-label="下个月" @click="goNextMonth"><BaseIcon :icon="icons.next" :size="20" /></Button>
        </div>
      </header>
      <DataLoadNotice v-if="!monthState.ready" :error="monthState.error" loading-text="正在加载本月记录…" @retry="loadRecord(cursor)" />
      <DataLoadNotice v-if="completionDays.error.value" :error="'无法读取本月任务完成记录。' + completionDays.error.value"
        loading-text="正在读取本月任务完成记录…" @retry="completionDays.retry()" />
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
        :record-dots="f3History"
        @select="onSelectDate"
      />
      <div v-if="f3History" class="history__cal-foot">
        <p class="history__hint">点击日期查看当天记录，慢慢回看走过的日子。</p>
        <p class="history__legend history__legend--blocks" aria-label="月历色块说明">
          <span class="legend-item"><i class="legend-swatch legend-swatch--recorded" />已有记录</span>
          <span class="legend-item"><i class="legend-swatch legend-swatch--today" />今天</span>
          <span class="legend-item"><i class="legend-swatch legend-swatch--selected" />选中日</span>
        </p>
      </div>
      <footer v-else class="history__legend">
        <span class="legend-item"><i class="legend-swatch legend-swatch--zero" />0%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--low" />1–49%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--mid" />50–99%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--full" />100%</span>
        <span class="legend-item"><i class="legend-swatch legend-swatch--today" />今天</span>
      </footer>
    </section>

    <section class="panel history__summary" aria-labelledby="history-selected-date">
      <header class="history__summary-head">
        <div>
          <h3 id="history-selected-date" class="history__summary-title">{{ f3History ? selectedShort : '选中日期：' + selectedDateText }}</h3>
          <div v-if="f3History" class="history__summary-tags">
            <BaseBadge tone="success">实时摘要</BaseBadge>
            <BaseBadge v-if="selectedSnapshot" tone="success">已保存快照</BaseBadge>
            <BaseBadge v-else-if="snapshotState?.kind === 'missing'">未保存快照</BaseBadge>
          </div>
          <p v-else class="history__hint">{{ selectedWeekday }} · 实时分类摘要</p>
        </div>
        <div class="history__actions">
          <Button :type="f3History ? 'primary' : 'default'" :disabled="!f3History && !selectedState.ready" @click="openDetail('current')">查看当日详情</Button>
          <Button
            :type="!f3History && snapshotState?.kind === 'missing' ? 'primary' : 'default'"
            :loading="snapshotBusy"
            :disabled="snapshotBusy || snapshotState?.kind === 'incompatible' || (snapshotState?.kind === 'missing' && !canSaveSnapshot)"
            @click="handleSnapshot"
          >
            {{ snapshotLabel }}
          </Button>
        </div>
      </header>
      <template v-if="f3History">
        <dl v-if="v14Day" class="history__live-values">
          <div><dt>任务计划执行<small>按计划执行日和实际安排去重</small></dt>
            <dd>{{ v14Day.task_plan.total == null || v14Day.task_plan.done == null ? '未知' : v14Day.task_plan.done + ' / ' + v14Day.task_plan.total }}</dd></div>
          <div><dt>实际完成任务<small>按实际完成日统计</small></dt>
            <dd>{{ actual == null ? '未知' : actual + ' 项' }}</dd></div>
          <div><dt>习惯打卡<small>按所选日期规则统计</small></dt>
            <dd>{{ v14Day.habits.completion.done }} / {{ v14Day.habits.completion.total }}</dd></div>
          <div><dt>独立日程<small>独立记录勾选结果</small></dt>
            <dd>{{ currentPlans ? currentPlanDone + ' / ' + currentPlans.length : '暂未读取' }}</dd></div>
        </dl>
        <p v-else-if="selectedDate > appStore.today" class="history__hint">未来日期没有历史记录。</p>
        <DataLoadNotice v-else :error="v14DayError" loading-text="正在读取所选日记录" @retry="reloadV14Day" />
      </template>
      <div v-if="!f3History && selectedState.ready" class="history__summary-grid">
        <div class="summary-item">
          <div class="summary-item__head">
            <span class="summary-item__label">习惯</span>
            <strong class="summary-item__value">
              {{ selectedCategories.habits.done }} / {{ selectedCategories.habits.total }}
            </strong>
          </div>
          <BaseProgress v-if="selectedCategories.habits.rate !== null" :percent="selectedCategories.habits.rate" label="习惯完成率" size="small" tone="primary" />
          <span v-else class="history__hint">当日无应做习惯</span>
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
      <DataLoadNotice v-else-if="!f3History && !selectedInVisibleMonth" :error="selectedState.error" loading-text="正在加载选中日期的记录…" @retry="loadRecord(selectedDate)" />
      <div class="history__trio" aria-label="实际、预期与例外的口径">
        <div class="history__trio-item history__trio-item--actual">
          <strong>实际</strong><span>真实完成的记录，统计以它为准。</span>
        </div>
        <div class="history__trio-item">
          <strong>预期</strong><span>默认完成、只记例外，仅作辅助参考。</span>
        </div>
        <div class="history__trio-item">
          <strong>例外</strong><span>提前跳过的日子，不算未完成。</span>
        </div>
      </div>
      <div class="history__snapshot-note">
        <div class="history__snapshot-status" role="status">
          <BaseBadge v-if="selectedSnapshot && !f3History" tone="success">已保存快照</BaseBadge>
          <span v-if="snapshotNotice" class="history__hint">{{ snapshotNotice }}</span>
          <span v-else-if="!f3History && snapshotState?.kind === 'missing'" class="history__hint">每个日期可保存一份快照，保存后不可修改。</span>
        </div>
        <p v-if="snapshotError" class="history__snapshot-error" role="alert">{{ snapshotError }}</p>
        <p v-if="!f3History" class="history__hint">补存过去日期时，快照按保存时可查到的资料生成，不能还原当天的真实状态。</p>
      </div>
      <p v-if="!f3History && selectedState.ready" class="history__hint history__hint--foot">
        在「习惯」页面完成打卡后，这里的完成率会立即更新。
      </p>
      <BaseModal v-model:open="detailOpen" :title="detailTitle" :width="440">
        <div v-if="detailMode === 'snapshot' && selectedSnapshot" class="history__frozen">
          <BaseBadge tone="success">已保存快照 · 冻结记录</BaseBadge>
          <p class="history__hint">工作日期：{{ selectedSnapshot.date }} · 保存时间：{{ formatBusinessTimestamp(selectedSnapshot.created_at) }}</p>
          <p class="history__hint">内容按保存时可查到的资料生成，之后的修改不会改变此快照。</p>
          <p v-if="legacySnapshot?.summary.overall.total === 0" class="history__hint">已保存空快照：保存时没有可冻结的条目。</p>
          <div v-if="legacySnapshot" class="history__frozen-counts" aria-label="冻结统计">
            <strong>整体完成率 {{ legacySnapshot.summary.overall.rate }}%</strong>
            <span v-for="[key, label] in frozenCategories" :key="key">
              {{ label }} {{ legacySnapshot.summary[key].done }} / {{ legacySnapshot.summary[key].total }}
            </span>
          </div>
          <SnapshotDetail v-if="selectedSnapshot.schema_version !== 1" :snapshot="selectedSnapshot" />
        </div>
        <p v-else class="history__hint history__snapshot-note">实时记录 · 随源数据更新</p>
        <template v-if="detailMode === 'current' && (f3History || detailRecord)">
          <div v-if="v14Day" class="history__hint" aria-label="当日任务统计">
            <p>计划执行 {{ v14Day.task_plan.total === null ? '未知' : `${v14Day.task_plan.done} / ${v14Day.task_plan.total}` }}</p>
            <p>当日到期 {{ v14Day.due_tasks?.length ?? '未知' }} 项 · 已记录完成 {{ v14Day.recorded_task_completions }} 次</p>
          </div>
          <DataLoadNotice v-else-if="!f3History && snapshotCapability === 3" :error="v14DayError" loading-text="正在加载当日任务统计…" @retry="reloadV14Day" />
          <template v-if="f3History">
            <p v-if="!v14Day && selectedDate > appStore.today">未来日期没有历史记录。</p>
            <DataLoadNotice v-else-if="!v14Day" :error="v14DayError"
              loading-text="正在读取日历史" @retry="reloadV14Day" />
            <div v-if="v14Day" aria-label="实时日历史">
              <p v-if="v14Day.knowledge === 'unknown'" role="status">该日期的计划与安排历史未知。</p>
              <p>实际完成量：{{ typeof actual === 'number' ? actual : '未知' }}</p>
              <h4>计划执行记录</h4>
              <p v-if="!scheduled">未知</p><p v-else-if="!scheduled.length">无已记录的计划执行。</p>
              <ul v-else>
                <li v-for="row in scheduled" :key="String(row.id)" :data-history-task="row.id">
                  {{ row.title ?? row.id }} <small v-if="row.scheduled_date"> · 计划执行日 {{ row.scheduled_date }}</small>
                  <small v-if="row.due"> · 截止日 {{ row.due }}</small>
                  <ul v-if="v14Day.task_paths?.[String(row.id)]?.length">
                    <li v-for="(path, index) in v14Day.task_paths[String(row.id)]" :key="index">
                      {{ path.plan_name ?? path.plan_id }}<span v-if="path.phase_name"> · {{ path.phase_name }}</span>
                    </li>
                  </ul>
                </li>
              </ul>
              <h4>Task 安排记录</h4>
              <p v-if="!arranged">未知</p><p v-else-if="!arranged.length">无已记录的安排。</p>
              <ul v-else><li v-for="row in arranged" :key="String(row.id)">
                {{ [...(scheduled ?? []), ...(dueRows ?? []), ...(completed ?? [])].find(item => (item.id ?? item.task_id) === row.task_id)?.title ?? row.task_id }} · 安排日 {{ row.arrangement_date }} {{ row.time }}
              </li></ul>
              <h4>到期事项</h4>
              <p v-if="!dueRows">未知</p><p v-else-if="!dueRows.length">无到期记录。</p>
              <ul v-else><li v-for="row in dueRows" :key="String(row.id)">{{ row.title ?? row.id }} · 截止日 {{ row.due }}</li></ul>
              <h4>实际完成事件</h4>
              <p v-if="!completed?.length">无已记录的完成事件。</p>
              <ul v-else><li v-for="row in completed" :key="String(row.event_id)">
                {{ row.title ?? row.task_id }} · {{ typeof row.completed_at === 'string' ? formatBusinessTimestamp(row.completed_at) : '完成时间未知' }}
              </li></ul>
            </div>
            <h4>每日独立日程（当前保留记录）</h4>
            <p v-if="!currentPlans">暂未读取独立日程。</p><p v-else-if="!currentPlans.length">无独立日程。</p>
            <ul v-else><li v-for="row in currentPlans" :key="row.id">{{ row.title }} · {{ row.time ?? '未指定时刻' }} · {{ row.done ? '已完成' : '未完成' }}</li></ul>
          </template>
          <HabitDayDetails v-if="liveHabits" :items="liveHabits" :date="selectedDate" />
          <DataLoadNotice v-else :error="habitError" loading-text="正在加载历史规则与打卡…" @retry="reloadHabits" />
          <HabitWeeklyProgress v-if="liveWeek?.length" :segments="liveWeek" />
          <DataLoadNotice v-else-if="!liveWeek" :error="weekError" loading-text="正在加载每周进度…" @retry="reloadWeek" />
        </template>
        <DayDetailPanel v-if="detailRecord && (!f3History || detailMode === 'snapshot')" :record="detailRecord" :show-habits="detailMode === 'snapshot'" :show-overdue="detailMode === 'current'" />
        <template #footer><Button @click="closeDetail">关闭</Button></template>
      </BaseModal>
    </section>
    <section v-if="f3History" class="panel history__footer">
      <h3>报告与快照存档</h3>
      <p class="history__hint">实时记录反映当前查询结果。每个业务日可保存一份快照，保存后的内容不会随源数据修改。</p>
      <p class="history__hint">过去日期按保存时可取得的资料生成，可保存空快照。</p>
      <div class="history__reports" aria-label="周月年报告存档">
        <article class="history__report">
          <strong>周报存档</strong>
          <span>一周的实际完成与预期对照，生成后冻结保存。</span>
          <em>筹备中</em>
        </article>
        <article class="history__report">
          <strong>月报存档</strong>
          <span>一个月的习惯、计划与任务回顾，数字可追溯。</span>
          <em>筹备中</em>
        </article>
        <article class="history__report">
          <strong>年报存档</strong>
          <span>一整年的足迹汇总，例外单独说明、不混入实际。</span>
          <em>筹备中</em>
        </article>
      </div>
      <p class="history__hint">每日简报只看今天，不设往期简报入口；想回看过去，就来这里翻记录与快照。</p>
    </section>
    <div v-if="f3History && (showAudit || trend)" class="history__extra">
      <AuditTimeline v-if="showAudit" @progress="(kind, id) => chosenTrend = { kind, id }" />
      <ProgressTrend v-if="trend" :key="trend.kind + ':' + trend.id" :kind="trend.kind" :id="trend.id"
        :save-allowed="!chosenTrend && Boolean(routeTrend)" />
    </div>
  </div>
</template>

<style scoped>
.history {
  display: grid;
  grid-template-columns: minmax(0, 1.79fr) minmax(0, 1fr);
  gap: 20px;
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
  margin-block: var(--space-3);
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

.history__selection-note {
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-medium);
}

.history__hint--foot {
  margin-top: var(--space-4);
}

.history__nav .history__nav-arrow { width: 44px; min-width: 44px; min-height: 40px; padding: 0; }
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
  background: var(--color-primary-deep);
  border-color: var(--color-primary-deep);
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
.history:not(.history--daily) .history__summary-head { flex-wrap: wrap; }
.history:not(.history--daily) .history__summary-grid { grid-template-columns: minmax(0, 1fr); }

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
.history--daily { display: grid; grid-template-columns: minmax(0, 1.79fr) minmax(0, 1fr); gap: 20px; max-width: unset; }
.history--daily > .panel { border-radius: var(--radius-lg); border-color: var(--color-line); box-shadow: none; }
.history--daily .history__calendar-head { align-items: center; }
.history--daily :is(.history__month, .history__summary-title) { font-size: 20px; }
.history__audit-trigger { min-width: 182px; height: 38px; }
.history--daily .history__nav .ant-btn { min-width: 39px; border: 0; border-radius: 14px; background: var(--color-surface-3); }
.history--daily .history__summary { display: flex; flex-direction: column; }
.history--daily .history__summary-head { display: contents; }
.history__summary-tags { display: flex; gap: 8px; margin-top: 12px; }
.history__summary-tags :deep(span) { padding: 7px 14px; }
.history--daily .history__actions { order: 3; margin-top: auto; padding-top: 14px; }
.history--daily .history__actions .ant-btn { min-height: 38px; }
.history--daily .history__snapshot-note:has(.history__snapshot-status:empty):not(:has(.history__snapshot-error)) { display: none; }
.history__live-values { margin: 13px 0 0; }
.history__live-values div { display: flex; justify-content: space-between; gap: 12px; min-height: 70px; padding: 10px 0; }
.history__live-values div + div { border-top: 1px solid var(--color-line); }
.history__live-values dt { font-weight: 600; }
.history__live-values small { display: block; color: var(--color-text-secondary); font-weight: 400; }
.history__live-values dd { color: var(--color-primary-deep); font-weight: 600; white-space: nowrap; }
.history__footer, .history__extra { grid-column: 1 / -1; }
.history__footer .history__hint { margin-top: 10px; color: var(--color-text-secondary); }
.history__extra { display: grid; gap: 18px; }
@media (max-width: 970px) { .history { grid-template-columns: minmax(0, 1fr); } }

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

/* 精致温暖精修：柔和投影、摘要行悬停、弹窗明细排版 */
.history--daily > .panel { box-shadow: var(--shadow-sm); }
.history__month, .history__summary-title { letter-spacing: .01em; }
.history--daily .history__nav .ant-btn { transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease; }
.history--daily .history__nav .ant-btn:hover { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.history__live-values div { margin-inline: -10px; padding-inline: 10px; border-radius: var(--radius-md); transition: background-color var(--motion-fast) ease; }
.history__live-values div:hover { background: var(--color-surface-2); }
.history__live-values dd { font-size: var(--font-size-lg); font-variant-numeric: tabular-nums; }
.history__live-values dt small { margin-top: 2px; line-height: 1.5; }
.history__actions .ant-btn { border-radius: 12px; }
.history__footer { background: linear-gradient(135deg, var(--color-surface), var(--color-primary-soft)); }
.history__footer h3 { font-size: var(--font-size-lg); }
.summary-item { border-radius: var(--radius-md); }
.summary-item__value { font-variant-numeric: tabular-nums; }
/* 当日详情弹窗内的裸列表统一成温暖行卡 */
.history__frozen { border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); }
:deep(.ant-modal-body) h4 { margin: 18px 0 8px; font-size: var(--font-size-base); }
:deep(.ant-modal-body) h4:first-of-type { margin-top: 6px; }
:deep(.ant-modal-body) ul { display: grid; gap: 6px; margin: 0; padding: 0; list-style: none; }
:deep(.ant-modal-body) li { padding: 8px 12px; background: var(--color-surface-2); border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md); overflow-wrap: anywhere; }
:deep(.ant-modal-body) li li { margin-top: 6px; background: var(--color-surface); }
:deep(.ant-modal-body) li small { color: var(--color-text-secondary); }

</style>

<style>
/* 模拟器规格：弹窗圆角 20 */
.lifeos-modal .ant-modal-content { border-radius: 20px; overflow: hidden; }

/* 组D对齐：卡片圆角 18 柔和阴影、实际/预期/例外三栏、报告存档卡 */
.history > .panel { border-radius: 18px; box-shadow: 0 6px 24px rgba(var(--color-overlay-rgb), .06); }
.history__cal-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; margin-top: var(--space-4); }
.history__legend--blocks { margin: 0; padding: 0; border-top: 0; }
.legend-swatch--recorded { background: var(--color-primary-soft); border-color: var(--color-primary-border); }
.legend-swatch--selected { background: var(--color-primary-deep); border-color: var(--color-primary-deep); border-radius: 4px; }
.history__trio { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 16px; }
.history__trio-item { display: grid; gap: 3px; padding: 12px 14px; background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft); border-radius: 16px; }
.history__trio-item strong { font-size: var(--font-size-sm); }
.history__trio-item span { color: var(--color-text-secondary); font-size: var(--font-size-xs); line-height: 1.6; }
.history__trio-item--actual { background: var(--color-primary-soft); border-color: var(--color-primary-border); }
.history__trio-item--actual strong { color: var(--color-primary-deep); }
.history__reports { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 16px; }
.history__report { display: grid; gap: 5px; align-content: start; padding: 16px;
  background: var(--color-surface); border: 1px solid var(--color-line-soft); border-radius: 16px;
  box-shadow: 0 4px 16px rgba(var(--color-overlay-rgb), .05); }
.history__report span { color: var(--color-text-secondary); font-size: var(--font-size-sm); line-height: 1.65; }
.history__report em { justify-self: start; padding: 1px 10px; border-radius: var(--radius-pill);
  background: var(--color-amber-soft); color: var(--color-amber-deep); font-size: var(--font-size-xs); font-style: normal; }
:deep(.ant-modal-body) h4 { padding-inline-start: 10px; border-inline-start: 3px solid var(--color-primary); }
@media (max-width: 768px) { .history__trio, .history__reports { grid-template-columns: minmax(0, 1fr); } }

</style>
