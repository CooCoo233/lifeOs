<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useGoalsStore } from '@/stores/goals'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { canWriteF3 } from '@/config/api'
import { milestoneAct, removeEntity, setHabitCompleted, setPlanDone, setTaskDone } from '@/mobile/actions'
import { reportError, showUndo } from '@/mobile/feedback'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useTaskV2Store } from '@/stores/taskV2'
import { habitHistoryApi } from '@/utils/apiClient'
import { addDays } from '@/utils/date'
import type { MilestoneResource, EdgeResource, SyncChildKind, SyncLink, SyncPendingDerive, SyncThreshold, SyncThresholdSource } from '@/types/planning'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const app = useAppStore()
const goals = useGoalsStore()
const workspace = useVersionedWorkspace()
const id = computed(() => String(route.params.id || ''))
const goal = useWorkspaceQuery(() => id.value, () => workspace.goal(id.value))
const milestones = useWorkspaceQuery(() => id.value ? `milestones:${id.value}` : '', () => goals.milestones(id.value))
const editor = ref(false)
const editing = ref<MilestoneResource>()
const focus = computed(() => typeof route.query.milestone === 'string' ? route.query.milestone : '')
const ordered = computed(() => [...(milestones.data.value ?? [])].sort((a, b) => (a.expected_on || '9999').localeCompare(b.expected_on || '9999')))
const done = computed(() => ordered.value.filter((item) => item.completed).length)
// 纯展示：下一个未达成节点（时间线高亮）与详情卡进度
const nextId = computed(() => ordered.value.find((item) => !item.completed)?.id ?? '')
const rate = computed(() => ordered.value.length ? Math.round(done.value / ordered.value.length * 100) : 0)
watch(focus, (value) => {
  if (!value) return
  requestAnimationFrame(() => document.getElementById(`milestone-${value}`)?.scrollIntoView({ block: 'center' }))
})
async function act(item: MilestoneResource, action: 'confirm' | 'reopen') {
  try {
    await milestoneAct(item, action)
    showUndo(action === 'confirm' ? '已确认达成' : '已重新打开', () => milestoneAct(item, action === 'confirm' ? 'reopen' : 'confirm'))
    milestones.retry()
  } catch (error) { reportError(error) }
}
async function destroy(item: MilestoneResource) {
  try {
    await removeEntity('milestones', item.id)
    showUndo('已删除', async () => { throw new Error('请到回收站恢复，离线时不会假装已恢复。') })
    milestones.retry()
  } catch (error) { reportError(error) }
}
/* ---- 同步 B：关联 / 派生 / 完成父项 / 里程碑达成条件 ----
 * 真关联走 edges API；每日计划无边接口、离线派生等情况用 localStorage
 * lifeos.sync.v1.links / pendingDerive / thresholds 兜底（键名见 types/planning.ts）。 */
