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

  function getLoadState(date: DateString): { ready: boolean; error?: string } {
    const habitError = habitsStore.getLoadError(date)
    const planError = plansStore.getLoadError(date)
    const taskError = tasksStore.loadError
    const errors = [habitError && `习惯：${habitError}`, planError && `计划：${planError}`, taskError && `任务：${taskError}`]
      .filter(Boolean)
    return {
      ready: habitsStore.isMonthReady(date) && plansStore.isMonthReady(date) && tasksStore.ready,
      error: errors.length ? errors.join('；') : undefined,
    }
  }

  async function loadMonth(date: DateString): Promise<void> {
    await Promise.all([habitsStore.loadMonth(date), plansStore.loadMonth(date)])
  }

  async function loadRecord(date: DateString): Promise<void> {
    await Promise.all([loadMonth(date), tasksStore.fetchTasks()])
  }

  function getDailyRecord(date: DateString): DailyRecord {
    return {
      date,
      habits: habitsStore.getDailyHabits(date),
      plans: plansStore.getPlansByDate(date),
      tasks: tasksStore.getTasksByDate(date),
    }
  }

  return { getDailyRecord, getLoadState, loadMonth, loadRecord }
}
