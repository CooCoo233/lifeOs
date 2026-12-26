<script setup lang="ts">
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useDailyRecord } from '@/composables/useDailyRecord'
import type { DailyRecord } from '@/types'
import { isValidDateString } from '@/utils/date'
import { canWriteF3, f3Mode } from '@/config/api'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { useHabitDayQueue } from '@/stores/habitDayQueue'
import SectionCard from '@/components/common/SectionCard.vue'
import HabitEmptyScene from '@/components/common/HabitEmptyScene.vue'
import WelcomeBanner from '@/components/dashboard/WelcomeBanner.vue'
import HabitSummary from '@/components/dashboard/HabitSummary.vue'
import PlanSummary from '@/components/dashboard/PlanSummary.vue'
import TaskSummary from '@/components/dashboard/TaskSummary.vue'
import TaskWriteNotices from '@/components/tasks/TaskWriteNotices.vue'
import DailyBriefCard from '@/components/dashboard/DailyBriefCard.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { usePlansStore } from '@/stores/plans'
import { showBrief } from '@/stores/localPrefs'
import HabitIconTile from '@/components/common/HabitIconTile.vue'
import { useHabitsStore } from '@/stores/habits'
import { usePreferencesStore } from '@/stores/preferences'
import {
  STATE_TAGS, deriveHabitDay, habitCounts, hydrateItemSettings, itemSettings, settingsVersion, settingsWithServerProgress, type HabitDayDerived,
} from '@/stores/itemSettings'
import { useHabitCheckin } from '@/composables/useHabitCheckin'
import { celebrateBaselineTick, consumeConfirmedCelebration, setCelebrateBaseline } from '@/utils/celebrateEvents'
import { useHabitRead } from '@/composables/useHabitRead'
import { addDays } from '@/utils/date'
import { App } from 'ant-design-vue'

const appStore = useAppStore()
const auth = useAuthStore()
const modern = f3Mode !== 'legacy'
const legacy = modern ? undefined : useDailyRecord()
const loadState = computed(() => legacy?.getLoadState(appStore.currentDate))

/** 当前工作日期的聚合数据，后续 API 替换时只需更换各 store 的数据来源 */
const dailyRecord = computed<DailyRecord | undefined>(() => legacy?.getDailyRecord(appStore.currentDate))

const overall = computed(() => legacy?.getLiveCompletion(appStore.currentDate))
const categories = computed(() => legacy?.getLiveCategories(appStore.currentDate))
const overallLabel = computed(() => appStore.isToday ? '今日整体完成率' : '当日整体完成率')
const route = useRoute()
const router = useRouter()
if (modern) {
  watch(() => route.query.date, (date) => {
    if (typeof date === 'string' && isValidDateString(date)) appStore.setCurrentDate(date)
  }, { immediate: true })
}
const date = computed(() => appStore.currentDate)
const future = computed(() => date.value > appStore.today)
const workspace = useVersionedWorkspace()
const independent = usePlansStore()
if (modern) watch(date, (next) => { void independent.loadMonth(next) }, { immediate: true })
const independentReady = computed(() => independent.isRecordMonthReady(date.value))
const independentStats = computed(() => independentReady.value ? independent.getDailySummary(date.value) : undefined)
const day = useWorkspaceQuery(() => modern && !future.value ? date.value : '', () => workspace.dailySummary(date.value))
const summary = computed(() => day.data.value)
const due = computed(() => toTasks(summary.value?.due_tasks))
const planned = computed(() => toTasks(summary.value?.planned_tasks))
const completed = computed(() => summary.value?.completions)
const arrangements = computed(() => summary.value?.arrangements)
function toTasks(rows?: Array<Record<string, unknown>> | null) {
  return rows?.flatMap(row => typeof row.id === 'string' && typeof row.title === 'string'
    ? [{ id: row.id, title: row.title, outcome: row.outcome, life: row.life }] : [])
}
function taskLink(id: string, action?: 'complete') {
  return { name: 'task-detail', params: { id }, query: { from: 'dashboard', date: date.value, action } }
}
function arrangementTitle(id: unknown) {
  const recordedTitle = completed.value?.find(event => event.task_id === id)?.title
  return planned.value?.find(task => task.id === id)?.title ?? due.value?.find(task => task.id === id)?.title
    ?? (typeof recordedTitle === 'string' ? recordedTitle : '已安排任务')
}
const openPlanned = computed(() => new Set(planned.value?.filter(task => task.life !== 'archived' && task.outcome === 'open').map(task => task.id)))
/* 今日进度 = 习惯（实际）+ 独立计划 + 任务计划，三类都计入；
 * 只算任务计划时，新建计划打卡了进度环也不动（Coo 手测）。 */
