import { defineStore } from 'pinia'
import type { CoreAction, GoalEdit, MilestoneAction, MilestoneEdit } from '@/types/planning'
import { planningApi } from '@/utils/planningApi'
import { assertF3Write, useVersionedWorkspace } from './versionedWorkspace'
import { useVersionedCache } from './versionedCache'

type GoalEdge = 'goal-plans' | 'goal-tasks' | 'goal-habits' | 'milestone-plans'

export const useGoalsStore = defineStore('goalsV2', () => {
  const cache = useVersionedCache()
  const workspace = useVersionedWorkspace()
  const list = (filters: Parameters<typeof planningApi.goals>[0] = {}) =>
    cache.read(['goal', 'list', JSON.stringify(filters)], () => planningApi.goals(filters))
  const milestones = (id: string, offset = 0) =>
    cache.read(['goal', 'milestones', id, String(offset)], () => planningApi.milestones(id, { offset }))
  const milestone = (id: string) =>
    cache.read(['goal', 'milestone', id], () => planningApi.milestone(id))
  const edges = (kind: GoalEdge, id: string) =>
    cache.read(['edges', kind, id], () => planningApi.edges(kind, id))
  const progress = (id: string) =>
    cache.read(['progress', 'goal', id], () => planningApi.progress('goals', id))

  function edit(id: string, body: GoalEdit) {
    assertF3Write()
    return workspace.observeWrite(() => planningApi.editGoal(id, body), () => workspace.goal(id), { kind: 'goal' })
  }
  function editMilestone(id: string, body: MilestoneEdit) {
    assertF3Write()
    return workspace.observeWrite(() => planningApi.editMilestone(id, body), () => milestone(id), { kind: 'goal' })
  }
  function relation(kind: GoalEdge, id: string, target: string, linked: boolean) {
    assertF3Write()
    return workspace.observeWrite(
      () => linked ? planningApi.link(kind, id, target) : planningApi.unlink(kind, id, target),
      () => edges(kind, id), { kind: 'relation' },
    )
  }
  return {
    list, detail: workspace.goal, milestones, milestone, edges, progress, edit, editMilestone, relation,
    creation: workspace.planningCreation(planningApi.createGoal, 'goal', list),
    milestoneCreation: (id: string) => workspace.planningCreation(planningApi.createMilestone(id), 'goal', () => milestones(id)),
    action: (id: string, body: CoreAction) => workspace.coreAction('goals', id, body),
    milestoneAction: (id: string, body: MilestoneAction) => workspace.coreAction('milestones', id, body),
  }
})
