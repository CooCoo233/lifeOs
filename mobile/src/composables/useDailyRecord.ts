import { useHabitsStore, usePlansStore, useTasksStore } from '@/stores'
import { computed } from 'vue'
import type { DailyRecord, DateString } from '@/types'
import { calculateCompletionRate, summarizeCompletion } from '@/utils/stats'

/**
 * 组装某一天的聚合记录。
 * Dashboard、History 等页面统一通过它取数，避免各页面自行拼装。
 */
export function useDailyRecord() {
  const habitsStore = useHabitsStore()
  const plansStore = usePlansStore()
  const tasksStore = useTasksStore()
  const monthCacheVersion = computed(() => habitsStore.cacheVersion + plansStore.cacheVersion)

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

  function getLiveCategories(date: DateString) {
    return {
      habits: habitsStore.getDailySummary(date),
      plans: summarizeCompletion(plansStore.getPlansByDate(date)),
      tasks: summarizeCompletion(tasksStore.getTasksByDate(date).map((task) => ({ done: task.status === 'done' }))),
    }
  }

  function getLiveCompletion(date: DateString) {
    const { habits, plans, tasks } = getLiveCategories(date)
    const done = habits.done + plans.done + tasks.done
    const total = habits.total + plans.total + tasks.total
    return { done, total, rate: calculateCompletionRate(done, total) }
  }

  return { getDailyRecord, getLiveCategories, getLiveCompletion, getLoadState, loadMonth, loadRecord, monthCacheVersion }
}
