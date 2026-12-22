import { requestJson } from '@/utils/apiClient'
import { clampFrequency, type HabitFrequencySpec, type HabitType } from '@/stores/itemSettings'
import { normalizeHabitIcon } from '@/utils/habitIcons'

/**
 * 系统推荐：藏进新建菜单最后一项，按页分组——习惯运动健康/生活作息、
 * 长期计划学习成长（派生习惯自动关联）、任务工作效率、目标财务管理。
 * 模板以 GET /api/v2/recommendations 为准（关联习惯、阶段/里程碑阈值都
 * 按模板生成，不在前端写死）；后端未就绪/形状不符时用与后端同 id 的
 * 内置目录兜底。已添加判定只认现存条目身上的来源标识 recoId：条目删掉
 * 后标识随之失效、可重新添加，不再用本地 id 集合或名称包含匹配。
 * 标识目前只存本机（按账号隔离的条目设置）：后端 item_settings 没有
 * reco_id 字段、目标/长期计划也不是它的 kind，跨设备同步需后端迁移。
 */
export type RecoPage = 'habits' | 'plans' | 'tasks' | 'goals' | 'longterm'

export interface RecoHabitSpec {
  kind: HabitType
  target: number
  unit: string
  freq: HabitFrequencySpec
  note: string
}
export interface RecoDeriveSpec {
  name: string
  icon: string
  kind: HabitType
  target: number
  unit: string
  freq: HabitFrequencySpec
  note: string
}
export interface RecoThreshold {
  name: string
  kind: 'count' | 'sum'
  value: number
  unit?: string
}
export interface RecoItem {
  id: string
  name: string
  desc: string
  icon: string
  habit?: RecoHabitSpec
  task?: { dueOffsetDays: number; note: string }
  plan?: { time: string }
  /** 目标的 associated_habits / 长期计划的 derived_habits，全部保留。 */
  derived: RecoDeriveSpec[]
  /** 目标的 milestones / 长期计划的 stage_thresholds，全部保留。 */
  thresholds: RecoThreshold[]
}
export interface RecoGroup { module: string; items: RecoItem[] }
export type RecoCatalog = Record<RecoPage, RecoGroup[]>

const habitSpec = (
  kind: HabitType, target: number, unit: string, freq: HabitFrequencySpec, note: string,
): RecoHabitSpec => ({ kind, target, unit, freq, note })
const deriveSpec = (
  name: string, icon: string, kind: HabitType, target: number, unit: string,
  freq: HabitFrequencySpec, note = '',
): RecoDeriveSpec => ({ name, icon, kind, target, unit, freq, note })
const daily = (n = 1): HabitFrequencySpec => ({ type: 'daily', n })
const weekly = (n: number): HabitFrequencySpec => ({ type: 'weekly', n })

