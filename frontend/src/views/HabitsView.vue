<script setup lang="ts">
import { App, Button, Dropdown, Menu, MenuItem } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import BaseProgress from '@/components/common/BaseProgress.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import WriteRecoveryNotice from '@/components/common/WriteRecoveryNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import HabitEmptyScene from '@/components/common/HabitEmptyScene.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import { useAppStore, useHabitsStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { DailyHabit, HabitDefinition, HabitRule, HabitRuleInput } from '@/types'
import { addDays, businessDate, formatFullDate, formatWeekday } from '@/utils/date'
import { habitFrequency, habitStatuses } from '@/utils/habitLabels'
import HabitFormCard from '@/components/habits/HabitFormCard.vue'
import { applyHabitFormExtras, type HabitFormExtras } from '@/composables/habitFormExtras'
import CreateMenu from '@/components/common/CreateMenu.vue'
import DeleteImpactDialog from '@/components/common/DeleteImpactDialog.vue'
import HabitIconTile from '@/components/common/HabitIconTile.vue'
import { usePreferencesStore } from '@/stores/preferences'
import {
  STATE_TAGS, deriveHabitDay, habitCounts, hydrateItemSettings, itemSettings, persistItemSettings, settingsVersion, settingsWithServerProgress,
  type HabitDayDerived,
} from '@/stores/itemSettings'
import { useHabitCheckin, habitKindOf } from '@/composables/useHabitCheckin'
import { celebrateBaselineTick, consumeConfirmedCelebration, setCelebrateBaseline } from '@/utils/celebrateEvents'
import { useHabitDayQueue } from '@/stores/habitDayQueue'
import HabitWeekChart from '@/components/habits/HabitWeekChart.vue'
import HabitWeeklyProgress from '@/components/habits/HabitWeeklyProgress.vue'
import HabitDayDetails from '@/components/habits/HabitDayDetails.vue'
import HabitManagement from '@/components/habits/HabitManagement.vue'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useHabitRead } from '@/composables/useHabitRead'
import { canWriteF3, f3Mode } from '@/config/api'

const appStore = useAppStore()
const route = useRoute()
const router = useRouter()
const preferences = usePreferencesStore()
const focusId = computed(() => typeof route.query.focus === 'string' ? route.query.focus : '')
const habitsStore = useHabitsStore()
const auth = useAuthStore()
const queue = useHabitDayQueue() // 必须在 watch(allDoneToday) 求值链之前，否则 serverDay 读 queue 触发 TDZ
const modern = f3Mode !== 'legacy'
const { message } = App.useApp()
const checkinError = ref('')

const daily = computed(() => habitsStore.getDailyHabits(appStore.currentDate))
const today = computed(() => appStore.today)
const filter = ref<'open' | 'archived' | 'all' | 'done' | 'todo'>('open')
const habits = computed(() => habitsStore.habits.filter((habit) => {
  if (filter.value === 'all') return true
  if (filter.value === 'archived') return habit.status === 'archived'
  if (habit.status === 'archived') return false
  if (filter.value === 'done') return Boolean(daysById.value.get(habit.id)?.audit?.completed)
  if (filter.value === 'todo') return !daysById.value.get(habit.id)?.audit?.completed
  return true
}))
const { data: definitions, error: listError, reload: reloadList } = useHabitRead(() => 'list', () => habitsStore.loadList())
const { data: entries, error: dayError, reload: reloadDay } = useHabitRead(() => appStore.currentDate, habitsStore.loadDay)
const { data: weekly, error: weekError, reload: reloadWeek } = useHabitRead(() => appStore.currentDate, habitsStore.loadWeek)
const { data: recent, error: recentError, reload: reloadRecent } = useHabitRead(() => appStore.currentDate, habitsStore.loadRecent)
const daysById = computed(() => new Map(entries.value?.map((row) => [row.id, row])))
const selectedBackfill = ref('')
const recordsOpen = ref(false)
const canBackfill = computed(() => entries.value?.filter((item) => item.rule?.status === 'active') ?? [])
watch(() => appStore.currentDate, () => { selectedBackfill.value = ''; recordsOpen.value = false })

/* 改名预约次日生效，但列表立即显示新名，不然像没保存；原名在备注里标明。 */
const displayName = (habit: HabitDefinition) => habit.scheduled_rule?.name ?? habit.name
const streakById = computed(() => new Map(daily.value.map((habit) => [habit.id, habit.streak])))
const summary = computed(() => habitsStore.getDailySummary(appStore.currentDate))

/* 频率/配额/休息/预期派生（口径同模拟器）：实际打卡日期只认服务端记录，
 * 周频习惯的实际日期从每周进度段补齐；相邻月份一并加载供周期扫描。 */
watch(() => appStore.currentDate, (date) => {
  void habitsStore.loadMonth(addDays(date, -32))
  void habitsStore.loadMonth(addDays(date, -62))
}, { immediate: true })
const derivedById = computed(() => {
  void settingsVersion.value
  void entries.value
  const date = appStore.currentDate
  const map = new Map<string, HabitDayDerived>()
  for (const habit of habitsStore.habits) {
    const actual = habitsStore.getActualDates(habit.id, addDays(date, -92), date)
    for (const segment of weekly.value ?? []) {
      if (segment.habit_id === habit.id) {
        for (const day of segment.completed_dates) actual.add(day)
      }
    }
    const server = serverDay(habit.id, date)
    const completed = server.known ? server.completed : Boolean(daysById.value.get(habit.id)?.audit?.completed)
    if (completed) actual.add(date)
    map.set(habit.id, deriveHabitDay({
      settings: settingsWithServerProgress(itemSettings('habit', habit.id), date, server),
      completed, date, today: appStore.today, actualDates: actual,
      streak: streakById.value.get(habit.id) ?? 0,
      weekStartsOn: preferences.weekStartsOn,
      note: habit.note || undefined,
    }))
  }
  return map
})
const activeHabits = computed(() => habitsStore.habits.filter((habit) => habit.status !== 'archived'))
const counts = computed(() => habitCounts(
  activeHabits.value.map((habit) => derivedById.value.get(habit.id)).filter(Boolean) as HabitDayDerived[],
))
const restHabits = computed(() => activeHabits.value.filter(
  (habit) => derivedById.value.get(habit.id)?.offSchedule,
))
const mainHabits = computed(() => {
  if (filter.value === 'archived') return habits.value
  if (filter.value === 'done') {
    return activeHabits.value.filter((habit) => daysById.value.get(habit.id)?.audit?.completed)
  }
  if (filter.value === 'todo') {
    return activeHabits.value.filter((habit) => {
      const derived = derivedById.value.get(habit.id)
      return derived && !derived.offSchedule
        && ['none', 'partial', 'expected'].includes(derived.state)
    })
  }
  return activeHabits.value.filter((habit) => !derivedById.value.get(habit.id)?.offSchedule)
})
const showRest = computed(() => (filter.value === 'open' || filter.value === 'all') && restHabits.value.length > 0)
/* 空状态小景（小克）：只在今天、未筛选时出现；过去/未来与筛选空只写一句话 */
const sceneFilter = computed(() => filter.value === 'open' || filter.value === 'all')
const allDoneToday = computed(() => appStore.currentDate === today.value && counts.value.total > 0
  && counts.value.done === counts.value.total)