const overallProgress = computed(() => {
  if (!modern || !summary.value) return undefined
  const habits = habitCountsDerived.value
  const plans = independentStats.value ?? { done: 0, total: 0 }
  const tasks = summary.value.task_plan
  const taskDone = tasks.done ?? 0
  const taskTotal = tasks.total ?? 0
  return {
    expected: habits.exp,
    done: habits.done + plans.done + taskDone,
    total: habits.total + plans.total + taskTotal,
    habits, plans, taskDone, taskTotal,
  }
})
const ringPercent = computed(() => {
  const progress = overallProgress.value
  if (progress) return progress.total ? Math.round(progress.done / progress.total * 100) : 0
  return overall.value?.rate ?? 0
})
const ringOffset = computed(() => 289 * (1 - Math.min(100, Math.max(0, ringPercent.value)) / 100))
/* 预期段：同色半透明接在实际段后，不算进百分比（实际为准，预期辅助）。 */
const ringExpected = computed(() => {
  const progress = overallProgress.value
  if (!progress?.total || !progress.expected) return null
  const actualLen = 289 * Math.min(1, progress.done / progress.total)
  const expLen = Math.min(289 - actualLen, 289 * progress.expected / progress.total)
  return expLen > 0 ? { dash: `${expLen} 289`, offset: -actualLen } : null
})
/* 习惯行派生（频率/配额/休息/预期口径同习惯页）：休息不进分母，额外完成单列 */
const habitsStore = useHabitsStore()
const preferences = usePreferencesStore()
const { message } = App.useApp()
const queue = useHabitDayQueue() // 必须在 watch(allDoneToday) 求值链之前，否则 serverDay 读 queue 触发 TDZ
watch(date, (next) => {
  void habitsStore.loadMonth(next)
  void habitsStore.loadMonth(addDays(next, -32))
}, { immediate: true })
/* 与习惯页同源：当日审计含周频习惯（每日汇总只含每日规则，周频会整行消失），
 * 删除/恢复经缓存失效自动重读，恢复后今日打卡按审计原样显示。 */
const { data: dayEntries, error: dayEntriesError, reload: reloadDayEntries } = useHabitRead(() => modern ? date.value : undefined, habitsStore.loadDay)
/* 与习惯页同源：定义含预约规则，改名预约次日生效但总览立即显示新名。 */
const { data: habitDefinitions } = useHabitRead(() => modern ? 'list' : undefined, () => habitsStore.loadList())
const scheduledById = computed(() => new Map((habitDefinitions.value ?? [])
  .map((habit) => [habit.id, habit.scheduled_rule])))
const displayName = (item: { habit_id: string; rule: { name: string } }) =>
  scheduledById.value.get(item.habit_id)?.name ?? item.rule.name
const { data: weeklySegments } = useHabitRead(() => modern ? date.value : undefined, habitsStore.loadWeek)
const habitRows = computed(() => {
  const streaks = new Map((summary.value?.habits.items ?? []).map((item) => [item.habit_id, item.streak]))
  if (dayEntries.value?.length) {
    return dayEntries.value
      .filter((entry) => entry.rule?.status === 'active')
      .map((entry) => ({
        habit_id: entry.id, completed: Boolean(entry.audit?.completed),
        streak: streaks.get(entry.id) ?? 0, rule: entry.rule!,
      }))
  }
  return summary.value?.habits.items ?? []
})
const habitDerived = computed(() => {
  void settingsVersion.value
  const map = new Map<string, HabitDayDerived>()
  for (const item of habitRows.value) {
    const actual = habitsStore.getActualDates(item.habit_id, addDays(date.value, -92), date.value)
    for (const segment of weeklySegments.value ?? []) {
      if (segment.habit_id === item.habit_id) for (const day of segment.completed_dates) actual.add(day)
    }
    const server = serverDay(item.habit_id, date.value)
    const completed = server.known ? server.completed : item.completed
    if (completed) actual.add(date.value)
    map.set(item.habit_id, deriveHabitDay({
      settings: settingsWithServerProgress(itemSettings('habit', item.habit_id), date.value, server),
      completed, date: date.value, today: appStore.today,
      actualDates: actual, streak: item.streak,
      weekStartsOn: preferences.weekStartsOn, note: item.rule.note || undefined,
    }))
  }
  return map
})
/* 与计划页同源：独立计划行来自 plansStore 当日列表，不只显示计数。 */
const independentPlans = computed(() => independentReady.value
  ? [...independent.getPlansByDate(date.value)].sort((a, b) => (a.time || '24:00').localeCompare(b.time || '24:00'))
  : [])
const habitCountsDerived = computed(() => habitCounts([...habitDerived.value.values()]))
/* 空状态小景（小克）：只在今天出现，过去/未来简单文字 */
const allDoneToday = computed(() => date.value === appStore.today && habitCountsDerived.value.total > 0
  && habitCountsDerived.value.done === habitCountsDerived.value.total)
const doneReplay = ref(0)
watch(allDoneToday, (done, was) => { if (done && was === false) doneReplay.value += 1 })
/* 第四态进行中（小克）：今天有习惯小景常驻标题行右侧，状态切换只换画面文字 */
const habitSceneState = computed<'empty' | 'done' | 'rest' | 'progress' | null>(() => {
  if (date.value !== appStore.today || dayEntries.value === undefined) return null
  if (!habitRows.value.length) return 'empty'
  if (allDoneToday.value) return 'done'
  if (habitCountsDerived.value.total === 0) return 'rest'
  return 'progress'
})
const habitSceneHeading = computed(() => habitSceneState.value === 'progress'
  ? `还差 ${habitCountsDerived.value.total - habitCountsDerived.value.done} 个`
  : habitSceneState.value === 'done' ? '今天的都做完了'
    : habitSceneState.value === 'rest' ? '今天是休息日' : '从第一件小事开始')
watch(() => habitRows.value.map((r) => r.habit_id).join(','), () => {
  void hydrateItemSettings('habit', habitRows.value.map((r) => r.habit_id))
}, { immediate: true })
/* 全部真实习惯都进模块（休息的排最后），超出盒高在模块内滚动，不静默藏起 */
const visibleHabits = computed(() => [...habitRows.value]
  .sort((a, b) => Number(Boolean(habitDerived.value.get(a.habit_id)?.offSchedule))
    - Number(Boolean(habitDerived.value.get(b.habit_id)?.offSchedule))))

