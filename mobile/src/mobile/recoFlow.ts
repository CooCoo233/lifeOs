import { normalizeFrequency, type FrequencySetting, type HabitType } from '@/types'

/**
 * 系统推荐的纯逻辑：模板形状、后端解析、已添加判定、添加编排。
 * 模板以 GET /api/v2/recommendations 为准（关联习惯、阶段/里程碑阈值
 * 按模板生成）；已添加只认现存条目身上的来源标识，删掉后可再加，
 * 不用本地 id 集合或名称匹配。标识目前只存本机（按账号隔离）：
 * 后端 item_settings 没有 reco_id 字段、目标/长期计划也不是它的
 * kind，跨设备同步需后端迁移。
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

export interface RecoThreshold {
  name: string
  kind: 'count' | 'sum'
  value: number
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
  thresholds: RecoThreshold[]
}

const freq = (type: FrequencySetting['type'], value: number): FrequencySetting =>
  normalizeFrequency(type === 'interval' ? { type, count: 1, interval_days: value } : { type, count: value, interval_days: null })

/** 本机兜底模板：与后端 services/recommendations.py 同 id、同内容。 */
export const localTemplates: RecoTemplate[] = [
  { id: 'habit-run', scope: 'habit', module: '运动健康', title: '晨间跑步', description: '每周三次，跑出好状态', icon: 'run', frequency: freq('weekly', 3), habitType: 'continuous', dailyTarget: 3, unit: '公里', derivedHabits: [], thresholds: [] },
  { id: 'habit-strength', scope: 'habit', module: '运动健康', title: '力量训练', description: '每周三次，练出力量感', icon: 'sport', frequency: freq('weekly', 3), habitType: 'one_step', derivedHabits: [], thresholds: [] },
  { id: 'habit-stretch', scope: 'habit', module: '运动健康', title: '拉伸放松', description: '每天十分钟，舒展身体', icon: 'health', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 10, unit: '分钟', derivedHabits: [], thresholds: [] },
  { id: 'habit-steps', scope: 'habit', module: '运动健康', title: '走满八千步', description: '日常多走动，积少成多', icon: 'run', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 8000, unit: '步', derivedHabits: [], thresholds: [] },
  { id: 'habit-early-sleep', scope: 'habit', module: '生活作息', title: '早睡', description: '十一点前放下手机', icon: 'sleep', frequency: freq('daily', 1), habitType: 'one_step', derivedHabits: [], thresholds: [] },
  { id: 'habit-early-rise', scope: 'habit', module: '生活作息', title: '早起', description: '迎着晨光开始一天', icon: 'rise', frequency: freq('daily', 1), habitType: 'one_step', derivedHabits: [], thresholds: [] },
  { id: 'habit-water', scope: 'habit', module: '生活作息', title: '喝水', description: '每天八杯，少量多次', icon: 'water', frequency: freq('daily', 3), habitType: 'continuous', dailyTarget: 8, unit: '杯', derivedHabits: [], thresholds: [] },
  { id: 'habit-meditate', scope: 'habit', module: '生活作息', title: '冥想', description: '每天十分钟，安放思绪', icon: 'meditate', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 10, unit: '分钟', derivedHabits: [], thresholds: [] },
  { id: 'plan-morning', scope: 'plan', module: '生活安排', title: '晨间规划', description: '早上花十分钟，把今天排顺', icon: 'rise', planTime: '08:00', derivedHabits: [], thresholds: [] },
  { id: 'plan-focus', scope: 'plan', module: '生活安排', title: '专注时段', description: '留一段不被打扰的时间', icon: 'work', planTime: '09:30', derivedHabits: [], thresholds: [] },
  { id: 'plan-evening', scope: 'plan', module: '生活安排', title: '晚间整理', description: '收拾桌面，也收拾心情', icon: 'home', planTime: '21:00', derivedHabits: [], thresholds: [] },
  {
    id: 'longterm-english', scope: 'longterm', module: '学习成长', title: '英语学习', description: '单词与听力双线推进', icon: 'study',
    derivedHabits: [
      { title: '背单词', icon: 'read', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 20, unit: '个' },
      { title: '听力练习', icon: 'music', frequency: freq('weekly', 5), habitType: 'continuous', dailyTarget: 15, unit: '分钟' },
    ],
    thresholds: [
      { name: '累计学习 30 天', kind: 'count', value: 30, unit: '天' },
      { name: '累计学习 60 天', kind: 'count', value: 60, unit: '天' },
    ],
  },
  {
    id: 'longterm-reading', scope: 'longterm', module: '学习成长', title: '阅读计划', description: '每天读一点，读完一本本', icon: 'read',
    derivedHabits: [{ title: '每日阅读', icon: 'read', frequency: freq('daily', 1), habitType: 'continuous', dailyTarget: 20, unit: '页' }],
    thresholds: [
      { name: '累计阅读 30 天', kind: 'count', value: 30, unit: '天' },
      { name: '累计阅读 60 天', kind: 'count', value: 60, unit: '天' },
    ],
  },
  {
    id: 'longterm-coding', scope: 'longterm', module: '学习成长', title: '编程练习', description: '隔天一练，手感常在', icon: 'work',
    derivedHabits: [{ title: '刷题练习', icon: 'study', frequency: freq('interval', 2), habitType: 'continuous', dailyTarget: 2, unit: '题' }],
    thresholds: [
      { name: '累计练习 30 天', kind: 'count', value: 30, unit: '天' },
      { name: '累计练习 60 天', kind: 'count', value: 60, unit: '天' },
    ],
  },
  { id: 'task-daily-plan', scope: 'task', module: '工作效率', title: '整理今日待办', description: '先理清，再动手', icon: 'work', derivedHabits: [], thresholds: [] },
  { id: 'task-weekly-review', scope: 'task', module: '工作效率', title: '周复盘', description: '回望一周，校准方向', icon: 'write', derivedHabits: [], thresholds: [] },
  { id: 'task-inbox-zero', scope: 'task', module: '工作效率', title: '清空收件箱', description: '消息归零，心里清净', icon: 'home', derivedHabits: [], thresholds: [] },
  { id: 'task-monthly-summary', scope: 'task', module: '工作效率', title: '月度总结', description: '每月一次，沉淀经验', icon: 'write', derivedHabits: [], thresholds: [] },
  {
    id: 'goal-emergency-fund', scope: 'goal', module: '财务管理', title: '存下备用金', description: '先记账，再攒钱', icon: 'money',
    derivedHabits: [{ title: '每日记账', icon: 'money', frequency: freq('daily', 1), habitType: 'one_step' }],
    thresholds: [
      { name: '存满 1000 元', kind: 'sum', value: 1000, unit: '元' },
      { name: '存满 5000 元', kind: 'sum', value: 5000, unit: '元' },
      { name: '存满 10000 元', kind: 'sum', value: 10000, unit: '元' },
    ],
  },
  {
    id: 'goal-monthly-saving', scope: 'goal', module: '财务管理', title: '每月定存', description: '发薪先存，剩下的再花', icon: 'money',
    derivedHabits: [
      { title: '每日记账', icon: 'money', frequency: freq('daily', 1), habitType: 'one_step' },
      { title: '每周核对支出', icon: 'money', frequency: freq('weekly', 1), habitType: 'one_step' },
    ],
    thresholds: [
      { name: '累计定存 6 次', kind: 'count', value: 6, unit: '次' },
      { name: '累计定存 12 次', kind: 'count', value: 12, unit: '次' },
    ],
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

export function parseRecoTemplate(raw: unknown, scope: RecoScope): RecoTemplate | null {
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
      const value = Number(t.threshold_value)
      return name && value > 0
        ? [{ name, kind: t.threshold_kind === 'sum' ? 'sum' as const : 'count' as const,
            value, unit: text(t.threshold_unit) || undefined }]
        : []
    }),
  }
}