interface AssocItem { kind: SyncChildKind; id: string; name: string; label: string; source: 'edge' | 'local'; edgeKind?: 'goal-habits' | 'goal-tasks' | 'goal-plans' }
const habitsStore = useHabitsStore()
const plansStore = usePlansStore()
const longStore = useLongTermPlansStore()
const assoc = ref<AssocItem[]>([])
const assocOpen = ref(false)
const toast = ref('')
let toastTimer = 0
function showToast(text: string) {
  toast.value = text
  window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => { toast.value = '' }, 4200)
}
function readLocal<T>(key: string, fallback: T): T {
  try { return (JSON.parse(localStorage.getItem(key) || 'null') as T | null) ?? fallback } catch { return fallback }
}
function writeLocal(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* 本机状态写不进去时只留在内存。 */ }
}
const localLinks = () => readLocal<SyncLink[]>('lifeos.sync.v1.links', [])
function addLocalLink(childKind: SyncChildKind, childId: string, childName: string) {
  const rows = localLinks().filter((row) => !(row.parentKind === 'goal' && row.parentId === id.value && row.childKind === childKind && row.childId === childId))
  rows.push({ parentKind: 'goal', parentId: id.value, childKind, childId, childName, createdAt: new Date().toISOString() })
  writeLocal('lifeos.sync.v1.links', rows)
}
function dropLocalLink(childKind: SyncChildKind, childId: string) {
  writeLocal('lifeos.sync.v1.links', localLinks().filter((row) => !(row.parentKind === 'goal' && row.parentId === id.value && row.childKind === childKind && row.childId === childId)))
}
const kindLabel: Record<SyncChildKind, string> = { habit: '习惯', plan: '计划', task: '任务' }
const assocCounts = computed(() => ({
  habit: assoc.value.filter((item) => item.kind === 'habit').length,
  plan: assoc.value.filter((item) => item.kind === 'plan').length,
  task: assoc.value.filter((item) => item.kind === 'task').length,
}))
async function loadAssoc() {
  const rows: AssocItem[] = []
  const [habitEdges, taskEdges, planEdges] = await Promise.allSettled([
    goals.edges('goal-habits', id.value) as Promise<EdgeResource[]>, goals.edges('goal-tasks', id.value) as Promise<EdgeResource[]>, goals.edges('goal-plans', id.value) as Promise<EdgeResource[]>,
  ])
  if (habitEdges.status === 'fulfilled') for (const edge of habitEdges.value) if (edge.habit_id) rows.push({ kind: 'habit', id: edge.habit_id, name: edge.name, label: '习惯', source: 'edge', edgeKind: 'goal-habits' })
  if (taskEdges.status === 'fulfilled') for (const edge of taskEdges.value) if (edge.task_id) rows.push({ kind: 'task', id: edge.task_id, name: edge.name, label: '任务', source: 'edge', edgeKind: 'goal-tasks' })
  if (planEdges.status === 'fulfilled') for (const edge of planEdges.value) if (edge.plan_id) rows.push({ kind: 'plan', id: edge.plan_id, name: edge.name, label: '长期计划', source: 'edge', edgeKind: 'goal-plans' })
  for (const link of localLinks()) {
    if (link.parentKind !== 'goal' || link.parentId !== id.value) continue
    if (!rows.some((row) => row.kind === link.childKind && row.id === link.childId)) {
      rows.push({ kind: link.childKind, id: link.childId, name: link.childName, label: kindLabel[link.childKind], source: 'local' })
    }
  }
  assoc.value = rows
}
async function unlink(item: AssocItem) {
  try {
    if (item.source === 'edge' && item.edgeKind) await goals.relation(item.edgeKind, id.value, item.id, false)
    dropLocalLink(item.kind, item.id)
    assoc.value = assoc.value.filter((row) => !(row.kind === item.kind && row.id === item.id))
    showToast(`已解除关联「${item.name}」`)
  } catch (error) { reportError(error) }
}
/* 派生创建：从目标内新建习惯/计划/任务，创建后按新条目差集自动关联 */
const deriveKind = ref<SyncChildKind | ''>('')
let deriveKnown: string[] = []
async function childIds(kind: SyncChildKind): Promise<Array<{ id: string; name: string }>> {
  if (kind === 'habit') { await habitsStore.loadList(); return habitsStore.habits.map((row) => ({ id: row.id, name: row.name })) }
  if (kind === 'plan') { await plansStore.loadMonth(app.today); return plansStore.plans.map((row) => ({ id: row.id, name: row.title })) }
  const rows = await useTaskV2Store().list()
  return rows.map((row) => ({ id: row.id, name: row.title }))
}
async function startDerive(kind: SyncChildKind) {
  try { deriveKnown = (await childIds(kind)).map((row) => row.id) } catch { deriveKnown = [] }
  deriveKind.value = kind
}
async function linkDerived(kind: SyncChildKind, childId: string, childName: string): Promise<boolean> {
  addLocalLink(kind, childId, childName)
  try {
    if (kind === 'habit') await goals.relation('goal-habits', id.value, childId, true)
    else if (kind === 'task') await goals.relation('goal-tasks', id.value, childId, true)
    else return false // 每日计划没有边接口，只记本机
    return true
  } catch { return false }
}
async function finishDerive(state: 'queued' | 'synced' | 'local') {
  const kind = deriveKind.value
  deriveKind.value = ''
  if (!kind) return
  if (state === 'queued') {
    const pending = readLocal<SyncPendingDerive[]>('lifeos.sync.v1.pendingDerive', [])
    pending.push({ parentKind: 'goal', parentId: id.value, childKind: kind, knownIds: deriveKnown, at: new Date().toISOString() })
    writeLocal('lifeos.sync.v1.pendingDerive', pending)
    showToast('已记在本机，联网同步后会自动关联到这个目标')
    return
  }
  try {
    const fresh = (await childIds(kind)).find((row) => !deriveKnown.includes(row.id))
    if (fresh) {
      const real = await linkDerived(kind, fresh.id, fresh.name)
      showToast(real ? `已创建并关联「${fresh.name}」` : `已创建「${fresh.name}」，关联记在本机`)
    } else showToast('已创建，但没识别出新条目，未能自动关联')
  } catch (error) { reportError(error) }
  void loadAssoc()
}
async function resolvePending() {
  const pending = readLocal<SyncPendingDerive[]>('lifeos.sync.v1.pendingDerive', [])
  const mine = pending.filter((row) => row.parentKind === 'goal' && row.parentId === id.value)
  if (!mine.length) return
  const rest = pending.filter((row) => !mine.includes(row))
  for (const row of mine) {
    try {
      const fresh = (await childIds(row.childKind)).find((item) => !row.knownIds.includes(item.id))
      if (fresh) await linkDerived(row.childKind, fresh.id, fresh.name)
      else rest.push(row)
    } catch { rest.push(row) }
  }
  writeLocal('lifeos.sync.v1.pendingDerive', rest)
}
/* 完成目标：三选项（保留继续为默认） */
const completeOpen = ref(false)
const completeChoice = ref<'keep' | 'all' | 'unlink-all'>('keep')
const completing = ref(false)
async function completeChild(item: AssocItem) {
  if (item.kind === 'habit') {
    await habitsStore.loadMonth(app.today)
    await setHabitCompleted(item.id, app.today, true, habitsStore.isHabitCompletedOn(item.id, app.today))
  } else if (item.kind === 'task') {
    const rows = await useTaskV2Store().list()
    await setTaskDone(item.id, true, rows.find((row) => row.id === item.id))
  } else if (item.edgeKind === 'goal-plans') {
    const plan = await longStore.detail(item.id)
    if (plan.confirmation !== 'completed') await longStore.action(item.id, { operation_id: crypto.randomUUID(), expected_revision: plan.revision, action: 'confirm' })
  } else {
    await setPlanDone(item.id, true)
  }
}
async function doCompleteGoal() {
  const current = goal.data.value
  if (!current || completing.value) return
  completing.value = true
  let finished = 0
  let unlinked = 0
  const failures: string[] = []
  try {
    if (completeChoice.value !== 'keep') {
      for (const item of [...assoc.value]) {
        try { await completeChild(item); finished += 1 } catch { failures.push(item.name) }
        if (completeChoice.value === 'unlink-all') {
          try {
            if (item.source === 'edge' && item.edgeKind) await goals.relation(item.edgeKind, id.value, item.id, false)
            dropLocalLink(item.kind, item.id)
            unlinked += 1
          } catch { failures.push(`${item.name}解除关联`) }
        }
      }
    }
    await goals.action(id.value, { operation_id: crypto.randomUUID(), expected_revision: current.revision, action: 'confirm' })
    completeOpen.value = false
    showToast(`已完成目标：关联 ${assoc.value.length} 项${completeChoice.value === 'keep' ? '保留继续' : `，${finished} 项一并完成`}${unlinked ? `，${unlinked} 项已解除关联` : ''}${failures.length ? `；未成功：${failures.join('、')}` : ''}`)
    goal.retry()
    void loadAssoc()
  } catch (error) { reportError(error) } finally { completing.value = false }
}
/* 里程碑达成条件（阈值）：设置存本机，累计从打卡/完成数据真算 */
const thresholds = ref<Record<string, SyncThreshold>>(readLocal('lifeos.sync.v1.thresholds', {}))
const habitCountRange = ref('')
async function ensureHabitCounts() {
  const rows = Object.values(thresholds.value)
  if (!rows.some((row) => row.mode !== 'manual' && row.sources.some((source) => source.kind === 'habit'))) return
  const start = rows.reduce((min, row) => {
    const from = row.includeHistory ? addDays(app.today, -730) : (row.since || app.today)
    return from < min ? from : min
  }, app.today)
  if (habitCountRange.value === start) return
  try {
    const stats = await habitHistoryApi.stats(start, app.today)
    habitDayCounts.value = stats.days.flatMap((day) => day.items.filter((item) => item.completed).map((item) => ({ habitId: item.habit_id, date: day.date })))
    habitCountRange.value = start
  } catch { /* 读不到打卡统计时累计显示为已加载部分，不假装。 */ }
}
const habitDayCounts = ref<Array<{ habitId: string; date: string }>>([])
const coreTaskRows = ref<Array<{ id: string; done: boolean; completedOn: string }>>([])
async function loadCumulativeBase() {
  await Promise.allSettled([habitsStore.loadList(), plansStore.loadMonth(app.today)])
  try {
    const rows = await useTaskV2Store().list()
    coreTaskRows.value = rows.map((row) => ({
      id: row.id, done: row.outcome === 'completed' || row.status === 'completed',
      completedOn: row.completed_at ? row.completed_at.slice(0, 10) : '',
    }))
  } catch { /* 任务累计读不到时按 0 显示并在报告说明。 */ }
  await ensureHabitCounts()
}
function sourceCount(source: SyncThresholdSource, setting: SyncThreshold): number {
  const from = setting.includeHistory ? '0000-00-00' : (setting.since || app.today)
  if (source.kind === 'habit') return habitDayCounts.value.filter((row) => row.habitId === source.id && row.date >= from).length
  if (source.kind === 'task') {
    const row = coreTaskRows.value.find((item) => item.id === source.id)
    return row?.done && (!row.completedOn || row.completedOn >= from) ? 1 : 0
  }
  return plansStore.plans.filter((row) => row.id === source.id && row.done && row.date >= from).length
}
function currentOf(setting?: SyncThreshold): number {
  if (!setting || setting.mode === 'manual') return 0
  const total = setting.sources.reduce((sum, source) => sum + sourceCount(source, setting) * (setting.mode === 'amount' ? (source.amountPer || 1) : 1), 0)
  return Math.round(total * 100) / 100
}
const thresholdOf = (milestoneId: string) => thresholds.value[`milestone:${milestoneId}`]
const thresholdEditor = ref<{ milestone: MilestoneResource } | null>(null)
const draft = ref({ mode: 'manual' as SyncThreshold['mode'], threshold: 10, unit: '', includeHistory: true, selected: [] as string[], amountPer: {} as Record<string, number> })
const sourceOptions = computed(() => {
  const rows = assoc.value.map((item) => ({ kind: item.kind, id: item.id, name: item.name, label: item.label }))
  for (const habit of habitsStore.habits) if (!rows.some((row) => row.kind === 'habit' && row.id === habit.id)) rows.push({ kind: 'habit', id: habit.id, name: habit.name, label: '习惯' })
  return rows
})
function openThreshold(item: MilestoneResource) {
  const setting = thresholdOf(item.id)
  draft.value = {
    mode: setting?.mode ?? 'manual', threshold: setting?.threshold ?? 10, unit: setting?.unit ?? '',
    includeHistory: setting?.includeHistory ?? true,
    selected: setting?.sources.map((source) => `${source.kind}:${source.id}`) ?? [],
    amountPer: Object.fromEntries((setting?.sources ?? []).map((source) => [`${source.kind}:${source.id}`, source.amountPer || 1])),
  }
  thresholdEditor.value = { milestone: item }
}
const draftSetting = computed<SyncThreshold>(() => ({
  mode: draft.value.mode, threshold: draft.value.threshold, unit: draft.value.unit,
  includeHistory: draft.value.includeHistory, since: thresholdEditor.value ? (thresholdOf(thresholdEditor.value.milestone.id)?.since || app.today) : app.today,
  sources: sourceOptions.value.filter((row) => draft.value.selected.includes(`${row.kind}:${row.id}`))
    .map((row) => ({ kind: row.kind, id: row.id, name: row.name, amountPer: draft.value.amountPer[`${row.kind}:${row.id}`] || 1 })),
  updatedAt: new Date().toISOString(),
}))
const thresholdChanged = computed(() => {
  if (!thresholdEditor.value) return false
  const old = thresholdOf(thresholdEditor.value.milestone.id)
  return Boolean(old && old.mode !== 'manual' && (old.threshold !== draft.value.threshold || old.mode !== draft.value.mode))
})
async function saveThreshold() {
  if (!thresholdEditor.value) return
  const key = `milestone:${thresholdEditor.value.milestone.id}`
  const old = thresholds.value[key]
  thresholds.value = { ...thresholds.value, [key]: { ...draftSetting.value, achievedBy: old?.achievedBy ?? null } }
  writeLocal('lifeos.sync.v1.thresholds', thresholds.value)
  await ensureHabitCounts()
  const setting = thresholds.value[key]
  showToast(setting.mode === 'manual' ? '已保存达成条件：手动确认' : `已保存并重新计算：当前 ${currentOf(setting)} / 阈值 ${setting.threshold}${setting.unit || ''}${currentOf(setting) >= setting.threshold ? '，已达标' : ''}`)
  thresholdEditor.value = null
}
async function actWithOrigin(item: MilestoneResource, action: 'confirm' | 'reopen', origin: 'manual' | 'cumulative') {
  const key = `milestone:${item.id}`
  if (thresholds.value[key]) {
    thresholds.value = { ...thresholds.value, [key]: { ...thresholds.value[key], achievedBy: action === 'confirm' ? origin : null } }
    writeLocal('lifeos.sync.v1.thresholds', thresholds.value)
  }
  await act(item, action)
}
watch(id, () => { void loadAssoc(); void resolvePending().then(loadAssoc); void loadCumulativeBase() }, { immediate: true })

