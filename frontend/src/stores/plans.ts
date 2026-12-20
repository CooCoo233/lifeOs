import { defineStore } from 'pinia'
import { reactive, ref, watch } from 'vue'
import type { CompletionSummary, DateString, PlanInput, PlanItem } from '@/types'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { createSessionWriteLock } from '@/stores/sessionWriteLock'
import { createBusinessCacheSync } from '@/stores/businessCacheSync'
import { ApiError, matchesPlanInput, plansApi } from '@/utils/apiClient'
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
  const cacheVersion = ref(0)
  const writes = createSessionWriteLock(() => sessionVersion, () => sync.notify(), {
    operation: 'plans', owner: () => auth.user?.id,
    reconcile: (date) => reconcileMonth(date ?? app.currentDate, () => true),
  })
  const sync = createBusinessCacheSync('plans', () => auth.sessionId,
    () => writes.writing.value || !writes.isDataCurrent(), async () => {
      loadedMonths.clear()
      pendingMonths.clear()
      loadErrors.clear()
      cacheVersion.value += 1
      await loadMonth(app.currentDate)
    })

  const monthKey = (date: DateString) => date.slice(0, 7)

  function isMonthReady(date: DateString): boolean {
    return loadedMonths.has(monthKey(date)) && writes.isDataCurrent()
  }

  function isRecordMonthReady(date: DateString): boolean {
    return loadedMonths.has(monthKey(date)) && writes.isRecordDataCurrent()
  }

  function getLoadError(date: DateString): string | undefined {
    return writes.getRecoveryLoadError() ?? loadErrors.get(monthKey(date))
  }

  async function loadMonth(date: DateString): Promise<void> {
    const version = sessionVersion
    if (writes.getRecoveryLoadError()) await writes.retryFailedRecovery()
    if (version !== sessionVersion) return
    const month = monthKey(date)
    if (!auth.accessToken || loadedMonths.has(month)) return
    const pending = pendingMonths.get(month)
    if (pending) return pending
    const cache = cacheVersion.value
    const isCurrent = () => version === sessionVersion && cache === cacheVersion.value

    loadErrors.delete(month)
    const parsed = parseDateString(date)
    const days = getMonthDays(parsed.getUTCFullYear(), parsed.getUTCMonth())
    const request = plansApi.list(days[0], days[days.length - 1]).then((items) => {
      if (!isCurrent()) return
      plans.value = [...plans.value.filter((plan) => monthKey(plan.date) !== month), ...items]
      loadedMonths.add(month)
    }).catch((error: unknown) => {
      if (!isCurrent()) return
      loadErrors.set(month, error instanceof Error ? error.message : '无法读取计划，请重试')
    }).finally(() => {
      if (isCurrent()) pendingMonths.delete(month)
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

  function reconcileMonth(date: DateString, matches: (items: PlanItem[]) => boolean) {
    return async (isCurrent: () => boolean) => {
      const month = monthKey(date)
      await pendingMonths.get(month)
      if (!isCurrent()) return false
      const parsed = parseDateString(date)
      const days = getMonthDays(parsed.getUTCFullYear(), parsed.getUTCMonth())
      const items = await plansApi.list(days[0], days[days.length - 1])
      if (!isCurrent()) return false
      if (items.some((plan) => monthKey(plan.date) !== month)) throw new Error('计划服务返回了其他月份的数据')
      plans.value = [...plans.value.filter((plan) => monthKey(plan.date) !== month), ...items]
      return matches(items)
    }
  }

  async function reloadMonth(date: DateString): Promise<void> {
    const version = sessionVersion
    const month = monthKey(date)
    const parsed = parseDateString(date)
    const days = getMonthDays(parsed.getUTCFullYear(), parsed.getUTCMonth())
    const items = await plansApi.list(days[0], days[days.length - 1])
    if (version !== sessionVersion) return
    if (items.some((plan) => monthKey(plan.date) !== month)) throw new Error('计划服务返回了其他月份的数据')
    plans.value = [...plans.value.filter((plan) => monthKey(plan.date) !== month), ...items]
  }

  async function runPlanWrite<T>(date: DateString, request: () => Promise<T>, apply: (result: T) => void,
    matches: (items: PlanItem[]) => boolean): Promise<boolean> {
    try {
      return await writes.run(request, apply, reconcileMonth(date, matches), date)
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        try { await reloadMonth(date) } catch { /* 冲突已经确定，刷新失败时仍把 409 交给页面。 */ }
      }
      throw error
    }
  }

  async function togglePlan(id: string): Promise<boolean> {
    const plan = plans.value.find((item) => item.id === id)
    if (!plan || !isRecordMonthReady(plan.date)) return false
    const done = !plan.done
    return runPlanWrite(plan.date, () => plansApi.setDone(id, done, plan.date, plan.revision), replacePlan,
      (items) => items.some((item) => item.id === id && item.done === done))
  }

  /** 新增计划，绑定到指定日期 */
  async function addPlan(date: DateString, input: PlanInput, onCreated?: (plan: PlanItem) => void): Promise<boolean> {
    if (!isMonthReady(date)) return false
    return writes.runCreate(date, (originalDate) => ({
      date: originalDate ?? date, title: input.title.trim(), time: input.time || undefined,
    }), plansApi.createOnce, (plan) => {
      if (!plans.value.some((item) => item.id === plan.id)) plans.value.push(plan)
      onCreated?.(plan)
    })
  }

  /** 编辑计划（仅标题与时间），不影响其他计划 */
  function updatePlan(id: string, input: PlanInput): Promise<boolean> {
    const plan = plans.value.find((item) => item.id === id)
    if (!plan || !isRecordMonthReady(plan.date)) return Promise.resolve(false)
    return runPlanWrite(plan.date, () => plansApi.update(id, input, plan.date, plan.revision), replacePlan,
      (items) => items.some((item) => item.id === id && matchesPlanInput(item, input)))
  }

  /** 删除指定计划 */
  function removePlan(id: string): Promise<boolean> {
    const plan = plans.value.find((item) => item.id === id)
    if (!plan || !isRecordMonthReady(plan.date)) return Promise.resolve(false)
    return writes.run(() => plansApi.remove(id), () => {
      plans.value = plans.value.filter((item) => item.id !== id)
    }, reconcileMonth(plan.date, (items) => !items.some((item) => item.id === id)), plan.date)
  }

  return {
    plans,
    cacheVersion,
    writing: writes.writing,
    writeRecovery: writes.recovery,
    createRecovery: writes.createRecovery,
    canRetryCreate: writes.canRetryCreate,
    creationBlocked: writes.creationBlocked,
    retryCreateRecovery: writes.retryCreateRecovery,
    acknowledgeExpiredCreate: writes.acknowledgeExpiredCreate,
    pendingCreateDate: writes.createDate,
    retryWriteRecovery: writes.retryRecovery,
    acknowledgeWriteRecovery: writes.acknowledgeRecovery,
    loadMonth,
    isMonthReady,
    isRecordMonthReady,
    getLoadError,
    getPlansByDate,
    getDailySummary,
    togglePlan,
    addPlan,
    updatePlan,
    removePlan,
  }
})