const doneReplay = ref(0)
watch(allDoneToday, (done, was) => { if (done && was === false) doneReplay.value += 1 })
/* 第四态进行中（小克）：列表上方固定 88 横条，状态切换不增减高度 */
const habitSceneState = computed<'empty' | 'done' | 'rest' | 'progress' | null>(() => {
  if (appStore.currentDate !== today.value || !sceneFilter.value || !definitions.value) return null
  if (!activeHabits.value.length) return 'empty'
  if (allDoneToday.value) return 'done'
  if (counts.value.total === 0) return 'rest'
  return 'progress'
})
const habitSceneHeading = computed(() => habitSceneState.value === 'progress'
  ? `还差 ${counts.value.total - counts.value.done} 个，慢慢来`
  : habitSceneState.value === 'done' ? '今天的都做完了'
    : habitSceneState.value === 'rest' ? '今天是休息日' : '从第一件小事开始')
watch(() => activeHabits.value.map((h) => h.id).join(','), () => {
  void hydrateItemSettings('habit', activeHabits.value.map((h) => h.id))
}, { immediate: true })
const currentDateText = computed(() => formatFullDate(appStore.currentDate))
/* 展示只要有数据（写入后旧数据标过期后台重取，卡片不消失）；
 * 写操作仍要求数据新，过期期间 locked。 */
const ready = computed(() => habitsStore.hasMonthData(appStore.currentDate))
const loadError = computed(() => habitsStore.getLoadError(appStore.currentDate))
const locked = computed(() => !habitsStore.isRecordMonthReady(appStore.currentDate)
  || habitsStore.writing || Boolean(habitsStore.writeRecovery))
const createLocked = computed(() => locked.value || habitsStore.creationBlocked)
const { actionError, runAction } = useWriteFeedback(locked)
const leadingHabit = computed(() => daily.value.reduce<DailyHabit | null>((best, habit) => {
  return habit.streak > (best?.streak ?? 0) ? habit : best
}, null))
const filterOptions = [
  { value: 'open', label: '未归档' }, { value: 'todo', label: '待打卡' },
  { value: 'done', label: '已打卡' }, { value: 'archived', label: '已归档' }, { value: 'all', label: '全部' },
] as const
/** 周格仅呈现已加载月份内的数据：无记录的日子标为无数据，不推断完成状态 */
const weekByHabit = computed(() => {
  void entries.value; void ready.value // 打卡/月份数据更新后重算周格
  const dates = Array.from({ length: 7 }, (_, index) => addDays(appStore.currentDate, index - 6))
  return new Map(habits.value.map((habit) => [habit.id, dates.map((date) => {
    const known = habitsStore.getDailyHabits(date).some((row) => row.id === habit.id)
    const state = !known ? 'none' : habitsStore.isHabitCompletedOn(habit.id, date) ? 'done' : 'todo'
    return { date, weekday: formatWeekday(date).slice(-1), state,
      label: `${formatFullDate(date)} ${state === 'done' ? '已打卡' : state === 'todo' ? '未打卡' : '无记录'}` }
  })]))
})
const recentDayCount = 7
const recentDays = computed(() => {
  if (!ready.value) return {}

  return Object.fromEntries(Array.from({ length: recentDayCount }, (_, index) => {
    const date = addDays(appStore.currentDate, index - recentDayCount + 1)
    return [date, habitsStore.getDailySummary(date, appStore.currentDate)]
  }))
})

/** 表单状态：新增 / 编辑 */
const formOpen = ref(false)
const editingHabit = ref<HabitDefinition | null>(null)
const scheduled = ref<HabitRule>()
const manageId = ref<string>()
const manageOpen = ref(false)
let afterManagement: { habit: HabitDefinition; rule?: HabitRule } | undefined
const formLocked = computed(() => editingHabit.value ? locked.value : createLocked.value)
const { actionError: formError, runAction: runFormAction } = useWriteFeedback(formLocked)
const formArea = ref<HTMLElement | null>(null)
let needsFormFocus = false
watch([formArea, formLocked], ([area, blocked]) => {
  if (!needsFormFocus || !area || blocked) return
  const input = area.querySelector('input:not(:disabled)')
  if (!(input instanceof HTMLInputElement)) return
  input.focus()
  needsFormFocus = document.activeElement !== input
}, { flush: 'post' })
let formTrigger: HTMLElement | null = null

function openForm(event: MouseEvent | undefined, habit: HabitDefinition | null, rule?: HabitRule): void {
  actionError.value = ''
  formError.value = ''
  formTrigger = event?.currentTarget instanceof HTMLElement ? event.currentTarget : null
  needsFormFocus = true
  editingHabit.value = habit
  scheduled.value = rule
  formOpen.value = true
}

function closeForm(): void {
  formOpen.value = false
  needsFormFocus = false
  editingHabit.value = null
  scheduled.value = undefined
  const trigger = formTrigger
  formTrigger = null
  void nextTick(() => trigger?.focus())
}

const deletion = ref<{ kind: 'habits'; id: string; name: string }>()
function askDeleteFromForm(): void {
  const habit = editingHabit.value
  if (!habit) return
  closeForm()
  deletion.value = { kind: 'habits', id: habit.id, name: habit.name }
}

function openManagement(id: string) {
  manageId.value = id
  manageOpen.value = true
}

function editAfterManagement(habit: HabitDefinition, rule?: HabitRule) {
  afterManagement = { habit, rule }
  manageOpen.value = false
}

function finishManagement() {
  manageId.value = undefined
  const edit = afterManagement
  afterManagement = undefined
  if (edit) openForm(undefined, edit.habit, edit.rule)
}

watch(() => auth.sessionId, () => {
  actionError.value = ''
  formError.value = ''
  manageOpen.value = false
  manageId.value = undefined
  afterManagement = undefined
  selectedBackfill.value = ''
  recordsOpen.value = false
  checkinError.value = ''
  closeForm()
}, { flush: 'sync' })

