<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import SkyCard from '@/mobile/parts/SkyCard.vue'
import WeekStrip from '@/mobile/parts/WeekStrip.vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { useDailyRecord } from '@/composables/useDailyRecord'
import { useDailyBrief } from '@/composables/useDailyBrief'
import { useDelayedFlag } from '@/mobile/delayed'
import { f3Mode } from '@/config/api'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { futurePromptMutedOn, habitIcon, habitRemind, muteFuturePrompt, settingsVersion, shownName } from '@/mobile/profile'
import { habitIconList } from '@/mobile/icons'
import { badgeFor, queueItems } from '@/mobile/offline'
import {
  bumpProgress, clearDayMarks, habitOverlay, planOverlay, removeEntity, rowExpect,
  setHabitCompleted, setPlanDone, setProgress, setSkipMark, taskOverlay, toggleMissedMark,
} from '@/mobile/actions'
import { expectPreStep, summarizeExpect } from '@/mobile/logic'
import { pageError, reportError, showUndo } from '@/mobile/feedback'
import type { DateString } from '@/types'
import { loadWeather, weather, weatherTip } from '@/mobile/weather'

const app = useAppStore()
const auth = useAuthStore()
const habits = useHabitsStore()
const plans = usePlansStore()
const tasks = useTasksStore()
const router = useRouter()
const modern = f3Mode !== 'legacy'
const legacy = modern ? undefined : useDailyRecord()
const brief = useDailyBrief()
const workspace = useVersionedWorkspace()
const day = useWorkspaceQuery(() => modern && app.currentDate <= app.today ? app.currentDate : '', () => workspace.dailySummary(app.currentDate))
const openBrief = ref(false)
const editor = ref<'habit' | 'plan' | ''>('')
const habitId = ref<string>()
const planId = ref<string>()
const futurePrompt = ref<{ id: string; title: string; muteToday: boolean } | null>(null)
const name = computed(() => shownName(auth.nickname))
onMounted(() => { void loadWeather() })
const dayWeather = computed(() => weather.value?.days.find((d) => d.date === app.currentDate))
const skyScene = computed(() => app.currentDate < app.today ? '' : (dayWeather.value?.scene ?? ''))
const skyTitle = computed(() => {
  if (app.currentDate < app.today) return '那天过得怎么样'
  if (app.currentDate > app.today && dayWeather.value)
    return `${dayWeather.value.label}  ${dayWeather.value.low}–${dayWeather.value.high}°C`
  return ''
})
const skySub = computed(() => {
  if (app.currentDate < app.today) return '回头看看，也是一种前进'
  if (app.currentDate > app.today && dayWeather.value) {
    const week = ['周日','周一','周二','周三','周四','周五','周六'][new Date(`${app.currentDate}T00:00:00`).getDay()]
    return `${week} · ${weatherTip(dayWeather.value.scene)}`
  }
  if (app.currentDate === app.today && weather.value && weather.value.currentTemp !== null)
    return `${weather.value.city} ${weather.value.currentTemp}°C · ${weather.value.currentLabel}`
  return ''
})
const loading = computed(() => modern
  ? app.currentDate <= app.today && !day.data.value && !day.error.value
  : Boolean(legacy && !legacy.getLoadState(app.currentDate).ready && !legacy.getLoadState(app.currentDate).error))