</script>

<template>
  <div data-testid="mobile-goal">
    <header class="subpage-head">
      <RouterLink class="m-back" to="/goals" aria-label="返回">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m14.5 5.5-6.5 6.5 6.5 6.5" /></svg>
      </RouterLink>
      <h1>目标详情</h1>
    </header>
    <p v-if="goal.error.value" class="m-error">{{ goal.error.value }}</p>
    <section class="m-card goal-detail-card">
      <div class="goal-detail-top">
        <span class="tile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="8.5" /><circle cx="12" cy="12" r="4.8" /><circle cx="12" cy="12" r="1.3" fill="currentColor" stroke="none" /></svg></span>
        <div class="goal-detail-main">
          <h2 class="goal-detail-title">{{ goal.data.value?.name || '目标' }}</h2>
          <p class="goal-detail-meta">
            {{ goal.data.value?.target_date ? `目标日期 ${goal.data.value.target_date}` : '没有目标日期' }}
            <template v-if="goal.data.value?.description"> · {{ goal.data.value.description }}</template>
          </p>
        </div>
      </div>
      <div class="goal-progress-row">
        <div class="bar-track" aria-hidden="true"><div class="bar-fill" :style="{ width: `${rate}%` }" /></div>
        <span class="objective-pct">{{ rate }}%</span>
      </div>
      <p class="objective-foot"><span>里程碑 <b>{{ done }}/{{ ordered.length }}</b></span><span v-if="ordered.length && done === ordered.length">已全部达成</span></p>
      <button v-if="goal.data.value && goal.data.value.confirmation !== 'completed'" class="complete-parent" type="button" :disabled="!canWriteF3" @click="completeChoice = 'keep'; completeOpen = true">完成目标</button>
      <p v-else-if="goal.data.value" class="parent-done">已完成</p>
    </section>

    <section class="m-card assoc-card" aria-label="关联摘要">
      <div class="assoc-head">
        <b>关联 {{ assoc.length }} 项</b>
        <span>习惯 {{ assocCounts.habit }} · 计划 {{ assocCounts.plan }} · 任务 {{ assocCounts.task }}</span>
      </div>
      <p v-if="!assoc.length" class="assoc-empty">还没有关联项。可以从这里派生创建，创建后自动关联。</p>
      <ul v-else class="assoc-list">
        <li v-for="item in (assocOpen ? assoc : assoc.slice(0, 3))" :key="item.kind + item.id">
          <span class="assoc-kind">{{ item.label }}</span>
          <span class="assoc-name">{{ item.name }}</span>
          <button type="button" @click="unlink(item)">解除</button>
        </li>
      </ul>
      <button v-if="assoc.length > 3" class="assoc-more" type="button" @click="assocOpen = !assocOpen">{{ assocOpen ? '收起' : `查看详情（全部 ${assoc.length} 项）` }}</button>
      <div class="derive-row">
        <span>派生创建</span>
        <button type="button" @click="startDerive('habit')">＋习惯</button>
        <button type="button" @click="startDerive('plan')">＋计划</button>
        <button type="button" @click="startDerive('task')">＋任务</button>
      </div>
    </section>

    <div class="group-head">
      <h2>里程碑</h2><span class="count-pill">{{ done }}/{{ ordered.length }}</span>
      <button class="milestone-create" type="button" :disabled="!canWriteF3" @click="editing = undefined; editor = true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14" /></svg>
        新建里程碑
      </button>
    </div>
    <p v-if="milestones.error.value" class="m-error">{{ milestones.error.value }}</p>
    <section v-if="!ordered.length" class="m-card milestone-empty">
      <span class="tile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M5 21V4" /><path d="M5 4.5c4-2 7 2 12 0v8c-5 2-8-2-12 0" /></svg></span>
      <b>还没有里程碑</b>
      <p>把目标拆成几个能确认的节点，达成一个就点亮一个。</p>
    </section>
    <ol v-else class="m-card milestone-timeline">
      <li
        v-for="item in ordered"
        :id="`milestone-${item.id}`"
        :key="item.id"
        class="milestone-row"
        :class="{ 'is-achieved': item.completed, 'is-next': item.id === nextId, 'is-focus': focus === item.id }"
      >
        <span class="milestone-node" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.8 4.6 4.6L19 7" /></svg>
        </span>
        <div class="milestone-main">
          <strong class="milestone-name">{{ item.name }}</strong>
          <p class="milestone-meta">
            <span class="milestone-status" :class="{ 'is-achieved': item.completed, 'is-next': item.id === nextId }">{{ item.completed ? '已达成' : item.id === nextId ? '下一个' : '未达成' }}</span>
            <span>{{ item.expected_on || '没有预期日期' }}</span>
          </p>
          <p v-if="item.description" class="milestone-desc">{{ item.description }}</p>
          <p v-if="thresholdOf(item.id) && thresholdOf(item.id)!.mode !== 'manual'" class="threshold-line">
            <span class="threshold-badge" :class="{ 'is-hit': currentOf(thresholdOf(item.id)) >= thresholdOf(item.id)!.threshold }">
              {{ item.completed ? (thresholdOf(item.id)!.achievedBy === 'cumulative' ? '累计达成' : '手动达成') : currentOf(thresholdOf(item.id)) >= thresholdOf(item.id)!.threshold ? '累计已达标' : '累计中' }}
            </span>
            进度 {{ currentOf(thresholdOf(item.id)) }} / {{ thresholdOf(item.id)!.threshold }}{{ thresholdOf(item.id)!.unit || (thresholdOf(item.id)!.mode === 'count' ? ' 次' : '') }}
            <span class="threshold-src">来源 {{ thresholdOf(item.id)!.sources.length }} 项{{ thresholdOf(item.id)!.includeHistory ? ' · 含历史' : ` · 自 ${thresholdOf(item.id)!.since} 起` }}</span>
          </p>
          <p v-else-if="item.completed" class="threshold-line"><span class="threshold-badge">手动达成</span></p>
          <div class="milestone-actions">
            <button class="act" type="button" :disabled="!canWriteF3" @click="editing = item; editor = true">编辑</button>
            <button class="act" type="button" @click="openThreshold(item)">达成条件</button>
            <button v-if="!item.completed && thresholdOf(item.id) && thresholdOf(item.id)!.mode !== 'manual' && currentOf(thresholdOf(item.id)) >= thresholdOf(item.id)!.threshold" class="act is-main" type="button" :disabled="!canWriteF3" @click="actWithOrigin(item, 'confirm', 'cumulative')">确认达成（累计）</button>
            <button v-else class="act is-main" type="button" :disabled="!canWriteF3" @click="actWithOrigin(item, item.completed ? 'reopen' : 'confirm', 'manual')">{{ item.completed ? '重新打开' : '确认达成' }}</button>
            <button class="act is-danger" type="button" :disabled="!canWriteF3" @click="destroy(item)">删除</button>
          </div>
        </div>
      </li>
    </ol>

    <RecordSheet v-if="deriveKind" :kind="deriveKind" :title="deriveKind === 'habit' ? '新建习惯' : deriveKind === 'plan' ? '新建计划' : '新建任务'" :date="app.today" @close="deriveKind = ''" @done="finishDerive" />
    <BottomSheet v-if="completeOpen" title="完成目标" @close="completeOpen = false">
      <p class="sheet-lead">这个目标关联了 {{ assoc.length }} 项（习惯 {{ assocCounts.habit }} · 计划 {{ assocCounts.plan }} · 任务 {{ assocCounts.task }}）。关联项怎么处理？</p>
      <div class="choice-list" role="radiogroup" aria-label="关联项处理方式">
        <button class="choice" :class="{ 'is-on': completeChoice === 'keep' }" type="button" role="radio" :aria-checked="completeChoice === 'keep'" @click="completeChoice = 'keep'"><b>保留关联，继续进行</b><span>只完成目标，关联项照常推进（默认）</span></button>
        <button class="choice" :class="{ 'is-on': completeChoice === 'all' }" type="button" role="radio" :aria-checked="completeChoice === 'all'" @click="completeChoice = 'all'"><b>一并完成关联项</b><span>关联的习惯今日打卡、计划与任务标记完成，关联保留</span></button>
        <button class="choice" :class="{ 'is-on': completeChoice === 'unlink-all' }" type="button" role="radio" :aria-checked="completeChoice === 'unlink-all'" @click="completeChoice = 'unlink-all'"><b>解除关联并全部一并完成</b><span>先解除全部关联，再一并完成关联项</span></button>
      </div>
      <button class="sheet-save" type="button" :disabled="completing" @click="doCompleteGoal">{{ completing ? '处理中…' : '完成目标' }}</button>
    </BottomSheet>
    <BottomSheet v-if="thresholdEditor" :title="`达成条件 · ${thresholdEditor.milestone.name}`" @close="thresholdEditor = null">
      <div class="choice-list is-row" role="radiogroup" aria-label="达成方式">
        <button v-for="option in [{ id: 'manual', label: '手动' }, { id: 'count', label: '累计次数' }, { id: 'amount', label: '累计量' }]" :key="option.id" class="choice is-small" :class="{ 'is-on': draft.mode === option.id }" type="button" role="radio" :aria-checked="draft.mode === option.id" @click="draft.mode = option.id as typeof draft.mode">{{ option.label }}</button>
      </div>
      <template v-if="draft.mode !== 'manual'">
        <div class="field-row">
          <label class="field"><span>阈值</span><input v-model.number="draft.threshold" type="number" min="1" inputmode="decimal"></label>
          <label v-if="draft.mode === 'amount'" class="field"><span>单位</span><input v-model="draft.unit" type="text" maxlength="8" placeholder="如 公里"></label>
        </div>
        <p class="field-label">累计来源（可多选）</p>
        <div class="source-list">
          <label v-for="row in sourceOptions" :key="row.kind + row.id" class="source-row">
            <input v-model="draft.selected" type="checkbox" :value="`${row.kind}:${row.id}`">
            <span class="assoc-kind">{{ row.label }}</span><span class="assoc-name">{{ row.name }}</span>
            <span v-if="draft.mode === 'amount' && draft.selected.includes(`${row.kind}:${row.id}`)" class="amount-per">每次计
              <input v-model.number="draft.amountPer[`${row.kind}:${row.id}`]" type="number" min="0" step="any" inputmode="decimal" @click.stop>
            </span>
          </label>
          <p v-if="!sourceOptions.length" class="assoc-empty">暂无可选来源，先关联或创建习惯。</p>
        </div>
        <label class="switch-row"><span>包含历史<b>把设置之前的完成也算进来</b></span>
          <button class="mini-switch" type="button" role="switch" :aria-checked="draft.includeHistory" aria-label="包含历史" @click="draft.includeHistory = !draft.includeHistory" />
        </label>
        <p class="recalc-hint">当前进度 {{ currentOf(draftSetting) }} / {{ draft.threshold }}{{ draft.unit || '' }}{{ currentOf(draftSetting) >= draft.threshold ? '，已达标' : '，未达标' }}<template v-if="thresholdChanged">。阈值已变更，保存后按新阈值重新计算。</template></p>
      </template>
      <p v-else class="sheet-lead">手动达成：到时候点「确认达成」即可，不自动累计。</p>
      <button class="sheet-save" type="button" :disabled="draft.mode !== 'manual' && (!draft.selected.length || !(draft.threshold > 0))" @click="saveThreshold">保存达成条件</button>
    </BottomSheet>
    <p v-if="toast" class="sync-toast" role="status">{{ toast }}</p>
    <RecordSheet v-if="editor" kind="milestone" :title="editing ? '编辑里程碑' : '新建里程碑'" :date="app.today" :goal-id="id" :milestone="editing" @close="editor = false" @done="editor = false; milestones.retry()" />
  </div>