function onFormSubmit(input: HabitRuleInput, extras: HabitFormExtras): void {
  const id = editingHabit.value?.id
  const ownerId = auth.user?.id
  if (!id) {
    void runFormAction(
      () => habitsStore.addHabit(input, (habit) => { persistItemSettings('habit', habit.id, extras.settings, ownerId); closeForm() }),
      closeForm,
    )
    return
  }
  /* 同一天再次编辑：生效日已有预约规则就改那条（PATCH），否则后端 409
   * 会把只改频率/标记/今日量的保存也一起挡下。 */
  const replace = Boolean(scheduled.value)
    || editingHabit.value?.scheduled_rule?.effective_from === input.effective_from
  void runFormAction(() => habitsStore.updateHabit(id, input, replace), () => {
    closeForm()
    void applyFormExtras(id, extras, ownerId)
  })
}

/** 编辑保存后落 settings：今日量只改今天、标记只在高级设置里改。
 * 需要改打卡时等月份重取变新再发请求，结果失败不写进度不报已保存。 */
async function applyFormExtras(id: string, extras: HabitFormExtras, ownerId?: number) {
  await applyHabitFormExtras({
    date: businessDate(),
    completed: Boolean(daysById.value.get(id)?.audit?.completed),
    current: itemSettings('habit', id),
    extras,
    waitFresh: async () => {
      await habitsStore.loadMonth(appStore.currentDate)
      return habitsStore.isRecordMonthReady(appStore.currentDate)
    },
    checkin: (completed) => serverCheckin(id, completed),
    absolute: (value) => serverAbsolute(id, value),
    persist: (patch) => persistItemSettings('habit', id, patch, ownerId),
    notify: {
      success: (msg) => message.success(msg),
      error: (msg) => message.error(msg),
    },
  })
}

/** 编辑保存里的打卡也进入与 Dashboard 相同的队列，成功只认这条操作自己的回执。 */
async function serverCheckin(habitId: string, completed: boolean): Promise<boolean> {
  const day = appStore.currentDate
  const observed = Boolean(daysById.value.get(habitId)?.audit?.completed)
  queue.noteServerState(habitId, day, observed)
  const result = queue.enqueue({
    habitId, day, intent: { kind: 'relative_set_completed', completed },
    observedCompleted: observed, ...habitKindOf(habitId),
  })
  if (!result.ok) {
    checkinError.value = result.message
    return false
  }
  const status = await result.settled
  const confirmed = status === 'confirmed' || queue.outcomeOf(result.operationId)?.status === 'confirmed'
  if (confirmed) {
    reportEditConfirmed(day, result.operationId)
    return true
  }
  const op = queue.outcomeOf(result.operationId)
  checkinError.value = op?.error || queue.notice || '打卡没有保存，请重试'
  return false
}

function reportEditConfirmed(day: string, operationId: string) {
  const userId = auth.user?.id
  if (userId === undefined) return
  const confirmedEvent = queue.confirmedEvents.find((event) => event.operationId === operationId)
  // 全勤状态不可靠或基线未建立时不改基线，留给 confirmedEvents，等 watch 在可靠后再判断。
  const consumed = consumeConfirmedCelebration({
    userId,
    day,
    allDone: isServerAllDone(day),
    reliable: isServerAllDoneReliable(day),
    operationId,
    occurredAt: confirmedEvent?.occurredAt,
  })
  if (consumed) seenConfirmedOps.add(operationId)
}

/** 编辑里明确保存的持续量数值，作为绝对意图提交，不因完成状态没变而留在本机。 */
async function serverAbsolute(habitId: string, value: number): Promise<boolean> {
  const day = appStore.currentDate
  const observed = Boolean(daysById.value.get(habitId)?.audit?.completed)
  queue.noteServerState(habitId, day, observed)
  const result = queue.recordAbsoluteIntent({
    habitId, day, value,
    observedCompleted: observed, ...habitKindOf(habitId),
  })
  if (!result.ok) {
    checkinError.value = result.message
    return false
  }
  const status = await result.settled
  const confirmed = status === 'confirmed' || queue.outcomeOf(result.operationId)?.status === 'confirmed'
  if (confirmed) {
    reportEditConfirmed(day, result.operationId)
    return true
  }
  const op = queue.outcomeOf(result.operationId)
  checkinError.value = op?.error || queue.notice || '今日完成量没有保存，请重试'
  return false
}

function serverDay(habitId: string, day: string) {
  void queue.revision
  const audit = daysById.value.get(habitId)?.audit
  const loaded = entries.value !== undefined
  const userId = auth.user?.id
  const confirmed = userId === undefined ? undefined : queue.confirmed[userId + '|' + habitId + '|' + day]
  const pageRevision = typeof audit?.revision === 'number' ? audit.revision : (audit ? 1 : 0)
  if (confirmed && (!loaded || confirmed.revision >= pageRevision)) {
    return { known: true, completed: confirmed.completed, value: confirmed.value }
  }
  if (!loaded) return { known: false, completed: Boolean(audit?.completed), value: null }
  if (!audit) return { known: true, completed: false, value: null }
  return {
    known: true,
    completed: Boolean(audit.completed),
    value: typeof audit.value === 'number' ? audit.value : null,
  }
}
function isServerAllDone(day: string) {
  void queue.revision
  const rows = activeHabits.value.filter((habit) => !derivedById.value.get(habit.id)?.offSchedule)
  if (!rows.length) return false
  return rows.every((habit) => {
    const server = serverDay(habit.id, day)
    if (server.known) return server.completed
    return derivedById.value.get(habit.id)?.state === 'done'
  })
}
function isServerAllDoneReliable(day: string) {
  void queue.revision
  const rows = activeHabits.value.filter((habit) => !derivedById.value.get(habit.id)?.offSchedule)
  if (!rows.length) return false
  if (day !== appStore.currentDate) {
    return rows.every((habit) => {
      const userId = auth.user?.id
      return userId !== undefined && Boolean(queue.confirmed[userId + '|' + habit.id + '|' + day])
    })
  }
  return rows.every((habit) => serverDay(habit.id, day).known)
}
watch([counts, () => auth.user?.id, () => appStore.currentDate, entries, () => queue.revision], () => {
  const userId = auth.user?.id
  if (userId === undefined) return
  const total = counts.value.total
  if (total <= 0) return
  if (!isServerAllDoneReliable(appStore.currentDate)) return
  setCelebrateBaseline(userId, appStore.currentDate, isServerAllDone(appStore.currentDate))
}, { immediate: true })

