<script setup lang="ts">
import BaseProgress from '@/components/common/BaseProgress.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useDailyRecord } from '@/composables/useDailyRecord'
import type { DailyRecord } from '@/types'
import { isValidDateString } from '@/utils/date'
import { canWriteF3, f3Mode } from '@/config/api'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import SectionCard from '@/components/common/SectionCard.vue'
import WelcomeBanner from '@/components/dashboard/WelcomeBanner.vue'
import HabitSummary from '@/components/dashboard/HabitSummary.vue'
import PlanSummary from '@/components/dashboard/PlanSummary.vue'
import TaskSummary from '@/components/dashboard/TaskSummary.vue'
import DailyBriefCard from '@/components/dashboard/DailyBriefCard.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { usePlansStore } from '@/stores/plans'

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
const doneHabits = computed(() => summary.value?.habits.items.filter(item => item.completed).map(item => item.rule.name) ?? [])
const welcomeDescription = computed(() => {
  const counts = summary.value?.task_plan
  if (counts?.total != null && counts.done != null) return `所选工作日有 ${counts.total} 项计划执行任务，已完成 ${counts.done} 项。`
  if (overall.value?.total) return `所选工作日已完成 ${overall.value.done} / ${overall.value.total} 项。`
  return undefined
})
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
</script>