function serverDay(habitId: string, day: string) {
  void queue.revision
  const entry = dayEntries.value?.find((row) => row.id === habitId)
  const audit = entry?.audit
  const loaded = dayEntries.value !== undefined
  const userId = auth.user?.id
  const confirmed = userId === undefined ? undefined : queue.confirmed[userId + '|' + habitId + '|' + day]
  const pageRevision = typeof audit?.revision === 'number' ? audit.revision : (audit ? 1 : 0)
  if (confirmed && (!loaded || confirmed.revision >= pageRevision)) {
    return { known: true, completed: confirmed.completed, value: confirmed.value }
  }
  if (!loaded) return { known: false, completed: false, value: null }
  if (!audit) return { known: true, completed: false, value: null }
  return {
    known: true,
    completed: Boolean(audit.completed),
    value: typeof audit.value === 'number' ? audit.value : null,
  }
}
function isServerAllDone(day: string) {
  void queue.revision
  const rows = [...habitDerived.value.entries()].filter(([, derived]) => !derived.offSchedule)
  if (!rows.length) return false
  return rows.every(([habitId, derived]) => {
    const server = serverDay(habitId, day)
    if (server.known) return server.completed
    return derived.state === 'done'
  })
}
function isServerAllDoneReliable(day: string) {
  void queue.revision
  const rows = [...habitDerived.value.entries()].filter(([, derived]) => !derived.offSchedule)
  if (!rows.length) return false
  if (day !== date.value) {
    return rows.every(([habitId]) => {
      const userId = auth.user?.id
      return userId !== undefined && Boolean(queue.confirmed[userId + '|' + habitId + '|' + day])
    })
  }
  return rows.every(([habitId]) => serverDay(habitId, day).known)
}
watch([habitCountsDerived, () => auth.user?.id, date, dayEntries, () => queue.revision], () => {
  const userId = auth.user?.id
  if (userId === undefined) return
  const total = habitCountsDerived.value.total
  if (total <= 0) return
  if (!isServerAllDoneReliable(date.value)) return
  setCelebrateBaseline(userId, date.value, isServerAllDone(date.value))
}, { immediate: true })

const seenConfirmedOps = new Set<string>()
watch([() => queue.confirmedEvents, dayEntries, summary, () => queue.revision, () => celebrateBaselineTick.value], ([events]) => {
  const userId = auth.user?.id
  if (userId === undefined) return
  for (const event of events) {
    if (event.userId !== userId || seenConfirmedOps.has(event.operationId)) continue
    // 全勤状态还不可靠时不记入已消费，等可靠的服务器确认状态就绪后再判断边沿。
    const consumed = consumeConfirmedCelebration({
      userId,
      day: event.day,
      // 总览彩带等总进度 100%（习惯+计划+任务），习惯全完但任务没完不飘。
      allDone: isServerAllDone(event.day)
        && !!overallProgress.value?.total
        && overallProgress.value.done >= overallProgress.value.total,
      reliable: isServerAllDoneReliable(event.day),
      operationId: event.operationId,
      occurredAt: event.occurredAt,
    })
    if (consumed) seenConfirmedOps.add(event.operationId)
  }
}, { deep: true, immediate: true })
const habitCheckin = useHabitCheckin(
  (msg) => message.success(msg),
  (msg) => message.error(msg),
  { isServerAllDone, isServerAllDoneReliable },
)
const queueAttention = computed(() => { void queue.revision; return queue.attention() })
const queueNotice = computed(() => queue.storageProblem || queue.notice)
function habitSyncing(habitId: string) {
  void queue.revision
  return queue.isSyncing(habitId, date.value)
}
function toggleDashboardHabit(item: { habit_id: string; completed: boolean; rule: { name: string } }) {
  const derived = habitDerived.value.get(item.habit_id)
  if (!derived || future.value) return
  void habitCheckin.toggle({
    id: item.habit_id, name: displayName(item), date: date.value,
    completed: item.completed, derived,
  })
}

</script>

