import { onScopeDispose } from 'vue'
import { canWriteF3, f3Mode } from '@/config/api'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useTaskV2Store } from '@/stores/taskV2'
import { useOperationRecovery } from '@/stores/operationRecovery'
import { useVersionedWorkspace, workspaceError } from '@/stores/versionedWorkspace'
import { ApiTransportError, requestJson } from '@/utils/apiClient'
import type { HabitRuleInput, ItemKind, ItemSettings, PlanInput, TaskInput, TaskPatch } from '@/types'
import type { GoalEdit, GoalResource, MilestoneEdit, MilestoneResource, PlanEdit, PlanResource, ProjectPlanCreate } from '@/types/planning'
import type { EntityKind } from '@/types/recycleBin'
import type { TaskResourceV2 } from '@/types/taskV2'
import { useAppStore } from '@/stores/app'
import { addDays, businessDate } from '@/utils/date'
import {
  expectPreStep, expectState, frequencyState, offlinePolicy, round2, stageEnd,
  type ExpectState, type FrequencyState,
} from '@/mobile/logic'
import { dropByKey, dropQueue, enqueue, online, patchQueue, queueFor, queueItems, type QueueItem, type QueueType } from '@/mobile/offline'
import { copyItemSettings, itemSettings, saveHabitPref, saveItemSettings } from '@/mobile/profile'

const mode = (): 'legacy' | 'core' => f3Mode === 'legacy' ? 'legacy' : 'core'
let replaying = false

function text(value: unknown, fallback: string): string {
  return typeof value === 'string' ? value : fallback
}
function bool(value: unknown): boolean {
  return value === true
}
function optionalText(value: unknown): string | undefined {
  return typeof value === 'string' && value ? value : undefined
}

export function offlineRefusal(kind: 'delete' | 'purge' | 'restore' | 'login' | 'logout' | 'register'): string {
  if (offlinePolicy(kind) === 'refuse' && !online.value) {
    if (kind === 'logout' || kind === 'login' || kind === 'register') return '当前离线，账号操作不会执行，也没有成功。'
    return '当前离线，删除和恢复不会执行，也没有成功。'
  }
  return ''
}

/** 本机设置为准；尝试同步到后端 settings 接口，失败不阻塞、不假装成功。 */
export function syncItemSettings(kind: ItemKind, id: string): Promise<boolean> {
  if (!id || !online.value) return Promise.resolve(false)
  const s = itemSettings(kind, id)
  const body = {
    expectation_kind: s.expectMode === 'stage' ? 'staged' : s.expectMode,
    expectation_from: s.expectMode === 'manual' ? null : (s.stageStart ?? null),
    expectation_until: s.expectMode === 'stage' && s.stageStart
      ? stageEnd(s.stageStart, s.stageDays ?? 7) : null,
    daily_target: s.multi && s.dailyTarget > 0 ? s.dailyTarget : null,
    unit: s.unit || null,
    multi: s.multi,
    goal_id: null,
    longterm_id: null,
    /* 频率四档与习惯类型（后端契约 frequency{type,count,interval_days} + habit_type）。 */
    frequency: {
      type: s.frequency.type,
      count: s.frequency.type === 'interval' ? 1
        : (s.habitType === 'continuous' && s.frequency.type === 'daily' ? 1 : s.frequency.count),
      interval_days: s.frequency.type === 'interval' ? (s.frequency.interval_days ?? 2) : null,
    },
    habit_type: s.habitType,
  }
  return requestJson(`/api/v2/items/${kind}/${encodeURIComponent(id)}/settings`, {
    method: 'PUT', body,
  }).then(() => true).catch(() => false)
}

export function persistItemSettings(kind: ItemKind, id: string, patch: Partial<ItemSettings>): ItemSettings {
  const next = saveItemSettings(kind, id, patch)
  void syncItemSettings(kind, id)
  return next
}

function settingsFromPayload(payload: QueueItem['payload']): Partial<ItemSettings> | undefined {
  const raw = payload.settingsJson
  if (typeof raw !== 'string' || !raw) return undefined
  try { return JSON.parse(raw) as Partial<ItemSettings> } catch { return undefined }
}

function applyPayloadSettings(kind: ItemKind, id: string | undefined, payload: QueueItem['payload']) {
  const patch = settingsFromPayload(payload)
  if (id && patch) persistItemSettings(kind, id, patch)
}

function assertWritable() {
  if (f3Mode !== 'legacy' && !canWriteF3) throw new Error('当前模式只读')
}

function queued(type: QueueType, key: string, label: string, payload: QueueItem['payload']): 'queued' {
  enqueue({ id: crypto.randomUUID(), type, key, label, mode: mode(), payload })
  return 'queued'
}

async function confirmed(kind: string, error: unknown): Promise<void> {
  const recovery = useOperationRecovery()
  if (recovery.state.kind === 'confirmed') return
  if (recovery.state.kind === 'rejected') throw new Error(workspaceError(recovery.state.error))
  throw new Error(error instanceof Error ? error.message : `${kind}结果未确认`)
}