<template>
  <div class="dashboard">
    <div class="dashboard__hero">
      <WelcomeBanner
        :user-name="auth.nickname || appStore.displayName"
        :date="appStore.currentDate"
        :description="welcomeDescription"
      >
        <RouterLink class="btn btn--primary dashboard__daily-link" :to="{ name:'plans', query: modern ? { date } : undefined }">查看每日计划</RouterLink>
      </WelcomeBanner>
      <section v-if="modern && summary" class="overall overall--modern" aria-label="当日任务统计">
        <p class="overall__label">计划执行</p>
        <div class="overall__modern">
          <div>
            <template v-if="summary.task_plan.total !== null && summary.task_plan.done !== null">
              <strong class="overall__value">{{ summary.task_plan.done }} / {{ summary.task_plan.total }}</strong>
              <p class="overall__sub" data-testid="dashboard-plan-completion">{{ summary.task_plan.done }} / {{ summary.task_plan.total }} 项已完成</p>
            </template>
            <p v-else data-testid="dashboard-plan-completion">当日计划完成率未知。</p>
            <p v-if="summary.task_plan.unknown_count">{{ summary.task_plan.unknown_count }} 项完成时间未知。</p>
          </div>
          <div>
            <strong class="overall__actual" data-testid="dashboard-actual-completion">实际完成 {{ summary.actual_completion_count.knowledge === 'known'
              ? summary.actual_completion_count.value + ' 项' : '未知（已记录 ' + summary.recorded_task_completions + ' 次）' }}</strong>
            <p class="overall__sub">按实际完成日记录</p>
          </div>
        </div>
        <p class="overall__sub">按计划执行日或实际安排纳入，同一任务只计一次。</p>
      </section>
      <template v-else-if="modern">
        <p v-if="future">未来日期没有完成统计。</p>
        <DataLoadNotice v-else :error="day.error.value" loading-text="正在加载当日统计…" @retry="day.retry()" />
      </template>
      <section v-else-if="loadState?.ready && overall && categories" class="overall">
        <p class="overall__label">{{ overallLabel }}</p>
        <div class="overall__row">
          <strong class="overall__value">{{ overall.rate }}%</strong>
          <div class="overall__detail">
            <BaseProgress :percent="overall.rate" :label="overallLabel" />
            <p class="overall__sub">{{ overall.done }} / {{ overall.total }} 项已完成</p>
          </div>
        </div>
        <ul class="overall__cats">
          <li><span class="dot dot--green" />习惯 {{ categories.habits.rate === null ? '无应做习惯' : `${categories.habits.done}/${categories.habits.total}` }}</li>
          <li><span class="dot dot--blue" />计划 {{ categories.plans.done }}/{{ categories.plans.total }}</li>
          <li><span class="dot dot--amber" />任务 {{ categories.tasks.done }}/{{ categories.tasks.total }}</li>
        </ul>
      </section>
      <DataLoadNotice v-else :error="loadState?.error" loading-text="正在加载当日记录…" @retry="legacy?.loadRecord(appStore.currentDate)" />
    </div>

    <div v-if="modern" class="dashboard__section">
      <header v-if="summary"><h2>所选日记录</h2><p>任务执行、到期事项与习惯打卡分别统计</p></header>
      <div v-if="summary" class="dashboard__grid">
      <SectionCard title="习惯打卡" class="dashboard__card dashboard__card--habits">
        <template #action>
          <span class="dashboard__count" data-testid="dashboard-habit-completion">{{ summary.habits.completion.done }} / {{ summary.habits.completion.total }} 项已完成</span>
        </template>
        <div class="dashboard__entry">
          <span class="dashboard__icon"><BaseIcon symbol-id="icon-check" :size="20" /></span>
          <div>
            <strong>{{ doneHabits.length ? '已打卡 · ' + doneHabits.join('、') : '所选日还没有打卡' }}</strong>
            <p>已打卡 {{ summary.habits.completion.done }} 项 · 待打卡 {{ summary.habits.completion.total - summary.habits.completion.done }} 项</p>
          </div>
        </div>
        <RouterLink class="btn dashboard__outline" to="/habits">查看习惯</RouterLink>
        <details v-if="summary.habits.items.length">
          <summary>打卡明细</summary>
          <ul aria-label="习惯完成明细">
            <li v-for="item in summary.habits.items" :key="item.habit_id">{{ item.rule.name }} · {{ item.completed ? '已打卡' : '未打卡' }}</li>
          </ul>
        </details>
      </SectionCard>
      <SectionCard title="独立日程与任务安排" class="dashboard__card dashboard__card--schedule">
        <template #action><span v-if="independentStats" class="dashboard__count">{{ independentStats.done }} / {{ independentStats.total }}</span></template>
        <div class="dashboard__entry">
          <span class="dashboard__icon"><BaseIcon symbol-id="icon-calendar" :size="20" /></span>
          <div>
            <p v-if="!arrangements">每日安排未知。</p>
            <ul v-else-if="arrangements.some(row => !planned?.some(task => task.id === row.task_id))" aria-label="每日安排">
              <li v-for="row in arrangements.filter(row => !planned?.some(task => task.id === row.task_id))" :key="String(row.id)">
                <template v-if="typeof row.task_id === 'string'">
                  <RouterLink :to="taskLink(row.task_id)" :aria-label="arrangementTitle(row.task_id)">{{ row.time ? row.time + ' · ' : '' }}{{ arrangementTitle(row.task_id) }} ›</RouterLink>
                  <RouterLink v-if="canWriteF3 && openPlanned.has(row.task_id)" class="task-entry"
                    :to="taskLink(row.task_id, 'complete')" :aria-label="`前往完成 ${arrangementTitle(row.task_id)}`">前往完成</RouterLink>
                </template>
              </li>
            </ul>
            <p v-else-if="!arrangements.length">没有每日安排。</p>
            <p v-if="!planned">计划执行记录未知。</p>
            <ul v-else-if="planned.length" aria-label="计划执行事项">
              <li v-for="task in planned" :key="task.id">
                <RouterLink :to="taskLink(task.id)" :aria-label="task.title">{{ arrangements?.find(row => row.task_id === task.id)?.time
                  ? arrangements.find(row => row.task_id === task.id)?.time + ' · ' : '' }}{{ task.title }} ›</RouterLink>
                <RouterLink v-if="canWriteF3 && openPlanned.has(task.id)"
                  class="task-entry" :to="taskLink(task.id, 'complete')" :aria-label="`前往完成 ${task.title}`">前往完成</RouterLink>
              </li>
            </ul>
            <p v-if="independentStats">任务安排 {{ arrangements?.length ?? '未知' }} 项 · 独立日程完成 {{ independentStats.done }} / {{ independentStats.total }}</p>
            <DataLoadNotice v-else :error="independent.getLoadError(date)" loading-text="正在读取独立日程…" @retry="independent.loadMonth(date)" />
          </div>
        </div>
      </SectionCard>
      </div>
      <div class="dashboard__grid" :class="{ 'dashboard__grid--split': summary }">
      <SectionCard v-if="summary" title="当日到期" class="dashboard__card dashboard__card--due">
        <template #action><span v-if="due" class="dashboard__count">{{ due.length }} 项到期</span></template>
        <p v-if="!due">到期事项未知。</p>
        <p v-else-if="!due.length">没有到期事项。</p>
        <div v-else class="dashboard__entry">
          <span class="dashboard__icon"><BaseIcon symbol-id="icon-calendarrili" :size="20" /></span>
          <div>
            <ul aria-label="到期事项">
              <li v-for="task in due" :key="task.id">
                <RouterLink :to="taskLink(task.id)" :aria-label="task.title">{{ task.title }} ›</RouterLink>
                <RouterLink v-if="canWriteF3 && task.life !== 'archived' && task.outcome === 'open' && !planned?.some(row => row.id === task.id)"
                  class="task-entry" :to="taskLink(task.id, 'complete')" :aria-label="`前往完成 ${task.title}`">前往完成</RouterLink>
              </li>
            </ul>
            <p>仅到期的任务不计入当天的计划完成率。</p>
          </div>
        </div>
        <RouterLink class="dashboard__tasks-link" to="/tasks">进入任务列表 →</RouterLink>
      </SectionCard>
      <DailyBriefCard class="dashboard__brief dashboard__brief--compact" compact />
      </div>
      <details v-if="completed?.length">
        <summary>实际完成记录</summary>
        <ul aria-label="实际完成事件">
          <li v-for="event in completed" :key="String(event.event_id)">{{ event.title ?? event.task_id }}</li>
        </ul>
      </details>
    </div>
    <div v-else-if="!modern && loadState?.ready && dailyRecord && categories" class="dashboard__grid">
      <HabitSummary :habits="dailyRecord.habits" :is-today="appStore.isToday" :completion="categories.habits" />
      <PlanSummary :plans="dailyRecord.plans" :is-today="appStore.isToday" />
      <TaskSummary :tasks="dailyRecord.tasks" :is-today="appStore.isToday" />
    </div>
    <DailyBriefCard v-if="!modern" class="dashboard__brief" />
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
  grid-template-columns: minmax(0, 1.72fr) minmax(0, 1fr);
  gap: var(--space-4);
}

