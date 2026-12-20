import { requestJson } from '@/utils/apiClient'
import { clampFrequency, type HabitFrequencySpec, type HabitType } from '@/stores/itemSettings'
import { normalizeHabitIcon } from '@/utils/habitIcons'

/**
 * 系统推荐：藏进新建菜单最后一项，按页分组——习惯运动健康/生活作息、
 * 长期计划学习成长（派生习惯自动关联）、任务工作效率、目标财务管理。
 * 先读 GET /api/v2/recommendations，后端未就绪/形状不符时用内置目录兜底，
 * 不假装是后端数据（面板不标注来源，添加走真实创建）。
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
  key: string
  icon: string
  kind: HabitType
  target: number
  unit: string
  note: string
}
export interface RecoItem {
  id: string
  name: string
  desc: string
  icon: string
  similar: string[]
  habit?: RecoHabitSpec
  task?: { dueOffsetDays: number; note: string }
  plan?: { time: string }
  derive?: RecoDeriveSpec
}
export interface RecoGroup { module: string; items: RecoItem[] }
export type RecoCatalog = Record<RecoPage, RecoGroup[]>

export const FALLBACK_RECOMMENDATIONS: RecoCatalog = {
  habits: [
    { module: '运动健康', items: [
      { id: 'reco-run', name: '晨跑', desc: '隔天一次 · 每次 20 分钟', icon: 'run', similar: ['晨跑'],
        habit: { kind: 'amount', target: 20, unit: '分钟', freq: { type: 'interval', n: 2 }, note: '每次 20 分钟 · 隔天一次' } },
      { id: 'reco-water', name: '喝水', desc: '持续量 · 目标 8 杯', icon: 'water', similar: ['喝水'],
        habit: { kind: 'amount', target: 8, unit: '杯', freq: { type: 'daily', n: 1 }, note: '目标 8 杯 · 每天' } },
      { id: 'reco-sleep', name: '早睡', desc: '23:00 前睡觉', icon: 'sleep', similar: ['早睡', '睡觉'],
        habit: { kind: 'once', target: 1, unit: '次', freq: { type: 'daily', n: 1 }, note: '23:00 前睡觉 · 每天' } },
    ] },
    { module: '生活作息', items: [
      { id: 'reco-wake', name: '起床', desc: '07:00 前起床', icon: 'sunrise', similar: ['起床'],
        habit: { kind: 'once', target: 1, unit: '次', freq: { type: 'daily', n: 1 }, note: '07:00 前起床 · 每天' } },
      { id: 'reco-breakfast', name: '吃早餐', desc: '08:30 前吃完', icon: 'food', similar: ['早餐'],
        habit: { kind: 'once', target: 1, unit: '次', freq: { type: 'daily', n: 1 }, note: '08:30 前吃完 · 每天' } },
      { id: 'reco-phone-down', name: '睡前放下手机', desc: '睡前 30 分钟', icon: 'meditation', similar: ['放下手机'],
        habit: { kind: 'once', target: 1, unit: '次', freq: { type: 'daily', n: 1 }, note: '睡前 30 分钟 · 每天' } },
    ] },
  ],
  plans: [
    { module: '生活安排', items: [
      { id: 'reco-plan-morning', name: '晨间规划', desc: '08:00 · 把今天排顺', icon: 'sunrise', similar: ['晨间规划'], plan: { time: '08:00' } },
      { id: 'reco-plan-focus', name: '专注时段', desc: '09:30 · 不被打扰的一段', icon: 'work', similar: ['专注时段'], plan: { time: '09:30' } },
      { id: 'reco-plan-evening', name: '晚间整理', desc: '21:00 · 收拾桌面和心情', icon: 'home', similar: ['晚间整理'], plan: { time: '21:00' } },
    ] },
  ],
  tasks: [
    { module: '工作效率', items: [
      { id: 'reco-weekly-report', name: '写周报', desc: '今天到期 · 工作', icon: 'work', similar: ['写周报'],
        task: { dueOffsetDays: 0, note: '系统推荐 · 工作效率' } },
      { id: 'reco-meeting-notes', name: '整理会议纪要', desc: '明天到期 · 工作', icon: 'writing', similar: ['会议纪要'],
        task: { dueOffsetDays: 1, note: '系统推荐 · 工作效率' } },
      { id: 'reco-daily-review', name: '复盘今日工作', desc: '今天到期 · 工作', icon: 'work', similar: ['复盘今日'],
        task: { dueOffsetDays: 0, note: '系统推荐 · 工作效率' } },
    ] },
  ],
  goals: [
    { module: '财务管理', items: [
      { id: 'reco-save-money', name: '存下第一笔钱', desc: '目标 10000 元 · 记账习惯自动关联', icon: 'money',
        similar: ['存下', '存钱'],
        derive: { name: '记账', key: '记账', icon: 'money', kind: 'once', target: 1, unit: '次', note: '睡前记一笔 · 每天' } },
    ] },
  ],
  longterm: [
    { module: '学习成长', items: [
      { id: 'reco-words-plan', name: '背单词长期计划', desc: '关联背单词习惯 · 阶段累计 30 次', icon: 'study',
        similar: ['背单词长期'],
        derive: { name: '背单词', key: '背单词', icon: 'study', kind: 'amount', target: 50, unit: '个', note: '目标 50 个 · 每天' } },
      { id: 'reco-reading-plan', name: '阅读长期计划', desc: '关联阅读习惯 · 阶段累计 30 次', icon: 'reading',
        similar: ['阅读长期'],
        derive: { name: '阅读', key: '阅读', icon: 'reading', kind: 'amount', target: 30, unit: '分钟', note: '目标 30 分钟 · 每天' } },
      { id: 'reco-code-plan', name: '写代码长期计划', desc: '派生写代码习惯 · 阶段累计 30 次', icon: 'work',
        similar: ['写代码长期'],
        derive: { name: '写代码', key: '写代码', icon: 'work', kind: 'amount', target: 30, unit: '分钟', note: '目标 30 分钟 · 每天' } },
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

function readItem(raw: unknown): RecoItem | undefined {
  const row = asRecord(raw)
  const name = asText(row?.name) || asText(row?.title)
  if (!row || !name) return undefined
  /* 目标推荐的派生习惯在 associated_habits、长期计划在 derived_habits，
   * 两边都可能带空数组，要取第一个非空的，别被空数组挡住。 */
  const derivedList = [row.derived_habits, row.associated_habits]
    .find((list): list is unknown[] => Array.isArray(list) && list.length > 0) ?? []
  const deriveRaw = asRecord(row.derive) ?? asRecord(derivedList[0])
  const taskRaw = asRecord(row.task)
  return {
    id: asText(row.id) || name,
    name,
    desc: asText(row.desc ?? row.description),
    icon: normalizeHabitIcon(asText(row.icon) || undefined),
    similar: Array.isArray(row.similar)
      ? row.similar.filter((value): value is string => typeof value === 'string' && Boolean(value))
      : [name],
    habit: readHabitSpec(row.habit) ?? (row.frequency || row.habit_type ? readHabitSpec(row) : undefined),
    task: taskRaw
      ? { dueOffsetDays: Math.max(0, Math.round(Number(taskRaw.dueOffsetDays ?? taskRaw.due_offset_days) || 0)),
          note: asText(taskRaw.note) }
      : undefined,
    plan: asText(row.plan_time) ? { time: asText(row.plan_time) } : undefined,
    derive: deriveRaw && (asText(deriveRaw.name) || asText(deriveRaw.title))
      ? { name: asText(deriveRaw.name) || asText(deriveRaw.title),
          key: asText(deriveRaw.key) || asText(deriveRaw.name) || asText(deriveRaw.title),
          icon: normalizeHabitIcon(asText(deriveRaw.icon) || undefined),
          kind: deriveRaw.kind === 'amount' || deriveRaw.habit_type === 'continuous' ? 'amount' : 'once',
          target: Number(deriveRaw.target ?? deriveRaw.daily_target) > 0
            ? Number(deriveRaw.target ?? deriveRaw.daily_target) : 1,
          unit: asText(deriveRaw.unit) || '次', note: asText(deriveRaw.note) }
      : undefined,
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
    /* 后端契约：GET /api/v2/recommendations?scope=habit|task|goal|longterm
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

/* 已添加记录（本机）：同名相似判断之外，再记住点过添加的推荐 id。 */
const ADDED_KEY = 'lifeos.web.reco-added.v1'
export function recoAddedIds(): Set<string> {
  try {
    const raw = localStorage.getItem(ADDED_KEY)
    const parsed = raw ? JSON.parse(raw) as unknown : []
    return new Set(Array.isArray(parsed) ? parsed.filter((v): v is string => typeof v === 'string') : [])
  } catch { return new Set() }
}
export function markRecoAdded(id: string) {
  const ids = recoAddedIds()
  ids.add(id)
  try { localStorage.setItem(ADDED_KEY, JSON.stringify([...ids])) } catch { /* 本机偏好 */ }
}