export async function setHabitCompleted(habitId: string, date: string, completed: boolean, serverCompleted: boolean): Promise<'queued' | 'synced' | 'cleared'> {
  assertWritable()
  const key = `${habitId}:${date}`
  if (!online.value) {
    if (completed === serverCompleted) {
      dropByKey('habit-checkin', key)
      return 'cleared'
    }
    return queued('habit-checkin', key, '习惯打卡', { habitId, date, completed })
  }
  if (canWriteF3) {
    const workspace = useVersionedWorkspace()
    await workspace.checkin(habitId, date, completed, crypto.randomUUID())
    await confirmed('打卡', new Error('打卡结果未确认'))
  } else {
    const ok = await useHabitsStore().checkin(habitId, date, completed)
    if (!ok) throw new Error('打卡没有保存')
  }
  dropByKey('habit-checkin', key)
  return 'synced'
}

export async function setPlanDone(planId: string, done: boolean): Promise<'queued' | 'synced' | 'cleared'> {
  assertWritable()
  const plans = usePlansStore()
  const current = plans.plans.find((plan) => plan.id === planId)
  if (!online.value) {
    if (current && current.done === done) {
      dropByKey('plan-done', planId)
      return 'cleared'
    }
    return queued('plan-done', planId, current?.title || '计划', { planId, done })
  }
  if (current?.done === done) {
    dropByKey('plan-done', planId)
    return 'synced'
  }
  const ok = await plans.togglePlan(planId)
  const after = plans.plans.find((plan) => plan.id === planId)
  if (!ok || after?.done !== done) throw new Error('计划状态没有保存')
  dropByKey('plan-done', planId)
  return 'synced'
}

export async function setTaskDone(taskId: string, done: boolean, coreTask?: TaskResourceV2): Promise<'queued' | 'synced' | 'cleared'> {
  assertWritable()
  if (!online.value) {
    const tasks = useTasksStore()
    const current = tasks.tasks.find((task) => task.id === taskId)
    const serverDone = coreTask ? coreTask.outcome === 'completed' || coreTask.status === 'completed' : current?.status === 'done'
    if (serverDone === done) {
      dropByKey('task-done', taskId)
      return 'cleared'
    }
    return queued('task-done', taskId, coreTask?.title || current?.title || '任务', {
      taskId, done, core: Boolean(coreTask),
    })
  }
  if (f3Mode !== 'legacy') {
    const task = coreTask ?? await useVersionedWorkspace().task(taskId)
    const serverDone = task.outcome === 'completed' || task.status === 'completed'
    if (serverDone === done) {
      dropByKey('task-done', taskId)
      return 'synced'
    }
    await completeCoreTask(task, done)
    dropByKey('task-done', taskId)
    return 'synced'
  }
  const tasks = useTasksStore()
  const current = tasks.tasks.find((task) => task.id === taskId)
  if (!current) throw new Error('找不到这条任务')
  if ((current.status === 'done') === done) {
    dropByKey('task-done', taskId)
    return 'synced'
  }
  const ok = await tasks.updateTask(taskId, { status: done ? 'done' : 'todo' })
  const after = tasks.tasks.find((task) => task.id === taskId)
  if (!ok || (after?.status === 'done') !== done) throw new Error('任务状态没有保存')
  dropByKey('task-done', taskId)
  return 'synced'
}

async function completeCoreTask(task: TaskResourceV2, done: boolean) {
  const tasks = useTaskV2Store()
  const recovery = useOperationRecovery()
  if (['sending', 'checking', 'unknown', 'replayable'].includes(recovery.state.kind)) {
    throw new Error('上一项操作还没有确认')
  }
  const options = await tasks.options(task.id)
  if (options.task_revision !== task.revision) throw new Error('任务版本已变化，请刷新后再试')
  const base = { operation_id: crypto.randomUUID(), expected_revision: task.revision }
  if (done) {
    const selected = options.candidates.filter((item) => item.selected && item.eligible).map((item) => item.habit_id)
    await tasks.action(task.id, { ...base, action: 'complete', selected_habit_ids: selected })
  } else if (options.target_completion_id) {
    await tasks.action(task.id, { ...base, action: 'reopen', target_completion_id: options.target_completion_id })
  } else throw new Error('没有可撤销的完成记录')
  await confirmed('任务', new Error('任务结果未确认'))
}

export interface HabitDraft {
  habitId?: string
  name: string
  note: string
  frequency: 'daily' | 'weekly'
  weeklyTarget: number | null
  icon: string
  remind: string
  status?: 'active' | 'paused' | 'archived'
  effectiveFrom: string
  settings?: Partial<ItemSettings>
}

export async function saveHabitDraft(draft: HabitDraft): Promise<'queued' | 'synced'> {
  assertWritable()
  const payload = {
    habitId: draft.habitId ?? '', name: draft.name, note: draft.note, frequency: draft.frequency,
    weeklyTarget: draft.weeklyTarget, icon: draft.icon, remind: draft.remind,
    status: draft.status ?? 'active', effectiveFrom: draft.effectiveFrom,
    settingsJson: draft.settings ? JSON.stringify(draft.settings) : '',
  }
  if (!online.value) return queued('habit-save', draft.habitId || `new:${draft.name}`, draft.name, payload)
  await writeHabit(payload)
  return 'synced'
}