const seenConfirmedOps = new Set<string>()
watch([() => queue.confirmedEvents, entries, () => queue.revision, () => celebrateBaselineTick.value], ([events]) => {
  const userId = auth.user?.id
  if (userId === undefined) return
  for (const event of events) {
    if (event.userId !== userId || seenConfirmedOps.has(event.operationId)) continue
    // 全勤状态还不可靠时不记入已消费，等可靠的服务器确认状态就绪后再判断边沿。
    const consumed = consumeConfirmedCelebration({
      userId,
      day: event.day,
      allDone: isServerAllDone(event.day),
      reliable: isServerAllDoneReliable(event.day),
      operationId: event.operationId,
      occurredAt: event.occurredAt,
    })
    if (consumed) seenConfirmedOps.add(event.operationId)
  }
}, { deep: true, immediate: true })
const habitCheckin = useHabitCheckin(
  (msg) => message.success({ key: 'habit-checkin', content: msg }),
  (msg) => { checkinError.value = msg },
  { isServerAllDone, isServerAllDoneReliable },
)
const queueAttention = computed(() => { void queue.revision; return queue.attention() })
const queueNotice = computed(() => queue.storageProblem || queue.notice)
/** 同步中或月份刷新期间仍接受点击并排队，不因上一条 pending 丢弃。 */
const checkinBlocked = computed(() => !habitsStore.hasMonthData(appStore.currentDate) && !entries.value)
function habitSyncing(habitId: string) {
  void queue.revision
  return queue.isSyncing(habitId, appStore.currentDate)
}

function toggle(habitId: string): void {
  const item = daysById.value.get(habitId)
  const habit = habitsStore.habits.find((row) => row.id === habitId)
  const derived = derivedById.value.get(habitId)
  if (!habit || !derived || item?.rule?.status !== 'active' || appStore.currentDate > businessDate()) return
  void habitCheckin.toggle({
    id: habitId, name: habit.name, date: appStore.currentDate,
    completed: Boolean(item.audit?.completed), derived,
  })
}

/* 总新建菜单 / 跨页新建：?create=1 打开新建表单；搜索 focus 时切回全部筛选 */
watch(() => route.query.create, (create) => {
  if (create === '1') openForm(undefined, null)
}, { immediate: true })
watch(focusId, (focus) => {
  if (focus) filter.value = 'all'
}, { immediate: true })

</script>

