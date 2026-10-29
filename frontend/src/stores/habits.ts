import { defineStore } from 'pinia'
import { ref } from 'vue'
import type {
  CompletionSummary,
  DailyHabit,
  DateString,
  Habit,
  HabitInput,
  HabitRecordMap,
} from '@/types'
import { createMockHabitRecords, createMockHabits } from '@/data/mock'
import { todayString } from '@/utils/date'
import { calculateStreak, summarizeCompletion } from '@/utils/stats'

/** 习惯：定义与按日打卡记录 */
export const useHabitsStore = defineStore('habits', () => {
  const habits = ref<Habit[]>(createMockHabits())
  const records = ref<HabitRecordMap>(createMockHabitRecords())

  function isHabitCompletedOn(habitId: string, date: DateString): boolean {
    return Boolean(records.value[date]?.[habitId])
  }

  /** 获取某天的习惯列表（含当日完成状态与连续天数） */
  function getDailyHabits(date: DateString): DailyHabit[] {
    return habits.value.map((habit) => ({
      ...habit,
      completed: isHabitCompletedOn(habit.id, date),
      streak: calculateStreak((day) => isHabitCompletedOn(habit.id, day), date),
    }))
  }

  /** 某天习惯完成情况 */
  function getDailySummary(date: DateString): CompletionSummary {
    const items = getDailyHabits(date).map((habit) => ({ done: habit.completed }))
    return summarizeCompletion(items)
  }

  /** 切换某天某个习惯的打卡状态 */
  function toggleHabit(habitId: string, date: DateString): void {
    const day = records.value[date] ?? (records.value[date] = {})
    day[habitId] = !day[habitId]
  }

  /** 新增习惯 */
  function addHabit(input: HabitInput): void {
    const name = input.name.trim()
    if (!name) return
    const habit: Habit = {
      id: crypto.randomUUID(),
      name,
      note: input.note?.trim() || undefined,
      createdAt: todayString(),
    }
    habits.value.push(habit)
  }

  /** 编辑习惯（仅名称与备注） */
  function updateHabit(id: string, input: HabitInput): void {
    const habit = habits.value.find((item) => item.id === id)
    if (!habit) return
    const name = input.name.trim()
    if (name) {
      habit.name = name
    }
    habit.note = input.note?.trim() || undefined
  }

  /** 删除习惯，并清理其全部打卡记录 */
  function removeHabit(id: string): void {
    habits.value = habits.value.filter((item) => item.id !== id)
    for (const day of Object.values(records.value)) {
      delete day[id]
    }
  }

  return {
    habits,
    records,
    isHabitCompletedOn,
    getDailyHabits,
    getDailySummary,
    toggleHabit,
    addHabit,
    updateHabit,
    removeHabit,
  }
})