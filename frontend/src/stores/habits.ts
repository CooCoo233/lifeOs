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
  /* 写入后旧月份数据先留着展示、标过期后台重取：卡片不消失、上月记录不断，
   * 但过期期间写操作仍被 isMonthReady 挡住，直到新数据替换进来。 */
  const staleMonths = reactive(new Set<string>())
  const requestedMonths = new Set<string>()
  const loadErrors = reactive(new Map<string, string>())
  const pendingMonths = new Map<string, { cache: number; promise: Promise<void> }>()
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
    for (const key of requestedMonths) if (months.has(key)) staleMonths.add(key)
    loadErrors.clear()
    definitions = undefined
    cacheVersion.value++
    /* 已加载（含在途）的月份全部重取，跨月连续/配额不因只刷当前月算错；
     * 在途的旧请求靠 cacheVersion 变化被丢弃，不会覆盖新数据。 */
    for (const key of requestedMonths) void loadMonth(`${key}-01` as DateString)
    if (!requestedMonths.has(monthKey(app.currentDate))) void loadMonth(app.currentDate)
  }

  /* 只有换账号才清空，上一账号的数据一刻不多留。 */
  function clearSessionData() {
    months.clear()
    staleMonths.clear()
    requestedMonths.clear()
    pendingMonths.clear()
    loadErrors.clear()
    definitions = undefined
    habits.value = []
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
    requestedMonths.add(key)
    if (months.has(key) && !staleMonths.has(key)) return
    const cache = cacheVersion.value
    const pending = pendingMonths.get(key)
    if (pending && pending.cache === cache) return pending.promise
    const current = () => session === sessionVersion && cache === cacheVersion.value
    loadErrors.delete(key)
    const parsed = parseDateString(date)
    const days = getMonthDays(parsed.getUTCFullYear(), parsed.getUTCMonth())
    const request: Promise<void> = habitHistoryApi.stats(dateBefore(days[0], 6), days[days.length - 1]).then((stats) => {
      if (current()) {
        months.set(key, stats)
        staleMonths.delete(key)
        loadErrors.delete(key)
      }
    }).catch((error: unknown) => {
      /* 重取失败保留旧数据且仍算过期：能看不能写，loadMonth 可再重试。 */
      if (current()) loadErrors.set(key, message(error))
    }).finally(() => {
      if (pendingMonths.get(key)?.promise === request) pendingMonths.delete(key)
    })
    pendingMonths.set(key, { cache, promise: request })
    return request
  }

  watch(() => auth.sessionId, () => {
    sessionVersion++
    writes.reset()
    clearSessionData()
    invalidate()
  }, { immediate: true, flush: 'sync' })
  watch(() => app.currentDate, (date) => { void loadMonth(date) })

  function getDay(date: DateString, anchor = date) {
    return months.get(monthKey(anchor))?.days.find((row) => row.date === date)
  }
  /* 展示看 hasMonthData（过期旧数据也展示，不闪烁）；写操作看 Ready（必须新）。 */
  const hasMonthData = (date: DateString) => months.has(monthKey(date))
  const isMonthStale = (date: DateString) => staleMonths.has(monthKey(date))
  const isMonthReady = (date: DateString) => hasMonthData(date) && !isMonthStale(date) && writes.isDataCurrent()
  const isRecordMonthReady = (date: DateString) => hasMonthData(date) && !isMonthStale(date) && writes.isRecordDataCurrent()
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
    return writes.run(async () => {
      const rows = await habitHistoryApi.audit(date)
      const row = rows.find((item) => item.habitId === id)
      const expected_revision = typeof row?.revision === 'number' ? row.revision : 0
      const operation_id = crypto.randomUUID()
      return habitHistoryApi.checkin(id, date, { completed, operation_id, expected_revision })
    }, () => {}, async (isCurrent) => {
      const latest = await habitHistoryApi.audit(date)
      return isCurrent() && latest.some((item) => item.habitId === id && item.completed === completed)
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
    acknowledgeWriteRecovery: writes.acknowledgeRecovery, loadMonth, hasMonthData, isMonthStale, isMonthReady, isRecordMonthReady, getLoadError,
    isHabitCompletedOn, getActualDates, getDailyHabits, getDailySummary, toggleHabit, checkin, addHabit, updateHabit,
    transitionHabit, linkPlan, loadList, loadDay, loadWeek, loadRecent, loadManagement, loadPlanCatalog,
  }
})
