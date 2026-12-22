<script setup lang="ts">
import { computed, inject, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MobileTop from '@/mobile/parts/MobileTop.vue'
import WeekStrip from '@/mobile/parts/WeekStrip.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import HabitRow from '@/mobile/parts/HabitRow.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import { useAppStore } from '@/stores/app'
import { useHabitsStore } from '@/stores/habits'
import { habitIcon, habitRemind, settingsVersion } from '@/mobile/profile'
import { queueFor, queueItems } from '@/mobile/offline'
import {
  habitDaySummary, habitOverlay, localActualDone, removeEntity, retryQueueItem, rowExpect, seedActualLog, tapHabitCheck,
} from '@/mobile/actions'
import { reportError, showToast, showUndo } from '@/mobile/feedback'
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
  const daily = habits.getDailyHabits(app.currentDate)
  const seen = new Set(daily.map((habit) => habit.id))
  /* 服务端 weekly 规则的习惯不在当日列表里；合并定义列表，频率判定仍走本地四档。 */
  const merged = [...daily]
  for (const definition of habits.habits) {
    if (seen.has(definition.id)) continue
    const rule = definition.current_rule || definition.scheduled_rule
    if (!rule || rule.status !== 'active') continue
    merged.push({
      id: definition.id, createdAt: definition.createdAt, name: rule.name,
      note: rule.note ?? undefined, completed: habits.isHabitCompletedOn(definition.id, app.currentDate), streak: 0,
    })
  }
  return merged.map((habit) => {
    const completed = habitOverlay(habit.id, app.currentDate, habit.completed || localActualDone(habit.id, app.currentDate))
    return { ...habit, completed, expect: rowExpect('habit', habit.id, app.currentDate, app.today, completed) }
  })
})
const drafts = computed(() => queueItems.value.filter((item) => item.type === 'habit-save' && !item.payload.habitId))
/* 今日列表与休息灰卡分区：间隔不到期 / 配额打满进灰卡，不进分母；
   配额未满的每周 / 每月项今天没打也留在今日列表计入分母（说明 39、42）。 */
const dueRows = computed(() => rows.value.filter((habit) => !habit.expect.freq?.resting))
const restRows = computed(() => rows.value.filter((habit) => habit.expect.freq?.resting))
/* 统计以实际为准，预期只作辅助分开显示；休息与跳过不进分母。 */
const summary = computed(() => {
  const base = habitDaySummary(rows.value, app.currentDate, app.today)
  const total = base.total + drafts.value.length
  return {
    done: base.done, total, expected: base.expected, skipped: base.skipped,
    rate: total ? Math.round(base.done / total * 100) : null,
  }
})
const longestStreak = computed(() => {
  let best = { value: 0, unit: '天' }
  for (const habit of rows.value) {
    const cycles = habit.expect.freq?.streakCycles
    const value = cycles ?? habit.streak
    if (value > best.value) best = { value, unit: cycles === null || cycles === undefined ? '天' : (habit.expect.freq?.streakUnit || '周期') }
  }
  return best
})
watch(rows, (value) => { if (value.length) seedActualLog(value, app.today) }, { immediate: true })
void habits.loadList().catch(() => { /* 定义列表读不到时只显示当日列表。 */ })
/* 展示只要有数据：写入后旧数据标过期后台重取，不闪骨架屏。 */
const loading = computed(() => !habits.hasMonthData(app.currentDate) && !habits.getLoadError(app.currentDate))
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

/* 点勾只打卡 / 取消：一步到位逐次记、持续量记满直接成功不弹窗、
   预期空心勾确认实际、休息日记额外完成。跳过 / 未完成标记只在编辑高级设置里改。 */
async function tapCheck(habit: (typeof rows.value)[number]) {
  const failed = queueFor('habit-checkin', `${habit.id}:${app.currentDate}`)
  if (failed?.status === 'failed') { await retryQueueItem(failed.id); return }
  try {
    const before = habit.completed
    const result = await tapHabitCheck(habit.id, app.currentDate, app.today, before)
    if (result.completed !== before) {
      showUndo(result.message, () => tapHabitCheck(habit.id, app.currentDate, app.today, result.completed))
    } else {
      showToast(result.message)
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
        <p class="v">{{ longestStreak.value }}<small> {{ longestStreak.unit }}</small></p>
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
    <div v-if="dueRows.length || drafts.length" class="m-card m-rows habits-list">
      <article v-for="draft in drafts" :key="draft.id" class="habit-row">
        <HabitGlyph id="star" />
        <div class="habit-body">
          <span class="m-row-title">{{ draft.payload.name }}<em class="m-badge" :class="{ 'is-failed': draft.status === 'failed' }" @click="draft.status === 'failed' && retryQueueItem(draft.id)">{{ draft.status === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></span>
          <small class="m-row-meta">先记在本机，联网后才会出现在服务器列表里</small>
        </div>
      </article>
      <HabitRow
        v-for="habit in dueRows" :key="habit.id" :habit="habit" :date="app.currentDate"
        @edit="habitId = habit.id; editor = 'habit'" @tap="tapCheck(habit)" @delete="destroy(habit.id)"
      />
    </div>

    <!-- 今天可休息：间隔不到期 / 配额打满收进灰卡，不进分母；真做了点勾记额外完成。 -->
    <section v-if="restRows.length" class="rest-card" aria-label="今天可休息">
      <div class="rest-head">
        <h2>{{ app.isToday ? '今天可休息' : '这天可休息' }}</h2>
        <p>有些不用天天做的记录就在这里显示咯</p>
      </div>
      <div class="m-card m-rows rest-list">
        <HabitRow
          v-for="habit in restRows" :key="habit.id" :habit="habit" :date="app.currentDate" resting
          @edit="habitId = habit.id; editor = 'habit'" @tap="tapCheck(habit)" @delete="destroy(habit.id)"
        />
      </div>
    </section>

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

<style scoped>
.rest-card { margin-top: 22px; }
.rest-head { padding: 0 4px 8px; }
.rest-head h2 { font-size: 15px; font-weight: 700; color: var(--ink-2); }
.rest-head p { margin-top: 2px; color: var(--ink-3); font-size: 12.5px; }
.rest-list { opacity: 0.92; }
</style>
