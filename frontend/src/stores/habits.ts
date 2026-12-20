import { defineStore } from 'pinia'
import { onScopeDispose, reactive, ref, watch } from 'vue'
import type { DailyHabit, DateString, Habit, HabitCompletion, HabitDayEntry, HabitDefinition, HabitRule, HabitRuleInput, HabitStats, HabitWeekSegment, PlanItem } from '@/types'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { createSessionWriteLock } from '@/stores/sessionWriteLock'
import { createBusinessCacheSync } from '@/stores/businessCacheSync'
import { useVersionedCache } from '@/stores/versionedCache'
import { addDays, getMonthDays, parseDateString, businessDate } from '@/utils/date'
import { ApiError, habitHistoryApi, plansApi } from '@/utils/apiClient'

const emptySummary: HabitCompletion = { done: 0, total: 0, rate: null }
const monthKey = (date: DateString) => date.slice(0, 7)
const dateBefore = (date: DateString, days: number) => date <= '0001-01-07' ? '0001-01-01' : addDays(date, -days)
const message = (error: unknown) => error instanceof Error ? error.message : '无法读取习惯，请重试'

export const useHabitsStore = defineStore('habits', () => {
  const auth = useAuthStore()
  const app = useAppStore()
  const habits = ref<HabitDefinition[]>([])
  const cacheVersion = ref(0)
  const months = reactive(new Map<string, HabitStats>())
  const loadErrors = reactive(new Map<string, string>())
  const pendingMonths = new Map<string, Promise<void>>()
  let definitions: Promise<HabitDefinition[]> | undefined
  let sessionVersion = 0
  const writes = createSessionWriteLock(() => sessionVersion, () => {
    invalidate()
    sync.notify()
  }, {
    operation: 'habits', owner: () => auth.user?.id, reconcile: () => reconcileDefinitions(() => false),
  })
  const sync = createBusinessCacheSync('habits', () => auth.sessionId,
    () => writes.writing.value || !writes.isDataCurrent(), async () => { invalidate(); await loadMonth(app.currentDate) })

  function invalidate() {
    months.clear()
    pendingMonths.clear()
    loadErrors.clear()
    definitions = undefined
    cacheVersion.value++
    void loadMonth(app.currentDate)
  }

  onScopeDispose(useVersionedCache().registerHabitRefresh(() => {
    invalidate()
    sync.notifyPeers()
  }))

  function loadList() {
    const session = sessionVersion
    const cache = cacheVersion.value
    definitions ??= habitHistoryApi.definitions().then((items) => {
      if (session === sessionVersion && cache === cacheVersion.value) habits.value = items
      return items
    }).catch((error: unknown) => {
      if (session === sessionVersion && cache === cacheVersion.value) definitions = undefined
      throw error
    })
    return definitions
  }

  async function loadMonth(date: DateString): Promise<void> {
    const session = sessionVersion
    if (writes.getRecoveryLoadError()) await writes.retryFailedRecovery()
    if (session !== sessionVersion || !auth.accessToken) return
    const key = monthKey(date)
    if (months.has(key)) return
    const pending = pendingMonths.get(key)
    if (pending) return pending
    const cache = cacheVersion.value
    const current = () => session === sessionVersion && cache === cacheVersion.value
    loadErrors.delete(key)
    const parsed = parseDateString(date)
    const days = getMonthDays(parsed.getUTCFullYear(), parsed.getUTCMonth())
    const request = habitHistoryApi.stats(dateBefore(days[0], 6), days[days.length - 1]).then((stats) => {
      if (current()) months.set(key, stats)
    }).catch((error: unknown) => {
      if (current()) loadErrors.set(key, message(error))
    }).finally(() => {
      if (current()) pendingMonths.delete(key)
    })
    pendingMonths.set(key, request)
    return request
  }

  watch(() => auth.sessionId, () => {
    sessionVersion++
    writes.reset()
    habits.value = []
    invalidate()
  }, { immediate: true, flush: 'sync' })
  watch(() => app.currentDate, (date) => { void loadMonth(date) })

  function getDay(date: DateString, anchor = date) {
    return months.get(monthKey(anchor))?.days.find((row) => row.date === date)
  }
  const isMonthReady = (date: DateString) => months.has(monthKey(date)) && writes.isDataCurrent()
  const isRecordMonthReady = (date: DateString) => months.has(monthKey(date)) && writes.isRecordDataCurrent()
  const getLoadError = (date: DateString) => writes.getRecoveryLoadError() ?? loadErrors.get(monthKey(date))
  const getDailySummary = (date: DateString, anchor = date) => getDay(date, anchor)?.completion ?? emptySummary
  const isHabitCompletedOn = (id: string, date: DateString) => getDay(date)?.items.some((row) => row.habit_id === id && row.completed) ?? false
  /** 已加载月份内的实际打卡日期（配额/间隔/连续只认实际记录）。 */
  function getActualDates(id: string, from: DateString, to: DateString): Set<DateString> {
    const dates = new Set<DateString>()
    for (let date = from; date <= to; date = addDays(date, 1)) {
      if (isHabitCompletedOn(id, date)) dates.add(date)
    }
    return dates
  }
  function getDailyHabits(date: DateString): DailyHabit[] {
    return getDay(date)?.items.map(({ habit_id, createdAt, rule, completed, streak }) =>
      ({ id: habit_id, createdAt, name: rule.name, note: rule.note ?? undefined, completed, streak })) ?? []
  }
  async function loadDay(date: DateString): Promise<HabitDayEntry[]> {
    const session = sessionVersion
    const [items, audits] = await Promise.all([loadList(), habitHistoryApi.audit(date)])
    if (session !== sessionVersion) return []
    const auditById = new Map(audits.map((row) => [row.habitId, row]))
    const entries = await Promise.all(items.filter((habit) => habit.createdAt <= date || auditById.has(habit.id)).map(async (habit) => {
      let rule: HabitRule | undefined
      try { rule = await habitHistoryApi.rule(habit.id, date) }
      catch (error) {
        if (!(error instanceof ApiError && error.status === 404 && error.message === '该日期尚无习惯规则')) throw error
      }
      return { id: habit.id, rule, audit: auditById.get(habit.id) }
    }))
    return session === sessionVersion ? entries.filter((row) => row.rule || row.audit) : []
  }
  const loadWeek = (date: DateString): Promise<HabitWeekSegment[]> => habitHistoryApi.weekly(date)
  const loadRecent = async (date: DateString) => (await habitHistoryApi.stats(dateBefore(date, 6), date)).completion

  async function loadManagement(id: string) {
    const [habit, rules, links] = await Promise.all([
      habitHistoryApi.detail(id), habitHistoryApi.rules(id), habitHistoryApi.links(id),
    ])
    return { habit, rules, links }
  }
  async function loadPlanCatalog(): Promise<PlanItem[]> {
    const rows = await plansApi.list('0001-01-01', '9999-12-31')
    if (new Set(rows.map(({ id }) => id)).size !== rows.length) throw new Error('计划服务响应存在重复记录')
    return rows
  }
  function reconcileDefinitions(matches: (items: HabitDefinition[]) => boolean) {
    return async (isCurrent: () => boolean) => {
      const items = await habitHistoryApi.definitions()
      if (!isCurrent()) return false
      habits.value = items
      definitions = Promise.resolve(items)
      return matches(items)
    }
  }
  function addHabit(input: HabitRuleInput, onCreated?: (habit: Habit) => void): Promise<boolean> {
    if (!isMonthReady(app.currentDate)) return Promise.resolve(false)
    const { name, note, frequency_kind, weekly_target } = input
    type CreateInput = Parameters<typeof habitHistoryApi.create>[0]
    const payload = { name, note: note || undefined, frequency_kind, weekly_target }
    return writes.runCreate<CreateInput, Habit>(businessDate(), () => payload, habitHistoryApi.create,
      (habit) => onCreated?.(habit),
      (originalDate) => originalDate && frequency_kind === 'daily'
        ? { name, note: note || undefined, createdAt: originalDate } : undefined)
  }
  function checkin(id: string, date: DateString, completed: boolean): Promise<boolean> {
    if (date > businessDate()) return Promise.reject(new Error('不能为未来日期打卡'))
    return writes.run(() => habitHistoryApi.checkin(id, date, completed), () => {}, async (isCurrent) => {
      const rows = await habitHistoryApi.audit(date)
      return isCurrent() && rows.some((row) => row.habitId === id && row.completed === completed)
    }, date)
  }
  const toggleHabit = (id: string, date: DateString) => checkin(id, date, !isHabitCompletedOn(id, date))
  function updateHabit(id: string, input: HabitRuleInput, replace = false) {
    return writes.run(() => habitHistoryApi.saveRule(id, input, replace), () => {}, async (isCurrent) => {
      const rules = await habitHistoryApi.rules(id)
      return isCurrent() && rules.some((rule) => rule.effective_from === input.effective_from
        && rule.name === input.name && rule.note === (input.note || null) && rule.status === input.status
        && rule.frequency_kind === input.frequency_kind && rule.weekly_target === input.weekly_target)
    }, input.effective_from)
  }
  function transitionHabit(id: string, action: 'archive' | 'restore', date?: DateString) {
    const fallback = addDays(businessDate(), 1)
    return writes.run(() => habitHistoryApi.transition(id, action, date), () => {}, async (isCurrent) => {
      const rules = await habitHistoryApi.rules(id)
      return isCurrent() && rules.some((rule) => rule.effective_from === (date ?? fallback)
        && rule.status === (action === 'archive' ? 'archived' : 'active'))
    }, date ?? fallback)
  }
  function linkPlan(id: string, plan: string, linked: boolean) {
    return writes.run(() => habitHistoryApi.link(id, plan, linked), () => {}, async (isCurrent) => {
      const rows = await habitHistoryApi.links(id)
      return isCurrent() && rows.includes(plan) === linked
    })
  }

  return {
    habits, cacheVersion, writing: writes.writing, writeRecovery: writes.recovery, createRecovery: writes.createRecovery,
    canRetryCreate: writes.canRetryCreate, creationBlocked: writes.creationBlocked, retryCreateRecovery: writes.retryCreateRecovery,
    acknowledgeExpiredCreate: writes.acknowledgeExpiredCreate, retryWriteRecovery: writes.retryRecovery,
    acknowledgeWriteRecovery: writes.acknowledgeRecovery, loadMonth, isMonthReady, isRecordMonthReady, getLoadError,
    isHabitCompletedOn, getActualDates, getDailyHabits, getDailySummary, toggleHabit, checkin, addHabit, updateHabit,
    transitionHabit, linkPlan, loadList, loadDay, loadWeek, loadRecent, loadManagement, loadPlanCatalog,
  }
})