<template>
  <div class="habits">
    <header class="habits__intro">
      <p class="habits__intro-title">把日子，过成习惯</p>
      <p class="habits__intro-note">小事重复做，就是生活本身。今天实际完成 {{ counts.done }} / {{ counts.total }} 个，预期 {{ counts.exp }} 个<template v-if="counts.rest">，今天休息 {{ counts.rest }} 个（不进分母）</template><template v-if="counts.extra">，今日额外完成 {{ counts.extra }} 个</template>。</p>
    </header>
    <p v-if="checkinError" role="alert">{{ checkinError }}</p>
    <p v-if="queueNotice" role="alert">{{ queueNotice }}</p>
    <button v-if="queue.hasHeldSends()" type="button" @click="queue.retryHeld()">重新尝试发送</button>
    <ul v-if="queueAttention.length" role="status">
      <li v-for="op in queueAttention" :key="op.operationId">
        {{ op.day }} 的一条打卡{{ op.status === 'unknown' ? '结果待核对' : op.status === 'paused' ? '已暂停' : op.status === 'local_pending' ? '仅记在本机，尚未由服务器确认' : '没有保存' }}：{{ op.error || '后续操作已保留' }}
        <button v-if="op.status === 'unknown' || (op.status === 'paused' && op.pauseReason === 'baseline_unknown')" type="button" @click="queue.recheck(op.operationId)">重新核对</button>
      </li>
    </ul>
    <!-- 打卡确认只走 toast：页内状态行插入会把下方内容整体下推，看起来像重加载 -->
    <WriteRecoveryNotice
      v-if="habitsStore.writeRecovery"
      v-bind="habitsStore.writeRecovery"
      :busy="habitsStore.writing"
      @retry="habitsStore.retryWriteRecovery"
      @acknowledge="habitsStore.acknowledgeWriteRecovery"
    />
    <WriteRecoveryNotice
      v-if="habitsStore.createRecovery"
      v-bind="habitsStore.createRecovery"
      :busy="habitsStore.writing"
      @retry="habitsStore.retryCreateRecovery"
      @acknowledge="habitsStore.acknowledgeExpiredCreate"
    />
    <Teleport defer to="#workspace-actions">
      <button v-if="habitsStore.canRetryCreate" class="btn btn--primary habits__create" type="button"
        aria-label="恢复习惯创建" :disabled="createLocked" @click="openForm($event, null)">
        <BaseIcon :icon="icons.plus" />恢复习惯创建
      </button>
      <CreateMenu v-else label="新建习惯" aria-label="新增习惯" title="新建"
        button-class="btn btn--primary habits__create" :disabled="createLocked"
        :reco-pages="['habits']"
        :items="[
          { label: '新建习惯 — 每天重复的小事', action: () => openForm(undefined, null) },
          { label: '新建计划 — 某个时间要做的事', action: () => router.push({ path: '/plans', query: { create: '1' } }) },
        ]" />
    </Teleport>
    <div class="habits__metrics">
      <SectionCard title="今日打卡" class="habits__stat habits__overview">
        <div v-if="ready" class="habits__metric">
          <p class="habits__metric-value">{{ counts.done }} / {{ counts.total }}</p>
          <BaseProgress v-if="!modern && summary.rate !== null" :percent="summary.rate" label="当日习惯完成率" size="small" />
          <p class="habits__metric-note">
            实际完成算数，预期单独看 · 预期 {{ counts.exp }} 个<template v-if="counts.rest"> · 今天休息 {{ counts.rest }} 个（不进分母）</template><template v-if="counts.extra"> · 今日额外完成 {{ counts.extra }} 个</template>
          </p>
        </div>
        <DataLoadNotice v-else :error="loadError" loading-text="正在加载习惯…" @retry="habitsStore.loadMonth(appStore.currentDate)" />
      </SectionCard>
      <SectionCard v-if="ready" title="还差一点" class="habits__stat">
        <div class="habits__metric">
          <p class="habits__metric-value">{{ counts.left }} 项</p>
          <p class="habits__metric-note">
            还没打卡的（预期与休息不算在内）
          </p>
        </div>
      </SectionCard>
      <SectionCard v-if="ready" title="近 7 日完成率" class="habits__stat habits__stat--recent">
        <div class="habits__metric">
          <p v-if="recent" class="habits__metric-value">{{ recent.rate === null ? '—' : `${recent.rate}%` }}</p>
          <DataLoadNotice v-else :error="recentError" loading-text="正在加载七日汇总…" @retry="reloadRecent" />
          <p class="habits__metric-note">截至所选日，含所选日，按各日实际应做项汇总</p>
        </div>
      </SectionCard>
    </div>

    <p v-if="actionError" class="habits__error" role="alert">{{ actionError }}</p>
    <p v-if="ready && loadError" class="habits__error" role="alert">
      数据刷新失败，显示的是上次的数据，暂时不能打卡或编辑。{{ loadError }}
      <Button size="small" @click="habitsStore.loadMonth(appStore.currentDate)">重新读取</Button>
    </p>
    <BaseModal :open="formOpen" :title="scheduled ? '修改预约规则' : editingHabit ? '编辑习惯' : habitsStore.canRetryCreate ? '重新输入原习惯内容' : '新建习惯'"
      :width="560" :mask-closable="!habitsStore.writing" :keyboard="!habitsStore.writing" :closable="!habitsStore.writing"
      @update:open="!$event && closeForm()">
      <div v-if="formOpen" ref="formArea">
        <p v-if="formError" role="alert">{{ formError }}</p>
        <HabitFormCard embedded :mode="editingHabit ? 'edit' : 'create'" :habit="editingHabit"
          :scheduled="scheduled" :recovering="habitsStore.canRetryCreate" :disabled="formLocked"
          :completed-today="editingHabit ? Boolean(daysById.get(editingHabit.id)?.audit?.completed) : false"
          :deletable="canWriteF3"
          @submit="onFormSubmit" @cancel="closeForm" @delete="askDeleteFromForm" />
      </div>
    </BaseModal>

    <SectionCard v-if="!modern || appStore.currentDate !== today" title="回望与补记" class="habits__backfill">
      <template v-if="appStore.currentDate < today" #action><BaseBadge tone="success">历史日期</BaseBadge></template>
      <div class="habits__filters">
        <BaseDatePicker v-if="!modern" class="habits__work-date" label="打卡业务日期" :model-value="appStore.currentDate"
          required :max="today" @update:model-value="appStore.setCurrentDate" />
        <div v-else><strong>补记业务日</strong><p>{{ currentDateText }}</p></div>
        <span v-if="appStore.currentDate > today" role="status">未来日期不能打卡。</span>
        <template v-else-if="appStore.currentDate < today && entries">
          <BaseSelect show-label v-model="selectedBackfill" label="历史补记对象" :options="[
              { value: '', label: '请选择当时启用的习惯' }, ...canBackfill.map(item => ({ value: item.id, label: item.rule?.name ?? '' })),
            ]" />
          <Button type="primary" :disabled="checkinBlocked || !selectedBackfill" @click="toggle(selectedBackfill)">
            {{ daysById.get(selectedBackfill)?.audit?.completed ? '取消该日打卡' : '补记打卡' }}
          </Button>
        </template>
      </div>
      <DataLoadNotice v-if="!entries" :error="dayError" loading-text="正在加载当日打卡记录…" @retry="reloadDay" />
      <Button v-if="appStore.currentDate < today" class="habits__record-link" @click="recordsOpen = true">查看业务日期与记录时间</Button>
      <p v-if="modern" class="habits__metric-note">使用页头日期。可补记或取消当日打卡，规则按所选日期判断。</p>
    </SectionCard>
    <BaseModal v-model:open="recordsOpen" title="业务日期与记录时间" :width="560">
      <HabitDayDetails v-if="recordsOpen && entries" :date="appStore.currentDate" :items="entries" />
      <template #footer><Button @click="recordsOpen = false">关闭</Button></template>
    </BaseModal>

    <div class="habits__grid">
      <SectionCard :title="`${currentDateText} · 习惯清单`" aria-label="习惯清单" class="habits__list-panel">
        <template #action>
          <div class="habits__seg" role="group" aria-label="习惯状态筛选">
            <button v-for="option in filterOptions" :key="option.value" type="button"
              class="habits__seg-item" :class="{ 'habits__seg-item--active': filter === option.value }"
              :aria-pressed="filter === option.value" @click="filter = option.value">{{ option.label }}</button>
          </div>
        </template>
        <p class="habits__legend">
          <span class="habits__legend-chip habits__legend-chip--expected" aria-hidden="true" />空心虚线是预期、还没确认
          <span class="habits__legend-chip habits__legend-chip--actual" aria-hidden="true" />实心是已经实际打卡
        </p>
        <DataLoadNotice v-if="!definitions" :error="listError" loading-text="正在加载习惯规则…" @retry="reloadList" />
        <template v-else>
        <DataLoadNotice v-if="modern && appStore.currentDate === today && !entries" :error="dayError"
          loading-text="正在加载当日打卡记录…" @retry="reloadDay" />
        <HabitEmptyScene v-if="habitSceneState" :state="habitSceneState" :size="211" variant="strip"
          :date="appStore.currentDate" :heading="habitSceneHeading" :replay="doneReplay"
          @create="openForm(undefined, null)" />
        <ul v-if="mainHabits.length" class="habits__list">
          <li v-for="habit in mainHabits" :key="habit.id" class="habit-row"
            :data-search-target="`habits:${habit.id}`"
            :class="{ 'habit-row--done': daysById.get(habit.id)?.audit?.completed, 'habit-row--focus': habit.id === focusId }">
            <HabitIconTile :icon="itemSettings('habit', habit.id).icon" :size="40" />
            <span class="habit-row__body" :title="`${habit.name} · ${derivedById.get(habit.id)?.meta ?? ''}`">
              <span class="habit-row__name-line">
                <span class="habit-row__name">{{ displayName(habit) }}</span>
                <span class="habit-row__streak">{{ derivedById.get(habit.id)?.streakText }}</span>
              </span>
              <span :id="habit.note ? `habit-note-${habit.id}` : undefined" class="habit-row__note">
                {{ derivedById.get(habit.id)?.meta || habitFrequency(habit.current_rule) }}
                <template v-if="habit.status !== 'active'"> · {{ habitStatuses[habit.status] }}</template>
                <template v-if="habit.scheduled_rule"> · 已预约 {{ habit.scheduled_rule.effective_from }} 生效<template v-if="habit.scheduled_rule.name !== habit.name">（原名「{{ habit.name }}」）</template></template>
              </span>
            </span>
            <span class="habit-row__week" role="img"
              :aria-label="`近七日打卡：${weekByHabit.get(habit.id)?.map((cell) => cell.label).join('；')}`">
              <span v-for="cell in weekByHabit.get(habit.id)" :key="cell.date" class="habit-row__cell"
                :class="[`habit-row__cell--${cell.state}`, { 'habit-row__cell--today': cell.date === appStore.currentDate }]"
                :title="cell.label" aria-hidden="true">{{ cell.weekday }}</span>
            </span>
            <span class="habit-row__status">
              <BaseBadge v-if="!entries">{{ dayError ? '打卡状态未知' : '正在读取打卡状态' }}</BaseBadge>
              <span v-else class="habit-row__tag" :class="`habit-row__tag--${derivedById.get(habit.id)?.state}`">
                {{ STATE_TAGS[derivedById.get(habit.id)?.state ?? 'none'] }}
              </span>
            </span>
            <div class="habit-row__actions">
              <Button v-if="habit.current_rule && habit.status !== 'archived'" type="text" size="small"
                :aria-label="`编辑 ${habit.name}`" title="编辑（频率、预期与打卡标记在高级设置里）"
                :disabled="locked" @click="openForm($event, habit)">✎<span class="habit-row__edit-label"> 编辑</span></Button>
              <Dropdown v-if="modern" :trigger="['click']" placement="bottomRight">
                <Button size="small" :aria-label="`更多操作 ${habit.name}`">高级设置</Button>
                <template #overlay>
                  <Menu>
                    <MenuItem key="manage" @click="openManagement(habit.id)">查看记录与规则</MenuItem>
                  </Menu>
                </template>
              </Dropdown>
              <Button v-else size="small" :aria-label="`管理 ${habit.name}`" @click="openManagement(habit.id)">高级设置</Button>
            </div>
            <button
              class="habit-row__toggle"
              :class="{
                'habit-row__toggle--expected': derivedById.get(habit.id)?.state === 'expected',
                'habit-row__toggle--rest': derivedById.get(habit.id)?.state === 'rest',
              }"
              type="button"
              :aria-label="`打卡 ${habit.name}`"
              :aria-pressed="entries ? Boolean(daysById.get(habit.id)?.audit?.completed) : undefined"
              :aria-describedby="habit.note ? `habit-note-${habit.id}` : undefined"
              :title="derivedById.get(habit.id)?.state === 'expected' ? '预期完成，点一下确认实际完成'
                : daysById.get(habit.id)?.audit?.completed ? '已完成，点一下撤销'
                : itemSettings('habit', habit.id).habit_type === 'amount' ? '点一下直接打卡成功记满，量可在编辑里改' : '点一下打卡'"
              :disabled="checkinBlocked || appStore.currentDate > today || daysById.get(habit.id)?.rule?.status !== 'active'"
              @click="toggle(habit.id)"
            >
              <BaseIcon :icon="icons.check" :size="18" />
              <span v-if="derivedById.get(habit.id)?.state === 'partial'
                && itemSettings('habit', habit.id).frequency.type === 'daily'
                && itemSettings('habit', habit.id).frequency.n > 1"
                class="habit-row__plus" aria-hidden="true">+</span>
            </button>
            <span v-if="habitSyncing(habit.id)" role="status">同步中</span>
          </li>
        </ul>
        <EmptyState v-else-if="!habitSceneState" :title="!sceneFilter ? '没有符合条件的习惯' : appStore.currentDate > today ? '未来日期还没有习惯' : '这一天没有习惯记录'" />
        <section v-if="showRest" class="rest-sec" aria-label="今天可休息">
          <h3>今天可休息<span class="rest-sec__count">{{ restHabits.length }} 个</span></h3>
          <p class="rest-sec__note">有些不用天天做的记录就在这里显示咯</p>
          <div class="rest-grid">
            <div v-for="habit in restHabits" :key="habit.id" class="rest-card"
              :data-search-target="`habits:${habit.id}`"
              :class="{ 'habit-row--focus': habit.id === focusId }">
              <HabitIconTile :icon="itemSettings('habit', habit.id).icon" :size="34" />
              <span class="rest-card__body" :title="`${habit.name} · ${derivedById.get(habit.id)?.meta ?? ''}`">
                <span class="rest-card__name">{{ displayName(habit) }}</span>
                <span class="rest-card__meta">{{ derivedById.get(habit.id)?.meta }}</span>
              </span>
              <span class="habit-row__tag" :class="`habit-row__tag--${derivedById.get(habit.id)?.state}`">
                {{ STATE_TAGS[derivedById.get(habit.id)?.state ?? 'rest'] }}
              </span>
              <Button v-if="habit.current_rule" type="text" size="small" class="rest-card__edit"
                :aria-label="`编辑 ${habit.name}`" :disabled="locked" @click="openForm($event, habit)">
                ✎<span class="habit-row__edit-label"> 编辑</span>
              </Button>
              <button class="habit-row__toggle habit-row__toggle--rest" type="button"
                :aria-label="`打卡 ${habit.name}`"
                :aria-pressed="Boolean(daysById.get(habit.id)?.audit?.completed)"
                :title="daysById.get(habit.id)?.audit?.completed
                  ? '已记今日额外完成，点一下取消' : '今天可休息，做了也能打卡，记今日额外完成'"
                :disabled="checkinBlocked || appStore.currentDate > today || daysById.get(habit.id)?.rule?.status !== 'active'"
                @click="toggle(habit.id)">
                <BaseIcon :icon="icons.check" :size="18" />
              </button>
            </div>
          </div>
        </section>
        <p class="habits__foot-note">点右侧大勾直接打卡成功、不弹窗：持续量记满目标，实际量不对点行进编辑改「今日完成量」；一步到位点勾完成，每日多次逐次记。频率（每日 / 每周 / 每月 / 自定义间隔）、预期档位和打卡标记都在编辑的「高级设置」里，卡片上不留误触点。休息日不算未完成、不进完成率分母，真做了点勾记今日额外完成；每周 / 每月配额只认实际记录，配额没满时今天没打也计入分母。统计以实际完成为准，预期只作辅助参考。</p>
        </template>
      </SectionCard>

      <aside class="habits__aside" aria-label="习惯辅助信息">
        <SectionCard v-if="ready" title="近一周完成情况">
          <HabitWeekChart :days="recentDays" :selected-date="appStore.currentDate" />
        </SectionCard>
        <SectionCard title="打卡摘要">
          <p v-if="ready" class="habit-summary__daily">实际完成 {{ counts.done }} / {{ counts.total }} · 预期 {{ counts.exp }} · 还没打卡 {{ counts.left }}<template v-if="counts.rest"> · 休息 {{ counts.rest }}</template><template v-if="counts.extra"> · 额外完成 {{ counts.extra }}</template></p>
          <HabitWeeklyProgress v-if="weekly" :segments="weekly" />
          <DataLoadNotice v-else :error="weekError" loading-text="正在加载每周进度…" @retry="reloadWeek" />
          <p v-if="leadingHabit" class="habits__metric-note">{{ leadingHabit.name }} · 连续 {{ leadingHabit.streak }} 天</p>
        </SectionCard>
      </aside>
    </div>

    <DeleteImpactDialog v-if="deletion" :item="deletion" mode="delete" @close="deletion = undefined" />
    <HabitManagement v-if="manageId" :id="manageId" :open="manageOpen"
      :receipt="manageId ? queue.lastReceipt(manageId, appStore.currentDate) : undefined"
      @close="manageOpen = false" @after-close="finishManagement" @edit="editAfterManagement" />

  </div>