</template>

<style scoped>
/* 子页头（原型 .subpage-head；返回钮用全局 .m-back 原语） */
.subpage-head { display: flex; align-items: center; gap: 12px; padding: 8px 2px 18px; }
.subpage-head h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }

/* 目标详情卡（原型 .goal-detail-* 照抄取值） */
.goal-detail-card { padding: 18px; }
.goal-detail-top { display: flex; gap: 13px; align-items: flex-start; }
.goal-detail-card .tile {
  width: 46px;
  height: 46px;
  border-radius: 15px;
  display: grid;
  place-items: center;
  flex: none;
  background: var(--primary-soft);
  color: var(--primary);
}
.goal-detail-card .tile svg { width: 24px; height: 24px; }
.goal-detail-main { flex: 1; min-width: 0; }
.goal-detail-title { font-size: 19px; font-weight: 750; line-height: 1.35; letter-spacing: -0.01em; overflow-wrap: anywhere; }
.goal-detail-meta { font-size: 12.5px; color: var(--ink-2); margin-top: 4px; line-height: 1.55; overflow-wrap: anywhere; }
.goal-progress-row { display: flex; align-items: center; gap: 13px; margin-top: 17px; }
.bar-track {
  flex: 1;
  height: 8px;
  background: var(--bar-track);
  border-radius: 999px;
  overflow: hidden;
}
.bar-fill {
  height: 100%;
  background: var(--primary);
  border-radius: inherit;
  transition: width 0.38s cubic-bezier(0.22, 1, 0.36, 1);
}
.objective-pct {
  font-size: 19px;
  font-weight: 800;
  color: var(--primary-ink);
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  flex: none;
}
.objective-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 9px;
  font-size: 12px;
  color: var(--ink-2);
}
.objective-foot b { color: var(--ink); font-weight: 600; }