const skeleton = useDelayedFlag(() => loading.value)
const record = computed(() => legacy?.getDailyRecord(app.currentDate))
const pendingHabits = computed(() => queueItems.value.filter((item) => item.type === 'habit-save' && !item.payload.habitId))
const progress = computed(() => {
  const listed = habitRows.value
  const stored = habits.getDailySummary(app.currentDate)
  const habitSummary = summarizeExpect(listed.map((habit) => habit.expect.state))
  const habitDone = listed.length ? habitSummary.actual : stored.done
  const habitTotal = listed.length ? habitSummary.total : stored.total
  const planSummary = summarizeExpect(planRows.value.map((plan) => plan.expect.state))
  const planDone = planSummary.actual
  const planTotal = planSummary.total
  const taskPlan = modern ? day.data.value?.task_plan : undefined
  const taskDone = taskPlan?.done ?? 0
  const taskTotal = taskPlan?.total ?? 0
  if (!modern && legacy) return legacy.getLiveCompletion(app.currentDate)
  const done = habitDone + planDone + taskDone
  const total = habitTotal + planTotal + taskTotal + pendingHabits.value.length
  return { done, total, rate: total ? Math.round(done / total * 100) : 0 }
})
const habitRows = computed(() => {
  void settingsVersion.value
  return (record.value?.habits ?? day.data.value?.habits.items.map((item) => ({
    id: item.habit_id, name: item.rule.name, note: item.rule.note ?? undefined, completed: item.completed, streak: item.streak,
  })) ?? []).map((habit) => {
    const completed = habitOverlay(habit.id, app.currentDate, habit.completed)
    return { ...habit, completed, expect: rowExpect('habit', habit.id, app.currentDate, app.today, completed) }
  })
})
const planRows = computed(() => {
  void settingsVersion.value
  return plans.getPlansByDate(app.currentDate).map((plan) => {
    const done = planOverlay(plan.id, plan.done)
    return { ...plan, done, expect: rowExpect('plan', plan.id, app.currentDate, app.today, done) }
  })
})
const habitStat = computed(() => {
  const listed = habitRows.value
  if (listed.length) {
    const summary = summarizeExpect(listed.map((habit) => habit.expect.state))
    return { done: summary.actual, total: summary.total, expected: summary.expected }
  }
  const stored = habits.getDailySummary(app.currentDate)
  return { done: stored.done, total: stored.total, expected: 0 }
})
const planStat = computed(() => {
  const task = modern ? day.data.value?.task_plan : undefined
  const summary = summarizeExpect(planRows.value.map((plan) => plan.expect.state))
  return {
    done: summary.actual + (task?.done ?? 0),
    total: summary.total + (task?.total ?? 0),
    expected: summary.expected,
  }
})
const dayLabel = computed(() => app.isToday ? '今天' : `${Number(app.currentDate.slice(5, 7))} 月 ${Number(app.currentDate.slice(-2))} 日`)
const briefItems = computed(() => brief.state.value.kind === 'response' && brief.state.value.brief.status === 'ready' ? brief.state.value.brief.items : [])
function glyphTint(habitId: string) {
  const tint = habitIconList.find((item) => item.id === habitIcon(habitId))?.tint
  return tint === 'green' ? undefined : tint
}
const briefLead = computed(() => {
  const state = brief.state.value
  if (state.kind !== 'response' || state.brief.status !== 'ready') return '今天的简报还在准备。'
  return state.brief.items[0]?.summary || state.brief.items[0]?.title || '今天的简报还在准备。'
})
const dueRows = computed(() => {
  if (modern) return (day.data.value?.due_tasks ?? []).flatMap((row) => typeof row.id === 'string' && typeof row.title === 'string'
    ? [{ id: row.id, title: row.title, done: taskOverlay(row.id, row.outcome === 'completed') }] : [])
  return (record.value?.tasks ?? []).filter((task) => task.status !== 'done' || taskOverlay(task.id, true)).map((task) => ({
    id: task.id, title: task.title, done: taskOverlay(task.id, task.status === 'done'), task,
  }))
})

function select(date: DateString) {
  if (date === app.today) app.goToToday()
  else app.setCurrentDate(date)
}
type HabitRow = (typeof habitRows.value)[number]
type PlanRow = (typeof planRows.value)[number]

async function setHabitActual(habit: HabitRow, completed: boolean) {
  if (completed) clearDayMarks('habit', habit.id, app.currentDate)
  const state = await setHabitCompleted(habit.id, app.currentDate, completed, habit.completed)
  if (state !== 'cleared') {
    showUndo(
      state === 'queued' ? '已记在本机，联网后同步' : completed ? '已打卡' : '已取消打卡',
      () => setHabitCompleted(habit.id, app.currentDate, habit.completed, completed),
    )
  }
}

