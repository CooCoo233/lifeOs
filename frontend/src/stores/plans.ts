import { defineStore } from 'pinia'
import { reactive, ref, watch } from 'vue'
import type { CompletionSummary, DateString, PlanInput, PlanItem } from '@/types'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { createSessionWriteLock } from '@/stores/sessionWriteLock'
import { plansApi } from '@/utils/apiClient'
import { getMonthDays, parseDateString } from '@/utils/date'
import { summarizeCompletion } from '@/utils/stats'

/** 每日计划 */
export const usePlansStore = defineStore('plans', () => {
  const app = useAppStore()
  const auth = useAuthStore()
  const plans = ref<PlanItem[]>([])
  const loadedMonths = reactive(new Set<string>())
  const loadErrors = reactive(new Map<string, string>())
  const pendingMonths = new Map<string, Promise<void>>()
  let sessionVersion = 0
  const writes = createSessionWriteLock(() => sessionVersion)

  const monthKey = (date: DateString) => date.slice(0, 7)

  function isMonthReady(date: DateString): boolean {
    return loadedMonths.has(monthKey(date))
  }

  function getLoadError(date: DateString): string | undefined {
    return loadErrors.get(monthKey(date))
  }

  async function loadMonth(date: DateString): Promise<void> {
    const month = monthKey(date)
    if (!auth.accessToken || loadedMonths.has(month)) return
    const pending = pendingMonths.get(month)
    if (pending) return pending

    const version = sessionVersion
    loadErrors.delete(month)
    const parsed = parseDateString(date)
    const days = getMonthDays(parsed.getFullYear(), parsed.getMonth())
    const request = plansApi.list(days[0], days[days.length - 1]).then((items) => {
      if (sessionVersion !== version) return
      plans.value = [...plans.value.filter((plan) => monthKey(plan.date) !== month), ...items]
      loadedMonths.add(month)
    }).catch((error: unknown) => {
      if (sessionVersion !== version) return
      loadErrors.set(month, error instanceof Error ? error.message : '无法读取计划，请重试')
    }).finally(() => {
      if (sessionVersion === version) pendingMonths.delete(month)
    })
    pendingMonths.set(month, request)
    return request
  }

  watch(() => auth.sessionId, () => {
    sessionVersion += 1
    writes.reset()
    plans.value = []
    loadedMonths.clear()
    loadErrors.clear()
    pendingMonths.clear()
    void loadMonth(app.currentDate)
  }, { immediate: true, flush: 'sync' })

  watch(() => app.currentDate, (date) => { void loadMonth(date) })

  /**
   * 获取某天的计划项。
   * 按时间升序排列，无时间的计划排在最后。
   */
  function getPlansByDate(date: DateString): PlanItem[] {
    return plans.value
      .filter((plan) => plan.date === date)
      .sort((a, b) => {
        const timeA = a.time ?? ''
        const timeB = b.time ?? ''
        if (!timeA && !timeB) return 0
        if (!timeA) return 1
        if (!timeB) return -1
        return timeA.localeCompare(timeB)
      })
  }

  /** 某天计划完成情况 */
  function getDailySummary(date: DateString): CompletionSummary {
    const items = getPlansByDate(date).map((plan) => ({ done: plan.done }))
    return summarizeCompletion(items)
  }

  function replacePlan(saved: PlanItem): void {
    plans.value = plans.value.map((plan) => plan.id === saved.id ? saved : plan)
  }

  async function togglePlan(id: string): Promise<boolean> {
    const plan = plans.value.find((item) => item.id === id)
    if (!plan) return false
    return writes.run(() => plansApi.setDone(id, !plan.done), replacePlan)
  }

  /** 新增计划，绑定到指定日期 */
  async function addPlan(date: DateString, input: PlanInput): Promise<boolean> {
    if (!isMonthReady(date)) return false
    return writes.run(() => plansApi.create(date, input), (plan) => {
      plans.value.push(plan)
    })
  }

  /** 编辑计划（仅标题与时间），不影响其他计划 */
  function updatePlan(id: string, input: PlanInput): Promise<boolean> {
    return writes.run(() => plansApi.update(id, input), replacePlan)
  }

  /** 删除指定计划 */
  function removePlan(id: string): Promise<boolean> {
    return writes.run(() => plansApi.remove(id), () => {
      plans.value = plans.value.filter((item) => item.id !== id)
    })
  }

  return {
    plans,
    writing: writes.writing,
    loadMonth,
    isMonthReady,
    getLoadError,
    getPlansByDate,
    getDailySummary,
    togglePlan,
    addPlan,
    updatePlan,
    removePlan,
  }
})