/* 里程碑分区头 + 新建钮 */
.group-head { display: flex; align-items: center; gap: 8px; margin: 23px 4px 10px; }
.group-head h2 { font-size: 16.5px; font-weight: 700; }
.count-pill {
  font-size: 11.5px;
  font-weight: 700;
  color: var(--primary-ink);
  background: var(--primary-soft);
  border-radius: 999px;
  padding: 2px 8px;
  font-variant-numeric: tabular-nums;
}
.milestone-create {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 5px;
  flex: none;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--primary-ink);
  background: var(--primary-soft);
  border: 1px solid var(--primary-border);
  border-radius: 999px;
  padding: 8px 12px;
  min-height: 38px;
}
.milestone-create svg { width: 15px; height: 15px; }
.milestone-create:disabled { opacity: 0.38; cursor: default; }

/* 里程碑竖向时间线（原型 .milestone-* 照抄取值） */
.milestone-timeline { padding: 7px 16px; list-style: none; margin: 0; }
.milestone-row {
  display: grid;
  grid-template-columns: 26px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
  position: relative;
  padding: 15px 0;
  transition: background 0.45s ease, box-shadow 0.45s ease;
}
.milestone-row::before {
  content: "";
  position: absolute;
  left: 12.5px;
  top: 0;
  bottom: 0;
  width: 1.5px;
  background: var(--line);
}
.milestone-row:first-child::before { top: 28px; }
.milestone-row:last-child::before { bottom: calc(100% - 28px); }
.milestone-row:only-child::before { display: none; }
/* 从搜索定位过来：整行短暂亮一下，眼睛不用自己找 */
.milestone-row.is-focus {
  background: var(--primary-soft);
  box-shadow: 0 0 0 7px var(--primary-soft);
  border-radius: 14px;
}
.milestone-node {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  position: relative;
  z-index: 1;
  background: var(--card);
  border: 2px solid var(--check-border);
  color: transparent;
}
.milestone-node svg { width: 14px; height: 14px; }
.milestone-row.is-achieved .milestone-node {
  background: var(--primary);
  border-color: var(--primary);
  color: var(--on-primary);
}
.milestone-row.is-next .milestone-node {
  border-color: var(--primary);
  box-shadow: 0 0 0 4px var(--primary-soft);
}
.milestone-main { min-width: 0; }
.milestone-name { display: block; font-size: 15.5px; font-weight: 650; line-height: 1.42; color: var(--ink); overflow-wrap: anywhere; }
.milestone-row.is-achieved .milestone-name { color: var(--ink-2); }
.milestone-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 3px 7px;
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--ink-2);
  font-variant-numeric: tabular-nums;
}
.milestone-status { font-weight: 700; }
.milestone-status.is-achieved, .milestone-status.is-next { color: var(--primary-ink); }
.milestone-desc {
  margin-top: 5px;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--ink-2);
  overflow-wrap: anywhere;
}
/* 行内操作：沿用原型弹窗次级/危险按钮的配色，收成紧凑胶囊 */
.milestone-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.milestone-actions .act {
  min-height: 36px;
  padding: 7px 14px;
  border-radius: 999px;
  background: var(--surface);
  border: 1px solid var(--line);
  color: var(--ink-2);
  font-size: 12.5px;
  font-weight: 700;
}
.milestone-actions .act.is-main {
  background: var(--primary-soft);
  border-color: var(--primary-border);
  color: var(--primary-ink);
}
.milestone-actions .act.is-danger {
  background: var(--now-soft);
  border-color: var(--now-border);
  color: var(--red);
}
.milestone-actions .act:disabled { opacity: 0.38; cursor: default; }

