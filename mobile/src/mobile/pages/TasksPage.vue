<script setup lang="ts">
import { computed, inject, onMounted, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MobileTop from '@/mobile/parts/MobileTop.vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import { useAppStore } from '@/stores/app'
import { useTasksStore } from '@/stores/tasks'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useTaskV2Store } from '@/stores/taskV2'
import { f3Mode } from '@/config/api'
import { groupTasks } from '@/mobile/logic'
import { badgeFor } from '@/mobile/offline'
import { removeEntity, saveCoreTask, saveLegacyTask, setHabitCompleted, setPlanDone, setTaskDone, taskOverlay } from '@/mobile/actions'
import { reportError, showUndo } from '@/mobile/feedback'
import { recoAddedVersion } from '@/mobile/profile'
import { useEdgeSpring } from '@/mobile/spring'
import type { EdgeResource, GoalResource, PhaseResource, PlanResource, SyncChildKind, SyncLink, SyncPendingDerive, SyncThreshold, SyncThresholdSource } from '@/types/planning'
import CalendarSheet from '@/mobile/parts/CalendarSheet.vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useVersionedWorkspace } from '@/stores/versionedWorkspace'
import { habitHistoryApi } from '@/utils/apiClient'
import { addDays } from '@/utils/date'
import type { TaskResourceV2 } from '@/types/taskV2'
import type { Task } from '@/types'

const app = useAppStore()
const legacyTasks = useTasksStore()
const goalsStore = useGoalsStore()
const longStore = useLongTermPlansStore()
const taskV2 = useTaskV2Store()
const route = useRoute()
const router = useRouter()
const modern = f3Mode !== 'legacy'
const createRequest = inject<Ref<string>>('mobileCreate', ref(''))
const localSegment = ref<'task' | 'goal' | 'long'>('task')
const segment = computed(() => route.name === 'goals' ? 'goal' : route.name === 'long-term-plans' ? 'long' : localSegment.value)
const editor = ref<'task' | 'goal' | 'long' | ''>('')
const task = ref<Task>()
const coreTask = ref<TaskResourceV2>()
const goal = ref<GoalResource>()
const longPlan = ref<PlanResource>()
const goals = ref<GoalResource[]>([])
const longs = ref<PlanResource[]>([])
const coreTasks = ref<TaskResourceV2[]>([])
const error = ref('')
const doneOpen = ref(true)
const reduced = ref(window.matchMedia('(prefers-reduced-motion: reduce)').matches)
const edges = ref<{ left: number; right: number } | null>(null)
const spring = useEdgeSpring(edges, reduced)
const track = ref<HTMLElement>()
const labels = ['任务', '目标', '长期计划']
function dueText(due?: string | null) {
  if (!due) return '没有截止日期'
  return due === app.today ? '今天' : due
}

const legacyGroups = computed(() => groupTasks(
  legacyTasks.tasks.map((item) => ({ ...item, done: taskOverlay(item.id, item.status === 'done'), life: undefined, status: item.status })),
  app.today,
))
const coreGroups = computed(() => groupTasks(
  coreTasks.value.map((item) => ({
    ...item,
    done: taskOverlay(item.id, item.outcome === 'completed' || item.status === 'completed'),
  })),
  app.today,
))
const legacyHasTasks = computed(() => legacyGroups.value.due.length + legacyGroups.value.doing.length + legacyGroups.value.done.length > 0)
const coreHasTasks = computed(() => coreGroups.value.due.length + coreGroups.value.doing.length + coreGroups.value.done.length > 0)

function measure() {
  const root = track.value
  const index = segment.value === 'goal' ? 1 : segment.value === 'long' ? 2 : 0
  const cell = root?.querySelectorAll<HTMLElement>('button')[index]
  if (!root || !cell) return
  const box = root.getBoundingClientRect()
  const item = cell.getBoundingClientRect()
  edges.value = { left: item.left - box.left, right: item.right - box.left }
}
watch(segment, () => requestAnimationFrame(measure))
/* 系统推荐添加后刷新列表，关掉面板就能看到新任务 / 目标 / 长期计划。 */
watch(recoAddedVersion, () => { void load() })
onMounted(() => {
  measure()
  void load()
})
async function load() {
  error.value = ''
  try {
    if (modern) {
      goals.value = await goalsStore.list()
      longs.value = await longStore.list()
      coreTasks.value = await taskV2.list()
      void loadProgress()
      void resolvePending()
    } else await legacyTasks.fetchTasks()
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '没有读到列表' }
}
function choose(index: number) {
  const next = index === 1 ? 'goal' : index === 2 ? 'long' : 'task'
  localSegment.value = next
  if (!modern) return
  void router.push(next === 'goal' ? '/goals' : next === 'long' ? '/long-term-plans' : '/tasks')
}
watch(createRequest, (value) => {
  if (value === 'task' || value === 'goal' || value === 'long') {
    editor.value = value
    task.value = undefined
    coreTask.value = undefined
    goal.value = undefined
    longPlan.value = undefined
    createRequest.value = ''
  }
})
async function toggleLegacy(item: Task, done: boolean) {
  try {
    const state = await setTaskDone(item.id, !done)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : done ? '已取消完成' : '已完成任务', () => setTaskDone(item.id, done))
  } catch (cause) { reportError(cause) }
}
async function toggleCore(item: TaskResourceV2, done: boolean) {
  try {
    const state = await setTaskDone(item.id, !done, item)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : done ? '已取消完成' : '已完成任务', () => setTaskDone(item.id, done))
    if (state === 'synced') await load()
  } catch (cause) { reportError(cause) }
}
async function destroy(kind: 'tasks' | 'goals' | 'plans', id: string) {
  try {
    await removeEntity(kind, id)
    showUndo('已删除', async () => { throw new Error('请到回收站恢复。离线时不会假装已经恢复。') })
    await load()
  } catch (cause) { reportError(cause) }
}
const pillStyle = computed(() => ({ left: `${spring.left.value}px`, width: `${Math.max(0, spring.right.value - spring.left.value)}px` }))
/* ---- 同步 B：已逾期 / 进度真算 / 长期计划关联·阶段·派生·完成 ----
 * 真关联走 edges API；每日计划无边接口等情况用 localStorage
 * lifeos.sync.v1.links / pendingDerive / thresholds 兜底（键名见 types/planning.ts）。 */
const habitsStore = useHabitsStore()
const plansStore = usePlansStore()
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
/* 已逾期组：未完成且截止日早于今天，置顶并可快速改期 */
const overdueDays = (due?: string | null) => due ? Math.round((Date.parse(app.today) - Date.parse(due)) / 86_400_000) : 0
const legacyOverdue = computed(() => legacyGroups.value.doing.filter((item) => item.due && item.due < app.today)
  .sort((a, b) => String(a.due).localeCompare(String(b.due))))
const legacyDoing = computed(() => legacyGroups.value.doing.filter((item) => !(item.due && item.due < app.today)))
const coreOverdue = computed(() => coreGroups.value.doing.filter((item) => item.due && item.due < app.today)
  .sort((a, b) => String(a.due).localeCompare(String(b.due))))
