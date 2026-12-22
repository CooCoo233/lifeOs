import { requestJson } from '@/utils/apiClient'
import { businessDate } from '@/utils/date'
import { useGoalsStore } from '@/stores/goals'
import { useHabitsStore } from '@/stores/habits'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { useTaskV2Store } from '@/stores/taskV2'
import { f3Mode } from '@/config/api'
import { saveCoreTask, saveHabitDraft, saveLegacyTask, savePlanDraft } from '@/mobile/actions'
import { online } from '@/mobile/offline'
import { defaultItemSettings, type ItemSettings } from '@/types'
import { recoMarkerOf, saveRecoMarker, type RecoMarkerKind } from '@/mobile/profile'
import {
  addRecommendationFlow, legacyRecoMarkers, localTemplates, parseRecoTemplate, recoIsAdded,
  type RecoAddResult, type RecoDeps, type RecoScope, type RecoTemplate,
} from '@/mobile/recoFlow'

export type { RecoScope, RecoTemplate } from '@/mobile/recoFlow'

/**
 * 系统推荐（设计说明 38–39）：按页面分模块，入口只在 + 新建菜单最后一项，
 * 页底不展示；点「添加」成真条目可改可删，已添加不再推（显示已添加）。
 * 模板优先读后端 GET /api/v2/recommendations?scope=...，失败用同 id 的
 * 本机模板兜底。已添加只认现存条目身上的来源标识，删掉后可再加；
 * 关联习惯/阶段/里程碑按模板生成，每步查结果，部分失败如实列出。
 */

const cache = new Map<RecoScope, RecoTemplate[]>()

export async function loadRecommendations(scope: RecoScope): Promise<RecoTemplate[]> {
  const hit = cache.get(scope)
  if (hit) return hit
  let items: RecoTemplate[] = []
  try {
    const data = await requestJson(`/api/v2/recommendations?scope=${scope}`) as { items?: unknown[] }
    items = (Array.isArray(data?.items) ? data.items : [])
      .map((row) => parseRecoTemplate(row, scope)).filter((item): item is RecoTemplate => Boolean(item))
  } catch { /* 后端未就绪时用本机模板，添加照常走现有创建接口。 */ }
  if (!items.length) items = localTemplates.filter((item) => item.scope === scope)
  cache.set(scope, items)
  return items
}

const markerKind: Record<RecoScope, RecoMarkerKind> = {
  habit: 'habit', plan: 'plan', task: 'task', goal: 'goal', longterm: 'longterm',
}

/** 当前页现存（未删除）条目 id（已添加判定用）；读不到时返回空。
 * 旧版无标识条目按精确同名一次性补标识，之后只认标识、改名不放行。 */
export async function existingIds(scope: RecoScope): Promise<string[]> {
  try {
    let rows: Array<{ id: string; name: string }> = []
    if (scope === 'habit') {
      const habits = useHabitsStore()
      await habits.loadList()
      rows = habits.habits.filter((row) => row.status !== 'archived')
        .map((row) => ({ id: row.id, name: row.scheduled_rule?.name ?? row.name }))
    } else if (scope === 'plan') {
      /* 计划推荐建的是今天的计划，已添加只看今天，删掉可再加。 */
      const plans = usePlansStore()
      await plans.loadMonth(businessDate())
      rows = plans.getPlansByDate(businessDate()).map((row) => ({ id: row.id, name: row.title }))
    } else if (scope === 'goal') {
      rows = (await useGoalsStore().list()).map((row) => ({ id: row.id, name: row.name }))
    } else if (scope === 'longterm') {
      rows = (await useLongTermPlansStore().list()).map((row) => ({ id: row.id, name: row.name }))
    } else if (f3Mode !== 'legacy') {
      rows = (await useTaskV2Store().list()).map((row) => ({ id: row.id, name: row.title }))
    } else {
      const tasks = useTasksStore()
      await tasks.fetchTasks()
      rows = tasks.tasks.map((row) => ({ id: row.id, name: row.title }))
    }
    const templates = await loadRecommendations(scope)
    for (const row of legacyRecoMarkers(
      templates.map((item) => ({ id: item.id, name: item.title })), rows,
      (id) => recoMarkerOf(markerKind[scope], id))) {
      saveRecoMarker(markerKind[scope], row.id, row.recoId)
    }
    return rows.map((row) => row.id)
  } catch {
    return []
  }
}

