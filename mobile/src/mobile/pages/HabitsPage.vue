<script setup lang="ts">
import { computed, inject, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MobileTop from '@/mobile/parts/MobileTop.vue'
import WeekStrip from '@/mobile/parts/WeekStrip.vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import { useAppStore } from '@/stores/app'
import { useHabitsStore } from '@/stores/habits'
import { habitIcon, habitRemind, settingsVersion } from '@/mobile/profile'
import { habitIconList } from '@/mobile/icons'
import { badgeFor, queueFor, queueItems } from '@/mobile/offline'
import {
  bumpProgress, clearDayMarks, habitOverlay, removeEntity, retryQueueItem, rowExpect,
  setHabitCompleted, setProgress, setSkipMark, toggleMissedMark,
} from '@/mobile/actions'
import { expectPreStep, summarizeExpect } from '@/mobile/logic'
import { pageError, reportError, showUndo } from '@/mobile/feedback'
import { useDelayedFlag } from '@/mobile/delayed'
import type { DateString } from '@/types'

const app = useAppStore()
const habits = useHabitsStore()
const route = useRoute()
const router = useRouter()
const createRequest = inject<Ref<string>>('mobileCreate', ref(''))
const editor = ref<'habit' | 'plan' | ''>('')
const habitId = ref<string>()
const rows = computed(() => {
  void settingsVersion.value
  return habits.getDailyHabits(app.currentDate).map((habit) => {
    const completed = habitOverlay(habit.id, app.currentDate, habit.completed)
    return { ...habit, completed, expect: rowExpect('habit', habit.id, app.currentDate, app.today, completed) }
  })
})
const drafts = computed(() => queueItems.value.filter((item) => item.type === 'habit-save' && !item.payload.habitId))
/* 统计以实际为准，预期只作辅助分开显示；跳过不进分母。 */
const summary = computed(() => {
  const base = summarizeExpect(rows.value.map((habit) => habit.expect.state))
  const total = base.total + drafts.value.length
  return {
    done: base.actual, total, expected: base.expected, skipped: base.skipped,
    rate: total ? Math.round(base.actual / total * 100) : null,
  }
})
const longestStreak = computed(() => rows.value.reduce((max, habit) => Math.max(max, habit.streak), 0))
function glyphTint(habitId: string) {
  const tint = habitIconList.find((item) => item.id === habitIcon(habitId))?.tint
  return tint === 'green' ? undefined : tint
}
const loading = computed(() => !habits.isMonthReady(app.currentDate) && !habits.getLoadError(app.currentDate))
const skeleton = useDelayedFlag(() => loading.value)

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

async function setActual(id: string, completed: boolean, serverCompleted: boolean) {
  const failed = queueFor('habit-checkin', `${id}:${app.currentDate}`)
  if (failed?.status === 'failed') { await retryQueueItem(failed.id); return }
  if (completed) clearDayMarks('habit', id, app.currentDate)
  const state = await setHabitCompleted(id, app.currentDate, completed, serverCompleted)
  if (state !== 'cleared') {
    showUndo(
      state === 'queued' ? '已记在本机，联网后同步' : completed ? '已打卡' : '已取消打卡',
      () => setHabitCompleted(id, app.currentDate, serverCompleted, completed),
    )
  }
}

/* 点按：预期→标注未完成，未完成（预期）→恢复预期，跳过→取消跳过，
   未来待预期→标跳过；手动模式保持原打卡切换。左滑确认实际。 */
async function tapCheck(habit: (typeof rows.value)[number]) {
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
    await setActual(habit.id, !habit.completed, habit.completed)
  } catch (error) { reportError(error) }
}

async function swipeComplete(habit: (typeof rows.value)[number]) {
  if (app.currentDate > app.today) { pageError.value = '不能为未来日期打卡'; return }
  try {
    if (habit.expect.settings.multi && !habit.completed) {
      setProgress('habit', habit.id, app.currentDate, habit.expect.settings.dailyTarget)
    }
    await setActual(habit.id, !habit.completed, habit.completed)
  } catch (error) { reportError(error) }
}

