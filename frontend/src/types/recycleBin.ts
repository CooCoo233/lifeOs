// Wire fields from the v14 FastAPI OpenAPI schema.
export interface RestoreRequest {
  operation_id: string
  expected_revision: number
  new_name?: string
}

export interface PurgeRequest {
  operation_id: string
  expected_revision: number
}

// Response dictionaries follow recycle_bin.py.
export type EntityKind = 'goals' | 'milestones' | 'plans' | 'phases' | 'tasks' | 'habits'
  | 'task-templates' | 'occurrences' | 'arrangements' | 'legacy-plans'
export interface ReferenceCount { type: string; count: number; field?: string }
export interface RecycleItem {
  id: string
  kind: EntityKind
  name: string
  revision: number
  deleted_at: number | null
  eligible_at: string | null
  can_purge: boolean
  can_soft_delete: boolean
  can_restore: boolean
  name_conflict?: boolean
  references: ReferenceCount[]
  blockers: string[]
  restore_warnings: Array<{ type: string; id: string; state: 'in_recycle_bin' }>
}
export interface PurgeReceipt { operation_id: string; kind: EntityKind; id: string; purged: true; occurrence?: Record<string, unknown> }