</template>

<style scoped>
.habits, .habits__aside { display: grid; gap: 16px; font-size: 14.5px; }
.habits__intro { display: grid; gap: 2px; padding: 2px 2px 0; }
.habits__intro-title {
  font-family: 'Songti SC', 'STSong', 'SimSun', serif; font-size: 24px; font-weight: 700;
  letter-spacing: .04em; color: var(--color-text);
}
.habits__intro-note { color: var(--color-text-secondary); font-size: 13px; }
.habits__legend {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px;
  margin-bottom: 12px; color: var(--color-text-secondary); font-size: 12.5px;
}
.habits__legend-chip { width: 14px; height: 14px; border-radius: 50%; flex: none; }
.habits__legend-chip--expected { border: 1.5px dashed var(--color-primary); background: transparent; }
.habits__legend-chip--actual { border: 1.5px solid var(--color-primary); background: var(--color-primary); }
.habit-row__streak {
  justify-self: start; padding: 1px 9px; border-radius: var(--radius-pill);
  background: var(--color-amber-soft); color: var(--color-amber-deep);
  font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums;
}
.habit-row__tag {
  display: inline-block; padding: 2px 11px; border-radius: var(--radius-pill);
  font-size: 12px; font-weight: 600; white-space: nowrap;
}
.habit-row__tag--expected {
  border: 1.5px dashed var(--color-primary); background: transparent; color: var(--color-primary-deep);
}
.habit-row__tag--actual {
  border: 1.5px solid var(--color-primary); background: var(--color-primary); color: var(--color-on-primary);
}
.habit-row__tag--off {
  border: 1px solid var(--color-line); background: var(--color-surface-3); color: var(--color-text-secondary);
}
.habits__filters { display: flex; flex-wrap: wrap; align-items: end; gap: var(--space-3); }
.habits__filters label { display: grid; gap: var(--space-1); min-width: 0; }
.habits__metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.habits__metrics > :only-child { grid-column: 1 / -1; }

