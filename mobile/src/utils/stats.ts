import type { CompletionSummary, DailyRecord, DateString } from '@/types'
import { addDays } from '@/utils/date'

/** 计算完成率（0-100 的整数） */
export function calculateCompletionRate(done: number, total: number): number {
  if (total <= 0) return 0
  return Math.round((done / total) * 100)
}

/** 汇总一组布尔完成状态 */
export function summarizeCompletion(
  items: ReadonlyArray<{ done: boolean }>,
): CompletionSummary {
  const done = items.filter((item) => item.done).length
  return { done, total: items.length, rate: calculateCompletionRate(done, items.length) }
}

/**
 * 计算连续完成天数（含 endDate 当天，向前回溯）
 * @param isCompletedOn 判断某天是否完成
 * @param endDate 截止日期
 * @param maxDays 最大回溯天数，防御异常数据
 */
export function calculateStreak(
  isCompletedOn: (date: DateString) => boolean,
  endDate: DateString,
  maxDays = 365,
): number {
  let streak = 0
  let cursor = endDate
  for (let i = 0; i < maxDays; i += 1) {
    if (!isCompletedOn(cursor)) break
    streak += 1
    cursor = addDays(cursor, -1)
  }
  return streak
}

/** 最近 N 天的平均完成率 */
export function calculateRecentCompletionRate(
  rateOfDate: (date: DateString) => number,
  endDate: DateString,
  days: number,
): number {
  if (days <= 0) return 0
  let sum = 0
  for (let i = 0; i < days; i += 1) {
    sum += rateOfDate(addDays(endDate, -i))
  }
  return Math.round(sum / days)
}

/** 当日整体完成情况（习惯 + 计划 + 任务） */
export function getDailyCompletion(daily: DailyRecord): CompletionSummary {
  const categories = getDailyCategoryCompletion(daily)
  const done = categories.habits.done + categories.plans.done + categories.tasks.done
  const total = categories.habits.total + categories.plans.total + categories.tasks.total
  return { done, total, rate: calculateCompletionRate(done, total) }
}

/** 分类完成情况 */
export function getDailyCategoryCompletion(daily: DailyRecord): {
  habits: CompletionSummary
  plans: CompletionSummary
  tasks: CompletionSummary
} {
  return {
    habits: summarizeCompletion(daily.habits.map((habit) => ({ done: habit.completed }))),
    plans: summarizeCompletion(daily.plans.map((plan) => ({ done: plan.done }))),
    tasks: summarizeCompletion(daily.tasks.map((task) => ({ done: task.status === 'done' }))),
  }
}