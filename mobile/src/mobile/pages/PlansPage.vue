<script setup lang="ts">
import { computed, inject, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MobileTop from '@/mobile/parts/MobileTop.vue'
import WeekStrip from '@/mobile/parts/WeekStrip.vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import { useAppStore } from '@/stores/app'
import { usePlansStore } from '@/stores/plans'
import { futurePromptMutedOn, muteFuturePrompt, settingsVersion } from '@/mobile/profile'
import { badgeFor } from '@/mobile/offline'
import {
  bumpProgress, clearDayMarks, planOverlay, removeEntity, rowExpect, setPlanDone,
  setProgress, setSkipMark, toggleMissedMark,
} from '@/mobile/actions'
import { businessMinutes, expectPreStep, minutesOfClock, summarizeExpect } from '@/mobile/logic'
import { reportError, showUndo } from '@/mobile/feedback'
import { useDelayedFlag } from '@/mobile/delayed'
import type { DateString } from '@/types'

const app = useAppStore()
const plans = usePlansStore()
const route = useRoute()
const router = useRouter()
const createRequest = inject<Ref<string>>('mobileCreate', ref(''))
const editor = ref<'plan' | 'habit' | ''>('')
const planId = ref<string>()
const loading = computed(() => !plans.isMonthReady(app.currentDate) && !plans.getLoadError(app.currentDate))
const skeleton = useDelayedFlag(() => loading.value)
/* 计划页只显示计划，不再混排习惯（混排只在总览）。 */
const plansToday = computed(() => {
  void settingsVersion.value
  return plans.getPlansByDate(app.currentDate).map((plan) => {
    const done = planOverlay(plan.id, plan.done)
    return { ...plan, done, expect: rowExpect('plan', plan.id, app.currentDate, app.today, done) }
  })
})
const timedPlans = computed(() => plansToday.value.filter((item) => item.time))
const loosePlans = computed(() => plansToday.value.filter((item) => !item.time))
const now = computed(() => businessMinutes(app.now))
/* 统计以实际为准，预期辅助分开显示；跳过不进分母。 */
const summary = computed(() => summarizeExpect(plansToday.value.map((plan) => plan.expect.state)))
const nowClock = computed(() => `${String(Math.floor(now.value / 60)).padStart(2, '0')}:${String(now.value % 60).padStart(2, '0')}`)
const summaryRate = computed(() => summary.value.actualRate ?? 0)
type PlanRow = (typeof plansToday.value)[number]
const futurePrompt = ref<{ plan: PlanRow; muteToday: boolean } | null>(null)

function select(date: DateString) { if (date === app.today) app.goToToday(); else app.setCurrentDate(date) }
watch(() => route.query.edit, (value) => { if (typeof value === 'string') { planId.value = value; editor.value = 'plan' } }, { immediate: true })
watch(createRequest, (value) => {
  if (value === 'plan' || value === 'habit') { editor.value = value; planId.value = undefined; createRequest.value = '' }
})
function showNow(index: number) {
  if (!app.isToday) return false
  const current = minutesOfClock(timedPlans.value[index]?.time || '') ?? 24 * 60
  const previous = index === 0 ? -1 : (minutesOfClock(timedPlans.value[index - 1]?.time || '') ?? -1)
  return previous <= now.value && current > now.value
}
const nowAfterAll = computed(() => app.isToday
  && (timedPlans.value.length === 0
    || (minutesOfClock(timedPlans.value[timedPlans.value.length - 1]?.time || '') ?? 0) <= now.value))

async function setActual(plan: PlanRow, done: boolean) {
  if (done) clearDayMarks('plan', plan.id, app.currentDate)
  const state = await setPlanDone(plan.id, done)
  if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : '已更新计划', () => setPlanDone(plan.id, plan.done))
}