async function writeHabit(payload: QueueItem['payload']) {
  const habits = useHabitsStore()
  const input: HabitRuleInput = {
    name: text(payload.name, '').trim(),
    note: text(payload.note, ''),
    frequency_kind: payload.frequency === 'weekly' ? 'weekly' : 'daily',
    weekly_target: payload.frequency === 'weekly' ? Number(payload.weeklyTarget) || 1 : null,
    status: payload.status === 'archived' || payload.status === 'paused' ? payload.status : 'active',
    effective_from: text(payload.effectiveFrom, ''),
  }
  if (!input.name) throw new Error('请填写习惯名称')
  const habitId = text(payload.habitId, '')
  /* 后端规则变更只能未来生效：编辑已有习惯预约到明天（已有预约则改那条），
     本地设置（频率 / 类型 / 标记）仍即时生效，与网页端同一口径。 */
  let replace = false
  if (habitId) {
    /* 总是先拉定义：上次编辑建的预约规则要靠它识别，否则重复 POST 同一天会 409。 */
    try { await habits.loadList() } catch { /* 定义读不到时按无预约处理，失败会如实报错。 */ }
    const scheduled = habits.habits.find((habit) => habit.id === habitId)?.scheduled_rule
    const tomorrow = addDays(businessDate(), 1)
    if (scheduled) {
      input.effective_from = scheduled.effective_from
      replace = true
    } else if (!input.effective_from || input.effective_from <= businessDate()) {
      input.effective_from = tomorrow
    }
  }
  const ok = habitId ? await habits.updateHabit(habitId, input, replace) : await habits.addHabit(input)
  if (!ok) throw new Error('习惯没有保存')
  let id = habitId || habits.habits.find((habit) => habit.name === input.name)?.id
  if (!id) {
    try {
      const items = await habits.loadList()
      id = items.find((habit) => habit.name === input.name)?.id
    } catch { /* 新习惯已创建但列表未确认时，设置暂不落到错误条目上。 */ }
  }
  if (id) {
    saveHabitPref(id, { icon: text(payload.icon, 'star'), remind: text(payload.remind, '') })
    applyPayloadSettings('habit', id, payload)
  }
}

export async function savePlanDraft(planId: string | undefined, input: PlanInput, date: string, settings?: Partial<ItemSettings>): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!online.value) {
    return queued('plan-save', planId || `new:${date}:${input.title}`, input.title, {
      planId: planId ?? '', date, title: input.title, time: input.time ?? '',
      settingsJson: settings ? JSON.stringify(settings) : '',
    })
  }
  await writePlan({ planId: planId ?? '', date, title: input.title, time: input.time ?? '', settingsJson: settings ? JSON.stringify(settings) : '' })
  return 'synced'
}

async function writePlan(payload: QueueItem['payload']) {
  const plans = usePlansStore()
  const title = text(payload.title, '').trim()
  const time = optionalText(payload.time)
  const date = text(payload.date, '')
  const planId = text(payload.planId, '')
  if (!title) throw new Error('请填写计划标题')
  const before = new Set(plans.plans.map((plan) => plan.id))
  const ok = planId
    ? await plans.updatePlan(planId, { title, time })
    : await plans.addPlan(date, { title, time })
  if (!ok) throw new Error('计划没有保存')
  const id = planId || plans.plans.find((plan) => plan.title === title && plan.date === date && !before.has(plan.id))?.id
    || plans.plans.find((plan) => plan.title === title && plan.date === date)?.id
  applyPayloadSettings('plan', id, payload)
}

export async function saveLegacyTask(taskId: string | undefined, input: TaskInput, settings?: Partial<ItemSettings>): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!online.value) {
    return queued('task-save', taskId || `new:${input.title}`, input.title, {
      taskId: taskId ?? '', title: input.title, priority: input.priority, status: input.status,
      due: input.due ?? '', note: input.note ?? '', core: false,
      settingsJson: settings ? JSON.stringify(settings) : '',
    })
  }
  await writeTask({
    taskId: taskId ?? '', title: input.title, priority: input.priority, status: input.status,
    due: input.due ?? '', note: input.note ?? '', core: false,
    settingsJson: settings ? JSON.stringify(settings) : '',
  })
  return 'synced'
}

export async function saveCoreTask(task: TaskResourceV2 | undefined, input: { title: string; priority: 'high' | 'medium' | 'low'; due: string; note: string }, settings?: Partial<ItemSettings>): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!canWriteF3) throw new Error('当前模式只读')
  if (!online.value) {
    return queued('task-save', task?.id || `new:${input.title}`, input.title, {
      taskId: task?.id ?? '', title: input.title, priority: input.priority, due: input.due, note: input.note,
      revision: task?.revision ?? 0, core: true,
      settingsJson: settings ? JSON.stringify(settings) : '',
    })
  }
  const store = useTaskV2Store()
  if (!task) {
    const result = await store.create({ title: input.title.trim(), priority: input.priority, note: input.note || null, due: input.due || null })
    if (result.kind !== 'confirmed') throw new Error(workspaceError('error' in result ? result.error : '任务没有确认创建'))
    if (settings) persistItemSettings('task', result.value.id, settings)
    return 'synced'
  }
  const outcome = await store.edit(task.id, {
    expected_revision: task.revision, title: input.title.trim(), priority: input.priority,
    note: input.note || null, due: input.due || null,
  })
  if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '任务没有保存'))
  if (settings) persistItemSettings('task', task.id, settings)
  return 'synced'
}