async function tapHabit(habit: HabitRow) {
  const { state, settings } = habit.expect
  try {
    if (app.currentDate > app.today) {
      if (state === 'pending-expect') { setSkipMark('habit', habit.id, app.currentDate, true); return }
      if (state === 'skipped') { setSkipMark('habit', habit.id, app.currentDate, false); return }
      pageError.value = '不能为未来日期打卡'
      return
    }
    if (state === 'expected') { toggleMissedMark('habit', habit.id, app.currentDate); return }
    if (state === 'missed' && settings.expectMode !== 'manual') { toggleMissedMark('habit', habit.id, app.currentDate); return }
    if (state === 'skipped') { setSkipMark('habit', habit.id, app.currentDate, false); return }
    await setHabitActual(habit, !habit.completed)
  } catch (error) { reportError(error) }
}

async function swipeHabit(habit: HabitRow) {
  if (app.currentDate > app.today) { pageError.value = '不能为未来日期打卡'; return }
  try {
    if (habit.expect.settings.multi && !habit.completed) {
      setProgress('habit', habit.id, app.currentDate, habit.expect.settings.dailyTarget)
    }
    await setHabitActual(habit, !habit.completed)
  } catch (error) { reportError(error) }
}

async function bumpHabit(habit: HabitRow, direction: 1 | -1) {
  const { settings } = habit.expect
  const next = bumpProgress('habit', habit.id, app.currentDate, direction * expectPreStep(settings.dailyTarget))
  try {
    if (next >= settings.dailyTarget && !habit.completed && app.currentDate <= app.today) await setHabitActual(habit, true)
    else if (next < settings.dailyTarget && habit.completed) await setHabitActual(habit, false)
  } catch (error) { reportError(error) }
}

async function setPlanActual(plan: PlanRow, done: boolean) {
  if (done) clearDayMarks('plan', plan.id, app.currentDate)
  const state = await setPlanDone(plan.id, done)
  if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : done ? '已完成' : '已标为未完成', () => setPlanDone(plan.id, plan.done))
}

async function tapPlan(plan: PlanRow) {
  const { state, settings } = plan.expect
  try {
    if (app.currentDate > app.today && state === 'pending-expect') { setSkipMark('plan', plan.id, app.currentDate, true); return }
    if (state === 'skipped') { setSkipMark('plan', plan.id, app.currentDate, false); return }
    if (state === 'expected') { toggleMissedMark('plan', plan.id, app.currentDate); return }
    if (state === 'missed' && settings.expectMode !== 'manual') { toggleMissedMark('plan', plan.id, app.currentDate); return }
    if (app.currentDate > app.today && !plan.done && futurePromptMutedOn.value !== app.today) {
      futurePrompt.value = { id: plan.id, title: plan.title, muteToday: false }
      return
    }
    await setPlanActual(plan, !plan.done)
  } catch (error) { reportError(error) }
}

async function confirmFuturePlan() {
  const prompt = futurePrompt.value
  if (!prompt) return
  futurePrompt.value = null
  if (prompt.muteToday) muteFuturePrompt(app.today)
  const plan = planRows.value.find((item) => item.id === prompt.id)
  if (!plan) return
  try { await setPlanActual(plan, true) } catch (error) { reportError(error) }
}

async function swipePlan(plan: PlanRow) {
  try {
    if (plan.expect.settings.multi && !plan.done) {
      setProgress('plan', plan.id, app.currentDate, plan.expect.settings.dailyTarget)
    }
    if (app.currentDate > app.today && !plan.done && futurePromptMutedOn.value !== app.today) {
      futurePrompt.value = { id: plan.id, title: plan.title, muteToday: false }
      return
    }
    await setPlanActual(plan, !plan.done)
  } catch (error) { reportError(error) }
}

function checkClass(state: string) {
  return {
    'is-on': state === 'actual',
    'is-expect': state === 'expected' || state === 'pending-expect',
    'is-missed': state === 'missed',
    'is-skipped': state === 'skipped',
  }
}
async function destroy(kind: 'habits' | 'legacy-plans' | 'tasks', id: string) {
  try {
    await removeEntity(kind, id)
    showUndo('已删除', async () => { throw new Error('请到回收站或列表里确认。离线时不会出现假的恢复成功。') })
  } catch (error) { reportError(error) }
}
</script>

