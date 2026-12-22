// Wire fields from the v14 FastAPI OpenAPI schema.
export interface TaskCreateV2 {
  title: string
  priority?: "high" | "medium" | "low"
  note?: string | null
  description?: string | null
  due?: string | null
  scheduled_date?: string | null
  category_id?: string | null
  habit_ids?: string[]
  completion?: { business_date: string; selected_habit_ids: string[] }
}

export interface TaskCreationOptions {
  business_date: string
  habits: { habit_id: string; name: string; eligible: boolean }[]
}

export interface TaskEditV2 {
  title?: string | null
  priority?: "high" | "medium" | "low" | null
  note?: string | null
  description?: string | null
  due?: string | null
  scheduled_date?: string | null
  category_id?: string | null
  expected_revision: number
}

export interface TaskResourceV2 {
  id: string
  title: string
  priority: "high" | "medium" | "low"
  status: "not_started" | "in_progress" | "completed" | "skipped" | "on_hold" | "archived"
  due: string | null
  note: string | null
  created_at: string
  updated_at: string
  life: "not_started" | "in_progress" | "on_hold" | "archived"
  outcome: "open" | "pending" | "completed" | "skipped"
  revision: number
  description: string | null
  scheduled_date: string | null
  category_id: string | null
  completed_at: string | null
  completion_time_known: boolean
  pending_confirmation: boolean
  available_actions: Array<string>
}

export interface DayPlan {
  date: string
  tasks: Array<DayTask>
  legacy_plans: Array<PlanResponse>
}

export interface DayTask {
  task: TaskResourceV2
  sources: Array<"scheduled" | "arrangement">
  arrangement_id: string | null
  time: string | null
  pending: boolean
}

export interface PlanResponse {
  id: string
  date: string
  title: string
  time?: string | null
  done: boolean
  revision?: number
}

export interface CompleteTask {
  operation_id: string
  expected_revision: number
  action: "complete"
  selected_habit_ids: Array<string>
}

export interface ReopenTask {
  operation_id: string
  expected_revision: number
  action: "reopen"
  target_completion_id: string
  undo_habit_ids?: Array<string>
}

export interface SkipTask {
  operation_id: string
  expected_revision: number
  action: "skip"
}

export interface RestoreSkippedTask {
  operation_id: string
  expected_revision: number
  action: "restore-skip"
  restored_life: "not_started" | "in_progress"
}

export interface TaskLifeAction {
  operation_id: string
  expected_revision: number
  action: "start" | "hold" | "archive" | "resume"
}

export interface TaskActionReceipt {
  event_id: string
  task_revision: number
  business_date: string
  completed_at?: string | null
  habit_results?: Array<TaskHabitResult> | null
}

export interface TaskHabitResult {
  habit_id: string
  status: "generated" | "supported" | "reverted" | "retained"
  business_date: string
  reason?: string | null
}

export interface ManualCheckin {
  completed: boolean
  operation_id: string
  /** 发送时绑定的服务器 revision；无行时为 0。 */
  expected_revision: number
  state?: 'actual' | 'expected' | 'missed' | 'skipped'
  value?: number
}

export interface CheckinCurrent {
  habitId: string
  date: string
  completed: boolean
  state: string | null
  value: number | null
  revision: number
  exists: boolean
}

export interface AuditedCheckin {
  habitId: string
  date: string
  completed?: boolean
  state?: string | null
  value?: number | null
  revision?: number
  created_at: string | null
  updated_at: string | null
}

export interface PlanLinkedHabit {
  habit_id: string
  name: string
  status: "draft" | "active" | "paused" | "archived" | "deleted"
  plan_id: string
  phase_id: string | null
}

export interface TaskLinkedHabit {
  habit_id: string
  name: string
  status: "draft" | "active" | "paused" | "archived" | "deleted"
  task_id: string
}

export type TaskAction = CompleteTask | ReopenTask | SkipTask | RestoreSkippedTask | TaskLifeAction
export interface CompletionOptions {
  task_id: string
  task_revision: number
  business_date: string
  candidates: Array<{ habit_id: string; name: string; selected: boolean; eligible: boolean; reason: string | null }>
  target_completion_id: string | null
  target_type: 'legacy_baseline' | 'task.complete' | null
  completed_at: string | null
  undo_options: Array<{ habit_id: string; effect: string; released: boolean }>
}
export interface ManualCheckinReceipt {
  operation_id: string
  business_date: string
  checkin: AuditedCheckin
  sources: Array<{ source_event_id: string; kind: 'manual' | 'task' | 'legacy'; effect: string }>
  released_source_ids: string[]
  /** 首次写入为 false；幂等重放为 true。旧回执不能覆盖当前 confirmed。 */
  replayed?: boolean
  current?: CheckinCurrent
}