const coreDoing = computed(() => coreGroups.value.doing.filter((item) => !(item.due && item.due < app.today)))
async function rescheduleLegacy(item: Task, target: string) {
  const before = item.due
  try {
    await saveLegacyTask(item.id, { title: item.title, priority: item.priority, status: item.status, due: target, note: item.note })
    showUndo(target === app.today ? '已改期到今天' : '已改期到明天', async () => {
      await saveLegacyTask(item.id, { title: item.title, priority: item.priority, status: item.status, due: before, note: item.note })
      await legacyTasks.fetchTasks()
    })
    await legacyTasks.fetchTasks()
  } catch (cause) { reportError(cause) }
}
async function rescheduleCore(item: TaskResourceV2, target: string) {
  const before = item.due || ''
  try {
    await saveCoreTask(item, { title: item.title, priority: item.priority, due: target, note: item.note || '' })
    showUndo(target === app.today ? '已改期到今天' : '已改期到明天', async () => {
      const fresh = (await taskV2.list()).find((row) => row.id === item.id)
      if (fresh) await saveCoreTask(fresh, { title: fresh.title, priority: fresh.priority, due: before, note: fresh.note || '' })
      await load()
    })
    await load()
  } catch (cause) { reportError(cause) }
}
/* 目标 / 长期计划卡进度真算：优先 progress 接口，缺失时按里程碑/阶段完成数，再缺失按时间进度 */
interface ProgressInfo { rate: number | null; foot: string }
const goalProgress = ref<Record<string, ProgressInfo>>({})
const longProgress = ref<Record<string, ProgressInfo>>({})
const phasesMap = ref<Record<string, PhaseResource[]>>({})
async function loadProgress() {
  await Promise.allSettled(goals.value.map(async (item) => {
    const [progress, miles] = await Promise.allSettled([goalsStore.progress(item.id), goalsStore.milestones(item.id)])
    const mileDone = miles.status === 'fulfilled' ? miles.value.filter((row) => row.completed).length : 0
    const mileTotal = miles.status === 'fulfilled' ? miles.value.length : 0
    const rate = progress.status === 'fulfilled' && progress.value.completion.rate != null
      ? Math.min(100, Math.max(0, Math.round(progress.value.completion.rate)))
      : mileTotal ? Math.round(mileDone / mileTotal * 100) : null
    goalProgress.value = { ...goalProgress.value, [item.id]: { rate, foot: mileTotal ? `里程碑 ${mileDone}/${mileTotal}` : '还没有里程碑' } }
  }))
  await Promise.allSettled(longs.value.map(async (item) => {
    const [progress, phases] = await Promise.allSettled([longStore.progress(item.id), longStore.phases(item.id)])
    if (phases.status === 'fulfilled') phasesMap.value = { ...phasesMap.value, [item.id]: [...phases.value].sort((a, b) => a.position - b.position || a.start_date.localeCompare(b.start_date)) }
    const phaseRows = phases.status === 'fulfilled' ? phases.value : []
    const phaseDone = phaseRows.filter((row) => row.confirmation === 'completed').length
    let rate: number | null = null
    let foot = ''
    if (progress.status === 'fulfilled' && progress.value.completion.rate != null) {
      rate = Math.min(100, Math.max(0, Math.round(progress.value.completion.rate)))
      foot = `关联完成 ${progress.value.completion.done}/${progress.value.completion.total}`
    } else if (phaseRows.length) {
      rate = Math.round(phaseDone / phaseRows.length * 100)
      foot = `阶段 ${phaseDone}/${phaseRows.length} 已完成`
    } else if (item.end_date && item.end_date > item.start_date) {
      const total = Date.parse(item.end_date) - Date.parse(item.start_date)
      rate = Math.min(100, Math.max(0, Math.round((Date.parse(app.today) - Date.parse(item.start_date)) / total * 100)))
      foot = '时间进度'
    } else foot = '持续进行中'
    longProgress.value = { ...longProgress.value, [item.id]: { rate, foot } }
  }))
}
/* 长期计划详情（展开卡）：关联摘要 + 阶段 + 派生 + 完成 */
interface AssocItem { kind: SyncChildKind; id: string; name: string; label: string; source: 'edge' | 'local'; edgeKind?: 'plan-habits' | 'plan-tasks' }
const expandedLong = ref('')
const assoc = ref<AssocItem[]>([])
const assocOpen = ref(false)
const phasesOpen = ref(false)
const kindLabel: Record<SyncChildKind, string> = { habit: '习惯', plan: '计划', task: '任务' }
const assocCounts = computed(() => ({
  habit: assoc.value.filter((item) => item.kind === 'habit').length,
  plan: assoc.value.filter((item) => item.kind === 'plan').length,
  task: assoc.value.filter((item) => item.kind === 'task').length,
}))
const expandedItem = computed(() => longs.value.find((item) => item.id === expandedLong.value))
const expandedPhases = computed(() => phasesMap.value[expandedLong.value] ?? [])
const currentPhase = computed(() => {
  const rows = expandedPhases.value
  return rows.find((row) => row.start_date <= app.today && (!row.end_date || row.end_date >= app.today) && row.confirmation !== 'completed')
    ?? rows.find((row) => row.confirmation !== 'completed' && row.start_date > app.today)
    ?? rows.filter((row) => row.confirmation !== 'completed').at(-1)
    ?? rows.at(-1)
})
const visiblePhases = computed(() => phasesOpen.value ? expandedPhases.value : (currentPhase.value ? [currentPhase.value] : []))
const localLinks = () => readLocal<SyncLink[]>('lifeos.sync.v1.links', [])
function addLocalLink(parentId: string, childKind: SyncChildKind, childId: string, childName: string) {
  const rows = localLinks().filter((row) => !(row.parentKind === 'long' && row.parentId === parentId && row.childKind === childKind && row.childId === childId))
  rows.push({ parentKind: 'long', parentId, childKind, childId, childName, createdAt: new Date().toISOString() })
  writeLocal('lifeos.sync.v1.links', rows)
}
function dropLocalLink(parentId: string, childKind: SyncChildKind, childId: string) {
  writeLocal('lifeos.sync.v1.links', localLinks().filter((row) => !(row.parentKind === 'long' && row.parentId === parentId && row.childKind === childKind && row.childId === childId)))
}
async function loadAssoc(longId: string) {
  const rows: AssocItem[] = []
  const [taskEdges, habitEdges] = await Promise.allSettled([
    longStore.edges('plan-tasks', longId) as Promise<EdgeResource[]>,
    longStore.edges('plan-habits', longId) as Promise<Array<{ habit_id: string; name: string }>>,
  ])
  if (taskEdges.status === 'fulfilled') for (const edge of taskEdges.value) if (edge.task_id) rows.push({ kind: 'task', id: edge.task_id, name: edge.name, label: '任务', source: 'edge', edgeKind: 'plan-tasks' })
  if (habitEdges.status === 'fulfilled') for (const edge of habitEdges.value) if (edge.habit_id) rows.push({ kind: 'habit', id: edge.habit_id, name: edge.name, label: '习惯', source: 'edge', edgeKind: 'plan-habits' })
  for (const link of localLinks()) {
    if (link.parentKind !== 'long' || link.parentId !== longId) continue
    if (!rows.some((row) => row.kind === link.childKind && row.id === link.childId)) {
      rows.push({ kind: link.childKind, id: link.childId, name: link.childName, label: kindLabel[link.childKind], source: 'local' })
    }
  }
  if (expandedLong.value === longId) assoc.value = rows
}
async function toggleLong(item: PlanResource) {
  if (expandedLong.value === item.id) { expandedLong.value = ''; return }
  expandedLong.value = item.id
  assocOpen.value = false
  phasesOpen.value = false
  assoc.value = []
  await Promise.allSettled([loadAssoc(item.id), loadCumulativeBase()])
  if (!phasesMap.value[item.id]) {
    try {
      const rows = await longStore.phases(item.id)
      phasesMap.value = { ...phasesMap.value, [item.id]: [...rows].sort((a, b) => a.position - b.position || a.start_date.localeCompare(b.start_date)) }
    } catch { /* 阶段读不到时详情里显示为空，不假装。 */ }
  }
}
async function unlink(item: AssocItem) {
  try {
    if (item.source === 'edge' && item.edgeKind) await longStore.relation(item.edgeKind, expandedLong.value, item.id)
    dropLocalLink(expandedLong.value, item.kind, item.id)
    assoc.value = assoc.value.filter((row) => !(row.kind === item.kind && row.id === item.id))
    showToast(`已解除关联「${item.name}」`)
  } catch (cause) { reportError(cause) }
}
/* 派生创建：从长期计划内新建，创建后按差集自动关联（真边优先，本机记录兜底） */
const deriveKind = ref<SyncChildKind | ''>('')
let deriveKnown: string[] = []
async function childIds(kind: SyncChildKind): Promise<Array<{ id: string; name: string }>> {
  if (kind === 'habit') { await habitsStore.loadList(); return habitsStore.habits.map((row) => ({ id: row.id, name: row.name })) }
  if (kind === 'plan') { await plansStore.loadMonth(app.today); return plansStore.plans.map((row) => ({ id: row.id, name: row.title })) }
  return coreTasks.value.map((row) => ({ id: row.id, name: row.title }))
}
async function startDerive(kind: SyncChildKind) {
  try { deriveKnown = (await childIds(kind)).map((row) => row.id) } catch { deriveKnown = [] }
  deriveKind.value = kind
}
async function linkDerived(parentId: string, kind: SyncChildKind, childId: string, childName: string): Promise<boolean> {
  addLocalLink(parentId, kind, childId, childName)
  try {
    if (kind === 'habit') await longStore.relation('plan-habits', parentId, childId, { phase_id: currentPhase.value?.id ?? null })
    else if (kind === 'task') await longStore.relation('plan-tasks', parentId, childId, { phase_id: currentPhase.value?.id ?? null })
    else return false
    return true
  } catch { return false }
}
async function finishDerive(state: 'queued' | 'synced' | 'local') {
  const kind = deriveKind.value
  const parentId = expandedLong.value
  deriveKind.value = ''
  if (!kind || !parentId) return
  if (state === 'queued') {
    const pending = readLocal<SyncPendingDerive[]>('lifeos.sync.v1.pendingDerive', [])
    pending.push({ parentKind: 'long', parentId, childKind: kind, knownIds: deriveKnown, at: new Date().toISOString() })
    writeLocal('lifeos.sync.v1.pendingDerive', pending)
    showToast('已记在本机，联网同步后会自动关联到这个长期计划')
    return
  }
  try {
    if (kind === 'task') coreTasks.value = await taskV2.list()
    const fresh = (await childIds(kind)).find((row) => !deriveKnown.includes(row.id))
    if (fresh) {
      const real = await linkDerived(parentId, kind, fresh.id, fresh.name)
      showToast(real ? `已创建并关联「${fresh.name}」` : `已创建「${fresh.name}」，关联记在本机`)
    } else showToast('已创建，但没识别出新条目，未能自动关联')
  } catch (cause) { reportError(cause) }
  void loadAssoc(parentId)
}
async function resolvePending() {
  const pending = readLocal<SyncPendingDerive[]>('lifeos.sync.v1.pendingDerive', [])
  const mine = pending.filter((row) => row.parentKind === 'long')
  if (!mine.length) return
  const rest = pending.filter((row) => !mine.includes(row))
  for (const row of mine) {
    try {
      if (row.childKind === 'task') coreTasks.value = await taskV2.list()
      const fresh = (await childIds(row.childKind)).find((item) => !row.knownIds.includes(item.id))
      if (fresh) await linkDerived(row.parentId, row.childKind, fresh.id, fresh.name)
      else rest.push(row)
    } catch { rest.push(row) }
  }
  writeLocal('lifeos.sync.v1.pendingDerive', rest)
}
/* 完成长期计划：三选项（保留继续为默认） */
const completeOpen = ref(false)
const completeChoice = ref<'keep' | 'all' | 'unlink-all'>('keep')
const completing = ref(false)
async function completeChild(item: AssocItem) {
  if (item.kind === 'habit') {
    await habitsStore.loadMonth(app.today)
    await setHabitCompleted(item.id, app.today, true, habitsStore.isHabitCompletedOn(item.id, app.today))
  } else if (item.kind === 'task') {
    await setTaskDone(item.id, true, coreTasks.value.find((row) => row.id === item.id))
  } else {
    await setPlanDone(item.id, true)
  }
}
async function doCompleteLong() {
  const current = expandedItem.value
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
            if (item.source === 'edge' && item.edgeKind) await longStore.relation(item.edgeKind, current.id, item.id)
            dropLocalLink(current.id, item.kind, item.id)
            unlinked += 1
          } catch { failures.push(`${item.name}解除关联`) }
        }
      }
    }
    await longStore.action(current.id, { operation_id: crypto.randomUUID(), expected_revision: current.revision, action: 'confirm' })
    completeOpen.value = false
    showToast(`已完成长期计划：关联 ${assoc.value.length} 项${completeChoice.value === 'keep' ? '保留继续' : `，${finished} 项一并完成`}${unlinked ? `，${unlinked} 项已解除关联` : ''}${failures.length ? `；未成功：${failures.join('、')}` : ''}`)
    await load()
    void loadAssoc(current.id)
  } catch (cause) { reportError(cause) } finally { completing.value = false }
}
/* 阶段达成条件（阈值）与累计真算，设置存本机 */
const thresholds = ref<Record<string, SyncThreshold>>(readLocal('lifeos.sync.v1.thresholds', {}))
const habitDayCounts = ref<Array<{ habitId: string; date: string }>>([])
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
  } catch { /* 读不到打卡统计时累计只算已加载部分。 */ }
}
async function loadCumulativeBase() {
  await Promise.allSettled([habitsStore.loadList(), plansStore.loadMonth(app.today)])
  await ensureHabitCounts()
}
function sourceCount(source: SyncThresholdSource, setting: SyncThreshold): number {
  const from = setting.includeHistory ? '0000-00-00' : (setting.since || app.today)
  if (source.kind === 'habit') return habitDayCounts.value.filter((row) => row.habitId === source.id && row.date >= from).length
  if (source.kind === 'task') {
    const row = coreTasks.value.find((item) => item.id === source.id)
    const done = row && (row.outcome === 'completed' || row.status === 'completed')
    return done && (!row.completed_at || row.completed_at.slice(0, 10) >= from) ? 1 : 0
  }
  return plansStore.plans.filter((row) => row.id === source.id && row.done && row.date >= from).length
}
function currentOf(setting?: SyncThreshold): number {
  if (!setting || setting.mode === 'manual') return 0
  const total = setting.sources.reduce((sum, source) => sum + sourceCount(source, setting) * (setting.mode === 'amount' ? (source.amountPer || 1) : 1), 0)
  return Math.round(total * 100) / 100
}
const thresholdOf = (phaseId: string) => thresholds.value[`phase:${phaseId}`]
const draft = ref({ mode: 'manual' as SyncThreshold['mode'], threshold: 10, unit: '', includeHistory: true, selected: [] as string[], amountPer: {} as Record<string, number> })
const sourceOptions = computed(() => {
  const rows = assoc.value.map((item) => ({ kind: item.kind, id: item.id, name: item.name, label: item.label }))
  for (const habit of habitsStore.habits) if (!rows.some((row) => row.kind === 'habit' && row.id === habit.id)) rows.push({ kind: 'habit', id: habit.id, name: habit.name, label: '习惯' })
  return rows
})
function fillDraft(setting?: SyncThreshold) {
  draft.value = {
    mode: setting?.mode ?? 'manual', threshold: setting?.threshold ?? 10, unit: setting?.unit ?? '',
    includeHistory: setting?.includeHistory ?? true,
    selected: setting?.sources.map((source) => `${source.kind}:${source.id}`) ?? [],
    amountPer: Object.fromEntries((setting?.sources ?? []).map((source) => [`${source.kind}:${source.id}`, source.amountPer || 1])),
  }
}
const draftSetting = computed<SyncThreshold>(() => ({
  mode: draft.value.mode, threshold: draft.value.threshold, unit: draft.value.unit,
  includeHistory: draft.value.includeHistory,
  since: (thresholdEditor.value ? thresholdOf(thresholdEditor.value.id)?.since : undefined) || app.today,
  sources: sourceOptions.value.filter((row) => draft.value.selected.includes(`${row.kind}:${row.id}`))
    .map((row) => ({ kind: row.kind, id: row.id, name: row.name, amountPer: draft.value.amountPer[`${row.kind}:${row.id}`] || 1 })),
  updatedAt: new Date().toISOString(),
}))
const thresholdEditor = ref<PhaseResource | null>(null)
const thresholdChanged = computed(() => {
  if (!thresholdEditor.value) return false
  const old = thresholdOf(thresholdEditor.value.id)
  return Boolean(old && old.mode !== 'manual' && (old.threshold !== draft.value.threshold || old.mode !== draft.value.mode))
})
async function saveThresholdFor(phaseId: string) {
  const key = `phase:${phaseId}`
  const old = thresholds.value[key]
  thresholds.value = { ...thresholds.value, [key]: { ...draftSetting.value, achievedBy: old?.achievedBy ?? null } }
  writeLocal('lifeos.sync.v1.thresholds', thresholds.value)
  await ensureHabitCounts()
  return thresholds.value[key]
}
async function savePhaseThreshold() {
  if (!thresholdEditor.value) return
  const setting = await saveThresholdFor(thresholdEditor.value.id)
  showToast(setting.mode === 'manual' ? '已保存达成条件：手动确认' : `已保存并重新计算：当前 ${currentOf(setting)} / 阈值 ${setting.threshold}${setting.unit || ''}${currentOf(setting) >= setting.threshold ? '，已达标' : ''}`)
  thresholdEditor.value = null
}
/* 阶段新建 / 编辑 / 删除（真 API；删除进回收站） */
const phaseDatePicker = ref<'start' | 'end' | ''>('')
const phaseForm = ref<{ id?: string; revision?: number; name: string; start: string; end: string } | null>(null)
const phaseSaving = ref(false)
function openPhaseCreate() {
  fillDraft(undefined)
  phaseForm.value = { name: '', start: app.today, end: '' }
}
function openPhaseEdit(phase: PhaseResource) {
  fillDraft(thresholdOf(phase.id))
  phaseForm.value = { id: phase.id, revision: phase.revision, name: phase.name, start: phase.start_date, end: phase.end_date || '' }
}
async function savePhase() {
  const form = phaseForm.value
  const parentId = expandedLong.value
  if (!form || !parentId || phaseSaving.value) return
  phaseSaving.value = true
  try {
    let phaseId = form.id
    if (form.id && form.revision != null) {
      const outcome = await longStore.editPhase(form.id, {
        expected_revision: form.revision, name: form.name.trim(), start_date: form.start, end_date: form.end || null,
      })
      if (outcome.kind !== 'confirmed') throw new Error('阶段没有保存，请刷新后重试')
    } else {
      const result = await longStore.phaseCreation(parentId).submit({
        name: form.name.trim(), start_date: form.start, end_date: form.end || null, position: expandedPhases.value.length,
      })
      if (result.kind !== 'confirmed') throw new Error('阶段创建未确认，请稍后在列表里核对')
      phaseId = result.value.id
    }
    if (phaseId) {
      const setting = await saveThresholdFor(phaseId)
      showToast(form.id ? '阶段已保存' : `阶段「${form.name.trim()}」已新建${setting.mode !== 'manual' ? `，当前 ${currentOf(setting)} / ${setting.threshold}${setting.unit || ''}` : ''}`)
    }
    phaseForm.value = null
    const rows = await longStore.phases(parentId)
    phasesMap.value = { ...phasesMap.value, [parentId]: [...rows].sort((a, b) => a.position - b.position || a.start_date.localeCompare(b.start_date)) }
    void loadProgress()
  } catch (cause) { reportError(cause) } finally { phaseSaving.value = false }
}
async function completePhase(phase: PhaseResource) {
  try {
    await longStore.phaseAction(phase.id, { operation_id: crypto.randomUUID(), expected_revision: phase.revision, action: 'confirm' })
    const key = `phase:${phase.id}`
    if (thresholds.value[key]) {
      const setting = thresholds.value[key]
      thresholds.value = { ...thresholds.value, [key]: { ...setting, achievedBy: setting.mode !== 'manual' && currentOf(setting) >= setting.threshold ? 'cumulative' : 'manual' } }
      writeLocal('lifeos.sync.v1.thresholds', thresholds.value)
    }
    showToast(`阶段「${phase.name}」已完成`)
    const rows = await longStore.phases(expandedLong.value)
    phasesMap.value = { ...phasesMap.value, [expandedLong.value]: [...rows].sort((a, b) => a.position - b.position || a.start_date.localeCompare(b.start_date)) }
    void loadProgress()
  } catch (cause) { reportError(cause) }
}
const deletingPhase = ref<PhaseResource | null>(null)
const nextPhaseAfterDelete = computed(() => {
  if (!deletingPhase.value || currentPhase.value?.id !== deletingPhase.value.id) return undefined
  return expandedPhases.value.find((row) => row.id !== deletingPhase.value!.id && row.confirmation !== 'completed')
})
async function doDeletePhase() {
  const phase = deletingPhase.value
  if (!phase) return
  try {
    const outcome = await useVersionedWorkspace().remove('phases', phase.id)
    if (outcome.kind !== 'confirmed') throw new Error('删除未确认，请刷新后重试')
    showToast(nextPhaseAfterDelete.value
      ? `阶段「${phase.name}」已移入回收站，下一阶段「${nextPhaseAfterDelete.value.name}」顺延为当前阶段`
      : `阶段「${phase.name}」已移入回收站，可在回收站恢复`)
    deletingPhase.value = null
    const rows = await longStore.phases(expandedLong.value)
    phasesMap.value = { ...phasesMap.value, [expandedLong.value]: [...rows].sort((a, b) => a.position - b.position || a.start_date.localeCompare(b.start_date)) }
    void loadProgress()
  } catch (cause) { reportError(cause) }
}