async function bump(habit: (typeof rows.value)[number], direction: 1 | -1) {
  const { settings } = habit.expect
  const step = expectPreStep(settings.dailyTarget)
  const next = bumpProgress('habit', habit.id, app.currentDate, direction * step)
  try {
    if (next >= settings.dailyTarget && !habit.completed && app.currentDate <= app.today) {
      await setActual(habit.id, true, habit.completed)
    } else if (next < settings.dailyTarget && habit.completed) {
      await setActual(habit.id, false, habit.completed)
    }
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
function onEditorDone() {
  close()
}
</script>

<template>
  <div data-testid="mobile-habits">
    <MobileTop title="习惯" />
    <WeekStrip :date="app.currentDate" :today="app.today" :week-starts-on="app.weekStartsOn" @select="select" />

    <section class="m-card stats" aria-label="习惯统计">
      <div class="stat">
        <p class="v">{{ summary.done }}<small> / {{ summary.total }}</small></p>
        <p class="k">{{ app.isToday ? '今日实际打卡' : '所选日实际打卡' }}</p>
      </div>
      <div class="stat">
        <p class="v">{{ summary.rate === null ? '—' : summary.rate }}<small v-if="summary.rate !== null">%</small></p>
        <p class="k">{{ summary.rate === null ? '没有应做习惯' : '实际完成率' }}</p>
      </div>
      <div class="stat">
        <p class="v">{{ longestStreak }}<small> 天</small></p>
        <p class="k">最长连续</p>
      </div>
      <p v-if="summary.expected || summary.skipped" class="stats-aux">
        <template v-if="summary.expected">另有预期 {{ summary.expected }} 项（辅助，不计入实际）</template>
        <template v-if="summary.expected && summary.skipped"> · </template>
        <template v-if="summary.skipped">跳过 {{ summary.skipped }} 项不计入</template>
      </p>
    </section>

    <p v-if="habits.getLoadError(app.currentDate)" class="m-error habits-error" role="alert">{{ habits.getLoadError(app.currentDate) }}</p>
    <div v-else-if="skeleton" class="m-skeleton habits-skeleton"><i /><i /><i /></div>
    <template v-if="!habits.getLoadError(app.currentDate) && !skeleton">
      <div class="m-sec">
        <h2>全部习惯</h2>
        <span v-if="rows.length + drafts.length" class="m-count">{{ rows.length + drafts.length }} 个</span>
      </div>
      <EmptyState v-if="!rows.length && !drafts.length" title="习惯列表是空的" body="先记下一条每天都能完成的小事。" action="新建习惯" @act="editor = 'habit'" />
    </template>
    <div v-if="rows.length || drafts.length" class="m-card m-rows habits-list">
      <article v-for="draft in drafts" :key="draft.id" class="habit-row">
        <HabitGlyph id="star" />
        <div class="habit-body">
          <span class="m-row-title">{{ draft.payload.name }}<em class="m-badge" :class="{ 'is-failed': draft.status === 'failed' }" @click="draft.status === 'failed' && retryQueueItem(draft.id)">{{ draft.status === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></span>
          <small class="m-row-meta">先记在本机，联网后才会出现在服务器列表里</small>
        </div>
      </article>
      <SwipeRow v-for="habit in rows" :key="habit.id" :title="habit.name" :actions="[{ id: 'complete', label: habit.completed ? '取消' : '确认', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="habitId = habit.id; editor = 'habit'" @action="(id) => id === 'delete' ? destroy(habit.id) : swipeComplete(habit)">
        <div class="habit-row" :class="{ done: habit.expect.state === 'actual', skipped: habit.expect.state === 'skipped' }">
          <HabitGlyph :id="habitIcon(habit.id)" :tint="glyphTint(habit.id)" />
          <div class="habit-body">
            <span class="m-row-title">{{ habit.name }}<em v-if="badgeFor(`${habit.id}:${app.currentDate}`) || badgeFor(habit.id)" class="m-badge" :class="{ 'is-failed': (badgeFor(`${habit.id}:${app.currentDate}`) || badgeFor(habit.id)) === 'failed' }">{{ (badgeFor(`${habit.id}:${app.currentDate}`) || badgeFor(habit.id)) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></span>
            <small class="habit-meta">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M12 3c1 3-2 4.5-2 7a2 2 0 0 0 4 0c0-1-.5-1.8-1-2.5 2.5 1.2 4 3.4 4 6a5 5 0 0 1-10 0c0-4 4-6 5-10.5Z" /></svg>
              连续 {{ habit.streak }} 天
              <em v-if="habit.expect.state === 'expected'" class="state-chip is-expect">预期</em>
              <em v-else-if="habit.expect.state === 'pending-expect'" class="state-chip is-expect">待预期</em>
              <em v-else-if="habit.expect.state === 'missed'" class="state-chip is-missed">未完成</em>
              <em v-else-if="habit.expect.state === 'skipped'" class="state-chip is-skipped">跳过</em>
              <template v-if="habit.expect.settings.multi">
                <span class="progress-text">{{ habit.expect.progressShown }} / {{ habit.expect.settings.dailyTarget }} {{ habit.expect.settings.unit }}</span>
                <button class="bump-btn" type="button" aria-label="减少一次" @click.stop="bump(habit, -1)">−</button>
                <button class="bump-btn" type="button" aria-label="增加一次" @click.stop="bump(habit, 1)">+</button>
              </template>
            </small>
          </div>
          <button class="m-pencil" type="button" aria-label="编辑" @click.stop="habitId = habit.id; editor = 'habit'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
          <button
            class="m-check"
            :class="{
              'is-on': habit.expect.state === 'actual',
              'is-expect': habit.expect.state === 'expected' || habit.expect.state === 'pending-expect',
              'is-missed': habit.expect.state === 'missed',
              'is-skipped': habit.expect.state === 'skipped',
            }"
            type="button"
            :aria-label="habit.expect.state === 'actual' ? '取消打卡' : habit.expect.state === 'expected' ? '预期完成，点按标注未完成' : habit.expect.state === 'pending-expect' ? '待预期，点按标跳过' : habit.expect.state === 'skipped' ? '已跳过，点按取消' : '打卡'"
            :aria-pressed="habit.expect.state === 'actual' || habit.expect.state === 'expected'"
            @click.stop="tapCheck(habit)"
          >
            <svg v-if="habit.expect.state === 'missed'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg>
          </button>
        </div>
      </SwipeRow>
    </div>

    <RecordSheet v-if="editor === 'habit'" kind="habit" title="习惯" :date="app.currentDate" :habit-id="habitId" :icon="habitId ? habitIcon(habitId) : 'star'" :remind="habitId ? habitRemind(habitId) : ''" @close="close" @done="onEditorDone" />
    <RecordSheet v-if="editor === 'plan'" kind="plan" title="计划" :date="app.currentDate" @close="close" @done="onEditorDone" />
  </div>
</template>
<style scoped>
.habits-error { margin-top: 14px; }
.habits-skeleton { margin-top: 16px; }
.habits-list { margin-top: 14px; }
.m-sec + .habits-list { margin-top: 0; }

/* 习惯页统计行 */
.stats {
  margin-top: 16px;
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  padding: 16px 6px;
}
.stat { text-align: center; padding: 0 6px; }
.stat + .stat { border-left: 1px solid var(--surface-2); }
.stat .v {
  font-size: 20px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
}
.stat .v small { font-size: 12.5px; font-weight: 500; color: var(--ink-3); }
.stat .k { font-size: 11.5px; color: var(--ink-2); margin-top: 4px; }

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


/* 预期行状态：灰空心勾=预期，灰叉=未完成，虚线=跳过，实心=实际 */
.m-check.is-expect { border-color: var(--check-border); background: var(--card); color: var(--ink-3); }
.m-check.is-missed { border-color: var(--line); background: var(--surface); color: var(--ink-3); }
.m-check.is-skipped { border-style: dashed; border-color: var(--ink-3); background: transparent; color: transparent; }
.habit-row.skipped .m-row-title { color: var(--ink-3); }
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
.stats-aux {
  grid-column: 1 / -1; margin-top: 10px; text-align: center;
  color: var(--ink-2); font-size: 12px;
}

@media (prefers-reduced-motion: reduce) {
  .habit-row { transition: none; }
}
</style>