export function recoAlreadyAdded(template: RecoTemplate, ids: readonly string[]): boolean {
  return recoIsAdded(template.id, ids, (id) => recoMarkerOf(markerKind[template.scope], id))
}

function habitSettings(template: RecoTemplate, habit: RecoTemplate['derivedHabits'][number], recoId: string): ItemSettings {
  const today = businessDate()
  const continuous = habit.habitType === 'continuous'
  return {
    ...defaultItemSettings(),
    habitType: habit.habitType,
    frequency: continuous && habit.frequency.type === 'daily'
      ? { type: 'daily', count: 1, interval_days: null } : habit.frequency,
    frequencyAnchor: habit.frequency.type === 'interval' ? today : undefined,
    multi: continuous || (habit.frequency.type === 'daily' && habit.frequency.count > 1),
    dailyTarget: continuous ? (habit.dailyTarget || 1)
      : (habit.frequency.type === 'daily' ? habit.frequency.count : 1),
    unit: continuous ? (habit.unit || '次') : '次',
    icon: habit.icon,
    note: template.description,
    recoTemplateId: recoId,
  }
}

/** 长期计划 / 目标的派生习惯自动关联：真边优先，本机 links 记录兜底显示。 */
function addLocalLink(parentKind: 'goal' | 'long', parentId: string, childId: string, childName: string) {
  if (!parentId || !childId) return
  try {
    const rows = JSON.parse(localStorage.getItem('lifeos.sync.v1.links') || '[]') as Array<Record<string, unknown>>
    const kept = rows.filter((row) => !(row.parentKind === parentKind && row.parentId === parentId
      && row.childKind === 'habit' && row.childId === childId))
    kept.push({ parentKind, parentId, childKind: 'habit', childId, childName, createdAt: new Date().toISOString() })
    localStorage.setItem('lifeos.sync.v1.links', JSON.stringify(kept))
  } catch { /* 本机记录写不进去时关联只留在服务端边。 */ }
}

/** 点「添加」：建成真条目（可改可删），派生习惯自动关联，阈值落里程碑 / 阶段。
 * 返回部分失败清单；主条目失败/未确认抛错，离线排队单独标 queued。 */