</script>

<template>
  <div data-testid="mobile-tasks">
    <MobileTop title="任务" />
    <div ref="track" class="segmented" role="tablist">
      <i class="seg-pill" :style="pillStyle" aria-hidden="true" />
      <button
        v-for="(label, index) in labels"
        :key="label"
        class="seg"
        :class="{ 'is-on': (segment === 'task' ? 0 : segment === 'goal' ? 1 : 2) === index }"
        type="button"
        role="tab"
        :aria-selected="(segment === 'task' ? 0 : segment === 'goal' ? 1 : 2) === index"
        @click="choose(index)"
      >{{ label }}</button>
    </div>
    <p v-if="!modern && segment !== 'task'" class="m-card note-card">当前工作区没有{{ segment === 'goal' ? '目标' : '长期计划' }}接口，这里不会显示示例数据。</p>
    <p v-if="error" class="m-error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>

    <template v-if="segment === 'task' && !modern">
      <EmptyState v-if="!legacyHasTasks" title="还没有任务" body="未开始、还没到截止日期的任务也会留在进行中。" action="新建任务" @act="editor = 'task'" />
      <template v-if="legacyOverdue.length">
        <div class="group-head is-overdue"><h2>已逾期</h2><span class="count-pill is-overdue">{{ legacyOverdue.length }}</span></div>
        <section class="m-card m-rows is-overdue-card">
          <SwipeRow v-for="item in legacyOverdue" :key="item.id" :title="item.title" :actions="[{ id: 'complete', label: '完成任务', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="task = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleLegacy(item, item.done)">
            <div class="task-row">
              <div class="task-main">
                <strong class="task-title">{{ item.title }}</strong>
                <div class="task-meta">
                  <span class="overdue-chip">已逾期 {{ overdueDays(item.due) }} 天 · {{ item.due }}</span>
                  <button class="resched" type="button" @click.stop="rescheduleLegacy(item, app.today)">改到今天</button>
                  <button class="resched" type="button" @click.stop="rescheduleLegacy(item, addDays(app.today, 1))">改到明天</button>
                  <em v-if="badgeFor(item.id)" class="m-badge" :class="{ 'is-failed': badgeFor(item.id) === 'failed' }">{{ badgeFor(item.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                </div>
              </div>
              <button class="m-check" type="button" aria-label="完成任务" @click.stop="toggleLegacy(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
            </div>
          </SwipeRow>
        </section>
      </template>
      <template v-if="legacyGroups.due.length">
        <div class="group-head"><h2>今天到期</h2><span class="count-pill">{{ legacyGroups.due.length }}</span></div>
        <section class="m-card m-rows">
          <SwipeRow v-for="item in legacyGroups.due" :key="item.id" :title="item.title" :actions="[{ id: 'complete', label: '完成任务', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="task = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleLegacy(item, item.done)">
            <div class="task-row" :class="{ 'is-done': item.done }">
              <div class="task-main">
                <strong class="task-title">{{ item.title }}</strong>
                <div class="task-meta">
                  <span class="due-text" :class="{ 'is-today': item.due === app.today }">{{ dueText(item.due) }}</span>
                  <span class="m-chip" :class="item.priority === 'high' ? 'is-high' : item.priority === 'low' ? 'is-low' : 'is-normal'">{{ item.priority === 'high' ? '高优先级' : item.priority === 'low' ? '低优先级' : '普通' }}</span>
                  <em v-if="badgeFor(item.id)" class="m-badge" :class="{ 'is-failed': badgeFor(item.id) === 'failed' }">{{ badgeFor(item.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                  <button class="m-pencil" type="button" aria-label="编辑" @click.stop="task = item; editor = 'task'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
                </div>
              </div>
              <button class="m-check" :class="{ 'is-on': item.done }" type="button" :aria-label="item.done ? '取消完成' : '完成任务'" @click.stop="toggleLegacy(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
            </div>
          </SwipeRow>
        </section>
      </template>
      <template v-if="legacyDoing.length">
        <div class="group-head"><h2>进行中</h2><span class="count-pill">{{ legacyDoing.length }}</span></div>
        <section class="m-card m-rows">
          <SwipeRow v-for="item in legacyDoing" :key="item.id" :title="item.title" :actions="[{ id: 'complete', label: '完成任务', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="task = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleLegacy(item, item.done)">
            <div class="task-row">
              <div class="task-main">
                <strong class="task-title">{{ item.title }}</strong>
                <div class="task-meta">
                  <span class="due-text" :class="{ 'is-today': item.due === app.today }">{{ dueText(item.due) }}</span>
                  <span class="m-chip" :class="item.priority === 'high' ? 'is-high' : item.priority === 'low' ? 'is-low' : 'is-normal'">{{ item.priority === 'high' ? '高优先级' : item.priority === 'low' ? '低优先级' : '普通' }}</span>
                  <em v-if="badgeFor(item.id)" class="m-badge" :class="{ 'is-failed': badgeFor(item.id) === 'failed' }">{{ badgeFor(item.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                  <button class="m-pencil" type="button" aria-label="编辑" @click.stop="task = item; editor = 'task'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
                </div>
              </div>
              <button class="m-check" type="button" aria-label="完成任务" @click.stop="toggleLegacy(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
            </div>
          </SwipeRow>
        </section>
      </template>
      <template v-if="legacyGroups.done.length">
        <div class="group-head">
          <h2>已完成</h2><span class="count-pill">{{ legacyGroups.done.length }}</span>
          <button class="collapse" type="button" :aria-expanded="doneOpen" @click="doneOpen = !doneOpen">{{ doneOpen ? '收起' : '展开' }}<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="m9 5 7 7-7 7" /></svg></button>
        </div>
        <div class="collapsible" :class="{ 'is-open': doneOpen }">
          <div class="collapsible-inner">
            <section class="m-card m-rows">
              <SwipeRow v-for="item in legacyGroups.done" :key="item.id" :title="item.title" :actions="[{ id: 'complete', label: '取消', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="task = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleLegacy(item, item.done)">
                <div class="task-row is-done">
                  <div class="task-main"><strong class="task-title">{{ item.title }}</strong></div>
                  <button class="m-check is-on" type="button" aria-label="取消完成" @click.stop="toggleLegacy(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
                </div>
              </SwipeRow>
            </section>
          </div>
        </div>
      </template>
    </template>

    <template v-else-if="segment === 'task'">
      <EmptyState v-if="!coreHasTasks" title="还没有任务" body="未开始、还没到截止日期的任务也会留在进行中。" action="新建任务" @act="editor = 'task'" />
      <template v-if="coreOverdue.length">
        <div class="group-head is-overdue"><h2>已逾期</h2><span class="count-pill is-overdue">{{ coreOverdue.length }}</span></div>
        <section class="m-card m-rows is-overdue-card">
          <SwipeRow v-for="item in coreOverdue" :key="item.id" :title="item.title" :actions="[{ id: 'complete', label: '完成任务', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="coreTask = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleCore(item, item.done)">
            <div class="task-row">
              <div class="task-main">
                <strong class="task-title">{{ item.title }}</strong>
                <div class="task-meta">
                  <span class="overdue-chip">已逾期 {{ overdueDays(item.due) }} 天 · {{ item.due }}</span>
                  <button class="resched" type="button" @click.stop="rescheduleCore(item, app.today)">改到今天</button>
                  <button class="resched" type="button" @click.stop="rescheduleCore(item, addDays(app.today, 1))">改到明天</button>
                  <em v-if="badgeFor(item.id)" class="m-badge" :class="{ 'is-failed': badgeFor(item.id) === 'failed' }">{{ badgeFor(item.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                </div>
              </div>
              <button class="m-check" type="button" aria-label="完成任务" @click.stop="toggleCore(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
            </div>
          </SwipeRow>
        </section>
      </template>
      <template v-if="coreGroups.due.length">
        <div class="group-head"><h2>今天到期</h2><span class="count-pill">{{ coreGroups.due.length }}</span></div>
        <section class="m-card m-rows">
          <SwipeRow v-for="item in coreGroups.due" :key="item.id" :title="item.title" :actions="[{ id: 'complete', label: '完成任务', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="coreTask = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleCore(item, item.done)">
            <div class="task-row" :class="{ 'is-done': item.done }">
              <div class="task-main">
                <strong class="task-title">{{ item.title }}</strong>
                <div class="task-meta">
                  <span class="due-text is-today">今天</span>
                  <span class="m-chip" :class="item.priority === 'high' ? 'is-high' : 'is-normal'">{{ item.priority === 'high' ? '高优先级' : '普通' }}</span>
                  <em v-if="badgeFor(item.id)" class="m-badge" :class="{ 'is-failed': badgeFor(item.id) === 'failed' }">{{ badgeFor(item.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                </div>
              </div>
              <button class="m-check" :class="{ 'is-on': item.done }" type="button" :aria-label="item.done ? '取消完成' : '完成任务'" @click.stop="toggleCore(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
            </div>
          </SwipeRow>
        </section>
      </template>
      <template v-if="coreDoing.length">
        <div class="group-head"><h2>进行中</h2><span class="count-pill">{{ coreDoing.length }}</span></div>
        <section class="m-card m-rows">
          <SwipeRow v-for="item in coreDoing" :key="item.id" :title="item.title" :actions="[{ id: 'complete', label: '完成任务', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="coreTask = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleCore(item, item.done)">
            <div class="task-row">
              <div class="task-main">
                <strong class="task-title">{{ item.title }}</strong>
                <div class="task-meta">
                  <span>{{ item.life === 'not_started' ? '未开始' : '进行中' }}{{ item.due ? ` · ${item.due}` : ' · 没有截止日期' }}</span>
                  <em v-if="badgeFor(item.id)" class="m-badge" :class="{ 'is-failed': badgeFor(item.id) === 'failed' }">{{ badgeFor(item.id) === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em>
                  <button class="m-pencil" type="button" aria-label="编辑" @click.stop="coreTask = item; editor = 'task'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
                </div>
              </div>
              <button class="m-check" type="button" aria-label="完成任务" @click.stop="toggleCore(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
            </div>
          </SwipeRow>
        </section>
      </template>
      <template v-if="coreGroups.done.length">
        <div class="group-head">
          <h2>已完成</h2><span class="count-pill">{{ coreGroups.done.length }}</span>
          <button class="collapse" type="button" :aria-expanded="doneOpen" @click="doneOpen = !doneOpen">{{ doneOpen ? '收起' : '展开' }}<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="m9 5 7 7-7 7" /></svg></button>
        </div>
        <div class="collapsible" :class="{ 'is-open': doneOpen }">
          <div class="collapsible-inner">
            <section class="m-card m-rows">
              <article v-for="item in coreGroups.done" :key="item.id" class="task-row is-done">
                <div class="task-main"><strong class="task-title">{{ item.title }}</strong></div>
                <span class="m-check is-on" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></span>
              </article>
            </section>
          </div>
        </div>
      </template>
    </template>

    <template v-else-if="segment === 'goal' && modern">
      <EmptyState v-if="!goals.length" title="还没有目标" body="目标用来收纳一组想完成的事。" action="新建目标" @act="editor = 'goal'" />
      <div v-else class="stack">
        <article v-for="item in goals" :key="item.id" class="m-card objective-card">
          <RouterLink class="goal-card-link" :to="`/goals/${item.id}`" :aria-label="item.name" />
          <div class="objective-top">
            <span class="tile is-green" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="8.5" /><circle cx="12" cy="12" r="4.8" /><circle cx="12" cy="12" r="1.3" fill="currentColor" stroke="none" /></svg></span>
            <div class="objective-main">
              <strong class="objective-title">{{ item.name }}</strong>
              <p class="objective-meta">{{ item.target_date ? `目标日期 ${item.target_date}` : '没有目标日期' }}</p>
            </div>
            <button class="m-pencil objective-edit" type="button" aria-label="编辑" @click="goal = item; editor = 'goal'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
          </div>
          <div v-if="goalProgress[item.id]?.rate != null" class="card-progress">
            <div class="bar-track" aria-hidden="true"><div class="bar-fill" :style="{ width: `${goalProgress[item.id].rate}%` }" /></div>
            <span class="objective-pct">{{ goalProgress[item.id].rate }}%</span>
          </div>
          <p class="card-foot"><span>{{ goalProgress[item.id]?.foot || '进度计算中…' }}</span><span v-if="item.confirmation === 'completed'">已完成</span></p>
        </article>
      </div>
    </template>

    <template v-else-if="segment === 'long' && modern">
      <EmptyState v-if="!longs.length" title="还没有长期计划" body="一段持续去做的安排可以从这里开始。" action="新建长期计划" @act="editor = 'long'" />
      <div v-else class="stack">
        <article v-for="item in longs" :key="item.id" class="m-card objective-card">
          <div class="objective-top">
            <span class="tile is-blue" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3.5 9 4.5-9 4.5-9-4.5Z" /><path d="m3.5 12.5 8.5 4.2 8.5-4.2" /><path d="m3.5 16.5 8.5 4.2 8.5-4.2" /></svg></span>
            <div class="objective-main">
              <strong class="objective-title">{{ item.name }}</strong>
              <p class="objective-meta">{{ item.start_date }} → {{ item.end_date || '未设结束' }}</p>
            </div>
            <span class="objective-side">
              <span class="m-chip is-normal">{{ item.kind === 'staged' ? '分阶段' : item.kind === 'ongoing' ? '持续' : '临时' }}</span>
              <button class="m-pencil" type="button" aria-label="编辑" @click="longPlan = item; editor = 'long'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
            </span>
          </div>
          <div v-if="longProgress[item.id]?.rate != null" class="card-progress">
            <div class="bar-track" aria-hidden="true"><div class="bar-fill is-blue" :style="{ width: `${longProgress[item.id].rate}%` }" /></div>
            <span class="objective-pct">{{ longProgress[item.id].rate }}%</span>
          </div>
          <p class="card-foot"><span>{{ longProgress[item.id]?.foot || '进度计算中…' }}</span><span v-if="item.confirmation === 'completed'">已完成</span></p>
          <button class="detail-toggle" type="button" :aria-expanded="expandedLong === item.id" @click="toggleLong(item)">{{ expandedLong === item.id ? '收起详情' : '查看详情（关联 · 阶段）' }}</button>
          <div v-if="expandedLong === item.id" class="long-detail">
            <div class="assoc-head"><b>关联 {{ assoc.length }} 项</b><span>习惯 {{ assocCounts.habit }} · 计划 {{ assocCounts.plan }} · 任务 {{ assocCounts.task }}</span></div>
            <p v-if="!assoc.length" class="assoc-empty">还没有关联项。可以从这里派生创建，创建后自动关联。</p>
            <ul v-else class="assoc-list">
              <li v-for="row in (assocOpen ? assoc : assoc.slice(0, 3))" :key="row.kind + row.id">
                <span class="assoc-kind">{{ row.label }}</span><span class="assoc-name">{{ row.name }}</span>
                <button type="button" @click="unlink(row)">解除</button>
              </li>
            </ul>
            <button v-if="assoc.length > 3" class="assoc-more" type="button" @click="assocOpen = !assocOpen">{{ assocOpen ? '收起' : `查看详情（全部 ${assoc.length} 项）` }}</button>
            <div class="derive-row">
              <span>派生创建</span>
              <button type="button" @click="startDerive('habit')">＋习惯</button>
              <button type="button" @click="startDerive('plan')">＋计划</button>
              <button type="button" @click="startDerive('task')">＋任务</button>
            </div>
            <div class="phase-head">
              <b>阶段</b>
              <span v-if="expandedPhases.length && !phasesOpen">只显示当前阶段</span>
              <button class="phase-create" type="button" @click="openPhaseCreate">＋新建阶段</button>
            </div>
            <p v-if="!expandedPhases.length" class="assoc-empty">还没有阶段。新建阶段后可以给它设置达成条件。</p>
            <ol v-else class="phase-list">
              <li v-for="phase in visiblePhases" :key="phase.id" :class="{ 'is-current': currentPhase?.id === phase.id }">
                <div class="phase-main">
                  <strong>{{ phase.name }}<em v-if="currentPhase?.id === phase.id" class="phase-now">当前阶段</em><em v-if="phase.confirmation === 'completed'" class="phase-now is-done">已完成{{ thresholdOf(phase.id)?.achievedBy === 'cumulative' ? ' · 累计达成' : thresholdOf(phase.id) ? ' · 手动达成' : '' }}</em></strong>
                  <p>{{ phase.start_date }} → {{ phase.end_date || '未设结束' }}</p>
                  <p v-if="thresholdOf(phase.id) && thresholdOf(phase.id)!.mode !== 'manual'" class="threshold-line">
                    <span class="threshold-badge" :class="{ 'is-hit': currentOf(thresholdOf(phase.id)) >= thresholdOf(phase.id)!.threshold }">{{ currentOf(thresholdOf(phase.id)) >= thresholdOf(phase.id)!.threshold ? '累计已达标' : '累计中' }}</span>
                    进度 {{ currentOf(thresholdOf(phase.id)) }} / {{ thresholdOf(phase.id)!.threshold }}{{ thresholdOf(phase.id)!.unit || (thresholdOf(phase.id)!.mode === 'count' ? ' 次' : '') }}
                    <span class="threshold-src">来源 {{ thresholdOf(phase.id)!.sources.length }} 项{{ thresholdOf(phase.id)!.includeHistory ? ' · 含历史' : ` · 自 ${thresholdOf(phase.id)!.since} 起` }}</span>
                  </p>
                  <div class="phase-actions">
                    <button type="button" @click="openPhaseEdit(phase)">编辑</button>
                    <button type="button" @click="fillDraft(thresholdOf(phase.id)); thresholdEditor = phase">达成条件</button>
                    <button v-if="phase.confirmation !== 'completed'" type="button" @click="completePhase(phase)">{{ thresholdOf(phase.id) && thresholdOf(phase.id)!.mode !== 'manual' && currentOf(thresholdOf(phase.id)) >= thresholdOf(phase.id)!.threshold ? '确认完成（累计）' : '完成阶段' }}</button>
                    <button class="is-danger" type="button" @click="deletingPhase = phase">删除</button>
                  </div>
                </div>
              </li>
            </ol>
            <button v-if="expandedPhases.length > 1" class="assoc-more" type="button" @click="phasesOpen = !phasesOpen">{{ phasesOpen ? '只看当前阶段' : `展开全部阶段（${expandedPhases.length}）` }}</button>
            <button v-if="item.confirmation !== 'completed'" class="complete-parent" type="button" @click="completeChoice = 'keep'; completeOpen = true">完成长期计划</button>
          </div>
        </article>
      </div>
    </template>


    <RecordSheet v-if="deriveKind" :kind="deriveKind" :title="deriveKind === 'habit' ? '新建习惯' : deriveKind === 'plan' ? '新建计划' : '新建任务'" :date="app.today" @close="deriveKind = ''" @done="finishDerive" />
    <BottomSheet v-if="completeOpen" title="完成长期计划" @close="completeOpen = false">
      <p class="sheet-lead">这个长期计划关联了 {{ assoc.length }} 项（习惯 {{ assocCounts.habit }} · 计划 {{ assocCounts.plan }} · 任务 {{ assocCounts.task }}）。关联项怎么处理？</p>
      <div class="choice-list" role="radiogroup" aria-label="关联项处理方式">
        <button class="choice" :class="{ 'is-on': completeChoice === 'keep' }" type="button" role="radio" :aria-checked="completeChoice === 'keep'" @click="completeChoice = 'keep'"><b>保留关联，继续进行</b><span>只完成长期计划，关联项照常推进（默认）</span></button>
        <button class="choice" :class="{ 'is-on': completeChoice === 'all' }" type="button" role="radio" :aria-checked="completeChoice === 'all'" @click="completeChoice = 'all'"><b>一并完成关联项</b><span>关联的习惯今日打卡、计划与任务标记完成，关联保留</span></button>
        <button class="choice" :class="{ 'is-on': completeChoice === 'unlink-all' }" type="button" role="radio" :aria-checked="completeChoice === 'unlink-all'" @click="completeChoice = 'unlink-all'"><b>解除关联并全部一并完成</b><span>先解除全部关联，再一并完成关联项</span></button>
      </div>
      <button class="sheet-save" type="button" :disabled="completing" @click="doCompleteLong">{{ completing ? '处理中…' : '完成长期计划' }}</button>
    </BottomSheet>
    <BottomSheet v-if="deletingPhase" title="删除阶段" @close="deletingPhase = null">
      <p class="sheet-lead">删除阶段「{{ deletingPhase.name }}」？它会进入回收站，之后可以恢复。<template v-if="nextPhaseAfterDelete">这是当前阶段，删除后下一阶段「{{ nextPhaseAfterDelete.name }}」将顺延为当前阶段。</template></p>
      <button class="sheet-save is-danger" type="button" @click="doDeletePhase">删除并移入回收站</button>
      <button class="sheet-cancel" type="button" @click="deletingPhase = null">取消</button>
    </BottomSheet>
    <BottomSheet v-if="phaseForm" :title="phaseForm.id ? '编辑阶段' : '新建阶段'" @close="phaseForm = null">
      <label class="field"><span>阶段名称</span><input v-model="phaseForm.name" type="text" maxlength="60" placeholder="如：基础期"></label>
      <div class="field-row">
        <div class="field"><span>开始日期</span><button class="phase-date-btn" type="button" @click="phaseDatePicker = 'start'">{{ phaseForm.start || '选择日期' }}</button></div>
        <div class="field"><span>结束日期（可空）</span><button class="phase-date-btn" type="button" @click="phaseDatePicker = 'end'">{{ phaseForm.end || '未设结束' }}</button></div>
      </div>
      <p class="field-label">达成条件</p>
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
        <p class="recalc-hint">当前进度 {{ currentOf(draftSetting) }} / {{ draft.threshold }}{{ draft.unit || '' }}{{ currentOf(draftSetting) >= draft.threshold ? '，已达标' : '，未达标' }}</p>
      </template>
      <button class="sheet-save" type="button" :disabled="phaseSaving || !phaseForm.name.trim() || !phaseForm.start || (draft.mode !== 'manual' && (!draft.selected.length || !(draft.threshold > 0)))" @click="savePhase">{{ phaseSaving ? '保存中…' : phaseForm.id ? '保存阶段' : '新建阶段' }}</button>
    </BottomSheet>
    <CalendarSheet v-if="phaseDatePicker && phaseForm" :value="phaseDatePicker === 'start' ? phaseForm.start : phaseForm.end" :today="app.today" @close="phaseDatePicker = ''" @pick="(value) => { if (phaseForm) { if (phaseDatePicker === 'start') phaseForm.start = value; else phaseForm.end = value } phaseDatePicker = '' }" />
    <BottomSheet v-if="thresholdEditor" :title="`达成条件 · ${thresholdEditor.name}`" @close="thresholdEditor = null">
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
      <p v-else class="sheet-lead">手动达成：不自动累计，由你确认阶段完成。</p>
      <button class="sheet-save" type="button" :disabled="draft.mode !== 'manual' && (!draft.selected.length || !(draft.threshold > 0))" @click="savePhaseThreshold">保存达成条件</button>
    </BottomSheet>
    <p v-if="toast" class="sync-toast" role="status">{{ toast }}</p>
    <RecordSheet v-if="editor === 'task'" kind="task" title="任务" :date="app.today" :task="task" :core-task="coreTask" @close="editor = ''" @done="editor = ''; load()" />
    <RecordSheet v-if="editor === 'goal'" kind="goal" title="目标" :date="app.today" :goal="goal" @close="editor = ''" @done="editor = ''; load()" />
    <RecordSheet v-if="editor === 'long'" kind="long" title="长期计划" :date="app.today" :long-plan="longPlan" @close="editor = ''" @done="editor = ''; load()" />
  </div>
</template>

<style scoped>
/* 三段控件：独立绿色胶囊，双弹簧驱动（原型 .segmented 一段照抄取值；
   pill 的 left/width 由脚本弹簧写，top/height 固定贴合内边距） */
.segmented {
  position: relative;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  background: var(--segmented);
  border: 1px solid var(--line);
  border-radius: 17px;
  padding: 4px;
  margin: 2px 0 4px;
}
.seg-pill {
  position: absolute;
  left: 0;
  top: 4px;
  height: calc(100% - 8px);
  z-index: 0;
  border-radius: 13px;
  background: var(--primary);
  pointer-events: none;
  will-change: left, width;
  box-shadow: var(--seg-shadow);
}
.seg {
  position: relative;
  z-index: 1;
  height: 44px;
  border-radius: 13px;
  font-size: 14.5px;
  font-weight: 600;
  color: var(--ink-2);
  transition: color 0.18s ease;
}
.seg.is-on { color: var(--on-primary); font-weight: 700; }

.note-card { margin-top: 18px; padding: 16px 18px; font-size: 14px; color: var(--ink-2); line-height: 1.65; }
.m-error { margin-top: 12px; }

/* 任务分组 */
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
.group-head .collapse {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 2px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--primary);
  padding: 6px 2px;
  min-height: 34px;
}
.group-head .collapse svg {
  width: 15px;
  height: 15px;
  transform: rotate(90deg);
  transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}
.group-head .collapse[aria-expanded="false"] svg { transform: rotate(0deg); }
.collapsible {
  display: grid;
  grid-template-rows: 0fr;
  visibility: hidden;
  transition: grid-template-rows 0.32s cubic-bezier(0.22, 1, 0.36, 1), visibility 0s 0.32s;
}
.collapsible.is-open {
  grid-template-rows: 1fr;
  visibility: visible;
  transition: grid-template-rows 0.32s cubic-bezier(0.22, 1, 0.36, 1), visibility 0s;
}
.collapsible-inner { overflow: hidden; min-height: 0; }

.m-rows > * + * { border-top: 1px solid var(--surface-2); }
.task-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 13px 14px 13px 16px;
  min-height: 79px;
  transition: background 0.2s ease;
}
.task-row.is-done { background: var(--done); }
.task-main { flex: 1; min-width: 0; }
.task-title { display: block; font-size: 15.5px; font-weight: 600; line-height: 1.38; overflow-wrap: anywhere; }
.task-row.is-done .task-title {
  color: var(--ink-3);
  text-decoration: line-through;
  text-decoration-thickness: 1px;
}
.task-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 7px;
  font-size: 11.5px;
  color: var(--ink-2);
}
.task-meta .m-pencil { margin-left: auto; margin-right: -5px; }
.task-meta .m-badge { margin-left: 0; font-style: normal; }
.due-text { display: inline-flex; align-items: center; gap: 4px; font-variant-numeric: tabular-nums; }
.due-text.is-today { color: var(--high-ink); font-weight: 700; }

/* 目标 / 长期计划进度卡 */
.stack { display: grid; gap: 12px; margin-top: 18px; }
.objective-card { position: relative; padding: 17px 18px 16px; }
.goal-card-link { position: absolute; inset: 0; z-index: 1; border-radius: inherit; }
.goal-card-link:focus-visible {
  outline: none;
  box-shadow: inset 0 0 0 2px var(--primary), 0 0 0 3px var(--primary-soft);
}
.objective-top { display: flex; gap: 13px; align-items: flex-start; }
.objective-card .tile {
  width: 46px;
  height: 46px;
  border-radius: 15px;
  display: grid;
  place-items: center;
  flex: none;
}
.objective-card .tile svg { width: 24px; height: 24px; }
.tile.is-green { background: var(--primary-soft); color: var(--primary); }
.tile.is-blue { background: var(--tile-blue); color: var(--blue); }
.objective-main { flex: 1; min-width: 0; }
.objective-title { display: block; font-size: 16px; font-weight: 700; line-height: 1.38; overflow-wrap: anywhere; }
.objective-meta { font-size: 12.5px; color: var(--ink-2); margin-top: 3px; line-height: 1.55; font-variant-numeric: tabular-nums; }
.objective-edit { position: relative; z-index: 2; }
.objective-side { display: flex; flex-direction: column; align-items: center; gap: 2px; flex: none; }


.group-head.is-overdue h2 { color: var(--red); }
.count-pill.is-overdue { background: var(--now-soft); color: var(--red); }
.is-overdue-card { border: 1px solid var(--now-border); }
.overdue-chip { padding: 2px 8px; border-radius: 999px; background: var(--now-soft); color: var(--red); font-weight: 700; font-variant-numeric: tabular-nums; }
.resched { min-height: 32px; padding: 4px 11px; border: 1px solid var(--primary-border); border-radius: 999px; background: var(--primary-soft); color: var(--primary-ink); font-size: 12px; font-weight: 700; }
.card-progress { display: flex; align-items: center; gap: 13px; margin-top: 15px; }
.bar-track { flex: 1; height: 8px; background: var(--bar-track); border-radius: 999px; overflow: hidden; }
.bar-fill { height: 100%; background: var(--primary); border-radius: inherit; transition: width .38s cubic-bezier(.22,1,.36,1); }
.bar-fill.is-blue { background: var(--blue); }
.objective-pct { font-size: 19px; font-weight: 800; color: var(--primary-ink); font-variant-numeric: tabular-nums; line-height: 1.2; flex: none; }
.card-foot { display: flex; justify-content: space-between; gap: 12px; margin-top: 8px; font-size: 12px; color: var(--ink-2); }
.detail-toggle { margin-top: 12px; min-height: 38px; padding: 7px 14px; border: 1px solid var(--line); border-radius: 999px; background: var(--surface); color: var(--ink-2); font-size: 13px; font-weight: 700; }
.long-detail { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--surface-2); }
.assoc-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.assoc-head b { font-size: 15px; }
.assoc-head span { color: var(--ink-2); font-size: 12.5px; }
.assoc-empty { margin-top: 8px; color: var(--ink-2); font-size: 13px; line-height: 1.65; }
.assoc-list { list-style: none; margin: 8px 0 0; padding: 0; }
.assoc-list li { display: flex; align-items: center; gap: 8px; padding: 8px 0; border-top: 1px solid var(--surface-2); }
.assoc-kind { flex: none; padding: 2px 8px; border-radius: 999px; background: var(--primary-soft); color: var(--primary-ink); font-size: 11.5px; font-weight: 700; }
.assoc-name { flex: 1; min-width: 0; font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
.assoc-list button { flex: none; min-height: 34px; padding: 4px 10px; color: var(--red); font-size: 12.5px; font-weight: 700; }
.assoc-more { margin-top: 6px; min-height: 36px; color: var(--primary); font-size: 13px; font-weight: 700; }
.derive-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--surface-2); }
.derive-row span { color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.derive-row button { min-height: 38px; padding: 7px 13px; border: 1px solid var(--primary-border); border-radius: 999px; background: var(--primary-soft); color: var(--primary-ink); font-size: 13px; font-weight: 700; }
.phase-head { display: flex; align-items: center; gap: 8px; margin-top: 18px; }
.phase-head b { font-size: 15px; }
.phase-head span { color: var(--ink-3); font-size: 12px; }
.phase-create { margin-left: auto; min-height: 36px; padding: 6px 12px; border: 1px solid var(--primary-border); border-radius: 999px; background: var(--primary-soft); color: var(--primary-ink); font-size: 12.5px; font-weight: 700; }
.phase-list { list-style: none; margin: 8px 0 0; padding: 0; }
.phase-list li { padding: 12px 13px; border: 1px solid var(--line); border-radius: 15px; background: var(--surface); }
.phase-list li + li { margin-top: 9px; }
.phase-list li.is-current { border-color: var(--primary-border); background: var(--primary-soft); }
.phase-main strong { font-size: 14.5px; }
.phase-now { margin-left: 8px; padding: 2px 8px; border-radius: 999px; background: var(--primary); color: var(--on-primary); font-size: 11px; font-style: normal; font-weight: 700; }
.phase-now.is-done { background: var(--surface-2); color: var(--ink-2); }
.phase-main p { margin-top: 3px; color: var(--ink-2); font-size: 12.5px; font-variant-numeric: tabular-nums; }
.phase-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.phase-actions button { min-height: 34px; padding: 5px 13px; border: 1px solid var(--line); border-radius: 999px; background: var(--card); color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.phase-actions button.is-danger { border-color: var(--now-border); background: var(--now-soft); color: var(--red); }
.threshold-line { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-top: 7px !important; font-size: 12.5px; color: var(--ink-2); font-variant-numeric: tabular-nums; }
.threshold-badge { padding: 2px 8px; border-radius: 999px; background: var(--surface-2); color: var(--ink-2); font-size: 11.5px; font-weight: 700; }
.threshold-badge.is-hit { background: var(--primary-soft); color: var(--primary-ink); }
.threshold-src { color: var(--ink-3); }
.complete-parent { width: 100%; min-height: 48px; margin-top: 15px; border-radius: 15px; background: var(--primary); color: var(--on-primary); font-size: 15px; font-weight: 700; }
.sheet-lead { color: var(--ink-2); font-size: 14px; line-height: 1.7; margin-bottom: 14px; }
.choice-list { display: grid; gap: 10px; }
.choice-list.is-row { grid-template-columns: repeat(3, 1fr); margin-bottom: 14px; }
.choice { display: block; width: 100%; padding: 14px 16px; border: 1px solid var(--line); border-radius: 16px; background: var(--surface); text-align: left; }
.choice b { display: block; font-size: 15px; }
.choice span { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12.5px; line-height: 1.55; }
.choice.is-small { padding: 11px 6px; text-align: center; font-size: 14px; font-weight: 700; }
.choice.is-on { border-color: var(--primary); background: var(--primary-soft); }
.sheet-save { width: 100%; min-height: 52px; margin-top: 16px; border-radius: 16px; background: var(--primary); color: var(--on-primary); font-size: 15.5px; font-weight: 700; }
.sheet-save.is-danger { background: var(--red); }
.sheet-save:disabled { opacity: 0.38; }
.sheet-cancel { width: 100%; min-height: 48px; margin-top: 8px; color: var(--ink-2); font-size: 14.5px; font-weight: 700; }
.field-row { display: flex; gap: 10px; }
.field { flex: 1; display: block; margin-bottom: 12px; }
.field span, .field-label { display: block; margin-bottom: 6px; color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.field-label { margin-top: 6px; }
.phase-date-btn { width: 100%; min-height: 48px; padding: 11px 13px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); color: var(--ink); font-size: 15.5px; text-align: left; cursor: pointer; }
.field input { width: 100%; min-height: 48px; padding: 11px 13px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); font-size: 15.5px; }
.source-list { display: grid; gap: 2px; max-height: 220px; overflow-y: auto; }
.source-row { display: flex; align-items: center; gap: 8px; padding: 9px 2px; border-top: 1px solid var(--surface-2); cursor: pointer; }
.source-row input[type="checkbox"] { width: 19px; height: 19px; flex: none; accent-color: var(--primary); }
.amount-per { display: flex; align-items: center; gap: 5px; flex: none; color: var(--ink-2); font-size: 12px; }
.amount-per input { width: 62px; min-height: 36px; padding: 6px 8px; border: 1px solid var(--line); border-radius: 10px; background: var(--card); font-size: 14px; }
.switch-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 16px; font-size: 14.5px; font-weight: 600; }
.switch-row b { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12px; font-weight: 500; }
.mini-switch { position: relative; width: 52px; height: 32px; flex: none; border: 1px solid var(--line); border-radius: 999px; background: var(--surface-2); transition: background .2s ease; }
.mini-switch::after { content: ""; position: absolute; top: 3px; left: 3px; width: 24px; height: 24px; border-radius: 50%; background: #fff; box-shadow: 0 1px 4px rgba(28,48,65,.25); transition: transform .22s cubic-bezier(.22,1,.36,1); }
.mini-switch[aria-checked="true"] { border-color: var(--primary); background: var(--primary); }
.mini-switch[aria-checked="true"]::after { transform: translateX(20px); }
.recalc-hint { margin-top: 13px; padding: 11px 13px; border-radius: 13px; background: var(--primary-soft); color: var(--primary-ink); font-size: 13px; line-height: 1.65; }
.sync-toast { position: fixed; left: 18px; right: 18px; bottom: calc(84px + env(safe-area-inset-bottom)); z-index: 45; max-width: 524px; margin: 0 auto; padding: 13px 16px; border-radius: 15px; background: var(--ink); color: var(--bg); font-size: 13.5px; line-height: 1.6; box-shadow: var(--shadow); }

@media (prefers-reduced-motion: reduce) {
  .seg, .task-row, .collapsible, .group-head .collapse svg { transition: none; }
}
</style>
