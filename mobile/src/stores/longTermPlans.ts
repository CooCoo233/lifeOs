import { defineStore } from 'pinia'
import type { CoreAction, PhaseEdit, PlanEdit, PlanHabitUpdate } from '@/types/planning'
import { planningApi } from '@/utils/planningApi'
import { assertF3Write, useVersionedWorkspace } from './versionedWorkspace'
import { useVersionedCache } from './versionedCache'

type PlanEdge = 'plan-tasks' | 'plan-habits'

export const useLongTermPlansStore = defineStore('longTermPlans', () => {
  const cache = useVersionedCache()
  const workspace = useVersionedWorkspace()
  const list = (filters: Parameters<typeof planningApi.plans>[0] = {}) =>
    cache.read(['plan', 'list', JSON.stringify(filters)], () => planningApi.plans(filters))
  const phases = (id: string, filters: Parameters<typeof planningApi.phases>[1] = {}) =>
    cache.read(['plan', 'phases', id, JSON.stringify(filters)], () => planningApi.phases(id, filters))
  const phase = (id: string) => cache.read(['plan', 'phase', id], () => planningApi.phase(id))
  const edges = (kind: PlanEdge, id: string) => kind === 'plan-tasks'
    ? workspace.planTasks(id)
    : cache.read(['edges', kind, id], () => planningApi.edges(kind, id))
  const progress = (id: string) =>
    cache.read(['progress', 'plan', id], () => planningApi.progress('plans', id))
  const categories = () => cache.read(['plan', 'categories'], planningApi.categories)

  function edit(id: string, body: PlanEdit) {
    assertF3Write()
    return workspace.observeWrite(() => planningApi.editPlan(id, body), () => workspace.plan(id), { kind: 'plan' })
  }
  function editPhase(id: string, body: PhaseEdit) {
    assertF3Write()
    return workspace.observeWrite(() => planningApi.editPhase(id, body), () => phase(id), { kind: 'plan' })
  }
  function relation(kind: PlanEdge, id: string, target: string, body?: PlanHabitUpdate) {
    assertF3Write()
    if (body && kind === 'plan-tasks') return workspace.setPlanTask(id, target, body)
    return workspace.observeWrite(
      () => body ? planningApi.setPhaseEdge(kind, id, target, body) : planningApi.unlink(kind, id, target),
      () => edges(kind, id), { kind: 'relation' },
    )
  }
  return {
    list, detail: workspace.plan, phases, phase, edges, progress, categories, edit, editPhase, relation,
    creation: workspace.planningCreation(planningApi.createPlan, 'plan', list),
    phaseCreation: (id: string) => workspace.planningCreation(planningApi.createPhase(id), 'plan', () => phases(id)),
    action: (id: string, body: CoreAction) => workspace.coreAction('plans', id, body),
    phaseAction: (id: string, body: CoreAction) => workspace.coreAction('phases', id, body),
  }
})
