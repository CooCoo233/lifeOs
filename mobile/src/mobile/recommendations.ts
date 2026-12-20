import { requestJson } from '@/utils/apiClient'
import { businessDate } from '@/utils/date'
import { useGoalsStore } from '@/stores/goals'
import { useHabitsStore } from '@/stores/habits'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { useTaskV2Store } from '@/stores/taskV2'
import { f3Mode } from '@/config/api'
import {
saveCoreTask, saveGoalDraft, saveHabitDraft, saveLegacyTask, saveLongPlan, saveMilestone, savePlanDraft,
} from '@/mobile/actions'
import { defaultItemSettings, normalizeFrequency, type FrequencySetting, type HabitType, type ItemSettings } from '@/types'
import { markRecoAdded, recoAddedName } from '@/mobile/profile'

/**
 * 系统推荐（设计说明 38–39）：按页面分模块，入口只在 + 新建菜单最后一项，
 * 页底不展示；点「添加」成真条目可改可删，已添加不再推（显示已添加）。
 * 模板优先读后端 GET /api/v2/recommendations?scope=...，失败用本机模板兜底，不阻塞。
 */
export type RecoScope = 'habit' | 'plan' | 'task' | 'goal' | 'longterm'

export interface RecoHabit {
  title: string
  icon: string
  frequency: FrequencySetting
  habitType: HabitType
  dailyTarget?: number
  unit?: string
}

export interface RecoTemplate {
  id: string
  scope: RecoScope
  module: string
  title: string
  description: string
  icon: string
  frequency?: FrequencySetting
  habitType?: HabitType
  dailyTarget?: number
  unit?: string
  planTime?: string
  derivedHabits: RecoHabit[]
  thresholds: Array<{ name: string; value: number; unit?: string }>
}

const freq = (type: FrequencySetting['type'], value: number): FrequencySetting =>
  normalizeFrequency(type === 'interval' ? { type, count: 1, interval_days: value } : { type, count: value, interval_days: null })