<template>
  <div data-testid="mobile-overview">
    <SkyCard :now="app.now" :name="name" :title="skyTitle" :sub="skySub" :scene="skyScene" />
    <WeekStrip :date="app.currentDate" :today="app.today" :week-starts-on="app.weekStartsOn" @select="select" />
    <div v-if="skeleton" class="m-skeleton ov-skeleton" aria-hidden="true"><i /><i /><i /></div>
    <template v-else>
      <p v-if="modern && day.error.value" class="m-error ov-error">{{ day.error.value }}</p>
      <p v-else-if="!modern && legacy?.getLoadState(app.currentDate).error" class="m-error ov-error">{{ legacy.getLoadState(app.currentDate).error }}</p>

      <section class="progress" aria-label="今日进度">
        <div class="ring">
          <svg viewBox="0 0 88 88" aria-hidden="true">
            <circle class="track" cx="44" cy="44" r="38" />
            <circle class="bar" cx="44" cy="44" r="38" stroke-dasharray="238.8" :stroke-dashoffset="238.8 - 238.8 * (progress?.rate || 0) / 100" />
          </svg>
          <span class="pct">{{ progress?.rate ?? 0 }}%</span>
        </div>
        <div class="metrics">
          <p class="cap">{{ dayLabel }}的进度</p>
          <p class="metric">
            <span class="k"><i class="dot-blue" />计划执行</span>
            <span class="v">{{ planStat.done }} <small>/ {{ planStat.total }} 项</small><small v-if="planStat.expected" class="aux"> · 预期 {{ planStat.expected }}</small></span>
          </p>
          <p class="metric">
            <span class="k"><i class="dot-primary" />习惯打卡</span>
            <span class="v">{{ habitStat.done }} <small>/ {{ habitStat.total }} 项</small><small v-if="habitStat.expected" class="aux"> · 预期 {{ habitStat.expected }}</small></span>
          </p>
        </div>
      </section>

      <div v-if="futurePrompt" class="future-prompt" role="alertdialog" aria-label="未来计划提示">
        <p>「{{ futurePrompt.title }}」是 {{ app.currentDate }} 的计划，还没到那一天。确定现在就打钩吗？</p>
        <label class="mute-row">
          <input v-model="futurePrompt.muteToday" type="checkbox" />
          今天不再提醒
        </label>
        <div class="future-actions">
          <button class="future-cancel" type="button" @click="futurePrompt = null">先不打</button>
          <button class="future-confirm" type="button" @click="confirmFuturePlan">确定打钩</button>
        </div>
      </div>

      <section class="m-card brief">
        <div class="cap">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 5.5h14v13H5zM8 9h8M8 12.5h5" /></svg>
          <span class="ttl">每日简报</span>
          <span class="fun">今日</span>
          <button class="expand" type="button" :aria-expanded="openBrief" @click="openBrief = !openBrief">
            <span>{{ openBrief ? '收起' : '展开' }}</span>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
          </button>
        </div>
        <p class="q">{{ briefLead }}</p>
        <div class="brief-body" :class="{ open: openBrief }" :aria-hidden="!openBrief">
          <div class="brief-body-inner">
            <p v-if="brief.state.value.kind === 'loading'" class="a">正在读取简报…</p>
            <p v-else-if="brief.state.value.kind !== 'response'" class="a">简报暂时没有内容。<button class="brief-retry" type="button" @click="brief.refresh()">重试</button></p>
            <article v-for="item in briefItems" :key="item.id" class="brief-item">
              <strong>{{ item.title }}</strong>
              <p v-if="item.summary && item.summary !== briefLead" class="a">{{ item.summary }}</p>
            </article>
            <p v-if="brief.state.value.kind === 'response' && brief.state.value.brief.status !== 'ready'" class="a">今天的简报还没准备好。</p>
          </div>
        </div>
      </section>

      <div class="m-sec">
        <h2>习惯打卡</h2>
        <button v-if="habitRows.length + pendingHabits.length" class="m-sec__more" type="button" @click="router.push({ name: 'habits' })">
          全部 {{ habitRows.length + pendingHabits.length }} 个
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
      <EmptyState v-if="!habitRows.length && !pendingHabits.length" title="还没有要打卡的习惯" body="从一件小到不会失败的事开始。" action="新建习惯" @act="editor = 'habit'" />
      <div v-else class="m-card m-rows">
        <article v-for="draft in pendingHabits" :key="draft.id" class="habit-row">
          <HabitGlyph id="star" />
          <div class="habit-body">
            <span class="m-row-title">{{ draft.payload.name }}<em class="m-badge" :class="{ 'is-failed': draft.status === 'failed' }">{{ draft.status === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></span>
            <small class="m-row-meta">还没提交到服务器</small>
          </div>
        </article>
        <SwipeRow v-for="habit in habitRows" :key="habit.id" :title="habit.name" :actions="[{ id: 'complete', label: habit.completed ? '取消' : '确认', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="habitId = habit.id; editor = 'habit'" @action="(id) => id === 'delete' ? destroy('habits', habit.id) : swipeHabit(habit)">
          <div class="habit-row" :class="{ done: habit.expect.state === 'actual', skipped: habit.expect.state === 'skipped' }">
            <HabitGlyph :id="habitIcon(habit.id)" :tint="glyphTint(habit.id)" />
            <div class="habit-body">
              <span class="m-row-title">{{ habit.name }}<em v-if="badgeFor(`${habit.id}:${app.currentDate}`)" class="m-badge" :class="{ 'is-failed': badgeFor(`${habit.id}:${app.currentDate}`) === 'failed' }">{{ badgeFor(`${habit.id}:${app.currentDate}`) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></span>
              <small class="habit-meta">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M12 3c1 3-2 4.5-2 7a2 2 0 0 0 4 0c0-1-.5-1.8-1-2.5 2.5 1.2 4 3.4 4 6a5 5 0 0 1-10 0c0-4 4-6 5-10.5Z" /></svg>
                连续 {{ habit.streak }} 天
                <em v-if="habit.expect.state === 'expected'" class="state-chip is-expect">预期</em>
                <em v-else-if="habit.expect.state === 'pending-expect'" class="state-chip is-expect">待预期</em>
                <em v-else-if="habit.expect.state === 'missed'" class="state-chip is-missed">未完成</em>
                <em v-else-if="habit.expect.state === 'skipped'" class="state-chip is-skipped">跳过</em>
                <template v-if="habit.expect.settings.multi">
                  <span class="progress-text">{{ habit.expect.progressShown }} / {{ habit.expect.settings.dailyTarget }} {{ habit.expect.settings.unit }}</span>
                  <button class="bump-btn" type="button" aria-label="减少一次" @click.stop="bumpHabit(habit, -1)">−</button>
                  <button class="bump-btn" type="button" aria-label="增加一次" @click.stop="bumpHabit(habit, 1)">+</button>
                </template>
              </small>
            </div>
            <button class="m-pencil" type="button" aria-label="编辑" @click.stop="habitId = habit.id; editor = 'habit'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
            <button class="m-check" :class="checkClass(habit.expect.state)" type="button" :aria-label="habit.expect.state === 'actual' ? '取消打卡' : habit.expect.state === 'expected' ? '预期完成，点按标注未完成' : habit.expect.state === 'pending-expect' ? '待预期，点按标跳过' : habit.expect.state === 'skipped' ? '已跳过，点按取消' : '打卡'" :aria-pressed="habit.expect.state === 'actual' || habit.expect.state === 'expected'" @click.stop="tapHabit(habit)"><svg v-if="habit.expect.state === 'missed'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg><svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
          </div>
        </SwipeRow>
      </div>

      <div class="m-sec">
        <h2>{{ app.isToday ? '今日计划' : `${dayLabel}计划` }}</h2>
        <button v-if="planRows.length" class="m-sec__more" type="button" @click="router.push({ name: 'plans' })">
          查看
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
      <EmptyState v-if="!planRows.length" title="今天还没有计划" body="写下一件此刻能做完的事。" action="新建计划" @act="editor = 'plan'" />
      <div v-else class="m-card m-rows timeline">
        <SwipeRow v-for="plan in planRows" :key="plan.id" :title="plan.title" :actions="[{ id: 'complete', label: plan.done ? '取消' : '确认', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @action="(id) => id === 'delete' ? destroy('legacy-plans', plan.id) : swipePlan(plan)" @open="planId = plan.id; editor = 'plan'">
          <div class="plan-row" :class="{ done: plan.expect.state === 'actual', skipped: plan.expect.state === 'skipped' }">
            <span class="plan-time">{{ plan.time || '未设' }}</span>
            <span class="plan-rail"><i class="plan-pt" /></span>
            <div class="plan-body">
              <span class="plan-name">{{ plan.title }}</span>
              <small class="m-row-meta">
                {{ plan.time ? '' : '未设时间 · ' }}{{ plan.expect.state === 'actual' ? '已完成' : plan.expect.state === 'expected' ? '预期' : plan.expect.state === 'pending-expect' ? '待预期' : plan.expect.state === 'missed' ? '未完成' : plan.expect.state === 'skipped' ? '跳过' : '待办' }}
                <template v-if="plan.expect.settings.multi"> · {{ plan.expect.progressShown }} / {{ plan.expect.settings.dailyTarget }} {{ plan.expect.settings.unit }}</template>
              </small>
            </div>
            <button class="m-check" :class="checkClass(plan.expect.state)" type="button" :aria-label="plan.expect.state === 'expected' ? `预期完成，点按标注未完成：${plan.title}` : plan.expect.state === 'pending-expect' ? `待预期，点按标跳过：${plan.title}` : plan.done ? `取消完成：${plan.title}` : `标记完成：${plan.title}`" :aria-pressed="plan.expect.state === 'actual' || plan.expect.state === 'expected'" @click.stop="tapPlan(plan)"><svg v-if="plan.expect.state === 'missed'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg><svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
          </div>
        </SwipeRow>
      </div>

      <div class="m-sec">
        <h2>当日到期</h2>
        <span v-if="dueRows.length" class="m-count">{{ dueRows.length }} 项</span>
      </div>
      <EmptyState v-if="!dueRows.length" title="没有到期的任务" body="到期的事会出现在这里。" />
      <div v-else class="due-list">
        <article v-for="task in dueRows" :key="task.id" class="due-row" :class="{ done: task.done }">
          <svg class="due-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></svg>
          <div class="due-body">
            <span class="due-name">{{ task.title }}</span>
            <small class="due-meta"><span class="m-chip is-high">今天到期</span></small>
          </div>
          <button class="m-check" :class="{ 'is-on': task.done }" type="button" aria-label="完成状态" :aria-pressed="task.done"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
        </article>
      </div>
    </template>
    <RecordSheet v-if="editor" :kind="editor" :title="editor === 'habit' ? '习惯' : '计划'" :date="app.currentDate" :habit-id="editor === 'habit' ? habitId : undefined" :icon="habitId ? habitIcon(habitId) : 'star'" :remind="habitId ? habitRemind(habitId) : ''" :plan="editor === 'plan' ? plans.plans.find(item => item.id === planId) : undefined" @close="editor = ''; habitId = undefined; planId = undefined" @done="editor = ''; habitId = undefined; planId = undefined" />
  </div>
</template>

<style scoped>
.ov-skeleton { margin-top: 16px; }
.ov-error { margin-top: 14px; }
.m-sec__more svg { width: 15px; height: 15px; }

/* 今日进度卡 */
.progress {
  margin-top: 16px;
  background: var(--primary-soft);
  border: 1px solid var(--primary-soft-border);
  border-radius: 22px;
  padding: 18px 20px;
  display: flex;
  align-items: center;
  gap: 18px;
}
.ring { position: relative; width: 88px; height: 88px; flex: none; }
.ring svg { width: 88px; height: 88px; transform: rotate(-90deg); }
.ring .track { fill: none; stroke: var(--ring-track); stroke-width: 8; }
.ring .bar {
  fill: none;
  stroke: var(--primary);
  stroke-width: 8;
  stroke-linecap: round;
  transition: stroke-dashoffset 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}
.ring .pct {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: 19px;
  font-weight: 700;
  color: var(--primary-ink);
  font-variant-numeric: tabular-nums;
}
.progress .metrics { flex: 1; min-width: 0; }
.progress .cap { font-size: 12.5px; color: var(--ink-2); margin-bottom: 9px; }
.metric {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  padding: 5px 0;
}
.metric + .metric { border-top: 1px solid var(--metric-line); }
.metric .k { font-size: 13.5px; color: var(--ink); display: flex; align-items: center; gap: 7px; }
.metric .k i { width: 7px; height: 7px; border-radius: 50%; flex: none; }
.metric .k .dot-blue { background: var(--blue); }
.metric .k .dot-primary { background: var(--primary); }
.metric .v { font-size: 15px; font-weight: 700; font-variant-numeric: tabular-nums; }
.metric .v small { font-size: 12px; font-weight: 500; color: var(--ink-2); }

/* 每日简报：紧凑态在进度下方、打卡上方；展开平滑长高、内容淡入、箭头转半圈 */
.brief { margin-top: 14px; padding: 13px 16px 14px; }
.brief .cap {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
  color: var(--ink-2);
  margin-bottom: 5px;
}
.brief .cap > svg { width: 16px; height: 16px; color: var(--primary); flex: none; }
.brief .cap .ttl { font-size: 13.5px; font-weight: 700; color: var(--ink); }
.brief .cap .fun {
  background: var(--amber-soft);
  color: var(--amber);
  font-size: 11px;
  font-weight: 600;
  border-radius: 999px;
  padding: 2px 8px;
}
.brief .expand {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 1px;
  flex: none;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--primary);
  padding: 6px 2px;
  min-height: 32px;
}
.brief .expand svg {
  width: 14px;
  height: 14px;
  color: var(--primary);
  transform: rotate(90deg);
  transition: transform 0.32s cubic-bezier(0.22, 1, 0.36, 1);
}
.brief .expand[aria-expanded="true"] svg { transform: rotate(-90deg); }
.brief .q { font-size: 14.5px; font-weight: 600; line-height: 1.55; }
/* 展开/收起：grid 行高 0fr→1fr 平滑长高，下方内容被顺滑推下去，不跳变 */
.brief-body {
  display: grid;
  grid-template-rows: 0fr;
  visibility: hidden;
  transition: grid-template-rows 0.32s cubic-bezier(0.22, 1, 0.36, 1), visibility 0s 0.32s;
}
.brief-body.open {
  grid-template-rows: 1fr;
  visibility: visible;
  transition: grid-template-rows 0.32s cubic-bezier(0.22, 1, 0.36, 1), visibility 0s;
}
.brief-body-inner { overflow: hidden; min-height: 0; }
.brief .a {
  font-size: 13.5px;
  color: var(--ink-2);
  line-height: 1.7;
  margin-top: 4px;
  opacity: 0;
  transform: translateY(6px);
  transition: opacity 0.18s ease, transform 0.32s cubic-bezier(0.22, 1, 0.36, 1);
}
.brief-body.open .a {
  opacity: 1;
  transform: translateY(0);
  transition: opacity 0.24s ease 0.07s, transform 0.32s cubic-bezier(0.22, 1, 0.36, 1) 0.04s;
}
.brief-item { padding: 9px 0 3px; }
.brief-item + .brief-item { border-top: 1px solid var(--surface-2); }
.brief-item strong { font-size: 14.5px; font-weight: 600; line-height: 1.45; }
.brief-retry { min-height: 32px; padding: 0 4px; color: var(--primary); font-weight: 700; }

/* 习惯行 */
.habit-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px 12px 16px;
  min-height: 72px;
  background: var(--card);
  border-bottom: 1px solid var(--surface-2);
  transition: background 0.2s ease;
}
.habit-row.done { background: var(--done); }
.m-rows > :deep(:last-child) .habit-row,
.m-rows > .habit-row:last-child { border-bottom: 0; }
.habit-row :deep(.m-glyph) { width: 44px; height: 44px; }
.habit-row :deep(.m-glyph svg) { width: 24px; height: 24px; }
.habit-body { flex: 1; min-width: 0; }
.habit-row.done .m-row-title { color: var(--ink-2); }
.habit-meta {
  font-size: 12.5px;
  color: var(--ink-2);
  margin-top: 2px;
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  line-height: 1.45;
}
.habit-meta svg { width: 13px; height: 13px; color: var(--amber); flex: none; }

/* 今日计划时间线 */
.timeline { padding: 0; }
.plan-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px 12px 18px;
  min-height: 68px;
  background: var(--card);
  border-bottom: 1px solid var(--surface-2);
}
.timeline > :deep(:last-child) .plan-row { border-bottom: 0; }
.plan-time {
  width: 44px;
  flex: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-2);
  font-variant-numeric: tabular-nums;
  padding-top: 2px;
}
.plan-rail { display: flex; flex-direction: column; align-items: center; flex: none; }
.plan-pt {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  border: 2px solid var(--blue);
  background: var(--card);
}
.plan-row.done .plan-pt { background: var(--primary); border-color: var(--primary); }
.plan-body { flex: 1; min-width: 0; }
.plan-name { display: block; font-size: 15px; font-weight: 600; line-height: 1.35; }
.plan-row.done .plan-name {
  color: var(--ink-3);
  text-decoration: line-through;
  text-decoration-thickness: 1px;
}

