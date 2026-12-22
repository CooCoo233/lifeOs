// Wire fields from the v14 FastAPI OpenAPI schema.
export interface GoalCreate {
  name: string
  description?: string | null
  time_type?: "long" | "short" | "custom"
  start_date?: string | null
  target_date?: string | null
  category_id?: string | null
}

export interface GoalEdit {
  expected_revision: number
  name?: string | null
  description?: string | null
  time_type?: "long" | "short" | "custom" | null
  start_date?: string | null
  target_date?: string | null
  category_id?: string | null
}

export interface GoalResource {
  id: string
  revision: number
  name: string
  completed_at: string | null
  available_actions: Array<string>
  life: "not_started" | "in_progress" | "on_hold" | "archived"
  confirmation: "active" | "pending" | "completed"
  start_date: string
  remind_on: string | null
  confirmation_eligible: boolean
  reminder_due: boolean
  description: string | null
  time_type: "long" | "short" | "custom"
  target_date: string | null
  category_id: string | null
  completed_on: string | null
  needs_review: boolean
}

export interface ProjectPlanCreate {
  name: string
  description?: string | null
  kind: "staged" | "ongoing" | "temporary"
  start_date: string
  end_date?: string | null
  category_id?: string | null
  enable_phases?: boolean
}

export interface PlanEdit {
  expected_revision: number
  name?: string | null
  description?: string | null
  kind?: "staged" | "ongoing" | "temporary" | null
  start_date?: string | null
  end_date?: string | null
  category_id?: string | null
}

export interface PlanResource {
  id: string
  revision: number
  name: string
  completed_at: string | null
  available_actions: Array<string>
  life: "not_started" | "in_progress" | "on_hold" | "archived"
  confirmation: "active" | "pending" | "completed"
  start_date: string
  remind_on: string | null
  confirmation_eligible: boolean
  reminder_due: boolean
  description: string | null
  kind: "staged" | "ongoing" | "temporary"
  end_date: string | null
  category_id: string | null
  default_phase_id?: string | null
}

export interface ThresholdFields {
  threshold_kind?: "count" | "sum" | null
  threshold_value?: number | null
  threshold_unit?: string | null
  threshold_sources?: Array<{ kind: "habit" | "plan" | "task"; id: string }> | null
  include_history?: boolean
}

export interface PhaseCreate extends ThresholdFields {
  name: string
  start_date: string
  end_date?: string | null
  position?: number
}

export interface PhaseEdit {
  expected_revision: number
  name?: string | null
  start_date?: string | null
  end_date?: string | null
  position?: number | null
}

export interface PhaseResource {
  id: string
  revision: number
  name: string
  completed_at: string | null
  available_actions: Array<string>
  life: "not_started" | "in_progress" | "on_hold" | "archived"
  confirmation: "active" | "pending" | "completed"
  start_date: string
  remind_on: string | null
  confirmation_eligible: boolean
  reminder_due: boolean
  plan_id: string
  end_date: string | null
  position: number
}

export interface MilestoneCreate extends ThresholdFields {
  name: string
  description?: string | null
  expected_on?: string | null
}

export interface MilestoneEdit {
  expected_revision: number
  name?: string | null
  description?: string | null
  expected_on?: string | null
}

export interface MilestoneResource {
  id: string
  revision: number
  name: string
  completed_at: string | null
  available_actions: Array<string>
  goal_id: string
  description: string | null
  expected_on: string | null
  completed: boolean
}

export interface CoreAction {
  operation_id: string
  expected_revision: number
  action: "start" | "pause" | "archive" | "resume" | "evaluate" | "confirm" | "decline" | "snooze"
  remind_on?: string | null
}

export interface MilestoneAction {
  operation_id: string
  expected_revision: number
  action: "confirm" | "reopen"
}

export interface CoreReceipt {
  event_id: string
  id: string
  revision: number
  action: string
  business_date: string
}

export interface CategoryOption {
  id: string
  name: string
  system_key: string | null
}

export interface PlanHabitUpdate {
  phase_id: string | null
  expected_phase_id?: string | null
}

export interface EdgeResource {
  goal_id?: string | null
  milestone_id?: string | null
  plan_id?: string | null
  task_id?: string | null
  habit_id?: string | null
  name: string
  status: string
  phase_id: string | null
}