/** 本机兜底模板（后端不可达时用；内容按设计说明 38 的模块与示例）。 */
const localTemplates: RecoTemplate[] = [
  { id: 'local-habit-run', scope: 'habit', module: '运动健康', title: '晨跑', description: '跑出好状态', icon: 'run', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 3.2, unit: '千米', derivedHabits: [], thresholds: [] },
  { id: 'local-habit-water', scope: 'habit', module: '运动健康', title: '喝水', description: '每天八杯，少量多次', icon: 'water', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 8, unit: '杯', derivedHabits: [], thresholds: [] },
  { id: 'local-habit-sleep', scope: 'habit', module: '运动健康', title: '早睡', description: '十一点前放下手机', icon: 'sleep', frequency: freq('daily', 1), habitType: 'one_step', derivedHabits: [], thresholds: [] },
  { id: 'local-habit-rise', scope: 'habit', module: '生活作息', title: '起床', description: '迎着晨光开始一天', icon: 'rise', frequency: freq('daily', 1), habitType: 'one_step', derivedHabits: [], thresholds: [] },
  { id: 'local-habit-breakfast', scope: 'habit', module: '生活作息', title: '吃早餐', description: '好好吃一顿早餐', icon: 'meal', frequency: freq('daily', 1), habitType: 'one_step', derivedHabits: [], thresholds: [] },
  { id: 'local-habit-phone', scope: 'habit', module: '生活作息', title: '睡前放下手机', description: '让眼睛和脑子都歇一歇', icon: 'sleep', frequency: freq('daily', 1), habitType: 'one_step', derivedHabits: [], thresholds: [] },
  { id: 'local-plan-morning', scope: 'plan', module: '生活安排', title: '晨间规划', description: '早上花十分钟，把今天排顺', icon: 'rise', planTime: '08:00', derivedHabits: [], thresholds: [] },
  { id: 'local-plan-focus', scope: 'plan', module: '生活安排', title: '专注时段', description: '留一段不被打扰的时间', icon: 'work', planTime: '09:30', derivedHabits: [], thresholds: [] },
  { id: 'local-plan-evening', scope: 'plan', module: '生活安排', title: '晚间整理', description: '收拾桌面，也收拾心情', icon: 'home', planTime: '21:00', derivedHabits: [], thresholds: [] },
  {
    id: 'local-long-words', scope: 'longterm', module: '学习成长', title: '背单词', description: '每天背一点，积少成多', icon: 'study',
    derivedHabits: [{ title: '背单词', icon: 'read', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 20, unit: '个' }],
    thresholds: [{ name: '累计打卡 30 次', value: 30, unit: '次' }, { name: '累计打卡 60 次', value: 60, unit: '次' }],
  },
  {
    id: 'local-long-reading', scope: 'longterm', module: '学习成长', title: '阅读', description: '每天读一点，读完一本本', icon: 'read',
    derivedHabits: [{ title: '每日阅读', icon: 'read', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 20, unit: '页' }],
    thresholds: [{ name: '累计打卡 30 次', value: 30, unit: '次' }, { name: '累计打卡 60 次', value: 60, unit: '次' }],
  },
  {
    id: 'local-long-coding', scope: 'longterm', module: '学习成长', title: '写代码', description: '隔天一练，手感常在', icon: 'work',
    derivedHabits: [{ title: '写代码', icon: 'work', frequency: freq('interval', 2), habitType: 'one_step' }],
    thresholds: [{ name: '累计打卡 30 次', value: 30, unit: '次' }, { name: '累计打卡 60 次', value: 60, unit: '次' }],
  },
  { id: 'local-task-weekly', scope: 'task', module: '工作效率', title: '写周报', description: '把这一周收个尾', icon: 'write', derivedHabits: [], thresholds: [] },
  { id: 'local-task-minutes', scope: 'task', module: '工作效率', title: '整理会议纪要', description: '结论和待办都落下来', icon: 'work', derivedHabits: [], thresholds: [] },
  { id: 'local-task-review', scope: 'task', module: '工作效率', title: '复盘今日工作', description: '看看今天推进了什么', icon: 'star', derivedHabits: [], thresholds: [] },
  {
    id: 'local-goal-saving', scope: 'goal', module: '财务管理', title: '存下第一笔钱', description: '先记账，再攒钱', icon: 'money',
    derivedHabits: [{ title: '每日记账', icon: 'money', frequency: freq('daily', 1), habitType: 'one_step' }],
    thresholds: [{ name: '累计记账 30 次', value: 30, unit: '次' }],
  },
]