/** 内置兜底目录：与后端 services/recommendations.py 同 id、同内容。 */
export const FALLBACK_RECOMMENDATIONS: RecoCatalog = {
  habits: [
    { module: '运动健康', items: [
      { id: 'habit-run', name: '晨间跑步', desc: '每周三次，跑出好状态', icon: 'run', derived: [], thresholds: [],
        habit: habitSpec('amount', 3, '公里', weekly(3), '每周三次，跑出好状态') },
      { id: 'habit-strength', name: '力量训练', desc: '每周三次，练出力量感', icon: 'sport', derived: [], thresholds: [],
        habit: habitSpec('once', 1, '次', weekly(3), '每周三次，练出力量感') },
      { id: 'habit-stretch', name: '拉伸放松', desc: '每天十分钟，舒展身体', icon: 'health', derived: [], thresholds: [],
        habit: habitSpec('amount', 10, '分钟', daily(), '每天十分钟，舒展身体') },
      { id: 'habit-steps', name: '走满八千步', desc: '日常多走动，积少成多', icon: 'run', derived: [], thresholds: [],
        habit: habitSpec('amount', 8000, '步', daily(), '日常多走动，积少成多') },
    ] },
    { module: '生活作息', items: [
      { id: 'habit-early-sleep', name: '早睡', desc: '十一点前放下手机', icon: 'sleep', derived: [], thresholds: [],
        habit: habitSpec('once', 1, '次', daily(), '十一点前放下手机') },
      { id: 'habit-early-rise', name: '早起', desc: '迎着晨光开始一天', icon: 'rise', derived: [], thresholds: [],
        habit: habitSpec('once', 1, '次', daily(), '迎着晨光开始一天') },
      { id: 'habit-water', name: '喝水', desc: '每天八杯，少量多次', icon: 'water', derived: [], thresholds: [],
        habit: habitSpec('amount', 8, '杯', daily(3), '每天八杯，少量多次') },
      { id: 'habit-meditate', name: '冥想', desc: '每天十分钟，安放思绪', icon: 'meditate', derived: [], thresholds: [],
        habit: habitSpec('amount', 10, '分钟', daily(), '每天十分钟，安放思绪') },
    ] },
  ],
  plans: [
    { module: '生活安排', items: [
      { id: 'plan-morning', name: '晨间规划', desc: '早上花十分钟，把今天排顺', icon: 'rise', derived: [], thresholds: [], plan: { time: '08:00' } },
      { id: 'plan-focus', name: '专注时段', desc: '留一段不被打扰的时间', icon: 'work', derived: [], thresholds: [], plan: { time: '09:30' } },
      { id: 'plan-evening', name: '晚间整理', desc: '收拾桌面，也收拾心情', icon: 'home', derived: [], thresholds: [], plan: { time: '21:00' } },
    ] },
  ],
  longterm: [
    { module: '学习成长', items: [
      { id: 'longterm-english', name: '英语学习', desc: '单词与听力双线推进', icon: 'study',
        derived: [
          deriveSpec('背单词', 'read', 'amount', 20, '个', daily()),
          deriveSpec('听力练习', 'music', 'amount', 15, '分钟', weekly(5)),
        ],
        thresholds: [
          { name: '累计学习 30 天', kind: 'count', value: 30, unit: '天' },
          { name: '累计学习 60 天', kind: 'count', value: 60, unit: '天' },
        ] },
      { id: 'longterm-reading', name: '阅读计划', desc: '每天读一点，读完一本本', icon: 'read',
        derived: [deriveSpec('每日阅读', 'read', 'amount', 20, '页', daily())],
        thresholds: [
          { name: '累计阅读 30 天', kind: 'count', value: 30, unit: '天' },
          { name: '累计阅读 60 天', kind: 'count', value: 60, unit: '天' },
        ] },
      { id: 'longterm-coding', name: '编程练习', desc: '隔天一练，手感常在', icon: 'work',
        derived: [deriveSpec('刷题练习', 'study', 'amount', 2, '题', { type: 'interval', n: 2 })],
        thresholds: [
          { name: '累计练习 30 天', kind: 'count', value: 30, unit: '天' },
          { name: '累计练习 60 天', kind: 'count', value: 60, unit: '天' },
        ] },
    ] },
  ],
  tasks: [
    { module: '工作效率', items: [
      { id: 'task-daily-plan', name: '整理今日待办', desc: '先理清，再动手', icon: 'work', derived: [], thresholds: [],
        task: { dueOffsetDays: 0, note: '先理清，再动手' } },
      { id: 'task-weekly-review', name: '周复盘', desc: '回望一周，校准方向', icon: 'write', derived: [], thresholds: [],
        task: { dueOffsetDays: 0, note: '回望一周，校准方向' } },
      { id: 'task-inbox-zero', name: '清空收件箱', desc: '消息归零，心里清净', icon: 'home', derived: [], thresholds: [],
        task: { dueOffsetDays: 0, note: '消息归零，心里清净' } },
      { id: 'task-monthly-summary', name: '月度总结', desc: '每月一次，沉淀经验', icon: 'write', derived: [], thresholds: [],
        task: { dueOffsetDays: 0, note: '每月一次，沉淀经验' } },
    ] },
  ],
  goals: [
    { module: '财务管理', items: [
      { id: 'goal-emergency-fund', name: '存下备用金', desc: '先记账，再攒钱', icon: 'money',
        derived: [deriveSpec('每日记账', 'money', 'once', 1, '次', daily())],
        thresholds: [
          { name: '存满 1000 元', kind: 'sum', value: 1000, unit: '元' },
          { name: '存满 5000 元', kind: 'sum', value: 5000, unit: '元' },
          { name: '存满 10000 元', kind: 'sum', value: 10000, unit: '元' },
        ] },
      { id: 'goal-monthly-saving', name: '每月定存', desc: '发薪先存，剩下的再花', icon: 'money',
        derived: [
          deriveSpec('每日记账', 'money', 'once', 1, '次', daily()),
          deriveSpec('每周核对支出', 'money', 'once', 1, '次', weekly(1)),
        ],
        thresholds: [
          { name: '累计定存 6 次', kind: 'count', value: 6, unit: '次' },
          { name: '累计定存 12 次', kind: 'count', value: 12, unit: '次' },
        ] },
    ] },
  ],
}