/* 空状态 */
.milestone-empty { padding: 24px 20px; text-align: center; }
.milestone-empty .tile {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  margin: 0 auto 11px;
  background: var(--primary-soft);
  color: var(--primary);
}
.milestone-empty .tile svg { width: 23px; height: 23px; }
.milestone-empty b { display: block; font-size: 15px; }
.milestone-empty p { font-size: 12.5px; line-height: 1.7; color: var(--ink-2); margin: 5px 0 0; }


.complete-parent { width: 100%; min-height: 48px; margin-top: 15px; border-radius: 15px; background: var(--primary); color: var(--on-primary); font-size: 15px; font-weight: 700; }
.complete-parent:disabled { opacity: 0.38; }
.parent-done { margin-top: 13px; color: var(--primary-ink); font-size: 13px; font-weight: 700; }
.assoc-card { margin-top: 14px; padding: 16px 18px; }
.assoc-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.assoc-head b { font-size: 15.5px; }
.assoc-head span { color: var(--ink-2); font-size: 12.5px; }
.assoc-empty { margin-top: 8px; color: var(--ink-2); font-size: 13px; line-height: 1.65; }
.assoc-list { list-style: none; margin: 10px 0 0; padding: 0; }
.assoc-list li { display: flex; align-items: center; gap: 8px; padding: 8px 0; border-top: 1px solid var(--surface-2); }
.assoc-kind { flex: none; padding: 2px 8px; border-radius: 999px; background: var(--primary-soft); color: var(--primary-ink); font-size: 11.5px; font-weight: 700; }
.assoc-name { flex: 1; min-width: 0; font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
.assoc-list button { flex: none; min-height: 34px; padding: 4px 10px; color: var(--red); font-size: 12.5px; font-weight: 700; }
.assoc-more { margin-top: 6px; min-height: 36px; color: var(--primary); font-size: 13px; font-weight: 700; }
.derive-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--surface-2); }
.derive-row span { color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.derive-row button { min-height: 38px; padding: 7px 13px; border: 1px solid var(--primary-border); border-radius: 999px; background: var(--primary-soft); color: var(--primary-ink); font-size: 13px; font-weight: 700; }
.threshold-line { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-top: 7px; font-size: 12.5px; color: var(--ink-2); font-variant-numeric: tabular-nums; }
.threshold-badge { padding: 2px 8px; border-radius: 999px; background: var(--surface-2); color: var(--ink-2); font-size: 11.5px; font-weight: 700; }
.threshold-badge.is-hit { background: var(--primary-soft); color: var(--primary-ink); }
.threshold-src { color: var(--ink-3); }
.sheet-lead { color: var(--ink-2); font-size: 14px; line-height: 1.7; margin-bottom: 14px; }
.choice-list { display: grid; gap: 10px; }
.choice-list.is-row { grid-template-columns: repeat(3, 1fr); margin-bottom: 14px; }
.choice { display: block; width: 100%; padding: 14px 16px; border: 1px solid var(--line); border-radius: 16px; background: var(--surface); text-align: left; }
.choice b { display: block; font-size: 15px; }
.choice span { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12.5px; line-height: 1.55; }
.choice.is-small { padding: 11px 6px; text-align: center; font-size: 14px; font-weight: 700; }
.choice.is-on { border-color: var(--primary); background: var(--primary-soft); }
.sheet-save { width: 100%; min-height: 52px; margin-top: 16px; border-radius: 16px; background: var(--primary); color: var(--on-primary); font-size: 15.5px; font-weight: 700; }
.sheet-save:disabled { opacity: 0.38; }
.field-row { display: flex; gap: 10px; }
.field { flex: 1; display: block; }
.field span, .field-label { display: block; margin-bottom: 6px; color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.field-label { margin-top: 16px; }
.field input { width: 100%; min-height: 48px; padding: 11px 13px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); font-size: 15.5px; }
.source-list { display: grid; gap: 2px; max-height: 240px; overflow-y: auto; }
.source-row { display: flex; align-items: center; gap: 8px; padding: 9px 2px; border-top: 1px solid var(--surface-2); cursor: pointer; }
.source-row input[type="checkbox"] { width: 19px; height: 19px; flex: none; accent-color: var(--primary); }
.amount-per { display: flex; align-items: center; gap: 5px; flex: none; color: var(--ink-2); font-size: 12px; }
.amount-per input { width: 62px; min-height: 36px; padding: 6px 8px; border: 1px solid var(--line); border-radius: 10px; background: var(--card); font-size: 14px; }
.switch-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 16px; font-size: 14.5px; font-weight: 600; }
.switch-row b { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12px; font-weight: 500; }
.mini-switch { position: relative; width: 52px; height: 32px; flex: none; border: 1px solid var(--line); border-radius: 999px; background: var(--surface-2); transition: background 0.2s ease; }
.mini-switch::after { content: ""; position: absolute; top: 3px; left: 3px; width: 24px; height: 24px; border-radius: 50%; background: #fff; box-shadow: 0 1px 4px rgba(28,48,65,.25); transition: transform 0.22s cubic-bezier(.22,1,.36,1); }
.mini-switch[aria-checked="true"] { border-color: var(--primary); background: var(--primary); }
.mini-switch[aria-checked="true"]::after { transform: translateX(20px); }
.recalc-hint { margin-top: 13px; padding: 11px 13px; border-radius: 13px; background: var(--primary-soft); color: var(--primary-ink); font-size: 13px; line-height: 1.65; }
.sync-toast { position: fixed; left: 18px; right: 18px; bottom: calc(84px + env(safe-area-inset-bottom)); z-index: 45; max-width: 524px; margin: 0 auto; padding: 13px 16px; border-radius: 15px; background: var(--ink); color: var(--bg); font-size: 13.5px; line-height: 1.6; box-shadow: var(--shadow); }

@media (prefers-reduced-motion: reduce) {
  .milestone-row, .bar-fill { transition: none; }
}
</style>
