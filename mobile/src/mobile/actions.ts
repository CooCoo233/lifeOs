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
import { ApiTransportError } from '@/utils/apiClient'
import type { HabitRuleInput, PlanInput, TaskInput, TaskPatch } from '@/types'
import type { GoalEdit, GoalResource, MilestoneEdit, MilestoneResource, PlanEdit, PlanResource, ProjectPlanCreate } from '@/types/planning'
import type { EntityKind } from '@/types/recycleBin'
import type { TaskResourceV2 } from '@/types/taskV2'
import { offlinePolicy } from '@/mobile/logic'
import { dropByKey, dropQueue, enqueue, online, patchQueue, queueFor, queueItems, type QueueItem, type QueueType } from '@/mobile/offline'
import { saveHabitPref } from '@/mobile/profile'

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
}

export async function saveHabitDraft(draft: HabitDraft): Promise<'queued' | 'synced'> {
  assertWritable()
  const payload = {
    habitId: draft.habitId ?? '', name: draft.name, note: draft.note, frequency: draft.frequency,
    weeklyTarget: draft.weeklyTarget, icon: draft.icon, remind: draft.remind,
    status: draft.status ?? 'active', effectiveFrom: draft.effectiveFrom,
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
  const ok = habitId ? await habits.updateHabit(habitId, input) : await habits.addHabit(input)
  if (!ok) throw new Error('习惯没有保存')
  const id = habitId || habits.habits.find((habit) => habit.name === input.name)?.id
  if (id) saveHabitPref(id, { icon: text(payload.icon, 'star'), remind: text(payload.remind, '') })
}

export async function savePlanDraft(planId: string | undefined, input: PlanInput, date: string): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!online.value) {
    return queued('plan-save', planId || `new:${date}:${input.title}`, input.title, {
      planId: planId ?? '', date, title: input.title, time: input.time ?? '',
    })
  }
  await writePlan({ planId: planId ?? '', date, title: input.title, time: input.time ?? '' })
  return 'synced'
}

async function writePlan(payload: QueueItem['payload']) {
  const plans = usePlansStore()
  const title = text(payload.title, '').trim()
  const time = optionalText(payload.time)
  const date = text(payload.date, '')
  const planId = text(payload.planId, '')
  if (!title) throw new Error('请填写计划标题')
  const ok = planId
    ? await plans.updatePlan(planId, { title, time })
    : await plans.addPlan(date, { title, time })
  if (!ok) throw new Error('计划没有保存')
}

export async function saveLegacyTask(taskId: string | undefined, input: TaskInput): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!online.value) {
    return queued('task-save', taskId || `new:${input.title}`, input.title, {
      taskId: taskId ?? '', title: input.title, priority: input.priority, status: input.status,
      due: input.due ?? '', note: input.note ?? '', core: false,
    })
  }
  await writeTask({
    taskId: taskId ?? '', title: input.title, priority: input.priority, status: input.status,
    due: input.due ?? '', note: input.note ?? '', core: false,
  })
  return 'synced'
}

export async function saveCoreTask(task: TaskResourceV2 | undefined, input: { title: string; priority: 'high' | 'medium' | 'low'; due: string; note: string }): Promise<'queued' | 'synced'> {
  assertWritable()
  if (!canWriteF3) throw new Error('当前模式只读')
  if (!online.value) {
    return queued('task-save', task?.id || `new:${input.title}`, input.title, {
      taskId: task?.id ?? '', title: input.title, priority: input.priority, due: input.due, note: input.note,
      revision: task?.revision ?? 0, core: true,
    })
  }
  const store = useTaskV2Store()
  if (!task) {
    const result = await store.create({ title: input.title.trim(), priority: input.priority, note: input.note || null, due: input.due || null })
    if (result.kind !== 'confirmed') throw new Error(workspaceError('error' in result ? result.error : '任务没有确认创建'))
    return 'synced'
  }
  const outcome = await store.edit(task.id, {
    expected_revision: task.revision, title: input.title.trim(), priority: input.priority,
    note: input.note || null, due: input.due || null,
  })
  if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '任务没有保存'))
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
      return
    }
    const current = await useVersionedWorkspace().task(taskId)
    const outcome = await store.edit(taskId, {
      expected_revision: current.revision, title, priority, note: note || null, due: due || null,
    })
    if (outcome.kind !== 'confirmed') throw new Error(workspaceError('error' in outcome ? outcome.error : '任务没有保存'))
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
  const ok = taskId ? await tasks.updateTask(taskId, patch) : await tasks.addTask(input)
  if (!ok) throw new Error('任务没有保存')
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

export async function restoreEntity(kind: EntityKind, id: string, revision: number) {
  const refused = offlineRefusal('restore')
  if (refused) throw new Error(refused)
  if (!canWriteF3) throw new Error('当前模式只读')
  await useVersionedWorkspace().restore(kind, id, { operation_id: crypto.randomUUID(), expected_revision: revision })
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