/* ---------- 已添加判定与添加编排 ---------- */

/** 派生习惯的来源标识：跨模板共享同名派生习惯，已存在时复用。 */
export const derivedRecoId = (name: string) => `reco-derived:${name}`

/** 已添加 = 现存（未删除）条目里有带本模板来源标识的；删掉后放行，
 * 名称相同但无标识不算。 */
export function recoIsAdded(
  templateId: string, existingIds: readonly string[], markerOf: (id: string) => string | undefined,
): boolean {
  return existingIds.some((id) => markerOf(id) === templateId)
}


/** 旧版（标识功能上线前添加）条目没有来源标识：打开推荐时按精确同名
 * 一次性补上标识，之后已添加只认标识属性，改名也不再放行重复添加。
 * 已有标识的模板/条目不抢，一条模板最多补一条。 */
export function legacyRecoMarkers(
  templates: readonly { id: string; name: string }[],
  existing: readonly { id: string; name: string }[],
  markerOf: (id: string) => string | undefined,
): Array<{ id: string; recoId: string }> {
  const marked = new Set(existing.map((row) => markerOf(row.id)).filter(Boolean))
  const used = new Set<string>()
  const out: Array<{ id: string; recoId: string }> = []
  for (const template of templates) {
    if (marked.has(template.id)) continue
    const row = existing.find((entry) => entry.name === template.name && !used.has(entry.id) && !markerOf(entry.id))
    if (row) { used.add(row.id); out.push({ id: row.id, recoId: template.id }) }
  }
  return out
}

