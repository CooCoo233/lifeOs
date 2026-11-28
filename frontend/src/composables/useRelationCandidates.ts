import { useHabitsStore } from '@/stores/habits'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useTaskV2Store } from '@/stores/taskV2'

export type RelationOption = { id: string; name: string }
export type RelationLookup = (filter: string, offset: number) => Promise<{ items: RelationOption[]; more: boolean }>
export const relationPageSize = 50

export function useRelationCandidates() {
  const tasks = useTaskV2Store()
  const habits = useHabitsStore()
  const plans = useLongTermPlansStore()
  const page = (items: RelationOption[], filter: string, paged: boolean) => ({
    items: items.filter(row => row.name.includes(filter)),
    more: paged && items.length === relationPageSize,
  })
  return {
    findTasks: async (filter: string, offset: number) => page(
      (await tasks.list({ limit: relationPageSize, offset })).map(row => ({ id: row.id, name: row.title })), filter, true,
    ),
    findPlans: async (filter: string, offset: number) => page(await plans.list({ limit: relationPageSize, offset }), filter, true),
    findHabits: async (filter: string) => page(await habits.loadList(), filter, false),
  }
}