async function writeTask(payload: QueueItem['payload']) {
  if (bool(payload.core)) {
    const store = useTaskV2Store()
    const taskId = text(payload.taskId, '')
    const title = text(payload.title, '').trim()
    const priority = payload.priority === 'high' || payload.priority === 'low' ? payload.priority : 'medium'
    const due = text(payload.due, '')
    const note = text(payload.note, '')
    if (!taskId) {
      const result = await store.create({ title, priority, note: note || null, due: due || null })
      if (result.kind !== 'confirmed') throw new Error(workspaceError('error' in result ? result.error : '任务没有确认创建'))
      applyPayloadSettings('task', result.value.id, payload)
      return
    }
    const current = await useVersionedWorkspace().task(taskId)
    const outcome = await store.edit(taskId, {
      expected_revision: current.revision, title, priority, note: note || null, due: due || null,
    })
    if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '任务没有保存'))
    applyPayloadSettings('task', taskId, payload)
    return
  }
  const tasks = useTasksStore()
  const patch: TaskPatch = {
    title: text(payload.title, '').trim(),
    priority: payload.priority === 'high' || payload.priority === 'low' ? payload.priority : 'medium',
    status: payload.status === 'doing' || payload.status === 'done' ? payload.status : 'todo',
    due: text(payload.due, '') || null,
    note: text(payload.note, '') || null,
  }
  const taskId = text(payload.taskId, '')
  const input: TaskInput = {
    title: patch.title || '', priority: patch.priority || 'medium', status: patch.status || 'todo',
    due: patch.due || undefined, note: patch.note || undefined,
  }
  const before = new Set(tasks.tasks.map((task) => task.id))
  const ok = taskId ? await tasks.updateTask(taskId, patch) : await tasks.addTask(input)
  if (!ok) throw new Error('任务没有保存')
  const id = taskId || tasks.tasks.find((task) => task.title === input.title && !before.has(task.id))?.id
  applyPayloadSettings('task', id, payload)
}

export async function saveGoalDraft(goal: GoalResource | undefined, body: { name: string; description: string; target: string }): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!canWriteF3) throw new Error('当前模式只读')
  if (!online.value) {
    return queued('goal-save', goal?.id || `new:${body.name}`, body.name, {
      goalId: goal?.id ?? '', name: body.name, description: body.description, target: body.target, revision: goal?.revision ?? 0,
    })
  }
  await writeGoal({ goalId: goal?.id ?? '', name: body.name, description: body.description, target: body.target, revision: goal?.revision ?? 0 })
  return 'synced'
}

async function writeGoal(payload: QueueItem['payload']) {
  const goals = useGoalsStore()
  const name = text(payload.name, '').trim()
  if (!name) throw new Error('请填写目标名称')
  const goalId = text(payload.goalId, '')
  if (!goalId) {
    const result = await goals.creation.submit({ name, description: text(payload.description, '') || null, target_date: text(payload.target, '') || null })
    if (result.kind !== 'confirmed') throw new Error(workspaceError('error' in result ? result.error : '目标没有确认创建'))
    return
  }
  const current = await useVersionedWorkspace().goal(goalId)
  const edit: GoalEdit = {
    expected_revision: current.revision, name, description: text(payload.description, '') || null,
    target_date: text(payload.target, '') || null,
  }
  const outcome = await goals.edit(goalId, edit)
  if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '目标没有保存'))
}

export async function saveLongPlan(plan: PlanResource | undefined, body: ProjectPlanCreate): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!canWriteF3) throw new Error('当前模式只读')
  if (!online.value) {
    return queued('long-save', plan?.id || `new:${body.name}`, body.name, {
      planId: plan?.id ?? '', name: body.name, description: body.description ?? '', kind: body.kind,
      start: body.start_date, end: body.end_date ?? '', revision: plan?.revision ?? 0,
    })
  }
  await writeLong({
    planId: plan?.id ?? '', name: body.name, description: body.description ?? '', kind: body.kind,
    start: body.start_date, end: body.end_date ?? '', revision: plan?.revision ?? 0,
  })
  return 'synced'
}

async function writeLong(payload: QueueItem['payload']) {
  const plans = useLongTermPlansStore()
  const name = text(payload.name, '').trim()
  const kind = payload.kind === 'ongoing' || payload.kind === 'temporary' ? payload.kind : 'staged'
  const start = text(payload.start, '')
  if (!name || !start) throw new Error('请填写名称和开始日期')
  const planId = text(payload.planId, '')
  if (!planId) {
    const result = await plans.creation.submit({
      name, description: text(payload.description, '') || null, kind, start_date: start, end_date: text(payload.end, '') || null,
    })
    if (result.kind !== 'confirmed') throw new Error(workspaceError('error' in result ? result.error : '长期计划没有确认创建'))
    return
  }
  const current = await useVersionedWorkspace().plan(planId)
  const edit: PlanEdit = {
    expected_revision: current.revision, name, description: text(payload.description, '') || null,
    kind, start_date: start, end_date: text(payload.end, '') || null,
  }
  const outcome = await plans.edit(planId, edit)
  if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '长期计划没有保存'))
}

export async function saveMilestone(goalId: string, milestone: MilestoneResource | undefined, body: { name: string; description: string; expected: string }): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!canWriteF3) throw new Error('当前模式只读')
  if (!online.value) {
    return queued('milestone-save', milestone?.id || `new:${goalId}:${body.name}`, body.name, {
      goalId, milestoneId: milestone?.id ?? '', name: body.name, description: body.description,
      expected: body.expected, revision: milestone?.revision ?? 0,
    })
  }
  await writeMilestone({
    goalId, milestoneId: milestone?.id ?? '', name: body.name, description: body.description,
    expected: body.expected, revision: milestone?.revision ?? 0,
  })
  return 'synced'
}

