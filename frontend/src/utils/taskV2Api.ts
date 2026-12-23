import { apiV2 } from '@/config/api'
import type { CompletionOptions, DayPlan, ManualCheckin, ManualCheckinReceipt,
  TaskAction, TaskActionReceipt, TaskCreateV2, TaskCreationOptions, TaskEditV2, TaskResourceV2 } from '@/types/taskV2'
import { readV2CreateReceipt, requestCreate } from './apiClient'
import { arrayOf, decodeWire, field, invalidWire, nullable, queryPath, ref, resourcePath, shape, wireRequest } from './wire'

const tasks = `${apiV2}/tasks`
const id = field('string')
const flag = field('boolean')
const date = { type: 'string', format: 'date' }
const moment = { type: 'string', format: 'date-time' }
const creationOptions = shape({ business_date: date, habits: arrayOf(shape({ habit_id: id, name: id, eligible: flag })) })
function createResource(value: unknown) {
  const task = decodeWire<TaskResourceV2>(value, ref('TaskResourceV2'))
  if (!task.id || task.revision < 1 || !['not_started', 'completed'].includes(task.status)
    || (task.status === 'completed') !== Boolean(task.completed_at && task.completion_time_known)) return invalidWire()
  return task
}
const candidate = shape({ habit_id: id, name: id, selected: flag, eligible: flag, reason: nullable(id) })
const undo = shape({ habit_id: id, effect: id, released: flag })
const options = shape({
  task_id: id, task_revision: field('integer'), business_date: date, candidates: arrayOf(candidate),
  target_completion_id: nullable(id), target_type: { enum: [null, 'task.complete', 'legacy_baseline'] },
  completed_at: nullable(moment), undo_options: arrayOf(undo),
})
const checkinCurrent = shape({
  habitId: id, date, completed: flag,
  state: nullable(id), value: nullable(field('number')),
  revision: field('integer'), exists: flag,
})
export const manualCheckinReceiptSchema = shape({
  operation_id: id, business_date: date, checkin: ref('AuditedCheckin'),
  sources: arrayOf(shape({ source_event_id: id, kind: { enum: ['manual', 'task', 'legacy'] }, effect: id })),
  released_source_ids: arrayOf(id),
  replayed: flag, current: checkinCurrent,
}, ['replayed', 'current'])

type Filters = { status?: TaskResourceV2['status']; due?: string; scheduled_date?: string; limit?: number; offset?: number }

export const taskV2Api = {
  creationOptions: () => wireRequest<TaskCreationOptions>(`${apiV2}/task-creation-options`, creationOptions),
  create(body: TaskCreateV2, key: string) {
    return requestCreate(tasks, { replayOnBearerChallenge: false }, body, key, (value) => {
      const task = createResource(value)
      const wanted = body.completion ? 'completed' : 'not_started'
      return task.title === body.title && task.status === wanted ? task : invalidWire()
    })
  },
  creationReceipt: (key: string) => readV2CreateReceipt(key, createResource),
  list: (filters: Filters = {}) => wireRequest<TaskResourceV2[]>(queryPath(tasks, filters), arrayOf(ref('TaskResourceV2'))),
  async get(taskId: string) {
    const task = await wireRequest<TaskResourceV2>(resourcePath(tasks, taskId), ref('TaskResourceV2'))
    return task.id === taskId ? task : invalidWire()
  },
  async edit(taskId: string, body: TaskEditV2) {
    const task = await wireRequest<TaskResourceV2>(resourcePath(tasks, taskId), ref('TaskResourceV2'), 'PATCH', body)
    return task.id === taskId ? task : invalidWire()
  },
  async options(taskId: string) {
    const result = await wireRequest<CompletionOptions>(`${resourcePath(tasks, taskId)}/completion-options`, options)
    return result.task_id === taskId ? result : invalidWire()
  },
  async action(taskId: string, body: TaskAction) {
    const result = await wireRequest<TaskActionReceipt>(`${resourcePath(tasks, taskId)}/actions`,
      ref('TaskActionReceipt'), 'POST', body)
    return result.event_id === body.operation_id ? result : invalidWire()
  },
  async dayPlan(day: string, view: 'pending' | 'all' = 'pending') {
    const result = await wireRequest<DayPlan>(queryPath(`${apiV2}/daily-plan`, { date: day, view }), ref('DayPlan'))
    return result.date === day && new Set(result.tasks.map(({ task }) => task.id)).size === result.tasks.length
      ? result : invalidWire()
  },
  async checkin(habitId: string, day: string, body: ManualCheckin) {
    const result = await wireRequest<ManualCheckinReceipt>(`${resourcePath(`${apiV2}/habits`, habitId)}/checkins/${encodeURIComponent(day)}`,
      manualCheckinReceiptSchema, 'PUT', body)
    return result.operation_id === body.operation_id && result.checkin.habitId === habitId
      && result.business_date === day && result.checkin.date === day ? result : invalidWire()
  },
}
