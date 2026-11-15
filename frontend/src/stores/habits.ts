import { defineStore } from 'pinia'
import { reactive, ref, watch } from 'vue'
import type {
  CompletionSummary,
  DailyHabit,
  DateString,
  Habit,
  HabitInput,
  HabitRecordMap,
} from '@/types'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { createSessionWriteLock } from '@/stores/sessionWriteLock'
import { addDays, getMonthDays, parseDateString, todayString } from '@/utils/date'
import { habitsApi } from '@/utils/habitsApi'
import { calculateStreak, summarizeCompletion } from '@/utils/stats'

/** 习惯：定义与按日打卡记录 */
export const useHabitsStore = defineStore('habits', () => {
  const auth = useAuthStore()
  const app = useAppStore()
  const habits = ref<Habit[]>([])
  const records = ref<HabitRecordMap>({})
  const loadedMonths = reactive(new Set<string>())
  const loadErrors = reactive(new Map<string, string>())
  const pendingMonths = new Map<string, Promise<void>>()
  let listRequest: Promise<void> | undefined
  let sessionVersion = 0
  const writes = createSessionWriteLock(() => sessionVersion)

  const monthKey = (date: DateString) => date.slice(0, 7)

  function isMonthReady(date: DateString): boolean {
    return loadedMonths.has(monthKey(date))
  }

  function getLoadError(date: DateString): string | undefined {
    return loadErrors.get(monthKey(date))
  }

  function loadList(): Promise<void> {
    const version = sessionVersion
    listRequest ??= habitsApi.list().then((items) => {
      if (sessionVersion === version) habits.value = items
    }).catch((error: unknown) => {
      if (sessionVersion === version) listRequest = undefined
      throw error
    })
    return listRequest
  }

  async function loadMonth(date: DateString): Promise<void> {
    const version = sessionVersion
    const month = monthKey(date)
    if (!auth.accessToken || loadedMonths.has(month)) return
    const pending = pendingMonths.get(month)
    if (pending) return pending
    loadErrors.delete(month)

    const parsed = parseDateString(date)
    const days = getMonthDays(parsed.getFullYear(), parsed.getMonth())
    // 多读 364 天，让月初也能按既有的 365 天上限计算连续打卡。
    const request = Promise.all([
      loadList(),
      habitsApi.listCheckins(addDays(days[0], -364), days[days.length - 1]),
    ]).then(([, checkins]) => {
      if (sessionVersion !== version) return
      const ids = new Set(habits.value.map((habit) => habit.id))
      for (const { habitId, date, completed } of checkins) {
        if (!ids.has(habitId)) continue
        const day = records.value[date] ?? (records.value[date] = {})
        // 重叠区间的旧查询不能覆盖已成功写入的状态（包括取消）。
        day[habitId] ??= completed
      }
      loadedMonths.add(month)
    }).catch((error: unknown) => {
      if (sessionVersion !== version) return
      loadErrors.set(month, error instanceof Error ? error.message : '无法读取习惯，请重试')
    }).finally(() => {
      if (sessionVersion === version) pendingMonths.delete(month)
    })
    pendingMonths.set(month, request)
    return request
  }

  watch(() => auth.sessionId, () => {
    sessionVersion += 1
    writes.reset()
    habits.value = []
    records.value = {}
    loadedMonths.clear()
    loadErrors.clear()
    pendingMonths.clear()
    listRequest = undefined
    void loadMonth(app.currentDate)
  }, { immediate: true, flush: 'sync' })

  watch(() => app.currentDate, (date) => { void loadMonth(date) })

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

  function toggleHabit(id: string, date: DateString): Promise<boolean> {
    const completed = !isHabitCompletedOn(id, date)
    return writes.run(() => habitsApi.setCheckin(id, date, completed), (checkin) => {
      const day = records.value[checkin.date] ?? (records.value[checkin.date] = {})
      day[checkin.habitId] = checkin.completed
    })
  }

  function addHabit(input: HabitInput): Promise<boolean> {
    return writes.run(() => habitsApi.create(input, todayString()), (habit) => {
      habits.value.push(habit)
    })
  }

  function updateHabit(id: string, input: HabitInput): Promise<boolean> {
    return writes.run(() => habitsApi.update(id, input), (habit) => {
      habits.value = habits.value.map((item) => item.id === id ? habit : item)
    })
  }

  function removeHabit(id: string): Promise<boolean> {
    return writes.run(() => habitsApi.remove(id), () => {
      habits.value = habits.value.filter((item) => item.id !== id)
      for (const day of Object.values(records.value)) delete day[id]
    })
  }

  return {
    habits,
    records,
    writing: writes.writing,
    loadMonth,
    isMonthReady,
    getLoadError,
    isHabitCompletedOn,
    getDailyHabits,
    getDailySummary,
    toggleHabit,
    addHabit,
    updateHabit,
    removeHabit,
  }
})