async function writeMilestone(payload: QueueItem['payload']) {
  const goals = useGoalsStore()
  const goalId = text(payload.goalId, '')
  const name = text(payload.name, '').trim()
  if (!name) throw new Error('请填写里程碑名称')
  const milestoneId = text(payload.milestoneId, '')
  if (!milestoneId) {
    const result = await goals.milestoneCreation(goalId).submit({
      name, description: text(payload.description, '') || null, expected_on: text(payload.expected, '') || null,
    })
    if (result.kind !== 'confirmed') throw new Error(workspaceError('error' in result ? result.error : '里程碑没有确认创建'))
    return
  }
  const current = await goals.milestone(milestoneId)
  const edit: MilestoneEdit = {
    expected_revision: current.revision, name, description: text(payload.description, '') || null,
    expected_on: text(payload.expected, '') || null,
  }
  const outcome = await goals.editMilestone(milestoneId, edit)
  if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '里程碑没有保存'))
}

export async function milestoneAct(milestone: MilestoneResource, action: 'confirm' | 'reopen') {
  if (!online.value) throw new Error('当前离线，里程碑状态不会更改。')
  if (!canWriteF3) throw new Error('当前模式只读')
  const goals = useGoalsStore()
  await goals.milestoneAction(milestone.id, { operation_id: crypto.randomUUID(), expected_revision: milestone.revision, action })
  await confirmed('里程碑', new Error('里程碑结果未确认'))
}

export async function removeEntity(kind: 'habits' | 'tasks' | 'goals' | 'plans' | 'milestones' | 'legacy-plans', id: string) {
  const refused = offlineRefusal('delete')
  if (refused) throw new Error(refused)
  if (kind === 'legacy-plans') {
    const ok = await usePlansStore().removePlan(id)
    if (!ok) throw new Error('计划没有删除')
    return
  }
  if (f3Mode === 'legacy' && kind === 'tasks') {
    const ok = await useTasksStore().removeTask(id)
    if (!ok) throw new Error('任务没有删除')
    return
  }
  if (f3Mode === 'legacy' && kind === 'habits') {
    const ok = await useHabitsStore().transitionHabit(id, 'archive')
    if (!ok) throw new Error('习惯没有归档')
    return
  }
  if (!canWriteF3) throw new Error('当前模式只读')
  const outcome = await useVersionedWorkspace().remove(kind, id)
  if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '删除未确认'))
}

export async function restoreEntity(kind: EntityKind, id: string, revision: number, newName?: string) {
  const refused = offlineRefusal('restore')
  if (refused) throw new Error(refused)
  if (!canWriteF3) throw new Error('当前模式只读')
  await useVersionedWorkspace().restore(kind, id, { operation_id: crypto.randomUUID(), expected_revision: revision, ...(newName ? { new_name: newName } : {}) })
  await confirmed('恢复', new Error('恢复结果未确认'))
}

export async function purgeEntity(kind: EntityKind, id: string, revision: number) {
  const refused = offlineRefusal('purge')
  if (refused) throw new Error(refused)
  if (!canWriteF3) throw new Error('当前模式只读')
  await useVersionedWorkspace().purge(kind, id, { operation_id: crypto.randomUUID(), expected_revision: revision })
  await confirmed('彻底删除', new Error('彻底删除结果未确认'))
}

async function replayOne(item: QueueItem): Promise<void> {
  if (item.mode !== mode()) throw new Error('这条待同步记录与当前工作区模式不一致，没有提交')
  if (item.type === 'habit-checkin') await setHabitCompleted(text(item.payload.habitId, ''), text(item.payload.date, ''), bool(item.payload.completed), !bool(item.payload.completed))
  else if (item.type === 'plan-done') await setPlanDone(text(item.payload.planId, ''), bool(item.payload.done))
  else if (item.type === 'task-done') await setTaskDone(text(item.payload.taskId, ''), bool(item.payload.done))
  else if (item.type === 'habit-save') await writeHabit(item.payload)
  else if (item.type === 'plan-save') await writePlan(item.payload)
  else if (item.type === 'task-save') await writeTask(item.payload)
  else if (item.type === 'goal-save') await writeGoal(item.payload)
  else if (item.type === 'long-save') await writeLong(item.payload)
  else if (item.type === 'milestone-save') await writeMilestone(item.payload)
}

export async function replayQueue(onlyId?: string) {
  if (!online.value || replaying) return
  replaying = true
  try {
    const batch = queueItems.value.filter((item) => item.status === 'pending' && (!onlyId || item.id === onlyId))
    for (const item of batch) {
      try {
        await replayOne(item)
        const still = queueFor(item.type, item.key)
        if (still?.id === item.id) dropQueue(item.id)
      } catch (error) {
        const message = error instanceof ApiTransportError ? error.message : workspaceError(error)
        patchQueue(item.id, { status: 'failed', error: message })
      }
    }
  } finally {
    replaying = false
  }
}

export async function retryQueueItem(id: string) {
  patchQueue(id, { status: 'pending', error: undefined })
  await replayQueue(id)
}

export function habitOverlay(habitId: string, date: string, server: boolean): boolean {
  const item = queueFor('habit-checkin', `${habitId}:${date}`)
  return item ? bool(item.payload.completed) : server
}

export function planOverlay(planId: string, server: boolean): boolean {
  const item = queueFor('plan-done', planId)
  return item ? bool(item.payload.done) : server
}

export function taskOverlay(taskId: string, server: boolean): boolean {
  const item = queueFor('task-done', taskId)
  return item ? bool(item.payload.done) : server
}