/* 未来计划打钩先提示（可勾选今天不再提醒）；未来待预期点按标跳过。 */
async function tapCheck(plan: PlanRow) {
  const { state, settings } = plan.expect
  try {
    if (app.currentDate > app.today && state === 'pending-expect') {
      setSkipMark('plan', plan.id, app.currentDate, true)
      return
    }
    if (state === 'skipped') { setSkipMark('plan', plan.id, app.currentDate, false); return }
    if (state === 'expected') { toggleMissedMark('plan', plan.id, app.currentDate); return }
    if (state === 'missed' && settings.expectMode !== 'manual') { toggleMissedMark('plan', plan.id, app.currentDate); return }
    if (app.currentDate > app.today && !plan.done && futurePromptMutedOn.value !== app.today) {
      futurePrompt.value = { plan, muteToday: false }
      return
    }
    await setActual(plan, !plan.done)
  } catch (error) { reportError(error) }
}

async function confirmFuture() {
  const prompt = futurePrompt.value
  if (!prompt) return
  futurePrompt.value = null
  if (prompt.muteToday) muteFuturePrompt(app.today)
  try { await setActual(prompt.plan, true) } catch (error) { reportError(error) }
}

async function swipeComplete(plan: PlanRow) {
  try {
    if (plan.expect.settings.multi && !plan.done) {
      setProgress('plan', plan.id, app.currentDate, plan.expect.settings.dailyTarget)
    }
    if (app.currentDate > app.today && !plan.done && futurePromptMutedOn.value !== app.today) {
      futurePrompt.value = { plan, muteToday: false }
      return
    }
    await setActual(plan, !plan.done)
  } catch (error) { reportError(error) }
}

