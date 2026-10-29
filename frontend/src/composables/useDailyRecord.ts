import { useHabitsStore, usePlansStore, useTasksStore } from '@/stores'
import type { DailyRecord, DateString } from '@/types'

/**
 * 组装某一天的聚合记录。
 * Dashboard、History 等页面统一通过它取数，避免各页面自行拼装。
 */
export function useDailyRecord() {
  const habitsStore = useHabitsStore()
  const plansStore = usePlansStore()
  const tasksStore = useTasksStore()

  function getDailyRecord(date: DateString): DailyRecord {
    return {
      date,
      habits: habitsStore.getDailyHabits(date),
      plans: plansStore.getPlansByDate(date),
      tasks: tasksStore.getTasksByDate(date),
    }
  }

  return { getDailyRecord }
}