export function watchOnlineReplay() {
  const sync = () => {
    online.value = navigator.onLine
    if (navigator.onLine) void replayQueue()
  }
  window.addEventListener('online', sync)
  window.addEventListener('offline', sync)
  onScopeDispose(() => {
    window.removeEventListener('online', sync)
    window.removeEventListener('offline', sync)
  })
}

/* ---------- 类型转换（习惯 / 计划 / 任务同层） ----------
 * 现有 stores 没有真转换接口：做法是先在目标类型新建、复制本地设置，
 * 再删除/归档源条目。历史打卡记录留在源条目上，无法随转换迁移。 */
export interface ConvertInput {
  from: ItemKind
  fromId: string
  to: ItemKind
  name: string
  note: string
  /** 转换落点日期（计划条目日期 / 习惯生效日）。 */
  date: string
  time?: string
  due?: string
  priority: 'high' | 'medium' | 'low'
  /** 表单里的完整设置，整份带到新条目，往返可恢复。 */
  settings: ItemSettings
}

export async function convertItem(input: ConvertInput): Promise<{ newId: string }> {
  assertWritable()
  if (!online.value) throw new Error('当前离线，类型转换不会执行，也没有成功。')
  const name = input.name.trim()
  if (!name) throw new Error('请填写名称')
  let newId = ''

  if (input.to === 'habit') {
    const habits = useHabitsStore()
    const before = new Set(habits.habits.map((habit) => habit.id))
    const ok = await habits.addHabit({
      name, note: input.note || null, frequency_kind: 'daily', weekly_target: null,
      status: 'active', effective_from: input.date,
    })
    if (!ok) throw new Error('习惯没有创建，转换未完成')
    try {
      const items = await habits.loadList()
      newId = items.find((habit) => habit.name === name && !before.has(habit.id))?.id
        || items.find((habit) => habit.name === name && habit.id !== input.fromId)?.id || ''
    } catch { newId = '' }
  } else if (input.to === 'plan') {
    const plans = usePlansStore()
    const before = new Set(plans.plans.map((plan) => plan.id))
    const ok = await plans.addPlan(input.date, { title: name, time: input.time || undefined })
    if (!ok) throw new Error('计划没有创建，转换未完成')
    newId = plans.plans.find((plan) => plan.title === name && plan.date === input.date && !before.has(plan.id))?.id || ''
  } else if (f3Mode !== 'legacy') {
    if (!canWriteF3) throw new Error('当前模式只读')
    const result = await useTaskV2Store().create({
      title: name, priority: input.priority, note: input.note || null, due: input.due || null,
    })
    if (result.kind !== 'confirmed') throw new Error(workspaceError('error' in result ? result.error : '任务没有确认创建'))
    newId = result.value.id
  } else {
    const tasks = useTasksStore()
    const before = new Set(tasks.tasks.map((task) => task.id))
    const ok = await tasks.addTask({
      title: name, priority: input.priority, status: 'todo', due: input.due || undefined, note: input.note || undefined,
    })
    if (!ok) throw new Error('任务没有创建，转换未完成')
    newId = tasks.tasks.find((task) => task.title === name && !before.has(task.id))?.id || ''
  }

  if (!newId) throw new Error('新条目已创建但没能确认它，源条目保留、设置未迁移，请到目标页核对')
  copyItemSettings(input.from, input.fromId, input.to, newId, { ...input.settings, note: input.note })
  void syncItemSettings(input.to, newId)

  try {
    if (input.from === 'habit') await removeEntity('habits', input.fromId)
    else if (input.from === 'plan') await removeEntity('legacy-plans', input.fromId)
    else await removeEntity('tasks', input.fromId)
  } catch (error) {
    throw new Error(`新条目已创建，但源条目没能移除（${error instanceof Error ? error.message : '未知错误'}），请手动删除源条目`)
  }
  return { newId }
}

/* ---------- 行状态（预期 / 实际 / 未完成 / 跳过 / 待预期） ---------- */
export interface RowExpect {
  state: ExpectState
  settings: ItemSettings
  /** 每日多次展示进度：已记录 + 预期预记的一步（封顶目标）。 */
  progressShown: number
  progressRecorded: number
  /** 频率判定（仅习惯；计划 / 任务为 null）。 */
  freq: FrequencyState | null
}

export function rowExpect(kind: ItemKind, id: string, date: string, today: string, serverDone: boolean): RowExpect {
  const settings = itemSettings(kind, id)
  const freq = kind === 'habit'
    ? frequencyState({
      frequency: settings.frequency, frequencyAnchor: settings.frequencyAnchor,
      extraDates: settings.extraDates, actualLog: settings.actualLog,
      date, today, weekStartsOn: useAppStore().weekStartsOn, serverDoneOnDate: serverDone,
    })
    : null
  let state = expectState({
    mode: settings.expectMode, stageStart: settings.stageStart, stageDays: settings.stageDays,
    date, today, serverDone, mark: settings.marks[date], skipDates: settings.skipDates,
  })
  /* 预期只在打卡日出现：休息日（间隔不到期 / 配额打满）不显示预期。 */
  if (freq && !freq.expectToday && (state === 'expected' || state === 'pending-expect')) {
    state = date > today ? 'future' : 'todo'
  }
  const recorded = settings.progress[date] ?? 0
  const pre = state === 'expected' || state === 'pending-expect' ? expectPreStep(settings.dailyTarget) : 0
  return {
    state, settings, freq,
    progressRecorded: recorded,
    progressShown: Math.min(settings.dailyTarget, round2(recorded + pre)),
  }
}