.overall {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: var(--space-3);
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-lg);
}

.overall--modern {
  gap: var(--space-2);
  padding-block: var(--space-4);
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
  color: var(--color-text-secondary);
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
.dashboard__section { display: grid; gap: 16px; margin-top: 12px; }
.dashboard__section header h2 { font-size: 19px; }
.dashboard__section header p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.dashboard__grid--split { grid-template-columns: minmax(0, 1.72fr) minmax(0, 1fr); }
.dashboard__card { min-height: 196px; padding: 18px 20px; border-radius: var(--radius-lg); box-shadow: none; }
.dashboard__card :deep(.panel-head) { min-height: 36px; padding-bottom: 13px; border-bottom: 1px solid var(--color-line); }
.dashboard__card :deep(.panel-title)::before { content: ''; display: inline-block; width: 9px; height: 9px; margin-right: 11px; vertical-align: 2px; border-radius: 50%; background: var(--color-success); }
.dashboard__card--schedule :deep(.panel-title)::before { background: var(--color-blue); }
.dashboard__card--due :deep(.panel-title)::before { background: var(--color-amber); }
.dashboard__count { padding: 4px 12px; border-radius: var(--radius-pill); background: var(--color-surface-3); color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.dashboard__entry { display: flex; align-items: flex-start; gap: 14px; margin: 18px 2px; }
.dashboard__entry p { margin-top: 3px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.dashboard__entry a, .dashboard__tasks-link { color: var(--color-primary-deep); font-weight: 600; }
.dashboard__icon { display: grid; place-items: center; flex: 0 0 44px; height: 44px; border-radius: 12px; background: var(--color-primary-soft); color: var(--color-success); }
.dashboard__card--schedule .dashboard__icon { background: var(--color-blue-soft); color: var(--color-blue); }
.dashboard__card--due .dashboard__icon { background: var(--color-amber-soft); color: var(--color-amber); }
.dashboard__outline { min-width: 136px; border: 1px solid var(--color-line); }
.dashboard__daily-link { min-width: min(191px, 100%); }
.dashboard__tasks-link { display: block; text-align: end; }
.overall__modern { display: grid; grid-template-columns: 1fr 1fr; align-items: center; gap: 12px; }
.overall__actual { display: block; font-size: var(--font-size-lg); line-height: 1.25; }
.dashboard__section ul { list-style: none; padding: 0; }
.dashboard__section details summary { color: var(--color-text-secondary); cursor: pointer; }
.dashboard__card details { display: inline-block; margin-inline-start: 14px; font-size: var(--font-size-sm); }
.task-entry { margin-inline-start: 0.75rem; }
.dashboard__grid li { overflow-wrap: anywhere; }

@media (max-width: 900px) {
  .dashboard__hero {
    grid-template-columns: minmax(0, 1fr);
  }

  .dashboard__grid, .dashboard__grid--split {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