async function bump(plan: PlanRow, direction: 1 | -1) {
  const { settings } = plan.expect
  const next = bumpProgress('plan', plan.id, app.currentDate, direction * expectPreStep(settings.dailyTarget))
  try {
    if (next >= settings.dailyTarget && !plan.done) await setActual(plan, true)
    else if (next < settings.dailyTarget && plan.done) await setActual(plan, false)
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
function checkClass(plan: PlanRow) {
  return {
    'is-on': plan.expect.state === 'actual',
    'is-expect': plan.expect.state === 'expected' || plan.expect.state === 'pending-expect',
    'is-missed': plan.expect.state === 'missed',
    'is-skipped': plan.expect.state === 'skipped',
  }
}
</script>

<template>
  <div data-testid="mobile-plans">
    <MobileTop title="每日计划" />
    <WeekStrip :date="app.currentDate" :today="app.today" :week-starts-on="app.weekStartsOn" @select="select" />
    <div v-if="skeleton" class="m-skeleton"><i /><i /></div>
    <template v-else>
      <div v-if="futurePrompt" class="future-prompt" role="alertdialog" aria-label="未来计划提示">
        <p>这是 {{ app.currentDate }} 的计划，还没到那一天。确定现在就打钩吗？</p>
        <label class="mute-row">
          <input v-model="futurePrompt.muteToday" type="checkbox" />
          今天不再提醒
        </label>
        <div class="future-actions">
          <button class="future-cancel" type="button" @click="futurePrompt = null">先不打</button>
          <button class="future-confirm" type="button" @click="confirmFuture">确定打钩</button>
        </div>
      </div>
      <div class="m-sec"><h2>{{ app.isToday ? '今日安排' : '当日安排' }}</h2><span class="m-count">{{ timedPlans.length }} 项</span></div>
      <section v-if="timedPlans.length" class="m-card schedule">
        <template v-for="(plan, index) in timedPlans" :key="plan.id">
          <p v-if="showNow(index)" class="now-line" :class="{ 'is-first': index === 0 }">
            <span class="now-time">{{ nowClock }}</span>
            <i class="now-dot" />
            <span class="now-track"><span class="now-label">现在</span></span>
          </p>
          <SwipeRow :title="plan.title" :actions="[{ id: 'complete', label: plan.done ? '取消' : '确认', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="planId = plan.id; editor = 'plan'" @action="(id) => id === 'delete' ? destroy(plan.id) : swipeComplete(plan)">
            <div
              class="schedule-row"
              :class="{ 'is-done': plan.expect.state === 'actual', 'is-skipped': plan.expect.state === 'skipped', 'is-first': index === 0 && !showNow(0), 'is-last': index === timedPlans.length - 1 && !nowAfterAll }"
            >
              <span class="schedule-time"><b>{{ plan.time }}</b><span>日程</span></span>
              <span class="schedule-rail"><i class="schedule-dot" /></span>
              <div class="schedule-body">
                <strong class="schedule-title">{{ plan.title }}</strong>
                <div class="item-meta">
                  <span class="m-chip">计划</span>
                  <em v-if="plan.expect.state === 'expected'" class="state-chip is-expect">预期</em>
                  <em v-else-if="plan.expect.state === 'pending-expect'" class="state-chip is-expect">待预期</em>
                  <em v-else-if="plan.expect.state === 'missed'" class="state-chip is-missed">未完成</em>
                  <em v-else-if="plan.expect.state === 'skipped'" class="state-chip is-skipped">跳过</em>
                  <template v-if="plan.expect.settings.multi">
                    <span class="progress-text">{{ plan.expect.progressShown }} / {{ plan.expect.settings.dailyTarget }} {{ plan.expect.settings.unit }}</span>
                    <button class="bump-btn" type="button" aria-label="减少一次" @click.stop="bump(plan, -1)">−</button>
                    <button class="bump-btn" type="button" aria-label="增加一次" @click.stop="bump(plan, 1)">+</button>
                  </template>
                  <em v-if="badgeFor(plan.id)" class="m-badge" :class="{ 'is-failed': badgeFor(plan.id) === 'failed' }">{{ badgeFor(plan.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                  <button class="m-pencil" type="button" aria-label="编辑" @click.stop="planId = plan.id; editor = 'plan'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
                </div>
              </div>
              <button class="m-check" :class="checkClass(plan)" type="button" :aria-label="plan.expect.state === 'expected' ? '预期完成，点按标注未完成' : plan.expect.state === 'pending-expect' ? '待预期，点按标跳过' : plan.done ? '取消完成' : '完成'" @click.stop="tapCheck(plan)">
                <svg v-if="plan.expect.state === 'missed'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
                <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg>
              </button>
            </div>
          </SwipeRow>
        </template>
        <p v-if="nowAfterAll" class="now-line is-last">
          <span class="now-time">{{ nowClock }}</span>
          <i class="now-dot" />
          <span class="now-track"><span class="now-label">现在</span></span>
        </p>
      </section>
      <div class="m-sec"><h2>独立日程</h2><span class="m-count">{{ loosePlans.length }} 项</span></div>
      <EmptyState v-if="!loosePlans.length" title="没有独立日程" body="没有固定时刻的小事会出现在这里。" action="新建计划" @act="editor = 'plan'" />
      <section v-else class="m-card m-rows">
        <SwipeRow v-for="plan in loosePlans" :key="plan.id" :title="plan.title" :actions="[{ id: 'complete', label: plan.done ? '取消' : '确认', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="planId = plan.id; editor = 'plan'" @action="(id) => id === 'delete' ? destroy(plan.id) : swipeComplete(plan)">
          <div class="independent-row" :class="{ 'is-done': plan.expect.state === 'actual', 'is-skipped': plan.expect.state === 'skipped' }">
            <span class="tile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><rect x="4" y="5.5" width="16" height="14" rx="3" /><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4" /></svg></span>
            <div class="body">
              <strong class="name">{{ plan.title }}</strong>
              <div class="item-meta">
                <span class="m-chip">计划</span>
                <em v-if="plan.expect.state === 'expected'" class="state-chip is-expect">预期</em>
                <em v-else-if="plan.expect.state === 'pending-expect'" class="state-chip is-expect">待预期</em>
                <em v-else-if="plan.expect.state === 'missed'" class="state-chip is-missed">未完成</em>
                <em v-else-if="plan.expect.state === 'skipped'" class="state-chip is-skipped">跳过</em>
                <template v-if="plan.expect.settings.multi">
                  <span class="progress-text">{{ plan.expect.progressShown }} / {{ plan.expect.settings.dailyTarget }} {{ plan.expect.settings.unit }}</span>
                  <button class="bump-btn" type="button" aria-label="减少一次" @click.stop="bump(plan, -1)">−</button>
                  <button class="bump-btn" type="button" aria-label="增加一次" @click.stop="bump(plan, 1)">+</button>
                </template>
                <em v-if="badgeFor(plan.id)" class="m-badge" :class="{ 'is-failed': badgeFor(plan.id) === 'failed' }">{{ badgeFor(plan.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                <button class="m-pencil" type="button" aria-label="编辑" @click.stop="planId = plan.id; editor = 'plan'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
              </div>
            </div>
            <button class="m-check" :class="checkClass(plan)" type="button" :aria-label="plan.expect.state === 'expected' ? '预期完成，点按标注未完成' : plan.expect.state === 'pending-expect' ? '待预期，点按标跳过' : plan.done ? '取消完成' : '完成'" @click.stop="tapCheck(plan)">
              <svg v-if="plan.expect.state === 'missed'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
              <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg>
            </button>
          </div>
        </SwipeRow>
      </section>
      <section class="day-summary">
        <div class="summary-line">
          <h2 class="summary-title">当日小结</h2>
          <p class="summary-value"><b>{{ summary.actual }}/{{ summary.total }}</b> 实际完成</p>
        </div>
        <div class="bar-track" aria-hidden="true"><div class="bar-fill" :style="{ width: `${summaryRate}%` }" /></div>
        <p v-if="summary.expected || summary.skipped" class="summary-aux">
          <template v-if="summary.expected">另有预期 {{ summary.expected }} 项（辅助，不计入实际）</template>
          <template v-if="summary.expected && summary.skipped"> · </template>
          <template v-if="summary.skipped">跳过 {{ summary.skipped }} 项不计入</template>
        </p>
      </section>
      <p v-if="plans.getLoadError(app.currentDate)" class="m-error">{{ plans.getLoadError(app.currentDate) }}</p>
    </template>
    <RecordSheet v-if="editor === 'plan'" kind="plan" title="计划" :date="app.currentDate" :plan="plans.plans.find(item => item.id === planId)" @close="close" @done="close" />
    <RecordSheet v-if="editor === 'habit'" kind="habit" title="习惯" :date="app.currentDate" @close="close" @done="close" />
  </div>
</template>
<style scoped>
/* 计划页时间线：时间、轨道、内容、拇指区完成钮（原型 .schedule 一段照抄取值） */
.schedule { padding: 6px 16px; }
.schedule-row {
  display: grid;
  grid-template-columns: 46px 18px minmax(0, 1fr) 44px;
  gap: 10px;
  align-items: center;
  position: relative;
  padding: 13px 0;
  min-height: 78px;
}
.schedule-row::before {
  content: "";
  position: absolute;
  left: 64.5px;
  top: 0;
  bottom: 0;
  width: 1px;
  background: var(--line);
}
/* 行被 SwipeRow 包裹、且与习惯行/现在线混排，首尾截线改由模板按位置打类 */
.schedule-row.is-first::before { top: 39px; }
.schedule-row.is-last::before { bottom: calc(100% - 39px); }
.schedule-row.is-first.is-last::before { display: none; }
.schedule-time { text-align: right; font-variant-numeric: tabular-nums; }
.schedule-time b { display: block; font-size: 13.5px; line-height: 1.25; color: var(--ink); }
.schedule-time span { display: block; font-size: 10.5px; line-height: 1.35; color: var(--ink-3); margin-top: 2px; }
.schedule-rail { display: grid; place-items: center; position: relative; z-index: 1; }
.schedule-dot {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: var(--card);
  border: 2.5px solid var(--blue);
}
.schedule-row.is-habit .schedule-dot { border-color: var(--primary); }
.schedule-row.is-done .schedule-dot { background: var(--primary); border-color: var(--primary); }
.schedule-body { min-width: 0; }
.schedule-title { display: block; font-size: 15.5px; font-weight: 600; line-height: 1.38; overflow-wrap: anywhere; }
.schedule-row.is-done .schedule-title {
  color: var(--ink-3);
  text-decoration: line-through;
  text-decoration-thickness: 1px;
}
.item-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--ink-2);
}
.item-meta .m-pencil { margin-left: auto; margin-right: -5px; }
.item-meta .m-badge { margin-left: 0; font-style: normal; }

/* 现在线 */
.now-line {
  display: grid;
  grid-template-columns: 46px 18px minmax(0, 1fr);
  gap: 10px;
  align-items: center;
  min-height: 26px;
  position: relative;
  z-index: 2;
}
.now-line::before {
  content: "";
  position: absolute;
  left: 64.5px;
  top: 0;
  bottom: 0;
  width: 1px;
  background: var(--line);
  z-index: -1;
}
.now-line.is-first::before { top: 13px; }
.now-line.is-last::before { bottom: calc(100% - 13px); }
.now-time {
  text-align: right;
  font-size: 11px;
  font-weight: 700;
  color: var(--red);
  font-variant-numeric: tabular-nums;
}
.now-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--red);
  justify-self: center;
  box-shadow: 0 0 0 4px var(--now-glow);
}
.now-track { display: flex; align-items: center; gap: 8px; }
.now-track::before { content: ""; height: 1.5px; background: var(--now-track); flex: 1; }
.now-label {
  font-size: 11px;
  font-weight: 700;
  color: var(--red);
  background: var(--now-soft);
  border: 1px solid var(--now-border);
  border-radius: 999px;
  padding: 2px 7px;
}

/* 独立日程 */
.m-rows > * + * { border-top: 1px solid var(--surface-2); }
.independent-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px 12px 16px;
  min-height: 72px;
  transition: background 0.2s ease;
}
.independent-row.is-done { background: var(--done); }
.independent-row .tile {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  flex: none;
  background: var(--tile-amber);
  color: var(--amber);
}
.independent-row .tile svg { width: 22px; height: 22px; }
.independent-row .body { flex: 1; min-width: 0; }
.independent-row .name { display: block; font-size: 15.5px; font-weight: 600; line-height: 1.35; overflow-wrap: anywhere; }
.independent-row.is-done .name { color: var(--ink-2); }

/* 当日小结 */
.day-summary {
  margin-top: 16px;
  background: var(--primary-soft);
  border: 1px solid var(--primary-soft-border);
  border-radius: 18px;
  padding: 14px 16px 15px;
}
.summary-line { display: flex; align-items: baseline; justify-content: space-between; gap: 14px; }
.summary-title { font-size: 14px; font-weight: 700; }
.summary-value { font-size: 13px; color: var(--ink-2); font-variant-numeric: tabular-nums; }
.summary-value b { color: var(--primary-ink); font-size: 15px; }
.bar-track {
  height: 8px;
  margin-top: 10px;
  background: var(--summary-track);
  border-radius: 999px;
  overflow: hidden;
}
.bar-fill {
  height: 100%;
  background: var(--primary);
  border-radius: inherit;
  transition: width 0.38s cubic-bezier(0.22, 1, 0.36, 1);
}

.m-error { margin-top: 12px; }


/* 预期行状态与未来打钩提示 */
.m-check.is-expect { border-color: var(--check-border); background: var(--card); color: var(--ink-3); }
.m-check.is-missed { border-color: var(--line); background: var(--surface); color: var(--ink-3); }
.m-check.is-skipped { border-style: dashed; border-color: var(--ink-3); background: transparent; color: transparent; }
.schedule-row.is-skipped .schedule-title, .independent-row.is-skipped .name { color: var(--ink-3); }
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
.summary-aux { margin-top: 8px; color: var(--ink-2); font-size: 12px; }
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
  .independent-row, .bar-fill { transition: none; }
}
</style>
