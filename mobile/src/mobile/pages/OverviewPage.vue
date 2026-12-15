<script setup lang="ts">
import { computed, ref } from 'vue'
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
import { habitIcon, habitRemind, shownName } from '@/mobile/profile'
import { badgeFor, queueItems } from '@/mobile/offline'
import { habitOverlay, planOverlay, removeEntity, setHabitCompleted, setPlanDone, taskOverlay } from '@/mobile/actions'
import { dismissUndo, pageError, reportError, showUndo } from '@/mobile/feedback'
import type { DateString } from '@/types'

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
const name = computed(() => shownName(auth.nickname))
const loading = computed(() => modern
  ? app.currentDate <= app.today && !day.data.value && !day.error.value
  : Boolean(legacy && !legacy.getLoadState(app.currentDate).ready && !legacy.getLoadState(app.currentDate).error))
const skeleton = useDelayedFlag(() => loading.value)
const record = computed(() => legacy?.getDailyRecord(app.currentDate))
const pendingHabits = computed(() => queueItems.value.filter((item) => item.type === 'habit-save' && !item.payload.habitId))
const progress = computed(() => {
  const listed = habitRows.value
  const stored = habits.getDailySummary(app.currentDate)
  const habitDone = listed.length ? listed.filter((habit) => habit.completed).length : stored.done
  const habitTotal = listed.length ? listed.length : stored.total
  const planDone = planRows.value.filter((plan) => plan.done).length
  const planTotal = planRows.value.length
  const taskPlan = modern ? day.data.value?.task_plan : undefined
  const taskDone = taskPlan?.done ?? 0
  const taskTotal = taskPlan?.total ?? 0
  if (!modern && legacy) return legacy.getLiveCompletion(app.currentDate)
  const done = habitDone + planDone + taskDone
  const total = habitTotal + planTotal + taskTotal + pendingHabits.value.length
  return { done, total, rate: total ? Math.round(done / total * 100) : 0 }
})
const habitRows = computed(() => (record.value?.habits ?? day.data.value?.habits.items.map((item) => ({
  id: item.habit_id, name: item.rule.name, note: item.rule.note ?? undefined, completed: item.completed, streak: item.streak,
})) ?? []).map((habit) => ({ ...habit, completed: habitOverlay(habit.id, app.currentDate, habit.completed) })))
const planRows = computed(() => plans.getPlansByDate(app.currentDate).map((plan) => ({ ...plan, done: planOverlay(plan.id, plan.done) })))
const habitStat = computed(() => {
  const listed = habitRows.value
  if (listed.length) return { done: listed.filter((habit) => habit.completed).length, total: listed.length }
  const stored = habits.getDailySummary(app.currentDate)
  return { done: stored.done, total: stored.total }
})
const planStat = computed(() => {
  const task = modern ? day.data.value?.task_plan : undefined
  return {
    done: planRows.value.filter((plan) => plan.done).length + (task?.done ?? 0),
    total: planRows.value.length + (task?.total ?? 0),
  }
})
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
async function toggleHabit(id: string, completed: boolean) {
  if (app.currentDate > app.today) { pageError.value = '不能为未来日期打卡'; return }
  try {
    const state = await setHabitCompleted(id, app.currentDate, !completed, completed)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : completed ? '已取消打卡' : '已打卡', () => setHabitCompleted(id, app.currentDate, completed, !completed))
  } catch (error) { reportError(error) }
}
async function togglePlan(id: string, done: boolean) {
  try {
    const state = await setPlanDone(id, !done)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : done ? '已标为未完成' : '已完成', () => setPlanDone(id, done))
  } catch (error) { reportError(error) }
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
    <SkyCard :now="app.now" :name="name" />
    <WeekStrip :date="app.currentDate" :today="app.today" :week-starts-on="app.weekStartsOn" @select="select" />
    <div v-if="skeleton" class="m-skeleton" aria-hidden="true"><i /><i /><i /></div>
    <template v-else>
      <p v-if="modern && day.error.value" class="m-error">{{ day.error.value }}</p>
      <p v-else-if="!modern && legacy?.getLoadState(app.currentDate).error" class="m-error">{{ legacy.getLoadState(app.currentDate).error }}</p>
      <section class="m-progress" aria-label="今日进度">
        <div class="m-ring">
          <svg viewBox="0 0 88 88" aria-hidden="true">
            <circle class="track" cx="44" cy="44" r="36" />
            <circle class="bar" cx="44" cy="44" r="36" stroke-dasharray="226" :stroke-dashoffset="226 - 226 * (progress?.rate || 0) / 100" />
          </svg>
          <strong>{{ progress?.rate ?? 0 }}%</strong>
        </div>
        <div class="m-metrics">
          <p class="m-kicker">{{ app.isToday ? '今日进度' : '当日进度' }}</p>
          <p class="m-metric"><span><i style="background:#2563eb" />计划执行</span><b>{{ planStat.done }}/{{ planStat.total }}</b></p>
          <p class="m-metric"><span><i style="background:var(--color-primary)" />习惯打卡</span><b>{{ habitStat.done }}/{{ habitStat.total }}</b></p>
        </div>
      </section>
      <section class="m-brief">
        <div class="m-brief__cap">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 5.5h14v13H5zM8 9h8M8 12.5h5" /></svg>
          <span class="m-brief__ttl">每日简报</span>
          <span class="m-brief__fun">今日</span>
          <button type="button" :aria-expanded="openBrief" @click="openBrief = !openBrief">{{ openBrief ? '收起' : '展开' }}</button>
        </div>
        <p v-if="!openBrief" class="m-brief__q">{{ briefLead }}</p>
        <div v-else>
          <p v-if="brief.state.value.kind === 'loading'" class="m-kicker">正在读取简报…</p>
          <p v-else-if="brief.state.value.kind !== 'response'" class="m-kicker">简报暂时没有内容。<button type="button" @click="brief.refresh()">重试</button></p>
          <article v-for="item in brief.state.value.kind === 'response' && brief.state.value.brief.status === 'ready' ? brief.state.value.brief.items : []" :key="item.id">
            <strong>{{ item.title }}</strong>
            <p>{{ item.summary }}</p>
          </article>
          <p v-if="brief.state.value.kind === 'response' && brief.state.value.brief.status !== 'ready'" class="m-kicker">今天的简报还没准备好。</p>
        </div>
      </section>
      <h2 class="m-group">习惯打卡</h2>
      <EmptyState v-if="!habitRows.length && !pendingHabits.length" title="还没有要打卡的习惯" body="从一件小到不会失败的事开始。" action="新建习惯" @act="editor = 'habit'" />
      <article v-for="draft in pendingHabits" :key="draft.id" class="m-row">
        <div class="m-row__main">
          <strong class="m-row__title">{{ draft.payload.name }}<em class="m-badge" :class="{ 'is-failed': draft.status === 'failed' }">{{ draft.status === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></strong>
          <small class="m-row__meta">还没提交到服务器</small>
        </div>
      </article>
      <div class="m-rows">
      <SwipeRow v-for="habit in habitRows" :key="habit.id" :actions="[{ id: 'complete', label: habit.completed ? '取消' : '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="habitId = habit.id; editor = 'habit'" @action="(id) => id === 'delete' ? destroy('habits', habit.id) : toggleHabit(habit.id, habit.completed)">
        <div class="m-habit" :class="{ 'is-done': habit.completed }">
          <HabitGlyph :id="habitIcon(habit.id)" />
          <div class="m-habit__body">
            <strong>{{ habit.name }}<em v-if="badgeFor(`${habit.id}:${app.currentDate}`)" class="m-badge" :class="{ 'is-failed': badgeFor(`${habit.id}:${app.currentDate}`) === 'failed' }">{{ badgeFor(`${habit.id}:${app.currentDate}`) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></strong>
            <small class="m-row__meta">连续 {{ habit.streak }} 天</small>
          </div>
          <button class="m-pencil" type="button" aria-label="编辑" @click.stop="habitId = habit.id; editor = 'habit'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
          <button class="m-check" :class="{ 'is-on': habit.completed }" type="button" :aria-label="habit.completed ? '取消打卡' : '打卡'" @click.stop="toggleHabit(habit.id, habit.completed)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
        </div>
      </SwipeRow>
      </div>
      <h2 class="m-group">今日计划</h2>
      <EmptyState v-if="!planRows.length" title="今天还没有计划" body="写下一件此刻能做完的事。" action="新建计划" @act="editor = 'plan'" />
      <SwipeRow v-for="plan in planRows" :key="plan.id" :actions="[{ id: 'complete', label: plan.done ? '取消' : '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @action="(id) => id === 'delete' ? destroy('legacy-plans', plan.id) : togglePlan(plan.id, plan.done)" @open="router.push({ name: 'plans', query: { edit: plan.id } })">
        <div class="m-row" :class="{ 'is-done': plan.done }">
          <button class="m-check" :class="{ 'is-on': plan.done }" type="button" @click.stop="togglePlan(plan.id, plan.done)"><i /></button>
          <button class="m-row__main" type="button"><strong class="m-row__title">{{ plan.title }}</strong><small class="m-row__meta">{{ plan.time || '未设时间' }}</small></button>
        </div>
      </SwipeRow>
      <h2 class="m-group">当日到期</h2>
      <EmptyState v-if="!dueRows.length" title="没有到期的任务" body="到期的事会出现在这里。" />
      <div v-if="dueRows.length" class="m-rows">
        <article v-for="task in dueRows" :key="task.id" class="m-task" :class="{ 'is-done': task.done }">
          <div class="m-task__body"><strong>{{ task.title }}</strong><small class="m-row__meta"><span class="m-chip is-high">今天到期</span></small></div>
          <button class="m-check" :class="{ 'is-on': task.done }" type="button" aria-label="完成状态"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
        </article>
      </div>
    </template>
    <RecordSheet v-if="editor" :kind="editor" :title="editor === 'habit' ? '习惯' : '计划'" :date="app.currentDate" :habit-id="habitId" :icon="habitId ? habitIcon(habitId) : 'star'" :remind="habitId ? habitRemind(habitId) : ''" :plan="plans.plans.find(item => item.id === habitId)" @close="editor = ''; habitId = undefined" @done="editor = ''; dismissUndo()" />
  </div>
</template>

<style scoped>
.m-card div[v-cloak], article { margin-top: 8px; }
section div { overflow: hidden; transition: max-height 320ms ease; }
@media (prefers-reduced-motion: reduce) { section div { transition: none; } }
</style>