/* 当日到期：琥珀提醒卡 */
.due-list { display: grid; gap: 10px; }
.due-row {
  background: var(--amber-soft);
  border: 1px solid var(--amber-border);
  border-radius: 18px;
  padding: 14px 14px 14px 16px;
  display: flex;
  gap: 12px;
  align-items: center;
}
.due-icon { width: 20px; height: 20px; color: var(--amber); flex: none; }
.due-body { flex: 1; min-width: 0; }
.due-name { display: block; font-size: 14.5px; font-weight: 600; line-height: 1.4; }
.due-row.done .due-name {
  color: var(--ink-3);
  text-decoration: line-through;
  text-decoration-thickness: 1px;
}
.due-meta { display: block; margin-top: 3px; }


/* 预期行状态与未来打钩提示 */
.m-check.is-expect { border-color: var(--check-border); background: var(--card); color: var(--ink-3); }
.m-check.is-missed { border-color: var(--line); background: var(--surface); color: var(--ink-3); }
.m-check.is-skipped { border-style: dashed; border-color: var(--ink-3); background: transparent; color: transparent; }
.habit-row.skipped .m-row-title, .plan-row.skipped .plan-name { color: var(--ink-3); }
.state-chip {
  font-style: normal; font-size: 11px; font-weight: 700;
  border-radius: 999px; padding: 1px 7px; border: 1px solid var(--line); color: var(--ink-2);
}
.state-chip.is-expect { background: var(--surface); }
.state-chip.is-missed { background: var(--surface-2); color: var(--ink-3); }
.state-chip.is-skipped { border-style: dashed; color: var(--ink-3); }
.progress-text { font-variant-numeric: tabular-nums; font-weight: 600; color: var(--ink-2); }
.bump-btn {
  display: grid; width: 26px; height: 26px; place-items: center;
  border: 1px solid var(--line); border-radius: 50%; background: var(--card);
  color: var(--primary-ink); font-size: 15px; font-weight: 700;
}
.metric .v small.aux { color: var(--ink-3); }
.future-prompt {
  margin-top: 14px; padding: 14px 16px; border: 1px solid var(--amber-border);
  border-radius: 18px; background: var(--amber-soft); color: var(--ink);
}
.future-prompt p { font-size: 14px; line-height: 1.6; }
.mute-row { display: flex; align-items: center; gap: 8px; margin-top: 10px; font-size: 13.5px; color: var(--ink-2); }
.mute-row input { width: 18px; height: 18px; accent-color: var(--primary); }
.future-actions { display: flex; gap: 10px; margin-top: 12px; }
.future-cancel, .future-confirm { flex: 1; min-height: 46px; border-radius: 14px; font-size: 14.5px; font-weight: 700; }
.future-cancel { background: var(--surface-2); color: var(--ink-2); }
.future-confirm { background: var(--primary); color: var(--on-primary); }

@media (prefers-reduced-motion: reduce) {
  .ring .bar, .brief .expand svg, .brief-body, .brief-body.open, .brief .a, .brief-body.open .a, .habit-row {
    transition: none;
  }
  .brief .a { opacity: 1; transform: none; }
}
</style>