export interface RecoDeps {
    /** 先认来源标识，其次同名现存习惯（复用时补标识）；没有返回 ''。 */
  findHabitByRecoId: (recoId: string, name: string) => Promise<string>
  /** 建习惯并记来源标识；返回新 id，离线排队/拿不到返回 ''。 */
  createHabit: (template: RecoTemplate, habit: RecoHabit, recoId: string) => Promise<string>
  /** 返回主条目 id；离线排队返回 ''（queued 另行说明，不当已添加）。 */
  createPlan: (template: RecoTemplate) => Promise<string>
  createTask: (template: RecoTemplate) => Promise<string>
  createGoal: (template: RecoTemplate) => Promise<string>
  createLongterm: (template: RecoTemplate) => Promise<string>
  createMilestone: (goalId: string, threshold: RecoThreshold, habitIds: string[]) => Promise<void>
  createPhase: (planId: string, threshold: RecoThreshold, habitIds: string[], position: number) => Promise<void>
  linkGoalHabit: (goalId: string, habitId: string) => Promise<void>
  linkPlanHabit: (planId: string, habitId: string) => Promise<void>
  saveMarker: (scope: RecoScope, id: string, recoId: string) => void
}

export interface RecoAddResult {
  id: string
  /** 部分失败逐条列出；为空才是全部成功。 */
  failures: string[]
  /** 离线排队：还没真建上，不当成功、不标已添加。 */
  queued?: boolean
}

const reason = (cause: unknown) => cause instanceof Error ? cause.message : '请重试'

/**
 * 点「添加」的编排：关联习惯全部建（已有同标识的复用）、主条目、逐个
 * 关联、阶段/里程碑按模板阈值建。每步查结果：子步骤失败逐条收集；
 * 主条目失败或未确认直接抛错。queuedOf 由调用方报告离线排队状态。
 */
export async function addRecommendationFlow(
  template: RecoTemplate, deps: RecoDeps, queuedOf: () => boolean = () => false,
): Promise<RecoAddResult> {
  const failures: string[] = []

  if (template.scope === 'habit' || template.scope === 'plan' || template.scope === 'task') {
    const id = template.scope === 'habit'
      ? await deps.createHabit(template, {
          title: template.title, icon: template.icon,
          frequency: template.frequency ?? freq('daily', 1),
          habitType: template.habitType ?? 'one_step',
          dailyTarget: template.dailyTarget, unit: template.unit,
        }, template.id)
      : template.scope === 'plan'
        ? await deps.createPlan(template)
        : await deps.createTask(template)
    if (queuedOf()) return { id, failures, queued: true }
    if (id) deps.saveMarker(template.scope, id, template.id)
    else failures.push('条目已创建但没拿到编号，来源标识没记上，面板可能还会显示可添加')
    return { id, failures }
  }

  const habitIds: string[] = []
  for (const habit of template.derivedHabits) {
    const recoId = derivedRecoId(habit.title)
    try {
      const existing = await deps.findHabitByRecoId(recoId, habit.title)
      const id = existing || await deps.createHabit(template, habit, recoId)
      habitIds.push(id)
      if (!id) failures.push(`关联习惯「${habit.title}」已创建但没拿到编号，没能关联`)
    } catch (cause) {
      habitIds.push('')
      failures.push(`关联习惯「${habit.title}」没建上：${reason(cause)}`)
    }
  }

  let id: string
  try {
    id = template.scope === 'goal'
      ? await deps.createGoal(template)
      : await deps.createLongterm(template)
  } catch (cause) {
    const extra = failures.length ? `（另外：${failures.join('；')}）` : ''
    throw new Error(`${reason(cause)}${extra}`)
  }
  if (id) deps.saveMarker(template.scope, id, template.id)
  else failures.push('主条目已创建但没拿到编号，来源标识与后续关联没记上')

  if (id) {
    for (const [index, habit] of template.derivedHabits.entries()) {
      const habitId = habitIds[index]
      if (!habitId) continue
      try {
        if (template.scope === 'goal') await deps.linkGoalHabit(id, habitId)
        else await deps.linkPlanHabit(id, habitId)
      } catch (cause) {
        failures.push(`习惯「${habit.title}」关联没成功：${reason(cause)}`)
      }
    }
    const sources = habitIds.filter(Boolean)
    for (const [position, threshold] of template.thresholds.entries()) {
      try {
        if (template.scope === 'goal') await deps.createMilestone(id, threshold, sources)
        else await deps.createPhase(id, threshold, sources, position)
      } catch (cause) {
        failures.push(`${template.scope === 'goal' ? '里程碑' : '阶段'}「${threshold.name}」没建上：${reason(cause)}`)
      }
    }
  }
  return { id, failures }
}