function text(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

/** 后端 frequency 为嵌套 {type,count,interval_days}；兼容旧的扁平 frequency_type/value。 */
function parseFrequency(row: Record<string, unknown>): FrequencySetting | undefined {
  const nested = row.frequency && typeof row.frequency === 'object'
    ? row.frequency as Record<string, unknown> : null
  const type = text(nested?.type ?? row.frequency_type) as FrequencySetting['type']
  if (!['daily', 'weekly', 'monthly', 'interval'].includes(type)) return undefined
  const value = type === 'interval'
    ? Number(nested?.interval_days ?? row.frequency_value) || 2
    : Number(nested?.count ?? row.frequency_value) || 1
  return freq(type, value)
}

function parseHabit(raw: unknown): RecoHabit | null {
  if (!raw || typeof raw !== 'object') return null
  const row = raw as Record<string, unknown>
  const title = text(row.title)
  if (!title) return null
  return {
    title,
    icon: text(row.icon) || 'star',
    frequency: parseFrequency(row) ?? freq('daily', 1),
    habitType: row.habit_type === 'continuous' ? 'continuous' : 'one_step',
    dailyTarget: typeof row.daily_target === 'number' ? row.daily_target : undefined,
    unit: text(row.unit) || undefined,
  }
}

function parseTemplate(raw: unknown, scope: RecoScope): RecoTemplate | null {
  if (!raw || typeof raw !== 'object') return null
  const row = raw as Record<string, unknown>
  const id = text(row.id)
  const title = text(row.title)
  if (!id || !title) return null
  const derived = [...(Array.isArray(row.derived_habits) ? row.derived_habits : []),
    ...(Array.isArray(row.associated_habits) ? row.associated_habits : [])]
    .map(parseHabit).filter((item): item is RecoHabit => Boolean(item))
  const thresholdsRaw = [...(Array.isArray(row.stage_thresholds) ? row.stage_thresholds : []),
    ...(Array.isArray(row.milestones) ? row.milestones : [])]
  return {
    id, scope,
    module: text(row.category_label) || text(row.category) || '系统推荐',
    title,
    description: text(row.description),
    icon: text(row.icon) || 'star',
    frequency: parseFrequency(row),
    habitType: row.habit_type === 'continuous' ? 'continuous' : row.habit_type === 'one_step' ? 'one_step' : undefined,
    dailyTarget: typeof row.daily_target === 'number' ? row.daily_target : undefined,
    unit: text(row.unit) || undefined,
    planTime: text(row.plan_time) || undefined,
    derivedHabits: derived,
    thresholds: thresholdsRaw.flatMap((item) => {
      if (!item || typeof item !== 'object') return []
      const t = item as Record<string, unknown>
      const name = text(t.name)
      return name ? [{ name, value: Number(t.threshold_value) || 0, unit: text(t.threshold_unit) || undefined }] : []
    }),
  }
}

const cache = new Map<RecoScope, RecoTemplate[]>()

export async function loadRecommendations(scope: RecoScope): Promise<RecoTemplate[]> {
  const hit = cache.get(scope)
  if (hit) return hit
  let items: RecoTemplate[] = []
  try {
    const data = await requestJson(`/api/v2/recommendations?scope=${scope}`) as { items?: unknown[] }
    items = (Array.isArray(data?.items) ? data.items : [])
      .map((row) => parseTemplate(row, scope)).filter((item): item is RecoTemplate => Boolean(item))
  } catch { /* 后端未就绪时用本机模板，添加照常走现有创建接口。 */ }
  if (!items.length) items = localTemplates.filter((item) => item.scope === scope)
  cache.set(scope, items)
  return items
}

/** 已添加判定：本机记录或现有条目同名（删掉条目后同名判定会放行，可重新添加）。 */
export function recoIsAdded(template: RecoTemplate, existingNames: string[]): boolean {
  if (existingNames.includes(template.title)) return true
  return Boolean(recoAddedName(template.id)) && existingNames.length === 0
}

function habitSettings(template: RecoTemplate, habit: RecoHabit): ItemSettings {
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
    recoTemplateId: template.id,
  }
}

async function createHabit(template: RecoTemplate, habit: RecoHabit): Promise<string> {
  const habits = useHabitsStore()
  const existing = habits.habits.find((row) => row.name === habit.title)
  if (existing) return existing.id
  const settings = habitSettings(template, habit)
  await saveHabitDraft({
    name: habit.title, note: template.description,
    frequency: 'daily',
    weeklyTarget: null,
    icon: habit.icon, remind: settings.remind, effectiveFrom: businessDate(), settings,
  })
  try { await habits.loadList() } catch { /* 列表刷新失败时靠名称兜底。 */ }
  return habits.habits.find((row) => row.name === habit.title)?.id ?? ''
}

/** 长期计划 / 目标的派生习惯自动关联：真边优先，本机 links 记录兜底（与派生创建同一口径）。 */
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

async function linkDerived(parentKind: 'goal' | 'long', parentId: string, habitId: string, habitName: string) {
  if (!parentId || !habitId) return
  addLocalLink(parentKind, parentId, habitId, habitName)
  if (parentKind === 'long') {
    try { await useLongTermPlansStore().relation('plan-habits', parentId, habitId) } catch { /* 真边失败时本机记录兜底。 */ }
  }
}