const PAGES: RecoPage[] = ['habits', 'plans', 'tasks', 'goals', 'longterm']

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : undefined
}
function asText(value: unknown): string {
  return typeof value === 'string' ? value : ''
}
function asList(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

function readHabitSpec(raw: unknown): RecoHabitSpec | undefined {
  const row = asRecord(raw)
  if (!row) return undefined
  const kind: HabitType = row.kind === 'amount' || row.habit_type === 'amount' || row.habit_type === 'continuous' ? 'amount' : 'once'
  const freqRaw = asRecord(row.freq ?? row.frequency)
  return {
    kind,
    target: Number(row.target ?? row.daily_target) > 0 ? Number(row.target ?? row.daily_target) : 1,
    unit: asText(row.unit) || '次',
    freq: clampFrequency(freqRaw as Partial<HabitFrequencySpec> | undefined),
    note: asText(row.note),
  }
}

function readDeriveSpec(raw: unknown): RecoDeriveSpec | undefined {
  const row = asRecord(raw)
  const name = asText(row?.name) || asText(row?.title)
  if (!row || !name) return undefined
  const spec = readHabitSpec(row)
  return {
    name,
    icon: normalizeHabitIcon(asText(row.icon) || undefined),
    kind: spec?.kind ?? 'once',
    target: spec?.target ?? 1,
    unit: spec?.unit ?? '次',
    freq: spec?.freq ?? daily(),
    note: spec?.note ?? '',
  }
}

function readThreshold(raw: unknown): RecoThreshold | undefined {
  const row = asRecord(raw)
  const name = asText(row?.name)
  const value = Number(row?.threshold_value ?? row?.value)
  if (!row || !name || !(value > 0)) return undefined
  return {
    name,
    kind: row.threshold_kind === 'sum' || row.kind === 'sum' ? 'sum' : 'count',
    value,
    unit: asText(row.threshold_unit ?? row.unit) || undefined,
  }
}

function readItem(raw: unknown): RecoItem | undefined {
  const row = asRecord(raw)
  const name = asText(row?.name) || asText(row?.title)
  if (!row || !name) return undefined
  const taskRaw = asRecord(row.task)
  return {
    id: asText(row.id) || name,
    name,
    desc: asText(row.desc ?? row.description),
    icon: normalizeHabitIcon(asText(row.icon) || undefined),
    habit: readHabitSpec(row.habit) ?? (row.frequency || row.habit_type ? readHabitSpec(row) : undefined),
    task: taskRaw
      ? { dueOffsetDays: Math.max(0, Math.round(Number(taskRaw.dueOffsetDays ?? taskRaw.due_offset_days) || 0)),
          note: asText(taskRaw.note) }
      : { dueOffsetDays: 0, note: asText(row.description) },
    plan: asText(row.plan_time) ? { time: asText(row.plan_time) }
      : asText(asRecord(row.plan)?.time) ? { time: asText(asRecord(row.plan)?.time) } : undefined,
    /* 目标的关联习惯在 associated_habits、长期计划在 derived_habits，全部取。 */
    derived: [...asList(row.derived_habits), ...asList(row.associated_habits), ...asList(row.derived)]
      .map(readDeriveSpec).filter((spec): spec is RecoDeriveSpec => Boolean(spec)),
    thresholds: [...asList(row.stage_thresholds), ...asList(row.milestones), ...asList(row.thresholds)]
      .map(readThreshold).filter((spec): spec is RecoThreshold => Boolean(spec)),
  }
}

/** 兼容后端几种可能形状：{habits:[{module,items}]} / {groups:{...}} / [{page,module,items}]。 */
export function readRecommendations(value: unknown): RecoCatalog | undefined {
  const catalog: RecoCatalog = { habits: [], plans: [], tasks: [], goals: [], longterm: [] }
  const pushGroups = (page: RecoPage, raw: unknown) => {
    if (!Array.isArray(raw)) return
    for (const groupRaw of raw) {
      const group = asRecord(groupRaw)
      if (!group) continue
      const items = Array.isArray(group.items)
        ? group.items.map(readItem).filter((item): item is RecoItem => Boolean(item))
        : []
      if (items.length) catalog[page].push({ module: asText(group.module) || '系统推荐', items })
    }
  }
  const root = asRecord(value)
  if (root && Array.isArray(root.items) && typeof root.scope === 'string') {
    /* 后端契约：GET /api/v2/recommendations?scope=habit|plan|task|goal|longterm
       -> {scope, items:[{category_label,title,description,...}]} */
    const page = ({ habit: 'habits', plan: 'plans', task: 'tasks', goal: 'goals', longterm: 'longterm' } as Record<string, RecoPage>)[root.scope]
    if (page) {
      for (const raw of root.items) {
        const item = readItem(raw)
        if (!item) continue
        const module = asText(asRecord(raw)?.category_label) || '系统推荐'
        const group = catalog[page].find((entry) => entry.module === module)
        if (group) group.items.push(item)
        else catalog[page].push({ module, items: [item] })
      }
    }
  } else if (root) {
    const source = asRecord(root.groups) ?? asRecord(root.pages) ?? root
    for (const page of PAGES) pushGroups(page, source[page])
  } else if (Array.isArray(value)) {
    for (const entry of value) {
      const row = asRecord(entry)
      const page = asText(row?.page)
      if (row && (PAGES as string[]).includes(page)) pushGroups(page as RecoPage, [row])
    }
  }
  return PAGES.some((page) => catalog[page].length) ? catalog : undefined
}

let cached: Promise<RecoCatalog> | undefined

/** 读后端推荐；失败或形状不符用内置目录。结果在会话内缓存。 */
export function loadRecommendations(): Promise<RecoCatalog> {
  cached ??= Promise.all(
    ([['habits', 'habit'], ['plans', 'plan'], ['tasks', 'task'], ['goals', 'goal'], ['longterm', 'longterm']] as const)
      .map(([page, scope]) => requestJson<unknown>(`/api/v2/recommendations?scope=${scope}`)
        .then((value) => readRecommendations(value)?.[page])
        .catch(() => undefined)),
  ).then(([habits, plans, tasks, goals, longterm]) => ({
    habits: habits?.length ? habits : FALLBACK_RECOMMENDATIONS.habits,
    plans: plans?.length ? plans : FALLBACK_RECOMMENDATIONS.plans,
    tasks: tasks?.length ? tasks : FALLBACK_RECOMMENDATIONS.tasks,
    goals: goals?.length ? goals : FALLBACK_RECOMMENDATIONS.goals,
    longterm: longterm?.length ? longterm : FALLBACK_RECOMMENDATIONS.longterm,
  }))
  return cached
}

/* ---------- 已添加判定与添加编排 ---------- */

/** 派生习惯的来源标识：同名派生习惯跨模板共享（如两个目标都关联每日记账），
 * 已存在时复用同一条，不重复建；用户自己建的同名习惯没有标识，不会被误认。 */
export const derivedRecoId = (name: string) => `reco-derived:${name}`

/** 已添加 = 现存（未删除）条目里有带本模板来源标识的。条目删掉后
 * 现存列表不再含它，判定自动放行；名称相同但无标识不算。 */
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

/** 创建结果未确认（可能已建、也可能没建）：不当成功、不记标识。 */
export class RecoUnconfirmedError extends Error {}

export interface RecoCreateHabitSpec extends RecoDeriveSpec { recoId: string }

export interface RecoDeps {
  /** 找可复用的派生习惯：先认来源标识，其次同名现存习惯（复用时补标识，
   * 不用包含匹配）；没有返回 ''。 */
  findHabitByRecoId: (recoId: string, name: string) => Promise<string>
  /** 建习惯并把 recoId 记到它身上；返回新 id，拿不到返回 ''。 */
  createHabit: (spec: RecoCreateHabitSpec) => Promise<string>
  createPlan: (item: RecoItem) => Promise<string>
  createTask: (item: RecoItem) => Promise<string>
  createGoal: (item: RecoItem) => Promise<string>
  createLongterm: (item: RecoItem) => Promise<string>
  createMilestone: (goalId: string, threshold: RecoThreshold, habitIds: string[]) => Promise<void>
  createPhase: (planId: string, threshold: RecoThreshold, habitIds: string[], position: number) => Promise<void>
  linkGoalHabit: (goalId: string, habitId: string) => Promise<void>
  linkPlanHabit: (planId: string, habitId: string) => Promise<void>
  /** 把模板来源标识记到主条目身上（习惯在 createHabit 内记）。 */
  saveMarker: (page: RecoPage, id: string, recoId: string) => void
}

export interface RecoAddResult {
  /** 主条目 id；建成了但没拿到 id 时为 ''（failures 里会说明）。 */
  id: string
  /** 部分失败逐条列出；为空才是全部成功。 */
  failures: string[]
}

const reason = (cause: unknown) => cause instanceof Error ? cause.message : '请重试'

/**
 * 点「添加」的编排：关联习惯全部建（已有同标识的复用）、主条目、逐个关联、
 * 阶段/里程碑按模板阈值建。每步都查结果：子步骤失败逐条收集、不挡其他
 * 步骤、最后如实列出；主条目失败或未确认直接抛错（不当成功、不记标识）。
 */
export async function addRecommendationFlow(
  page: RecoPage, item: RecoItem, deps: RecoDeps,
): Promise<RecoAddResult> {
  const failures: string[] = []

  if (page === 'habits') {
    if (!item.habit) throw new Error('这条推荐缺少习惯模板')
    const id = await deps.createHabit({
      name: item.name, icon: item.icon, kind: item.habit.kind, target: item.habit.target,
      unit: item.habit.unit, freq: item.habit.freq, note: item.habit.note || item.desc,
      recoId: item.id,
    })
    if (!id) failures.push('习惯已创建但没拿到编号，来源标识没记上，面板可能还会显示可添加')
    return { id, failures }
  }
  if (page === 'plans' || page === 'tasks') {
    const id = page === 'plans' ? await deps.createPlan(item) : await deps.createTask(item)
    if (id) deps.saveMarker(page, id, item.id)
    else failures.push(`${page === 'plans' ? '计划' : '任务'}已创建但没拿到编号，来源标识没记上，面板可能还会显示可添加`)
    return { id, failures }
  }

  /* 目标 / 长期计划：先把关联习惯全部备齐（失败逐条记，不挡主条目）。 */
  const habitIds: string[] = []
  for (const spec of item.derived) {
    const recoId = derivedRecoId(spec.name)
    try {
      const existing = await deps.findHabitByRecoId(recoId, spec.name)
      const id = existing || await deps.createHabit({ ...spec, recoId })
      habitIds.push(id)
      if (!id) failures.push(`关联习惯「${spec.name}」已创建但没拿到编号，没能关联`)
    } catch (cause) {
      habitIds.push('')
      failures.push(`关联习惯「${spec.name}」没建上：${reason(cause)}`)
    }
  }

  let id: string
  try {
    id = page === 'goals' ? await deps.createGoal(item) : await deps.createLongterm(item)
  } catch (cause) {
    const extra = failures.length ? `（另外：${failures.join('；')}）` : ''
    throw new Error(`${reason(cause)}${extra}`)
  }
  if (id) deps.saveMarker(page, id, item.id)
  else failures.push('主条目已创建但没拿到编号，来源标识与后续关联没记上')

  if (id) {
    for (const [index, spec] of item.derived.entries()) {
      const habitId = habitIds[index]
      if (!habitId) continue
      try {
        if (page === 'goals') await deps.linkGoalHabit(id, habitId)
        else await deps.linkPlanHabit(id, habitId)
      } catch (cause) {
        failures.push(`习惯「${spec.name}」关联没成功：${reason(cause)}`)
      }
    }
    const sources = habitIds.filter(Boolean)
    for (const [position, threshold] of item.thresholds.entries()) {
      try {
        if (page === 'goals') await deps.createMilestone(id, threshold, sources)
        else await deps.createPhase(id, threshold, sources, position)
      } catch (cause) {
        failures.push(`${page === 'goals' ? '里程碑' : '阶段'}「${threshold.name}」没建上：${reason(cause)}`)
      }
    }
  }
  return { id, failures }
}