<template>
  <div class="dashboard">
    <p v-if="queueNotice" role="alert">{{ queueNotice }}</p>
    <button v-if="queue.hasHeldSends()" type="button" @click="queue.retryHeld()">重新尝试发送</button>
    <!-- 统计卡未挂载时仍要暴露任务写入恢复入口，避免只在任务概览里才看得见。 -->
    <TaskWriteNotices />
    <ul v-if="queueAttention.length" class="habit-queue-attention" role="status">
      <li v-for="op in queueAttention" :key="op.operationId">
        {{ op.day }} 的一条打卡{{ op.status === 'unknown' ? '结果待核对' : op.status === 'paused' ? '已暂停' : op.status === 'local_pending' ? '只存在这台设备上，还没同步成功' : '没有保存' }}：{{ op.error || '后续操作已保留' }}
        <button v-if="op.status === 'unknown' || (op.status === 'paused' && op.pauseReason === 'baseline_unknown')" type="button" @click="queue.recheck(op.operationId)">重新核对</button>
      </li>
    </ul>
    <WelcomeBanner
      class="dashboard__hero"
      :user-name="auth.nickname || appStore.displayName"
      :date="appStore.currentDate"
    />

    <div class="dashboard__cols">
      <!-- 左列：今日进度环 + 每日简报 -->
      <div class="dashboard__col">
        <section v-if="modern && summary" class="card overall" aria-label="当日任务统计">
          <div class="ring" role="progressbar" :aria-label="overallLabel" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="ringPercent">
            <svg viewBox="0 0 104 104" aria-hidden="true">
              <circle class="ring__track" cx="52" cy="52" r="46" />
              <circle v-if="ringExpected" class="ring__expected" cx="52" cy="52" r="46"
                :style="{ strokeDasharray: ringExpected.dash, strokeDashoffset: ringExpected.offset }" />
              <circle class="ring__bar" cx="52" cy="52" r="46" :style="{ strokeDashoffset: ringOffset }" />
            </svg>
            <span class="ring__value">{{ ringPercent }}%</span>
          </div>
          <div class="overall__stats">
            <p class="card__label">{{ appStore.isToday ? '今日进度' : '当日进度' }}</p>
            <p class="overall__sub">百分比只算实际完成</p>
            <template v-if="overallProgress">
              <strong class="overall__value" data-testid="dashboard-plan-completion">{{ overallProgress.done }} / {{ overallProgress.total }} <span class="overall__unit">项已完成</span></strong>
              <ul class="overall__cats">
                <li><span class="dot dot--green" />习惯 {{ overallProgress.habits.done }}/{{ overallProgress.habits.total }}</li>
                <li><span class="dot dot--blue" />计划 {{ overallProgress.plans.done }}/{{ overallProgress.plans.total }}</li>
                <li><span class="dot dot--amber" />任务 {{ overallProgress.taskDone }}/{{ overallProgress.taskTotal }}</li>
                <li :class="{ 'overall__exp-zero': !overallProgress.expected }"><span class="dot dot--expected" />预期 {{ overallProgress.expected }}</li>
              </ul>
            </template>
            <p v-else data-testid="dashboard-plan-completion">这天的计划完成率暂时算不出来。</p>
            <p v-if="summary.task_plan.unknown_count" class="overall__sub">{{ summary.task_plan.unknown_count }} 项完成时间未知。</p>
          </div>
        </section>
        <section v-else-if="modern" class="card overall overall--notice">
          <p v-if="future">还没到这天，暂无完成统计。</p>
          <DataLoadNotice v-else :error="day.error.value" loading-text="正在加载当日统计…" @retry="day.retry()" />
        </section>
        <section v-else-if="loadState?.ready && overall && categories" class="card overall" aria-label="当日任务统计">
          <div class="ring" role="progressbar" :aria-label="overallLabel" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="ringPercent">
            <svg viewBox="0 0 104 104" aria-hidden="true">
              <circle class="ring__track" cx="52" cy="52" r="46" />
              <circle class="ring__bar" cx="52" cy="52" r="46" :style="{ strokeDashoffset: ringOffset }" />
            </svg>
            <span class="ring__value">{{ overall.rate }}%</span>
          </div>
          <div class="overall__stats">
            <p class="card__label">{{ overallLabel }}</p>
            <strong class="overall__value">{{ overall.done }} / {{ overall.total }}</strong>
            <p class="overall__sub">{{ overall.done }} / {{ overall.total }} 项已完成</p>
            <ul class="overall__cats">
              <li><span class="dot dot--green" />习惯 {{ categories.habits.rate === null ? '无应做习惯' : `${categories.habits.done}/${categories.habits.total}` }}</li>
              <li><span class="dot dot--blue" />计划 {{ categories.plans.done }}/{{ categories.plans.total }}</li>
              <li><span class="dot dot--amber" />任务 {{ categories.tasks.done }}/{{ categories.tasks.total }}</li>
            </ul>
          </div>
        </section>
        <section v-else class="card overall overall--notice">
          <DataLoadNotice :error="loadState?.error" loading-text="正在加载当日记录…" @retry="legacy?.loadRecord(appStore.currentDate)" />
        </section>

        <DailyBriefCard v-if="showBrief" class="dashboard__brief lifeos-scroll" compact />
      </div>

      <!-- 中列：习惯打卡（整列内部滚动） -->
      <div class="dashboard__col">
        <SectionCard v-if="modern && summary" title="今天的习惯" class="card dashboard__habits">
          <template #action>
            <HabitEmptyScene v-if="habitSceneState" :state="habitSceneState" :size="112" variant="title"
              :date="date" :heading="habitSceneHeading" :replay="doneReplay"
              data-testid="dashboard-habit-completion" />
            <span v-else class="dashboard__count" data-testid="dashboard-habit-completion">{{ habitCountsDerived.done }} / {{ habitCountsDerived.total }} 项已完成</span>
          </template>
          <DataLoadNotice v-if="modern && dayEntries === undefined" :error="dayEntriesError" loading-text="正在读取当日打卡状态…" @retry="reloadDayEntries" />
          <p class="dashboard__habits-sub">今天 {{ habitCountsDerived.done }}/{{ habitCountsDerived.total }}</p>
          <ul v-if="visibleHabits.length" class="habit-rows lifeos-scroll" aria-label="习惯完成明细">
            <template v-for="item in visibleHabits" :key="item.habit_id">
            <li class="habit-row"
              :data-search-target="`habits:${item.habit_id}`"
              :class="{ 'habit-row--done': item.completed,
                'habit-row--rest': habitDerived.get(item.habit_id)?.offSchedule }">
              <HabitIconTile :icon="itemSettings('habit', item.habit_id).icon" :size="40" />
              <span class="habit-row__body" :title="`${displayName(item)} · ${habitDerived.get(item.habit_id)?.meta ?? ''}`">
                <span class="habit-row__name-line">
                  <strong class="habit-row__name">{{ displayName(item) }}</strong>
                  <span class="habit-row__streak">{{ habitDerived.get(item.habit_id)?.streakText }}</span>
                </span>
                <small class="habit-row__note">{{ habitDerived.get(item.habit_id)?.meta || item.rule.note || '每日习惯' }}<template v-if="scheduledById.get(item.habit_id) && scheduledById.get(item.habit_id)!.name !== item.rule.name"> · 已预约 {{ scheduledById.get(item.habit_id)!.effective_from }} 生效（原名「{{ item.rule.name }}」）</template></small>
              </span>
              <span v-if="modern && !serverDay(item.habit_id, date).known" class="habit-row__tag">{{ dayEntriesError ? '打卡状态未知' : '正在读取打卡状态' }}</span>
              <span v-else class="habit-row__tag" :class="`habit-row__tag--${habitDerived.get(item.habit_id)?.state}`">
                {{ STATE_TAGS[habitDerived.get(item.habit_id)?.state ?? 'none'] }}
              </span>
              <button type="button" class="habit-row__check"
                :class="{
                  'habit-row__check--done': item.completed,
                  'habit-row__check--expected': habitDerived.get(item.habit_id)?.state === 'expected',
                }"
                :aria-label="`打卡 ${displayName(item)}`" :aria-pressed="item.completed"
                :title="habitDerived.get(item.habit_id)?.state === 'expected'
                  ? '现在是预期完成，点一下确认做了'
                  : item.completed ? '已完成，点一下撤销' : '点一下就打卡'"
                :disabled="future"
                @click="toggleDashboardHabit(item)">
                <BaseIcon :icon="icons.check" :size="18" />
                <span v-if="habitDerived.get(item.habit_id)?.state === 'partial'
                  && itemSettings('habit', item.habit_id).frequency.type === 'daily'
                  && itemSettings('habit', item.habit_id).frequency.n > 1"
                  class="habit-row__plus" aria-hidden="true">+</span>
              </button>
              <span v-if="habitSyncing(item.habit_id)" class="habit-row__sync" role="status">同步中</span>
            </li>
            </template>
          </ul>
          <p v-else-if="date === appStore.today" class="dashboard__empty">还没有习惯。<RouterLink :to="{ path: '/habits', query: { create: '1' } }">新建习惯</RouterLink></p>
          <p v-else class="dashboard__empty">所选日没有习惯。</p>
          <RouterLink class="dashboard__more-link" to="/habits">查看全部习惯 →</RouterLink>
        </SectionCard>
        <SectionCard v-else-if="modern" title="今天的习惯" class="card dashboard__habits">
          <p v-if="future" class="dashboard__empty">未来日期还没有打卡记录。</p>
          <DataLoadNotice v-else :error="day.error.value" loading-text="正在加载今天的习惯…" @retry="day.retry()" />
        </SectionCard>
        <HabitSummary v-else-if="loadState?.ready && dailyRecord && categories"
          :habits="dailyRecord.habits" :is-today="appStore.isToday" :completion="categories.habits" class="card dashboard__habits" />
        <SectionCard v-else title="今天的习惯" class="card dashboard__habits">
          <DataLoadNotice :error="loadState?.error" loading-text="正在加载今天的习惯…" @retry="legacy?.loadRecord(appStore.currentDate)" />
        </SectionCard>
      </div>

      <!-- 右列：接下来计划 + 身体状态 -->
      <div class="dashboard__col">
        <SectionCard v-if="modern && summary" title="接下来计划" class="card dashboard__plans">
          <template #action><span v-if="independentStats" class="dashboard__count">{{ independentStats.done }} / {{ independentStats.total }}</span></template>
          <div class="plan-scroll lifeos-scroll">
            <p v-if="!arrangements" class="dashboard__empty">暂时看不到每日安排。</p>
            <ul v-else-if="arrangements.some(row => !planned?.some(task => task.id === row.task_id))" class="plan-rows" aria-label="每日安排">
              <li v-for="row in arrangements.filter(row => !planned?.some(task => task.id === row.task_id))" :key="String(row.id)" class="plan-row">
                <template v-if="typeof row.task_id === 'string'">
                  <time class="plan-row__time">{{ row.time || '--:--' }}</time>
                  <RouterLink class="plan-row__title" :to="taskLink(row.task_id)" :aria-label="arrangementTitle(row.task_id)">{{ arrangementTitle(row.task_id) }} ›</RouterLink>
                  <RouterLink v-if="canWriteF3 && openPlanned.has(row.task_id)" class="plan-row__go"
                    :to="taskLink(row.task_id, 'complete')" :aria-label="`前往完成 ${arrangementTitle(row.task_id)}`">前往完成</RouterLink>
                </template>
              </li>
            </ul>
            <p v-else-if="!arrangements.length" class="dashboard__empty">没有每日安排。</p>
            <p v-if="!planned" class="dashboard__empty">暂时看不到计划完成记录。</p>
            <ul v-else-if="planned.length" class="plan-rows" aria-label="计划执行事项">
              <li v-for="task in planned" :key="task.id" class="plan-row">
                <time class="plan-row__time">{{ arrangements?.find(row => row.task_id === task.id)?.time || '--:--' }}</time>
                <RouterLink class="plan-row__title" :to="taskLink(task.id)" :aria-label="task.title">{{ task.title }} ›</RouterLink>
                <RouterLink v-if="canWriteF3 && openPlanned.has(task.id)"
                  class="plan-row__go" :to="taskLink(task.id, 'complete')" :aria-label="`前往完成 ${task.title}`">前往完成</RouterLink>
              </li>
            </ul>
            <ul v-if="independentPlans.length" class="plan-rows" aria-label="独立计划">
              <li v-for="plan in independentPlans" :key="plan.id" class="plan-row">
                <time class="plan-row__time">{{ plan.time || '--:--' }}</time>
                <RouterLink class="plan-row__title" to="/plans" :aria-label="plan.title">{{ plan.title }} ›</RouterLink>
                <span class="dashboard__count">{{ plan.done ? '已完成' : '未完成' }}</span>
              </li>
            </ul>
            <p v-if="independentStats" class="overall__sub">任务安排 {{ arrangements?.length ?? '未知' }} 项 · 独立日程完成 {{ independentStats.done }} / {{ independentStats.total }}</p>
            <DataLoadNotice v-else :error="independent.getLoadError(date)" loading-text="正在读取独立日程…" @retry="independent.loadMonth(date)" />

            <div class="dashboard__due">
              <p class="dashboard__due-head">当日到期<span v-if="due" class="dashboard__count">{{ due.length }} 项到期</span></p>
              <p v-if="!due" class="dashboard__empty">暂时看不到到期事项。</p>
              <p v-else-if="!due.length" class="dashboard__empty">没有到期事项。</p>
              <template v-else>
                <ul class="plan-rows" aria-label="到期事项">
                  <li v-for="task in due" :key="task.id" class="plan-row">
                    <time class="plan-row__time plan-row__time--due">到期</time>
                    <RouterLink class="plan-row__title" :to="taskLink(task.id)" :aria-label="task.title">{{ task.title }} ›</RouterLink>
                    <RouterLink v-if="canWriteF3 && task.life !== 'archived' && task.outcome === 'open' && !planned?.some(row => row.id === task.id)"
                      class="plan-row__go" :to="taskLink(task.id, 'complete')" :aria-label="`前往完成 ${task.title}`">前往完成</RouterLink>
                  </li>
                </ul>
                <p class="overall__sub">只是这天到期的任务，不算进计划完成率。</p>
              </template>
              <RouterLink class="dashboard__more-link" to="/tasks">进入任务列表 →</RouterLink>
            </div>
          </div>
        </SectionCard>
        <SectionCard v-else-if="modern" title="接下来计划" class="card dashboard__plans">
          <p v-if="future" class="dashboard__empty">未来日期的安排可在每日计划中查看。</p>
          <DataLoadNotice v-else :error="day.error.value" loading-text="正在加载接下来计划…" @retry="day.retry()" />
        </SectionCard>
        <template v-else-if="loadState?.ready && dailyRecord && categories">
          <PlanSummary :plans="dailyRecord.plans" :is-today="appStore.isToday" class="card dashboard__plans" />
          <TaskSummary :tasks="dailyRecord.tasks" :is-today="appStore.isToday" class="card" />
        </template>
        <SectionCard v-else title="接下来计划" class="card dashboard__plans">
          <DataLoadNotice :error="loadState?.error" loading-text="正在加载接下来计划…" @retry="legacy?.loadRecord(appStore.currentDate)" />
        </SectionCard>

        <section class="card body-card" aria-label="身体状态">
          <header class="body-card__head">
            <h3>身体状态</h3>
            <span class="dashboard__count">未接通</span>
          </header>
          <div class="body-card__grid">
            <div class="body-tile"><span class="body-tile__label">睡眠</span><strong class="body-tile__value">—</strong><small>未接通</small></div>
            <div class="body-tile"><span class="body-tile__label">步数</span><strong class="body-tile__value">—</strong><small>未接通</small></div>
            <div class="body-tile"><span class="body-tile__label">心率</span><strong class="body-tile__value">—</strong><small>未接通</small></div>
          </div>
          <p class="overall__sub">网页版还没连上手环，连上后这里显示记录。</p>
          <RouterLink class="dashboard__more-link" to="/health">查看健康数据 →</RouterLink>
        </section>

        <details v-if="modern && completed?.length" class="card dashboard__completed">
          <summary>实际完成记录</summary>
          <ul aria-label="实际完成事件">
            <li v-for="event in completed" :key="String(event.event_id)">{{ event.title ?? event.task_id }}</li>
          </ul>
        </details>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dashboard { display: flex; flex-direction: column; gap: 16px; min-height: 0; font-size: 14.5px; }