export async function addRecommendation(template: RecoTemplate): Promise<RecoAddResult> {
  const today = businessDate()
  let queued = false
  /* 目标/长期计划要连着建习惯、关联、阶段，离线排队补不齐后半截，
   * 与其假装成功，不如明确拒绝、联网后再加。 */
  if (!online.value && (template.scope === 'goal' || template.scope === 'longterm')) {
    throw new Error('当前离线，目标和长期计划推荐要联网才能完整添加（关联习惯和阶段都要一起建），没有添加成功')
  }
  const checked = <T extends { kind: string }>(result: T, label: string): T => {
    if (result.kind === 'confirmed') return result
    if (result.kind === 'unconfirmed') throw new Error(`${label}结果未确认，请到对应页面核对`)
    throw new Error(`${label}没有成功，请重试`)
  }
  const deps: RecoDeps = {
    async findHabitByRecoId(recoId, name) {
      const habits = useHabitsStore()
      await habits.loadList()
      const alive = habits.habits.filter((row) => row.status !== 'archived')
      const marked = alive.find((row) => recoMarkerOf('habit', row.id) === recoId)
      if (marked) return marked.id
      const sameName = alive.find((row) => row.name === name)
      if (sameName) saveRecoMarker('habit', sameName.id, recoId)
      return sameName?.id ?? ''
    },
    async createHabit(tpl, habit, recoId) {
      const habits = useHabitsStore()
      /* 连着建多个派生习惯时，上一个会让当月缓存过期；先重取，
       * 否则写锁以「月份未就绪」挡下后面的习惯（与网页端同一口径）。 */
      await habits.loadMonth(today)
      const before = new Set(habits.habits.map((row) => row.id))
      const settings = habitSettings(tpl, habit, recoId)
      const state = await saveHabitDraft({
        name: habit.title, note: tpl.description,
        frequency: 'daily',
        weeklyTarget: null,
        icon: habit.icon, remind: settings.remind, effectiveFrom: today, settings,
      })
      if (state === 'queued') { queued = true; return '' }
      try { await habits.loadList() } catch { /* 列表刷新失败时靠差集兜底。 */ }
      return habits.habits.find((row) => !before.has(row.id))?.id
        ?? habits.habits.find((row) => recoMarkerOf('habit', row.id) === recoId)?.id
        ?? ''
    },
    async createPlan(tpl) {
      const state = await savePlanDraft(undefined, { title: tpl.title, time: tpl.planTime }, today,
        { recoTemplateId: tpl.id })
      if (state === 'queued') { queued = true; return '' }
      const plans = usePlansStore()
      await plans.loadMonth(today)
      return plans.getPlansByDate(today)
        .find((row) => recoMarkerOf('plan', row.id) === tpl.id)?.id ?? ''
    },
    async createTask(tpl) {
      const state = f3Mode !== 'legacy'
        ? await saveCoreTask(undefined,
            { title: tpl.title, priority: 'medium', due: today, note: tpl.description },
            { recoTemplateId: tpl.id })
        : await saveLegacyTask(undefined,
            { title: tpl.title, priority: 'medium', status: 'todo', due: today, note: tpl.description },
            { recoTemplateId: tpl.id })
      if (state === 'queued') { queued = true; return '' }
      const ids = await existingIds('task')
      return ids.find((id) => recoMarkerOf('task', id) === tpl.id) ?? ''
    },
    async createGoal(tpl) {
      const result = checked(await useGoalsStore().creation.submit({
        name: tpl.title, description: tpl.description || null, start_date: today,
      }), '目标创建')
      return (result as { value: { id: string } }).value.id
    },
    async createLongterm(tpl) {
      const result = checked(await useLongTermPlansStore().creation.submit({
        name: tpl.title, description: tpl.description || null, kind: 'staged',
        start_date: today, end_date: null, enable_phases: false,
      }), '长期计划创建')
      return (result as { value: { id: string } }).value.id
    },
    async createMilestone(goalId, threshold, habitIds) {
      checked(await useGoalsStore().milestoneCreation(goalId).submit({
        name: threshold.name,
        threshold_kind: threshold.kind, threshold_value: threshold.value,
        threshold_unit: threshold.unit ?? null,
        threshold_sources: habitIds.map((id) => ({ kind: 'habit' as const, id })),
        include_history: true,
      }), `里程碑「${threshold.name}」创建`)
    },
    async createPhase(planId, threshold, habitIds, position) {
      const result = checked(await useLongTermPlansStore().phaseCreation(planId).submit({
        name: threshold.name, start_date: today, end_date: null, position,
        threshold_kind: threshold.kind, threshold_value: threshold.value,
        threshold_unit: threshold.unit ?? null,
        threshold_sources: habitIds.map((id) => ({ kind: 'habit' as const, id })),
        include_history: true,
      }), `阶段「${threshold.name}」创建`)
      /* 本机阈值记录与服务端同写，阶段页的累计显示读它。 */
      const phaseId = (result as { value: { id: string } }).value.id
      try {
        const raw = localStorage.getItem('lifeos.sync.v1.thresholds')
        const all = raw ? JSON.parse(raw) as Record<string, unknown> : {}
        all[`phase:${phaseId}`] = {
          mode: threshold.kind === 'sum' ? 'amount' : 'count',
          threshold: threshold.value, unit: threshold.unit ?? '次',
          sources: habitIds.map((id) => ({ kind: 'habit', id, name: '' })),
          includeHistory: true, achievedBy: null,
        }
        localStorage.setItem('lifeos.sync.v1.thresholds', JSON.stringify(all))
      } catch { /* 本机记录写不进去时服务端阈值仍在。 */ }
    },
    async linkGoalHabit(goalId, habitId) {
      checked(await useGoalsStore().relation('goal-habits', goalId, habitId, true), '习惯关联')
      const habit = useHabitsStore().habits.find((row) => row.id === habitId)
      addLocalLink('goal', goalId, habitId, habit?.name ?? '')
    },
    async linkPlanHabit(planId, habitId) {
      checked(await useLongTermPlansStore().relation('plan-habits', planId, habitId, { phase_id: null }), '习惯关联')
      const habit = useHabitsStore().habits.find((row) => row.id === habitId)
      addLocalLink('long', planId, habitId, habit?.name ?? '')
    },
    saveMarker(scope, id, recoId) {
      saveRecoMarker(markerKind[scope], id, recoId)
    },
  }
  return addRecommendationFlow(template, deps, () => queued)
}
