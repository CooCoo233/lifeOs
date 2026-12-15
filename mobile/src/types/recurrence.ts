// Wire fields from the v14 FastAPI OpenAPI schema.
export interface TemplateCreate {
  title: string
  description?: string | null
  note?: string | null
  priority?: "high" | "medium" | "low"
  frequency: "daily" | "weekly" | "monthly" | "yearly"
  anchor_date: string
  end_date?: string | null
}

export interface TemplateEdit {
  scope: "current" | "current_and_generated_unfinished" | "future"
  expected_revision: number
  boundary_task_id?: string | null
  expected_task_revision?: number | null
  title?: string | null
  description?: string | null
  note?: string | null
  priority?: "high" | "medium" | "low" | null
  frequency?: "daily" | "weekly" | "monthly" | "yearly" | null
  anchor_date?: string | null
  end_date?: string | null
  state?: "active" | "paused" | "archived" | null
  scheduled_date?: string | null
  due?: string | null
}

export interface TemplateResource {
  id: string
  revision: number
  title: string
  description: string | null
  note: string | null
  priority: "high" | "medium" | "low"
  frequency: "daily" | "weekly" | "monthly" | "yearly"
  anchor_date: string
  end_date: string | null
  state: "active" | "paused" | "archived"
  deleted_at: number | null
}

export interface GenerateOccurrences {
  start_date?: string | null
  end_date?: string | null
}

// These endpoints return dictionaries. Field names follow recurring_tasks.py.
export interface Occurrence {
  task_id: string
  template_id: string
  slot_key: string
  template_revision: number
  rule_snapshot: Record<string, unknown>
  instance_overridden: boolean
  revision: number
  life: import('./taskV2').TaskResourceV2['life']
  outcome: import('./taskV2').TaskResourceV2['outcome']
  scheduled_date: string | null
  due: string | null
  completed_at: number | null
  deleted_at: number | null
  title: string
  description: string | null
  note: string | null
  priority: import('./taskV2').TaskResourceV2['priority']
}
export type TemplateEditResult = TemplateResource | {
  template: TemplateResource
  modified_task_ids: string[]
  preserved_task_ids: string[]
  modified_count: number
  preserved_count: number
  occurrence?: Occurrence
  effective_on?: string
}
export interface GeneratedOccurrences { occurrences: Occurrence[]; created_task_ids: string[] }