@media (min-width: 1241px) {
  /* 桌面一屏：整页不滚动，滚动只发生在各卡内部 */
  .dashboard { flex: 1; min-height: 0; overflow: hidden; }
  .dashboard__cols { flex: 1; min-height: 0; }
  .dashboard__col { min-height: 0; }
  .dashboard__brief, .dashboard__habits, .dashboard__plans { flex: 1; min-height: 0; }
}
@media (min-width: 769px) and (max-width: 1240px) {
  .dashboard { flex: 1; overflow-y: auto; scrollbar-width: thin; scrollbar-color: rgba(var(--color-primary-rgb),.45) transparent; padding-inline-end: 4px; }
  .dashboard::-webkit-scrollbar { width: 6px; }
  .dashboard::-webkit-scrollbar-thumb { border-radius: 99px; background: rgba(var(--color-primary-rgb),.40); }
}
.dashboard__cols {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1.25fr) minmax(0, 1fr);
  gap: 16px;
  align-items: stretch;
}
.dashboard__col { display: flex; flex-direction: column; gap: 16px; min-width: 0; min-height: 0; }

/* 模拟器卡片规格：白底 1px 描边 圆角16 padding18 极淡阴影 标题15粗 */
.card, .dashboard :deep(.panel) {
  padding: 18px;
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: 18px;
  box-shadow: 0 1px 3px rgba(16, 24, 40, 0.04);
}
.dashboard :deep(.panel-head) { margin-bottom: 12px; flex-wrap: wrap; }
.dashboard :deep(.panel-title) { font-size: 15px; font-weight: 700; }
.card__label { color: var(--color-text-secondary); font-size: 13px; }
.dashboard__count {
  padding: 3px 10px; border-radius: var(--radius-pill);
  background: var(--color-surface-3); color: var(--color-text-secondary);
  font-size: var(--font-size-xs); white-space: nowrap;
}
.dashboard__empty { color: var(--color-text-secondary); font-size: 13.5px; }
.dashboard__more-link { display: inline-block; margin-top: 10px; color: var(--color-primary-deep); font-size: 13.5px; font-weight: 600; }
.dashboard__more-link:hover { text-decoration: underline; }