/**
 * 某日习惯汇总（分母口径与说明 42 一致）：休息与跳过不进分母，
 * 配额未满的每周 / 每月项今天没打也进分母、不进分子；分子只数实际。
 */
export function habitDaySummary(
  rows: Array<{ id: string; completed: boolean }>, date: string, today: string,
): { done: number; total: number; expected: number; skipped: number; resting: number } {
  let done = 0
  let total = 0
  let expected = 0
  let skipped = 0
  let resting = 0
  for (const row of rows) {
    const expect = rowExpect('habit', row.id, date, today, row.completed)
    if (expect.freq?.resting) { resting++; continue }
    if (expect.state === 'skipped') { skipped++; continue }
    total++
    if (expect.state === 'actual') done++
    else if (expect.state === 'expected' || expect.state === 'pending-expect') expected++
  }
  return { done, total, expected, skipped, resting }
}

/** 用服务端已加载月份的完成记录回填本机实际日志，让配额 / 连续周期有历史可数。 */
let seededActualKey = ''
export function seedActualLog(rows: Array<{ id: string }>, today: string) {
  const key = `${today}:${rows.map((row) => row.id).join(',')}`
  if (key === seededActualKey || !rows.length) return
  seededActualKey = key
  const habits = useHabitsStore()
  for (const row of rows) {
    const settings = itemSettings('habit', row.id)
    const actualLog = { ...settings.actualLog }
    let changed = false
    for (let back = 0; back < 92; back++) {
      const day = addDays(today, -back)
      if (actualLog[day] !== undefined || settings.extraDates.includes(day)) continue
      if (!habits.isHabitCompletedOn(row.id, day)) continue
      actualLog[day] = settings.habitType === 'one_step' && settings.frequency.type === 'daily'
        ? settings.frequency.count : 1
      changed = true
    }
    if (changed) saveItemSettings('habit', row.id, { actualLog })
  }
}

/** 点按预期切换未完成标注；再次点按恢复预期。 */
export function toggleMissedMark(kind: ItemKind, id: string, date: string) {
  const settings = itemSettings(kind, id)
  const marks = { ...settings.marks }
  if (marks[date] === 'missed') delete marks[date]
  else marks[date] = 'missed'
  persistItemSettings(kind, id, { marks })
}

/** 标注 / 取消跳过（例外日期与当天标注同一份数据）。 */
export function setSkipMark(kind: ItemKind, id: string, date: string, skipped: boolean) {
  const settings = itemSettings(kind, id)
  const marks = { ...settings.marks }
  let skipDates = settings.skipDates.filter((item) => item !== date)
  if (skipped) {
    marks[date] = 'skipped'
    skipDates = [...skipDates, date].sort()
  } else if (marks[date] === 'skipped') delete marks[date]
  persistItemSettings(kind, id, { marks, skipDates })
}

/** 确认实际前清掉未完成/跳过标注，避免状态打架。 */
export function clearDayMarks(kind: ItemKind, id: string, date: string) {
  const settings = itemSettings(kind, id)
  if (!settings.marks[date] && !settings.skipDates.includes(date)) return
  const marks = { ...settings.marks }
  delete marks[date]
  persistItemSettings(kind, id, { marks, skipDates: settings.skipDates.filter((item) => item !== date) })
}

/** 每日多次数值增减（本地记录），返回新进度。 */
export function bumpProgress(kind: ItemKind, id: string, date: string, delta: number): number {
  const settings = itemSettings(kind, id)
  const next = Math.max(0, round2((settings.progress[date] ?? 0) + delta))
  persistItemSettings(kind, id, { progress: { ...settings.progress, [date]: next } })
  return next
}

export function setProgress(kind: ItemKind, id: string, date: string, value: number) {
  const settings = itemSettings(kind, id)
  persistItemSettings(kind, id, { progress: { ...settings.progress, [date]: Math.max(0, round2(value)) } })
}

/* ---------- 点勾打卡（说明 39–43）：点勾只打卡 / 取消，绝不弹窗、绝不改标记 ----------
 * 一步到位每日多次逐次记；持续量点勾记满目标直接成功，取消恢复点勾前已记量；
 * 预期空心勾点一下确认实际；休息日点勾记今日额外完成（计入累计，不进分母）。 */
export interface TapResult { completed: boolean; message: string }

function writeDayState(id: string, date: string, patch: {
  progress?: number; actualUnits?: number | null; extra?: boolean; stash?: number | null
}) {
  const settings = itemSettings('habit', id)
  const progress = { ...settings.progress }
  if (patch.progress !== undefined) progress[date] = Math.max(0, round2(patch.progress))
  const actualLog = { ...settings.actualLog }
  if (patch.actualUnits === null) delete actualLog[date]
  else if (patch.actualUnits !== undefined) actualLog[date] = patch.actualUnits
  const preCheckProgress = { ...settings.preCheckProgress }
  if (patch.stash === null) delete preCheckProgress[date]
  else if (patch.stash !== undefined) preCheckProgress[date] = patch.stash
  let extraDates = settings.extraDates
  if (patch.extra === true && !extraDates.includes(date)) extraDates = [...extraDates, date].sort()
  if (patch.extra === false) extraDates = extraDates.filter((item) => item !== date)
  persistItemSettings('habit', id, { progress, actualLog, preCheckProgress, extraDates })
}