/** 点「添加」：建成真条目（可改可删），派生习惯自动关联，阈值落里程碑 / 阶段。 */
export async function addRecommendation(template: RecoTemplate): Promise<void> {
  const today = businessDate()
  if (template.scope === 'habit') {
    await createHabit(template, {
      title: template.title, icon: template.icon,
      frequency: template.frequency ?? freq('daily', 1),
      habitType: template.habitType ?? 'one_step',
      dailyTarget: template.dailyTarget, unit: template.unit,
    })
  } else if (template.scope === 'plan') {
    await savePlanDraft(undefined, { title: template.title, time: template.planTime }, today)
  } else if (template.scope === 'task') {
    if (f3Mode !== 'legacy') {
      await saveCoreTask(undefined, { title: template.title, priority: 'medium', due: today, note: template.description })
    } else {
      await saveLegacyTask(undefined, {
        title: template.title, priority: 'medium', status: 'todo', due: today, note: template.description,
      })
    }
  } else if (template.scope === 'goal') {
    await saveGoalDraft(undefined, { name: template.title, description: template.description, target: '' })
    const goals = useGoalsStore()
    let goalId = ''
    try { goalId = (await goals.list()).find((row) => row.name === template.title)?.id ?? '' } catch { /* 目标已建，关联稍后可手动补。 */ }
    for (const habit of template.derivedHabits) {
      const habitId = await createHabit(template, habit)
      await linkDerived('goal', goalId, habitId, habit.title)
    }
    if (goalId) {
      for (const threshold of template.thresholds) {
        try { await saveMilestone(goalId, undefined, { name: threshold.name, description: '', expected: '' }) } catch { /* 里程碑建失败不挡目标本身。 */ }
      }
    }
  } else {
    await saveLongPlan(undefined, {
      name: template.title, description: template.description || null, kind: 'staged', start_date: today, end_date: null,
    })
    const longs = useLongTermPlansStore()
    let longId = ''
    try { longId = (await longs.list()).find((row) => row.name === template.title)?.id ?? '' } catch { /* 长期计划已建，关联稍后可手动补。 */ }
    const derivedIds: string[] = []
    for (const habit of template.derivedHabits) {
      const habitId = await createHabit(template, habit)
      derivedIds.push(habitId)
      await linkDerived('long', longId, habitId, habit.title)
    }
    if (longId) {
      for (const threshold of template.thresholds) {
        try {
          const result = await longs.phaseCreation(longId).submit({
            name: threshold.name, start_date: today, end_date: null,
          })
          const phaseId = result.kind === 'confirmed' ? result.value.id : ''
          if (phaseId) {
            const raw = localStorage.getItem('lifeos.sync.v1.thresholds')
            const all = raw ? JSON.parse(raw) as Record<string, unknown> : {}
            all[`phase:${phaseId}`] = {
              mode: 'count', threshold: threshold.value, unit: threshold.unit ?? '次',
              sources: template.derivedHabits.map((habit, index) => ({ kind: 'habit', id: derivedIds[index] ?? '', name: habit.title })),
              includeHistory: true, achievedBy: null,
            }
            localStorage.setItem('lifeos.sync.v1.thresholds', JSON.stringify(all))
          }
        } catch { /* 阶段建失败不挡长期计划本身。 */ }
      }
    }
  }
  markRecoAdded(template.id, template.title)
}

/** 当前页已有条目名（已添加判定用）；读不到时返回空，靠本机记录判定。 */
export async function existingNames(scope: RecoScope): Promise<string[]> {
  try {
    if (scope === 'habit') {
      const habits = useHabitsStore()
      await habits.loadList()
      return habits.habits.map((row) => row.name)
    }
    if (scope === 'plan') {
      const plans = usePlansStore()
      await plans.loadMonth(businessDate())
      return plans.getPlansByDate(businessDate()).map((row) => row.title)
    }
    if (scope === 'goal') return (await useGoalsStore().list()).map((row) => row.name)
    if (scope === 'longterm') return (await useLongTermPlansStore().list()).map((row) => row.name)
    if (f3Mode !== 'legacy') return (await useTaskV2Store().list()).map((row) => row.title)
    const tasks = useTasksStore()
    await tasks.fetchTasks()
    return tasks.tasks.map((row) => row.title)
  } catch {
    return []
  }
}