/* 进度环 */
.overall { display: flex; align-items: center; gap: 18px; }
.overall--notice { min-height: 140px; }
.ring { position: relative; flex: 0 0 104px; width: 104px; height: 104px; }
.ring svg { width: 104px; height: 104px; transform: rotate(-90deg); }
.ring__track { fill: none; stroke: var(--color-surface-3); stroke-width: 10; }
.ring__expected {
  fill: none; stroke: var(--color-primary); stroke-opacity: .32; stroke-width: 10;
  transition: stroke-dasharray 900ms var(--motion-ease), stroke-dashoffset 900ms var(--motion-ease);
}
.ring__bar {
  fill: none; stroke: var(--color-primary); stroke-width: 10; stroke-linecap: round;
  stroke-dasharray: 289;
  transition: stroke-dashoffset 900ms var(--motion-ease);
  animation: ring-in 900ms var(--motion-ease);
}
@keyframes ring-in { from { stroke-dashoffset: 289; } }
.ring__value {
  position: absolute; inset: 0; display: grid; place-items: center;
  font-size: 24px; font-weight: 700; font-variant-numeric: tabular-nums;
}
.overall__stats { display: grid; gap: 3px; min-width: 0; }
.overall__value { font-size: 26px; line-height: 1.15; font-variant-numeric: tabular-nums; }
.overall__sub { color: var(--color-text-secondary); font-size: var(--font-size-xs); overflow-wrap: anywhere; }
.overall__cats { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 2px 10px; white-space: nowrap; padding: 0; margin: 6px 0 0; list-style: none; color: var(--color-text-secondary); font-size: 13px; }
.overall__cats li { display: inline-flex; align-items: center; gap: 5px; }
.dot { width: 8px; height: 8px; border-radius: 50%; }
.dot--green { background: var(--color-primary); }
.dot--blue { background: var(--color-blue); }
.dot--amber { background: var(--color-amber); }
.overall__unit { font-size: 13px; font-weight: 400; color: var(--color-text-secondary); }
.dot--expected { width: 10px; height: 10px; border: 1.5px dashed var(--color-primary); background: var(--color-primary-soft); box-sizing: border-box; }
.overall__exp-zero { opacity: .45; }