/* 模拟器卡片规格 */
.habits :deep(.panel) {
  padding: 18px; background: var(--color-surface);
  border: 1px solid var(--color-line-soft); border-radius: 18px;
  box-shadow: 0 2px 10px rgba(16, 24, 40, 0.05);
}
.habits :deep(.panel-head) { margin-bottom: 12px; flex-wrap: wrap; }
.habits :deep(.panel-title) { font-family: 'Songti SC', 'STSong', 'SimSun', serif; font-size: 16px; font-weight: 700; letter-spacing: .02em; }
.habits__create { min-width: 148px; min-height: 40px; }
.habits__stat { min-height: 112px; }
.habits__stat :deep(.panel-title) { color: var(--color-text-secondary); font-size: 13px; font-weight: 500; }
.habits__backfill :deep(.panel-head) { justify-content: flex-start; gap: 16px; }
.habits__filters > div { min-width: 178px; }
.habits__work-date, .habits__filters .base-select { width: 225px; }
.habits__record-link { margin-block: 8px; }
.habit-summary__daily { color: var(--color-text-secondary); font-weight: 600; margin-bottom: 8px; }
.habits__metric { min-width: 0; display: grid; align-content: start; gap: 4px; }
.habits__metric-note, .habit-row__note { color: var(--color-text-secondary); font-size: 12.5px; }
.habits__metric-value {
  color: var(--color-primary-deep); font-size: 30px; font-weight: 700;
  line-height: 1.15; font-variant-numeric: tabular-nums;
}
.habits__stat--recent .habits__metric-value { color: var(--color-blue-deep); }
.habits__grid {
  display: grid; grid-template-columns: minmax(0, 1fr) 340px;
  align-items: start; gap: 16px;
}

/* seg 筛选 */
.habits__seg {
  display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 3px;
  border: 1px solid var(--color-line); border-radius: var(--radius-pill);
  background: var(--color-surface-3);
}
.habits__seg-item {
  padding: 5px 14px; border: 0; border-radius: var(--radius-pill);
  background: transparent; color: var(--color-text-secondary);
  font: inherit; font-size: 13px; cursor: pointer;
  transition: background var(--motion-fast) var(--motion-ease), color var(--motion-fast) var(--motion-ease);
}
.habits__seg-item:hover { color: var(--color-text); }
.habits__seg-item--active {
  background: var(--color-surface); color: var(--color-primary-deep);
  font-weight: 600; box-shadow: 0 1px 3px rgba(16, 24, 40, 0.10);
}
.habits__seg-item:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 1px; }

