<script setup lang="ts">
import { computed, inject, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import WeekStrip from '@/mobile/parts/WeekStrip.vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { useHabitsStore } from '@/stores/habits'
import { letterAvatar } from '@/mobile/logic'
import { shownName, habitIcon, habitRemind } from '@/mobile/profile'
import { badgeFor, queueFor, queueItems } from '@/mobile/offline'
import { habitOverlay, removeEntity, retryQueueItem, setHabitCompleted } from '@/mobile/actions'
import { pageError, reportError, showUndo } from '@/mobile/feedback'
import { useDelayedFlag } from '@/mobile/delayed'
import type { DateString } from '@/types'

const app = useAppStore()
const auth = useAuthStore()
const habits = useHabitsStore()
const route = useRoute()
const router = useRouter()
const createRequest = inject<Ref<string>>('mobileCreate', ref(''))
const editor = ref<'habit' | 'plan' | ''>('')
const habitId = ref<string>()
const rows = computed(() => habits.getDailyHabits(app.currentDate).map((habit) => ({
  ...habit, completed: habitOverlay(habit.id, app.currentDate, habit.completed),
})))
const drafts = computed(() => queueItems.value.filter((item) => item.type === 'habit-save' && !item.payload.habitId))
const summary = computed(() => {
  const base = habits.getDailySummary(app.currentDate)
  const total = base.total + drafts.value.length
  return { ...base, total, rate: total ? Math.round(base.done / total * 100) : base.rate }
})
const loading = computed(() => !habits.isMonthReady(app.currentDate) && !habits.getLoadError(app.currentDate))
const skeleton = useDelayedFlag(() => loading.value)
const name = computed(() => shownName(auth.nickname))

function select(date: DateString) {
  if (date === app.today) app.goToToday()
  else app.setCurrentDate(date)
}
watch(() => route.query.edit, (value) => {
  if (typeof value === 'string') { habitId.value = value; editor.value = 'habit' }
}, { immediate: true })
watch(createRequest, (value) => {
  if (value === 'habit' || value === 'plan') { editor.value = value; habitId.value = undefined; createRequest.value = '' }
})
async function toggle(id: string, completed: boolean) {
  if (app.currentDate > app.today) { pageError.value = '不能为未来日期打卡'; return }
  const failed = queueFor('habit-checkin', `${id}:${app.currentDate}`)
  if (failed?.status === 'failed') { await retryQueueItem(failed.id); return }
  try {
    const state = await setHabitCompleted(id, app.currentDate, !completed, completed)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : completed ? '已取消打卡' : '已打卡', () => setHabitCompleted(id, app.currentDate, completed, !completed))
  } catch (error) { reportError(error) }
}
async function destroy(id: string) {
  try {
    await removeEntity('habits', id)
    showUndo('已处理删除', async () => {
      const ok = await habits.transitionHabit(id, 'restore')
      if (!ok) throw new Error('没有恢复这条习惯')
    })
  } catch (error) { reportError(error) }
}
function close() {
  editor.value = ''
  habitId.value = undefined
  if (route.query.edit) void router.replace({ query: {} })
}
</script>

<template>
  <div data-testid="mobile-habits">
    <header class="m-top">
      <h1>习惯</h1>
      <RouterLink class="m-icon-btn" to="/search" aria-label="搜索">⌕</RouterLink>
      <RouterLink class="m-avatar" to="/me" :aria-label="name">{{ letterAvatar(name) }}</RouterLink>
    </header>
    <WeekStrip :date="app.currentDate" :today="app.today" :week-starts-on="app.weekStartsOn" @select="select" />
    <section class="m-stat">
      <p class="m-kicker">这一天</p>
      <p class="m-strong">{{ summary.done }}/{{ summary.total }}</p>
      <p class="m-kicker">{{ summary.rate === null ? '没有应做习惯' : `完成率 ${summary.rate}%` }}</p>
    </section>
    <p v-if="habits.getLoadError(app.currentDate)" class="m-error" role="alert">{{ habits.getLoadError(app.currentDate) }}</p>
    <div v-else-if="skeleton" class="m-skeleton"><i /><i /><i /></div>
    <EmptyState v-else-if="!rows.length && !drafts.length" title="习惯列表是空的" body="先记下一条每天都能完成的小事。" action="新建习惯" @act="editor = 'habit'" />
    <article v-for="draft in drafts" :key="draft.id" class="m-row">
      <div class="m-row__main">
        <strong class="m-row__title">{{ draft.payload.name }}<em class="m-badge" :class="{ 'is-failed': draft.status === 'failed' }" @click="draft.status === 'failed' && retryQueueItem(draft.id)">{{ draft.status === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></strong>
        <small class="m-row__meta">先记在本机，联网后才会出现在服务器列表里</small>
      </div>
    </article>
    <div class="m-rows">
    <SwipeRow v-for="habit in rows" :key="habit.id" :actions="[{ id: 'complete', label: habit.completed ? '取消' : '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="habitId = habit.id; editor = 'habit'" @action="(id) => id === 'delete' ? destroy(habit.id) : toggle(habit.id, habit.completed)">
      <div class="m-habit" :class="{ 'is-done': habit.completed }">
        <HabitGlyph :id="habitIcon(habit.id)" />
        <div class="m-habit__body">
          <strong>{{ habit.name }}<em v-if="badgeFor(`${habit.id}:${app.currentDate}`) || badgeFor(habit.id)" class="m-badge" :class="{ 'is-failed': (badgeFor(`${habit.id}:${app.currentDate}`) || badgeFor(habit.id)) === 'failed' }">{{ (badgeFor(`${habit.id}:${app.currentDate}`) || badgeFor(habit.id)) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></strong>
          <small class="m-row__meta">连续 {{ habit.streak }} 天</small>
        </div>
        <button class="m-pencil" type="button" aria-label="编辑" @click.stop="habitId = habit.id; editor = 'habit'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
        <button class="m-check" :class="{ 'is-on': habit.completed }" type="button" :aria-label="habit.completed ? '取消打卡' : '打卡'" @click.stop="toggle(habit.id, habit.completed)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
      </div>
    </SwipeRow>
    </div>
    <RecordSheet v-if="editor === 'habit'" kind="habit" title="习惯" :date="app.currentDate" :habit-id="habitId" :icon="habitId ? habitIcon(habitId) : 'star'" :remind="habitId ? habitRemind(habitId) : ''" @close="close" @done="close" />
    <RecordSheet v-if="editor === 'plan'" kind="plan" title="计划" :date="app.currentDate" @close="close" @done="close" />
  </div>
</template>
