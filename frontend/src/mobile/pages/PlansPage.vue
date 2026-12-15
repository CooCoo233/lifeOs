<script setup lang="ts">
import { computed, inject, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import WeekStrip from '@/mobile/parts/WeekStrip.vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { usePlansStore } from '@/stores/plans'
import { useHabitsStore } from '@/stores/habits'
import { letterAvatar } from '@/mobile/logic'
import { shownName } from '@/mobile/profile'
import { badgeFor } from '@/mobile/offline'
import { habitOverlay, planOverlay, removeEntity, setPlanDone } from '@/mobile/actions'
import { reportError, showUndo } from '@/mobile/feedback'
import { businessMinutes, minutesOfClock } from '@/mobile/logic'
import { useDelayedFlag } from '@/mobile/delayed'
import type { DateString } from '@/types'

const app = useAppStore()
const auth = useAuthStore()
const plans = usePlansStore()
const habits = useHabitsStore()
const route = useRoute()
const router = useRouter()
const createRequest = inject<Ref<string>>('mobileCreate', ref(''))
const editor = ref<'plan' | 'habit' | ''>('')
const planId = ref<string>()
const name = computed(() => shownName(auth.nickname))
const loading = computed(() => !plans.isMonthReady(app.currentDate) && !plans.getLoadError(app.currentDate))
const skeleton = useDelayedFlag(() => loading.value)
const timed = computed(() => habits.getDailyHabits(app.currentDate).map((habit) => ({
  id: habit.id, title: habit.name, time: '', done: habitOverlay(habit.id, app.currentDate, habit.completed), kind: '习惯' as const,
})))
const plansToday = computed(() => plans.getPlansByDate(app.currentDate).map((plan) => ({ ...plan, done: planOverlay(plan.id, plan.done) })))
const now = computed(() => businessMinutes(app.now))
const summary = computed(() => {
  const items = plansToday.value
  const done = items.filter((item) => item.done).length
  return { done, total: items.length }
})
function select(date: DateString) { if (date === app.today) app.goToToday(); else app.setCurrentDate(date) }
watch(() => route.query.edit, (value) => { if (typeof value === 'string') { planId.value = value; editor.value = 'plan' } }, { immediate: true })
watch(createRequest, (value) => {
  if (value === 'plan' || value === 'habit') { editor.value = value; planId.value = undefined; createRequest.value = '' }
})
function showNow(index: number) {
  if (!app.isToday) return false
  const current = minutesOfClock(plansToday.value[index]?.time || '') ?? 24 * 60
  const previous = index === 0 ? -1 : (minutesOfClock(plansToday.value[index - 1]?.time || '') ?? -1)
  return previous <= now.value && current > now.value
}
async function toggle(id: string, done: boolean) {
  try {
    const state = await setPlanDone(id, !done)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : '已更新计划', () => setPlanDone(id, done))
  } catch (error) { reportError(error) }
}
async function destroy(id: string) {
  const plan = plans.plans.find((item) => item.id === id)
  try {
    await removeEntity('legacy-plans', id)
    showUndo('已删除', async () => {
      if (!plan) throw new Error('没有原内容，不能重新创建')
      const ok = await plans.addPlan(plan.date, { title: plan.title, time: plan.time })
      if (!ok) throw new Error('没有重新创建，删除仍然有效')
    })
  } catch (error) { reportError(error) }
}
function close() { editor.value = ''; planId.value = undefined; if (route.query.edit) void router.replace({ query: {} }) }
</script>

<template>
  <div data-testid="mobile-plans">
    <header class="m-top">
      <h1>计划</h1>
      <RouterLink class="m-icon-btn" to="/search" aria-label="搜索">⌕</RouterLink>
      <RouterLink class="m-avatar" to="/me">{{ letterAvatar(name) }}</RouterLink>
    </header>
    <WeekStrip :date="app.currentDate" :today="app.today" :week-starts-on="app.weekStartsOn" @select="select" />
    <div v-if="skeleton" class="m-skeleton"><i /><i /></div>
    <template v-else>
      <h2 class="m-group">今日时间线</h2>
      <div v-if="timed.length || plansToday.length" class="m-tl">
        <article v-for="habit in timed" :key="habit.id" class="m-tl__item" :class="{ 'is-done': habit.done }">
          <span class="m-tl__time">—</span>
          <span class="m-tl__rail"><i /></span>
          <div class="m-tl__body"><strong>{{ habit.title }}</strong><small class="m-row__meta">习惯</small></div>
        </article>
        <template v-for="(plan, index) in plansToday" :key="plan.id">
          <p v-if="showNow(index)" class="m-now"><span>现在</span></p>
          <SwipeRow :actions="[{ id: 'complete', label: plan.done ? '取消' : '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="planId = plan.id; editor = 'plan'" @action="(id) => id === 'delete' ? destroy(plan.id) : toggle(plan.id, plan.done)">
            <div class="m-tl__item" :class="{ 'is-done': plan.done }">
              <span class="m-tl__time">{{ plan.time || '—' }}</span>
              <span class="m-tl__rail"><i /></span>
              <div class="m-tl__body"><strong>{{ plan.title }}</strong><small class="m-row__meta">独立日程<em v-if="badgeFor(plan.id)" class="m-badge">{{ badgeFor(plan.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></small></div>
              <button class="m-check" :class="{ 'is-on': plan.done }" type="button" :aria-label="plan.done ? '取消完成' : '完成'" @click.stop="toggle(plan.id, plan.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
            </div>
          </SwipeRow>
        </template>
      </div>
      <h2 class="m-group">独立日程</h2>
      <EmptyState v-if="!plansToday.length" title="这一天没有独立日程" body="有开始时间的安排会排进上面的时间线。" action="新建计划" @act="editor = 'plan'" />
      <p v-else class="m-kicker">上面的时间线已经列出这 {{ plansToday.length }} 条独立日程。</p>
      <h2 class="m-group">当日小结</h2>
      <section class="m-card"><p class="m-strong">{{ summary.done }}/{{ summary.total }}</p><p class="m-kicker">独立日程已完成</p></section>
      <p v-if="plans.getLoadError(app.currentDate)" class="m-error">{{ plans.getLoadError(app.currentDate) }}</p>
    </template>
    <RecordSheet v-if="editor === 'plan'" kind="plan" title="计划" :date="app.currentDate" :plan="plans.plans.find(item => item.id === planId)" @close="close" @done="close" />
    <RecordSheet v-if="editor === 'habit'" kind="habit" title="习惯" :date="app.currentDate" @close="close" @done="close" />
  </div>
</template>