/* 简报：左列内滚 */
.dashboard__brief { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }

/* 习惯：中列整列内滚 */
.dashboard__habits { display: flex; flex-direction: column; min-height: 0; }
.dashboard__habits-sub { margin-bottom: 10px; color: var(--color-text-secondary); font-size: 13px; }
.habit-rows {
  display: grid; gap: 8px; align-content: start;
  flex: 1 1 auto; min-height: 0; max-height: 100%;
  overflow-y: auto; overscroll-behavior: contain;
  padding: 2px 6px 2px 2px; margin: 0; list-style: none;
}
.habit-row--rest { background: var(--color-surface-2); }
.habit-row {
  display: flex; align-items: center; gap: 12px;
  padding: 10px 12px;
  border: 1px solid var(--color-line-soft); border-radius: 14px;
  background: var(--color-surface);
  transition: border-color var(--motion-fast) var(--motion-ease), background var(--motion-fast) var(--motion-ease);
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
  color: var(--color-text-muted); background: var(--color-surface);
  transition: border-color var(--motion-fast) var(--motion-ease), color var(--motion-fast) var(--motion-ease);
}
.habit-row__check:hover { border-color: var(--color-primary); color: var(--color-primary-deep); }
.habit-row__check--done { border-color: var(--color-success); background: var(--color-success); color: var(--color-on-primary); }

