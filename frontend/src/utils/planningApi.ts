import { apiV2 } from '@/config/api'
import type { CategoryOption, CoreAction, CoreReceipt, EdgeResource, GoalEdit, GoalResource, MilestoneAction,
  MilestoneEdit, MilestoneResource, PhaseEdit, PhaseResource, PlanEdit, PlanHabitUpdate, PlanResource } from '@/types/planning'
import type { PlanLinkedHabit, TaskLinkedHabit } from '@/types/taskV2'
import type { ProgressResource, ProgressSnapshotResource } from '@/types/historyV14'
import { requestNoContent } from './apiClient'
import { arrayOf, invalidWire, queryPath, ref, resourcePath, wireRequest } from './wire'

type Owner = 'goals' | 'plans'
type Resource = Owner | 'phases' | 'milestones'
type Edge = 'goal-plans' | 'goal-tasks' | 'goal-habits' | 'milestone-plans' | 'plan-tasks' | 'plan-habits' | 'task-habits'
const edges = {
  'goal-plans': ['goals', 'plans', 'EdgeResource'],
  'goal-tasks': ['goals', 'tasks', 'EdgeResource'],
  'goal-habits': ['goals', 'habits', 'EdgeResource'],
  'milestone-plans': ['milestones', 'plans', 'EdgeResource'],
  'plan-tasks': ['plans', 'tasks', 'EdgeResource'],
  'plan-habits': ['plans', 'habits', 'PlanLinkedHabit'],
  'task-habits': ['tasks', 'habits', 'TaskLinkedHabit'],
} as const
const collectionPath = (kind: string) => `${apiV2}/${kind}`
const itemPath = (kind: string, id: string) => resourcePath(collectionPath(kind), id)
const edgePath = (edge: Edge, id: string) => `${itemPath(edges[edge][0], id)}/${edges[edge][1]}`
type PageFilters = { limit?: number; offset?: number; life?: GoalResource['life']; confirmation?: GoalResource['confirmation'] }
type ProgressFilters = { start_date?: string; end_date?: string; period?: 'day' | 'week' | 'month' }

function listing<T>(path: string, name: string, filters: PageFilters) {
  return wireRequest<T[]>(queryPath(path, filters), arrayOf(ref(name)))
}
async function item<T extends { id: string }>(kind: Resource, id: string, name: string, changes?: object) {
  const result = await wireRequest<T>(itemPath(kind, id), ref(name), changes ? 'PATCH' : 'GET', changes)
  return result.id === id ? result : invalidWire()
}

export const planningApi = {
  goals: (filters: PageFilters = {}) => listing<GoalResource>(collectionPath('goals'), 'GoalResource', filters),
  plans: (filters: PageFilters = {}) => listing<PlanResource>(collectionPath('plans'), 'PlanResource', filters),
  phases: (planId: string, filters: Omit<PageFilters, 'confirmation'> = {}) =>
    listing<PhaseResource>(`${itemPath('plans', planId)}/phases`, 'PhaseResource', filters),
  milestones: (goalId: string, filters: Pick<PageFilters, 'limit' | 'offset'> = {}) =>
    listing<MilestoneResource>(`${itemPath('goals', goalId)}/milestones`, 'MilestoneResource', filters),
  goal: (id: string) => item<GoalResource>('goals', id, 'GoalResource'),
  plan: (id: string) => item<PlanResource>('plans', id, 'PlanResource'),
  phase: (id: string) => item<PhaseResource>('phases', id, 'PhaseResource'),
  milestone: (id: string) => item<MilestoneResource>('milestones', id, 'MilestoneResource'),
  editGoal: (id: string, changes: GoalEdit) => item<GoalResource>('goals', id, 'GoalResource', changes),
  editPlan: (id: string, changes: PlanEdit) => item<PlanResource>('plans', id, 'PlanResource', changes),
  editPhase: (id: string, changes: PhaseEdit) => item<PhaseResource>('phases', id, 'PhaseResource', changes),
  editMilestone: (id: string, changes: MilestoneEdit) => item<MilestoneResource>('milestones', id, 'MilestoneResource', changes),
  categories: () => wireRequest<CategoryOption[]>(collectionPath('categories'), arrayOf(ref('CategoryOption'))),
  edges: (edge: Edge, id: string) => wireRequest<Array<EdgeResource | PlanLinkedHabit | TaskLinkedHabit>>(
    edgePath(edge, id), arrayOf(ref(edges[edge][2]))),
  setPhaseEdge: (edge: 'plan-tasks' | 'plan-habits', id: string, target: string, body: PlanHabitUpdate) =>
    requestNoContent(resourcePath(edgePath(edge, id), target), { method: 'PUT', body, replayOnBearerChallenge: false }),
  link: (edge: Exclude<Edge, 'plan-tasks' | 'plan-habits'>, id: string, target: string) =>
    requestNoContent(resourcePath(edgePath(edge, id), target), { method: 'PUT', replayOnBearerChallenge: false }),
  unlink: (edge: Edge, id: string, target: string) =>
    requestNoContent(resourcePath(edgePath(edge, id), target), { method: 'DELETE', replayOnBearerChallenge: false }),
  async action(...[kind, id, body]: [Exclude<Resource, 'milestones'>, string, CoreAction] | ['milestones', string, MilestoneAction]) {
    const result = await wireRequest<CoreReceipt>(`${itemPath(kind, id)}/actions`, ref('CoreReceipt'), 'POST', body)
    return result.event_id === body.operation_id && result.id === id && result.action === body.action ? result : invalidWire()
  },
  progress: (kind: Owner, id: string) => wireRequest<ProgressResource>(`${itemPath(kind, id)}/progress`, ref('ProgressResource')),
  samples: (kind: Owner, id: string, filters: ProgressFilters = {}) =>
    wireRequest<ProgressSnapshotResource[]>(queryPath(`${itemPath(kind, id)}/progress-snapshots`, filters), arrayOf(ref('ProgressSnapshotResource'))),
  saveSample: (kind: Owner, id: string) => wireRequest<ProgressSnapshotResource>(
    `${itemPath(kind, id)}/progress-snapshots`, ref('ProgressSnapshotResource'), 'POST', undefined, 201),
}