/* 整卡行 */
.habits__list { padding: 0; margin: 0; list-style: none; display: grid; gap: 10px; }
.habit-row {
  display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
  padding: 14px 16px;
  border: 1px solid var(--color-line-soft); border-radius: var(--radius-row);
  background: var(--color-surface);
  transition: border-color var(--motion-fast) var(--motion-ease), background var(--motion-fast) var(--motion-ease);
}
.habit-row:hover { border-color: var(--color-primary-border); }
.habit-row--done { background: var(--color-completed-surface); }
.habit-row--focus { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.habit-row__tile {
  display: grid; place-items: center; flex: 0 0 40px; width: 40px; height: 40px;
  border-radius: 12px; background: var(--color-primary-soft); color: var(--color-primary-deep);
  font-size: 16px; font-weight: 700;
}
.habit-row__body { display: grid; gap: 2px; flex: 1 1 160px; min-width: 0; overflow-wrap: anywhere; }
.habit-row__name { font-size: 15px; font-weight: 600; }
.habit-row--done .habit-row__name { color: var(--color-text-secondary); }
.habit-row__week { display: inline-flex; gap: 4px; flex-shrink: 0; }
.habit-row__cell {
  display: grid; place-items: center; width: 22px; height: 22px;
  border-radius: 7px; font-size: 11px; line-height: 1;
  border: 1px solid var(--color-line); color: var(--color-text-muted);
  background: var(--color-surface);
}
.habit-row__cell--done { background: var(--color-primary); border-color: var(--color-primary); color: var(--color-on-primary); font-weight: 600; }
.habit-row__cell--todo {
  border: 1.5px dashed var(--color-primary); background: transparent; color: var(--color-primary-deep);
}
.habit-row__cell--none { border-style: dashed; background: var(--color-surface-2); opacity: .65; }
.habit-row__cell--today { outline: 1.5px solid var(--color-primary-border); outline-offset: 1px; }
.habit-row__status { flex-shrink: 0; }
.habit-row__toggle {
  display: grid; place-items: center; flex: 0 0 36px; width: 36px; height: 36px;
  padding: 0; border-radius: 50%;
  border: 1.5px solid var(--color-line-strong);
  background: var(--color-surface); color: var(--color-on-primary); cursor: pointer;
  transition: border-color var(--motion-fast) var(--motion-ease), background var(--motion-fast) var(--motion-ease);
}
.habit-row__toggle:not(:disabled):hover { border-color: var(--color-primary); }
.habit-row__toggle[aria-pressed='true'] { background: var(--color-success); border-color: var(--color-success); }
.habit-row__toggle:disabled { cursor: default; opacity: 0.82; }
.habit-row__toggle:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.habit-row__actions { display: flex; gap: 2px; flex-shrink: 0; }
.habit-row__actions .ant-btn { min-height: 32px; color: var(--color-text-secondary); font-size: 13px; }
.habit-row__actions .ant-btn:disabled { color: var(--color-text-muted); }
.habits__metric-note { overflow-wrap: anywhere; }
.habits__error { color: var(--color-danger-deep); }

@media (max-width: 1100px) {
  .habit-row__week { order: 5; flex-basis: 100%; padding-inline-start: 54px; }
}
@media (max-width: 900px) { .habits__grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 1000px) {
  .habits__metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .habits__overview { grid-column: 1 / -1; }
}
@media (max-width: 640px) {
  .habit-row { gap: 10px; padding: 12px; }
  .habit-row__week { padding-inline-start: 50px; }
}

/* 2026-12-20 同步：防拉伸行 / 休息灰卡 / 状态标签 / 大勾 */
.habits__list-panel { container-type: inline-size; }
.habit-row {
  display: grid; grid-template-columns: 40px minmax(0, 1fr) auto auto auto auto;
  align-items: center; gap: 12px; flex-wrap: nowrap;
}
.habit-row__body { display: grid; gap: 1px; min-width: 0; }
.habit-row__name-line {
  display: flex; align-items: center; gap: 8px; min-width: 0;
  line-height: 22px; min-height: 22px;
}
.habit-row__name {
  flex: 0 1 auto; min-width: 0; max-width: min(62%, 15em);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 22px;
}
.habit-row__streak {
  flex: 0 0 auto; line-height: 22px; padding: 0 9px;
}
.habit-row__note {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 18px;
}
.habit-row__week, .habit-row__status, .habit-row__actions { flex: 0 0 auto; }
.habit-row__tag { line-height: 18px; }
.habit-row__tag--done, .habit-row__tag--extra {
  border: 1.5px solid var(--color-primary); background: var(--color-primary); color: var(--color-on-primary);
}
.habit-row__tag--extra { background: var(--color-amber-soft); border-color: var(--color-amber); color: var(--color-amber-deep); }
.habit-row__tag--expected {
  border: 1.5px dashed var(--color-primary); background: transparent; color: var(--color-primary-deep);
}
.habit-row__tag--rest, .habit-row__tag--none, .habit-row__tag--skipped {
  border: 1px dashed var(--color-line-strong); background: var(--color-surface-3); color: var(--color-text-secondary);
}
.habit-row__tag--missed {
  border: 1px solid var(--color-danger); background: var(--color-danger-soft); color: var(--color-danger-deep);
}
.habit-row__tag--partial {
  border: 1px solid var(--color-blue); background: var(--color-blue-soft); color: var(--color-blue-deep);
}
.habit-row__toggle {
  position: relative; flex: 0 0 44px; width: 44px; height: 44px;
  color: var(--color-text-muted);
}
.habit-row__toggle[aria-pressed='true'] { color: var(--color-on-primary); }
.habit-row__toggle--expected {
  border-style: dashed; border-color: var(--color-primary); color: var(--color-primary);
  background: transparent;
}
.habit-row__toggle--rest {
  border-style: dashed; color: var(--color-text-muted); background: var(--color-surface-3);
}
.habit-row__toggle--rest:hover:not(:disabled) { border-color: var(--color-primary); color: var(--color-primary-deep); }
.habit-row__plus {
  position: absolute; right: -3px; top: -3px; width: 16px; height: 16px;
  border-radius: 50%; background: var(--color-amber); color: #fff;
  font-size: 12px; line-height: 16px; font-weight: 700; text-align: center;
}
.rest-sec { margin-top: 16px; container-type: inline-size; }
.rest-sec h3 { font-size: 15px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
.rest-sec__count {
  font-size: 12px; color: var(--color-text-secondary); background: var(--color-surface-3);
  border: 1px solid var(--color-line); border-radius: 999px; padding: 2px 9px; font-weight: 600;
}
.rest-sec__note { color: var(--color-text-muted); font-size: 12.5px; margin: 4px 0 12px; }
.rest-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr)); gap: 12px;
}
.rest-card {
  display: grid; grid-template-columns: 34px minmax(0, 1fr) auto auto auto;
  align-items: center; gap: 11px;
  background: var(--color-surface-3); border: 1px solid var(--color-line);
  border-radius: 14px; padding: 12px 14px; opacity: .92;
}
.rest-card .habit-tile { filter: grayscale(.35); }
.rest-card__body { display: grid; min-width: 0; }
.rest-card__name, .rest-card__meta {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.rest-card__name { font-weight: 600; color: var(--color-text-secondary); line-height: 22px; }
.rest-card__meta { font-size: 12.5px; color: var(--color-text-muted); line-height: 18px; }
.rest-card .habit-row__tag, .rest-card__edit { flex: 0 0 auto; white-space: nowrap; }
.habits__foot-note { margin-top: 14px; color: var(--color-text-secondary); font-size: 12.5px; line-height: 1.7; }
@container (max-width: 760px) {
  .habit-row__week { display: none; }
  .habit-row { grid-template-columns: 40px minmax(0, 1fr) auto auto auto; }
}
@container (max-width: 560px) {
  .habit-row__edit-label { display: none; }
}
@container (max-width: 400px) {
  /* 操作入口留在行内时会把名称挤成 0 宽并撑出横向溢出。窄容器改为两行：名称独占中间列。 */
  .habit-row {
    gap: 8px 10px;
    grid-template-columns: 36px minmax(0, 1fr) auto;
    grid-template-areas:
      "icon body toggle"
      "icon status actions";
  }
  .habit-row > .habit-tile { grid-area: icon; align-self: start; }
  .habit-row__body { grid-area: body; }
  .habit-row__toggle { grid-area: toggle; }
  .habit-row__status { grid-area: status; justify-self: start; }
  .habit-row__actions { grid-area: actions; display: flex; justify-self: end; }
  .habit-row__name { max-width: 100%; flex: 1 1 auto; }
  .habit-row__name-line { gap: 6px; flex-wrap: wrap; }
  .rest-card .habit-row__tag { padding: 2px 6px; }
}
@container (max-width: 330px) {
  /* 窄屏仍保留编辑/高级设置入口；操作已是图标按钮，不再整组隐藏。 */
  .habit-row { gap: 8px; }
  .habit-row__actions { display: flex; }
  .rest-card {
    grid-template-columns: 30px minmax(0, 1fr) auto;
    grid-template-areas:
      "icon body edit"
      "icon tag edit";
  }
  .rest-card > .habit-tile { grid-area: icon; }
  .rest-card__body { grid-area: body; }
  .rest-card .habit-row__tag { grid-area: tag; justify-self: start; }
  .rest-card__edit { grid-area: edit; display: inline-flex; }
}
</style>