/* 计划：时间列 */
.dashboard__plans { display: flex; flex-direction: column; min-height: 0; }
.plan-scroll { flex: 1; min-height: 0; overflow-y: auto; padding-inline-end: 2px; }
.plan-rows { display: grid; gap: 4px; padding: 0; margin: 0; list-style: none; }
.plan-row {
  display: flex; align-items: center; gap: 12px;
  padding: 8px 10px; border-radius: 12px;
}
.plan-row:hover { background: var(--color-surface-2); }
.plan-row__time {
  flex: 0 0 46px; color: var(--color-primary-deep);
  font-size: 13.5px; font-weight: 600; font-variant-numeric: tabular-nums;
}
.plan-row__time--due { color: var(--color-amber-deep); }
.plan-row__title { flex: 1; min-width: 0; color: inherit; overflow-wrap: anywhere; }
.plan-row__title:hover { color: var(--color-primary-deep); }
.plan-row__go { flex-shrink: 0; color: var(--color-primary-deep); font-size: 13px; font-weight: 600; }
.dashboard__due { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--color-line-soft); }
.dashboard__due-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; font-size: 14px; font-weight: 700; }
.dashboard__completed summary { cursor: pointer; font-size: 14px; font-weight: 600; color: var(--color-text-secondary); }
.dashboard__completed ul { padding: 8px 0 0 18px; margin: 0; color: var(--color-text-secondary); font-size: 13.5px; }

/* 身体状态三小卡（未接通，不造假数字） */
.body-card__head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.body-card__head h3 { font-size: 15px; font-weight: 700; }
.body-card__grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 10px; }
.body-tile {
  display: grid; gap: 2px; justify-items: center; padding: 12px 6px;
  border: 1px dashed var(--color-line-strong); border-radius: 14px;
  background: var(--color-surface-2); color: var(--color-text-secondary);
}
.body-tile__label { font-size: 12.5px; }
.body-tile__value { font-size: 20px; line-height: 1.2; color: var(--color-text-muted); }
.body-tile small { font-size: var(--font-size-xs); }

@media (max-width: 1240px) {
  .dashboard__cols { grid-template-columns: minmax(0, 1.05fr) minmax(0, 1.25fr); }
  .dashboard__col:last-child { grid-column: 1 / -1; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
}
@media (max-width: 860px) {
  .dashboard__cols, .dashboard__col:last-child { grid-template-columns: minmax(0, 1fr); }
  .habit-rows { max-height: 420px; flex: none; }
  .plan-scroll { max-height: 420px; flex: none; }
}
@media (prefers-reduced-motion: reduce) {
  .ring__expected {
  fill: none; stroke: var(--color-primary); stroke-opacity: .32; stroke-width: 10;
  transition: stroke-dasharray 900ms var(--motion-ease), stroke-dashoffset 900ms var(--motion-ease);
}
.ring__bar { animation: none; transition: none; }
}

/* 2026-12-20 同步：进度环正圆、习惯行防拉伸 */
.ring { aspect-ratio: 1 / 1; max-width: 44%; }
.ring svg { display: block; width: 100%; height: 100%; aspect-ratio: 1 / 1; }
.dashboard__habits { container-type: inline-size; }
.habit-row {
  display: grid; grid-template-columns: 40px minmax(0, 1fr) auto auto; gap: 12px;
}
.habit-row__body { display: grid; gap: 1px; min-width: 0; }
.habit-row__name-line {
  display: flex; align-items: center; gap: 8px; min-width: 0;
  line-height: 22px; min-height: 22px;
}
.habit-row__name {
  flex: 0 1 auto; min-width: 0; max-width: min(62%, 15em);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 22px;
}
.habit-row__streak {
  flex: 0 0 auto; line-height: 22px; font-size: 12px; font-weight: 600;
  padding: 0 9px; border-radius: var(--radius-pill);
  background: var(--color-amber-soft); color: var(--color-amber-deep);
  font-variant-numeric: tabular-nums;
}
.habit-row__note {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 18px;
}
.habit-row__tag { line-height: 18px; white-space: nowrap; }
.habit-row__tag--done { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.habit-row__tag--expected {
  border: 1.5px dashed var(--color-primary); background: transparent; color: var(--color-primary-deep);
}
.habit-row__tag--extra { background: var(--color-amber-soft); color: var(--color-amber-deep); }
.habit-row__tag--missed { background: var(--color-danger-soft); color: var(--color-danger-deep); }
.habit-row__tag--partial { background: var(--color-blue-soft); color: var(--color-blue-deep); }
.habit-row__tag--rest, .habit-row__tag--none, .habit-row__tag--skipped {
  background: var(--color-surface-3); color: var(--color-text-secondary);
}
.habit-row__check {
  position: relative; flex: 0 0 44px; width: 44px; height: 44px; cursor: pointer;
  font: inherit;
}
.habit-row__check--expected {
  border-style: dashed; border-color: var(--color-primary); color: var(--color-primary);
  background: transparent;
}
.habit-row__check:disabled { cursor: default; opacity: .55; }
.habit-row__plus {
  position: absolute; right: -3px; top: -3px; width: 16px; height: 16px;
  border-radius: 50%; background: var(--color-amber); color: #fff;
  font-size: 12px; line-height: 16px; font-weight: 700; text-align: center;
}
.plan-row__title {
  max-width: min(100%, 28em); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
@container (max-width: 400px) {
  .habit-row { gap: 10px; grid-template-columns: 36px minmax(0, 1fr) auto auto; }
  .habit-row__name { max-width: 58%; }
  .habit-row__tag { padding: 2px 7px; }
}
@container (max-width: 330px) {
  .habit-row { gap: 8px; grid-template-columns: 32px minmax(0, 1fr) auto; }
  .habit-row__tag { display: none; }
  .habit-row__name { max-width: 52%; }
  .habit-row__name-line { gap: 6px; }
}
.habit-row__sync { margin-left: 6px; font-size: 12px; color: var(--color-text-secondary); }
.habit-queue-attention { margin: 8px 0; padding-left: 18px; font-size: 13px; }
</style>