export async function tapHabitCheck(id: string, date: string, today: string, serverDone: boolean): Promise<TapResult> {
  /* 本地先行只为跟手；服务端明确拒绝时回滚当天本地状态，不留假成功。 */
  const before = itemSettings('habit', id)
  const snapshot = {
    progress: { ...before.progress }, actualLog: { ...before.actualLog },
    extraDates: [...before.extraDates], preCheckProgress: { ...before.preCheckProgress },
    marks: { ...before.marks }, skipDates: [...before.skipDates],
  }
  try {
    return await tapHabitCheckInner(id, date, today, serverDone)
  } catch (error) {
    persistItemSettings('habit', id, snapshot)
    throw error
  }
}

async function tapHabitCheckInner(id: string, date: string, today: string, serverDone: boolean): Promise<TapResult> {
  if (date > today) throw new Error('不能为未来日期打卡')
  const settings = itemSettings('habit', id)
  const freq = frequencyState({
    frequency: settings.frequency, frequencyAnchor: settings.frequencyAnchor,
    extraDates: settings.extraDates, actualLog: settings.actualLog,
    date, today, weekStartsOn: useAppStore().weekStartsOn, serverDoneOnDate: serverDone,
  })
  const recorded = settings.progress[date] ?? 0
  const stash = settings.preCheckProgress[date] ?? 0
  const fullAmount = settings.habitType === 'continuous'
    ? settings.dailyTarget
    : (settings.frequency.type === 'daily' ? settings.frequency.count : 1)

  const complete = async (message: string, extra: boolean): Promise<TapResult> => {
    clearDayMarks('habit', id, date)
    writeDayState(id, date, {
      progress: fullAmount, actualUnits: fullAmount, extra,
      stash: recorded >= fullAmount ? stash : recorded,
    })
    const state = await setHabitCompleted(id, date, true, serverDone)
    return { completed: true, message: state === 'queued' ? '已记在本机，联网后同步' : message }
  }
  const cancel = async (message: string, restore: number): Promise<TapResult> => {
    writeDayState(id, date, {
      progress: restore, actualUnits: restore > 0 && settings.habitType === 'one_step' ? restore : null,
      extra: false, stash: null,
    })
    const state = await setHabitCompleted(id, date, false, serverDone)
    return { completed: false, message: state === 'queued' ? '已记在本机，联网后同步' : message }
  }

  if (freq.resting) {
    if (freq.extraDone) return cancel('已取消额外完成', stash)
    /* 配额就是今天打满的：点勾取消今天这次，回到待打卡（不是额外完成）。 */
    if (serverDone) return cancel('已取消打卡', stash)
    return complete('今日额外完成', true)
  }

  /* 一步到位每日 2–3 次：逐次记，补满才算完成；已补满再点退回一次。 */
  if (settings.habitType === 'one_step' && settings.frequency.type === 'daily' && settings.frequency.count > 1) {
    const times = Math.min(settings.frequency.count, Math.max(0, Math.floor(recorded)))
    if (serverDone || times >= settings.frequency.count) {
      const next = Math.max(0, settings.frequency.count - 1)
      writeDayState(id, date, { progress: next, actualUnits: next || null, extra: false, stash: null })
      const state = await setHabitCompleted(id, date, false, serverDone)
      return { completed: false, message: state === 'queued' ? '已记在本机，联网后同步' : `已记 ${next} / ${settings.frequency.count} 次` }
    }
    const next = times + 1
    if (next >= settings.frequency.count) return complete('已打卡', false)
    clearDayMarks('habit', id, date)
    writeDayState(id, date, { progress: next, actualUnits: next, extra: false })
    return { completed: false, message: `已记 ${next} / ${settings.frequency.count} 次` }
  }

  if (serverDone) return cancel('已取消打卡', stash)
  return complete('已打卡', false)
}

/** 编辑里改今日完成量后落账：只改当天；达到目标记实际完成，未达到取消完成。
 * 服务端先行（离线入队也算落账）：打卡没成功就抛错，本地进度不先写，
 * 不留「量记上了、打卡没记上」的假成功。 */
export async function recordTodayAmount(
  id: string, date: string, amount: number, target: number, serverDone: boolean,
): Promise<boolean> {
  const completed = amount >= target && amount > 0
  if (completed !== serverDone) {
    await setHabitCompleted(id, date, completed, serverDone)
    if (completed) clearDayMarks('habit', id, date)
  }
  writeDayState(id, date, {
    progress: amount, actualUnits: completed ? 1 : null, extra: false,
  })
  return completed
}

/** 打卡标记（只在编辑高级设置里改）：正常 / 未完成 / 跳过，保存后生效。 */
export function setDayMark(kind: ItemKind, id: string, date: string, mark: 'missed' | 'skipped' | null) {
  const settings = itemSettings(kind, id)
  const marks = { ...settings.marks }
  let skipDates = settings.skipDates.filter((item) => item !== date)
  if (mark) marks[date] = mark
  else delete marks[date]
  if (mark === 'skipped') skipDates = [...skipDates, date].sort()
  persistItemSettings(kind, id, { marks, skipDates })
}

/** 本机实际日志是否已记满当天（服务端 weekly 规则不回当日完成态时以此为准）。 */
export function localActualDone(id: string, date: string): boolean {
  const settings = itemSettings('habit', id)
  const units = settings.actualLog[date] ?? 0
  if (units <= 0) return false
  if (settings.habitType === 'one_step' && settings.frequency.type === 'daily') {
    return units >= settings.frequency.count
  }
  return true
}
