// Wire fields from the v14 FastAPI OpenAPI schema.
export interface HistorySnapshotResourceV2 {
  id: string
  date: string
  created_at: string
  schema_version: 2
  formula_version: 1
  record: SnapshotDailyRecordV2
  summary: SnapshotSummaryV2
}

export interface HistorySnapshotResourceV3 {
  id: string
  date: string
  created_at: string
  schema_version: 3
  formula_version: 1
  record: SnapshotDailyRecordV2
  summary: SnapshotSummaryV2
  task_paths: Record<string, Array<Record<string, unknown>>> | null
  path_knowledge: "at_capture" | "known" | "unknown"
  daily_history: Record<string, unknown>
}

export interface SnapshotDailyRecordV2 {
  date: string
  habits: Array<SnapshotHabit>
  plans: Array<SnapshotPlan>
  tasks: Array<SnapshotTaskV2>
  due_task_ids: Array<string>
  completions: Array<SnapshotTaskCompletionV2>
}

export interface SnapshotTaskV2 {
  id: string
  title: string
  note: string | null
  priority: "high" | "medium" | "low"
  life: "not_started" | "in_progress" | "on_hold" | "archived"
  outcome: "open" | "pending" | "completed" | "skipped"
  due: string | null
  scheduled_date: string | null
  arrangement_date: string | null
  arrangement_time: string | null
  completed_at: string | null
  completion_time_known: boolean
}

export interface SnapshotTaskCompletionV2 {
  event_id: string
  task_id: string
  title: string | null
  business_date: string
  completed_at: string
}

export interface SnapshotSummaryV2 {
  habits: SnapshotCompletion
  plans: SnapshotCompletion
  task_plan: SnapshotPlanCompletionV2
  recorded_task_completions: number
}

export interface SnapshotPlanCompletionV2 {
  done: number | null
  total: number | null
  rate: number | null
  unknown_count: number | null
  reason?: "legacy_no_event" | "historical_plan_membership_unknown" | null
}

export interface SnapshotCompletion {
  done: number
  total: number
  rate: number
}

export interface SnapshotHabit {
  id: string
  name: string
  note?: string | null
  createdAt: string
  completed: boolean
  streak: number
}

export interface SnapshotPlan {
  id: string
  date: string
  title: string
  time?: string | null
  done: boolean
}

export interface ArrangementCreate {
  task_id: string
  arrangement_date: string
  time?: string | null
}

export interface ArrangementEdit {
  expected_revision: number
  arrangement_date?: string | null
  time?: string | null
}

export interface ArrangementResource {
  id: string
  task_id: string
  arrangement_date: string
  time: string | null
  revision: number
}

export interface DailySummaryResource {
  source: "live"
  formula_version: number
  date: string
  coverage_started_at: string
  habits: DailyHabitStats
  recorded_task_completions: number
  actual_completion_count: Record<string, unknown>
  completions: Array<Record<string, unknown>>
  knowledge: "known" | "at_capture" | "unknown"
  planned_tasks: Array<Record<string, unknown>> | null
  due_tasks: Array<Record<string, unknown>> | null
  arrangements: Array<Record<string, unknown>> | null
  task_paths: Record<string, Array<Record<string, unknown>>> | null
  task_plan: DailyPlanCompletion
}

export interface DailyPlanCompletion {
  done: number | null
  total: number | null
  rate: number | null
  unknown_count: number | null
  reason: string | null
}

export interface DailyHabitStats {
  date: string
  items: Array<DailyHabitItem>
  completion: HabitCompletion
}

export interface DailyHabitItem {
  habit_id: string
  createdAt: string
  rule: RuleResponse
  completed: boolean
  streak: number
}

export interface RuleResponse {
  effective_from: string
  name: string
  note: string | null
  status: "active" | "paused" | "archived"
  frequency_kind: "daily" | "weekly"
  weekly_target: number | null
  created_at: string | null
}

export interface HabitCompletion {
  done: number
  total: number
  rate: number | null
}

export interface HistoryEventResource {
  event_id: string
  subject_kind: string
  subject_key: string
  event_type: string
  business_date: string
  recorded_at: string
  actor_kind: "system" | "user" | "migration"
  actor_user_id: number | null
  before: Record<string, unknown> | null
  after: Record<string, unknown>
  result: Record<string, unknown>
  related_event_id: string | null
  knowledge: "unknown" | "observed" | "recorded"
}

export interface HistoryEventsResource {
  items: Array<HistoryEventResource>
  next_cursor: string | null
  coverage: "recorded_events_only"
}

export interface ProgressResource {
  kind: "goal" | "plan"
  id: string
  name: string
  life: string
  confirmation: string
  formula_version: number
  timezone: "Asia/Shanghai"
  completion: HabitCompletion
  contributions: Array<Record<string, unknown>>
  plan_context: Array<Record<string, unknown>>
  habits: Array<Record<string, unknown>>
}

export interface ProgressSnapshotResource {
  kind: "goal" | "plan"
  id: string
  name: string
  life: string
  confirmation: string
  formula_version: number
  timezone: "Asia/Shanghai"
  completion: HabitCompletion
  contributions: Array<Record<string, unknown>>
  plan_context: Array<Record<string, unknown>>
  habits: Array<Record<string, unknown>>
  snapshot_id: string
  as_of_date: string
  captured_at: string
  schema_version: number
}

export type { HistorySnapshot as LegacySnapshot } from '@/types'
export type FrozenSnapshot = import('@/types').HistorySnapshot | HistorySnapshotResourceV2 | HistorySnapshotResourceV3

// The v3 route stores this projection with its source set to frozen.
export type FrozenDailySummary = Omit<DailySummaryResource, 'source'> & { source: 'frozen' }
