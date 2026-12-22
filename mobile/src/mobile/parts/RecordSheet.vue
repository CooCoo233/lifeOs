<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import CalendarSheet from '@/mobile/parts/CalendarSheet.vue'
import TimeSheet from '@/mobile/parts/TimeSheet.vue'
import OptionSheet from '@/mobile/parts/OptionSheet.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import { habitIconList, isHabitIcon } from '@/mobile/icons'
import { canWriteF3, f3Mode } from '@/config/api'
import { planningApi } from '@/utils/planningApi'
import { addMonths, businessDate, getMonthDays, getWeekday, parseDateString } from '@/utils/date'
import { useGoalsStore } from '@/stores/goals'
import { useHabitsStore } from '@/stores/habits'
import {
  convertItem, recordTodayAmount, removeEntity, saveCoreTask, saveGoalDraft, saveHabitDraft,
  saveLegacyTask, saveLongPlan, saveMilestone, savePlanDraft, setDayMark,
} from '@/mobile/actions'
import { hasItemSettings, itemSettings, saveDisplayName } from '@/mobile/profile'
import { daysBetween, extendPlanEnd, planRemaining, remainingDays, renewStage, round2, stageEnd, stepTarget } from '@/mobile/logic'
import { reportError, showUndo } from '@/mobile/feedback'
import { clearDraft, loadScopedDraft, syncScopedDraft } from '@/utils/localDraft'
import { useAuthStore } from '@/stores/auth'
import type { GoalResource, MilestoneResource, PlanResource } from '@/types/planning'
import type { TaskResourceV2 } from '@/types/taskV2'
import { normalizeFrequency, type ExpectMode, type FrequencySetting, type HabitType, type ItemKind, type ItemSettings, type PlanItem, type Task } from '@/types'

const props = defineProps<{
  kind: 'habit' | 'plan' | 'task' | 'goal' | 'long' | 'milestone' | 'profile'
  title: string
  date: string
  habitId?: string
  plan?: PlanItem
  task?: Task
  coreTask?: TaskResourceV2
  goal?: GoalResource
  longPlan?: PlanResource
  milestone?: MilestoneResource
  goalId?: string
  serverName?: string
  icon?: string
  remind?: string
}>()
const emit = defineEmits<{ close: []; done: [state: 'queued' | 'synced' | 'local'] }>()

const router = useRouter()
const today = businessDate()
const kindLabels: Record<ItemKind, string> = { habit: '习惯', plan: '计划', task: '任务' }
const kindRoutes: Record<ItemKind, string> = { habit: 'habits', plan: 'plans', task: 'tasks' }
const unitChips = ['次', '个', '杯', '页', '分钟', '千米', '千卡']

const name = ref('')
const note = ref('')
const time = ref('')
const due = ref('')
const priority = ref<'high' | 'medium' | 'low'>('medium')
/* 习惯类型与频率：一步到位 / 持续量在台面二选一，频率四档只在高级设置。 */
const habitType = ref<HabitType>('one_step')
const freqType = ref<FrequencySetting['type']>('daily')
const freqCount = ref(1)
const intervalDays = ref(2)
const amountTarget = ref(1)
const todayAmount = ref(1)
const todayAmountDirty = ref(false)
const dayMark = ref<'none' | 'missed' | 'skipped'>('none')
const icon = ref('star')
const remind = ref('20:00')
const planKind = ref<'staged' | 'ongoing' | 'temporary'>('staged')
const start = ref(props.date)
const end = ref('')
const goalLink = ref('')
const iconsOpen = ref(false)
const picker = ref<'planTime' | 'remind' | 'due' | 'start' | 'end' | 'goal' | 'planStart' | ''>('')
const busy = ref(false)
const error = ref('')
const confirmDelete = ref(false)
const goals = ref<GoalResource[]>([])

/* 类型转换与高级设置（习惯 / 计划 / 任务同层） */
const targetKind = ref<ItemKind>('habit')
const advancedOpen = ref(false)
const expectMode = ref<ExpectMode>('manual')
const stageStart = ref(today)
const stageDays = ref(7)
const stageCustom = ref(false)
const skipDates = ref<string[]>([])
const multi = ref(false)
const dailyTarget = ref(1)
const unit = ref('次')
const planStart = ref(props.date)
const planDays = ref(7)
const planCustom = ref(false)
const planUnlimited = ref(false)
const loadedSettings = ref<ItemSettings | null>(null)
const planReturnChoice = ref<'extend7' | 'extend21' | 'extend30' | 'unlimited' | 'keep' | ''>('')
const skipCursor = ref(props.date)
const renewedNote = ref('')

const modern = f3Mode !== 'legacy'
const iconRows = computed(() => iconsOpen.value ? habitIconList : habitIconList.slice(0, 8))
const nameLabel = computed(() => props.kind === 'profile' ? '昵称' : '名称')
const isTrio = computed(() => props.kind === 'habit' || props.kind === 'plan' || props.kind === 'task')
const originalKind = computed<ItemKind>(() => (isTrio.value ? props.kind as ItemKind : 'habit'))
const originalId = computed(() => props.habitId || props.plan?.id || props.task?.id || props.coreTask?.id || '')
const converting = computed(() => isTrio.value && Boolean(originalId.value) && targetKind.value !== originalKind.value)
const stageEndDate = computed(() => stageEnd(stageStart.value, stageDays.value))
const stageRemaining = computed(() => remainingDays(stageEndDate.value, today))
const advancedSummary = computed(() => {
  const label = expectMode.value === 'stage' ? '阶段预期' : expectMode.value === 'long' ? '长期预期' : '手动打卡'
  return expectMode.value === 'stage' ? `打卡方式：${label} · 还剩 ${stageRemaining.value} 天` : `打卡方式：${label}`
})
const planEndDate = computed(() => (planUnlimited.value ? null : stageEnd(planStart.value, planDays.value)))
/* 转回计划时原期限的剩余情况：还剩天数直接提示，已结束必须由用户选择。 */
const returnPlanRemaining = computed(() => {
  if (!converting.value || targetKind.value !== 'plan' || !loadedSettings.value?.planEnd) return null
  return planRemaining(loadedSettings.value.planEnd, today)
})
const skipMonthDays = computed(() => {
  const parsed = parseDateString(skipCursor.value)
  return getMonthDays(parsed.getUTCFullYear(), parsed.getUTCMonth())
})
const skipBlanks = computed(() => (getWeekday(skipMonthDays.value[0]) + 6) % 7)
const skipMonthLabel = computed(() => `${skipCursor.value.slice(0, 4)} 年 ${Number(skipCursor.value.slice(5, 7))} 月`)
const freqLimits = computed(() => freqType.value === 'weekly' ? 7 : freqType.value === 'monthly' ? 31 : 3)
const showTodayAmount = computed(() => targetKind.value === 'habit' && habitType.value === 'continuous'
  && Boolean(originalId.value) && originalKind.value === 'habit' && props.date <= today)
/* 底部主按钮与网页统一：新建习惯/计划/任务，编辑保存。 */
const saveLabel = computed(() => isTrio.value && !originalId.value
  ? `新建${kindLabels[targetKind.value]}` : '保存')
const saveDisabled = computed(() => busy.value
  || (targetKind.value === 'habit' && habitType.value === 'continuous' && !unit.value.trim()))

/* 本地草稿：误关（点外部/下滑关闭）重开恢复，保存成功清掉。键带账号；
 * 与基线相同不存（打开即关不产生草稿）；今日完成量与打卡标记是当天值，
 * 不进草稿，跨天或基线变化时整份草稿丢弃。 */
const auth = useAuthStore()
const legacyDraftKey = computed(() => {
  const id = props.habitId || props.plan?.id || props.task?.id || props.coreTask?.id || props.goal?.id || props.longPlan?.id || props.milestone?.id
  return id ? `mobile:${props.kind}:edit:${id}` : `mobile:${props.kind}:create:${props.goalId ?? ''}`
})
const draftKey = computed(() => `u${auth.user?.id ?? 0}:${legacyDraftKey.value}`)
const draftRestored = ref(false)
let draftBaseline: ReturnType<typeof snapshot> | undefined
let initialToday: { amount: number; mark: typeof dayMark.value } | undefined
let draftReady = false
let draftToken = 0
function snapshot() {
  return { name: name.value, note: note.value, time: time.value, due: due.value, priority: priority.value,
    habitType: habitType.value, freqType: freqType.value, freqCount: freqCount.value, intervalDays: intervalDays.value,
    amountTarget: amountTarget.value, icon: icon.value, remind: remind.value, planKind: planKind.value, start: start.value,
    end: end.value, goalLink: goalLink.value, targetKind: targetKind.value, expectMode: expectMode.value,
    stageStart: stageStart.value, stageDays: stageDays.value, stageCustom: stageCustom.value,
    skipDates: [...skipDates.value], multi: multi.value, dailyTarget: dailyTarget.value, unit: unit.value,
    planStart: planStart.value, planDays: planDays.value, planCustom: planCustom.value, planUnlimited: planUnlimited.value }
}
function applySnapshot(v: ReturnType<typeof snapshot>) {
  name.value = v.name; note.value = v.note; time.value = v.time; due.value = v.due; priority.value = v.priority
  habitType.value = v.habitType; freqType.value = v.freqType; freqCount.value = v.freqCount; intervalDays.value = v.intervalDays
  amountTarget.value = v.amountTarget; icon.value = v.icon; remind.value = v.remind; planKind.value = v.planKind
  start.value = v.start; end.value = v.end; goalLink.value = v.goalLink; targetKind.value = v.targetKind
  expectMode.value = v.expectMode; stageStart.value = v.stageStart; stageDays.value = v.stageDays; stageCustom.value = v.stageCustom
  skipDates.value = [...v.skipDates]; multi.value = v.multi; dailyTarget.value = v.dailyTarget; unit.value = v.unit
  planStart.value = v.planStart; planDays.value = v.planDays; planCustom.value = v.planCustom; planUnlimited.value = v.planUnlimited
}
function discardDraft() {
  clearDraft(draftKey.value); draftRestored.value = false
  if (draftBaseline) applySnapshot(draftBaseline)
  if (initialToday) {
    todayAmount.value = initialToday.amount; todayAmountDirty.value = false; dayMark.value = initialToday.mark
  }
}
watch(snapshot, (v) => {
  if (draftReady && draftBaseline && props.kind !== 'profile') {
    syncScopedDraft(draftKey.value, v, draftBaseline, businessDate())
  }
}, { deep: true })

onBeforeUnmount(() => { draftToken += 1 })

watch(
  () => [props.kind, props.habitId, props.plan?.id, props.task?.id, props.coreTask?.id, props.goal?.id, props.longPlan?.id, props.milestone?.id, auth.user?.id],
  reset,
  { immediate: true },
)

function applySettings(settings: ItemSettings) {
  loadedSettings.value = settings
  expectMode.value = settings.expectMode
  stageStart.value = settings.stageStart || today
  stageDays.value = settings.stageDays || 7
  stageCustom.value = ![7, 21, 30].includes(stageDays.value)
  skipDates.value = [...settings.skipDates]
  multi.value = settings.multi
  dailyTarget.value = settings.dailyTarget || 1
  unit.value = settings.unit || '次'
  habitType.value = settings.habitType
  freqType.value = settings.frequency.type
  freqCount.value = settings.frequency.count
  intervalDays.value = settings.frequency.interval_days ?? 2
  amountTarget.value = settings.amountTarget || (settings.habitType === 'continuous' ? settings.dailyTarget || 1 : 1)
  /* 今日完成量：今天真记过量显示真量；没记过按目标量预填（预填不落账）。 */
  const recorded = settings.progress[props.date]
  todayAmount.value = recorded !== undefined ? recorded : amountTarget.value
  todayAmountDirty.value = false
  dayMark.value = settings.marks[props.date] ?? (settings.skipDates.includes(props.date) ? 'skipped' : 'none')
  remind.value = settings.remind
  icon.value = isHabitIcon(settings.icon) ? settings.icon : 'star'
  planStart.value = settings.planStart || props.plan?.date || props.date
  if (settings.planEnd === null) {
    planUnlimited.value = true
  } else if (settings.planEnd) {
    planUnlimited.value = false
    planDays.value = Math.max(1, daysBetween(planStart.value, settings.planEnd) + 1)
    planCustom.value = ![7, 21, 30].includes(planDays.value)
  } else {
    planUnlimited.value = false
    planDays.value = 7
    planCustom.value = false
  }
}

function reset() {
  const token = ++draftToken
  draftReady = false
  draftRestored.value = false
  targetKind.value = isTrio.value ? props.kind as ItemKind : 'habit'
  advancedOpen.value = false
  planReturnChoice.value = ''
  renewedNote.value = ''
  skipCursor.value = props.date
  const settings = isTrio.value
    ? itemSettings(originalKind.value, originalId.value)
    : itemSettings('habit', '')
  applySettings(settings)
  name.value = props.plan?.title || props.task?.title || props.coreTask?.title || props.goal?.name || props.longPlan?.name || props.milestone?.name || props.serverName || ''
  note.value = props.task?.note || props.coreTask?.note || props.goal?.description || props.longPlan?.description || props.milestone?.description || settings.note || ''
  time.value = props.plan?.time || ''
  due.value = props.task?.due || props.coreTask?.due || props.goal?.target_date || props.milestone?.expected_on || ''
  priority.value = props.task?.priority || props.coreTask?.priority || 'medium'
  if (props.icon && isHabitIcon(props.icon) && !originalId.value) icon.value = props.icon
  iconsOpen.value = habitIconList.findIndex((item) => item.id === icon.value) > 7
  start.value = props.longPlan?.start_date || props.date
  end.value = props.longPlan?.end_date || ''
  planKind.value = props.longPlan?.kind || 'staged'
  error.value = ''
  confirmDelete.value = false
  /* 习惯名称/备注要异步回填：等回填完再定基线和读草稿，
   * 否则回填本身会被当成改动存成草稿，草稿基线也对不上。 */
  const finishDraft = () => {
    if (token !== draftToken) return
    clearDraft(legacyDraftKey.value)
    draftBaseline = snapshot()
    initialToday = { amount: todayAmount.value, mark: dayMark.value }
    const savedDraft = props.kind !== 'profile'
      ? loadScopedDraft(draftKey.value, draftBaseline, businessDate()) : undefined
    draftRestored.value = Boolean(savedDraft)
    if (savedDraft) applySnapshot(savedDraft)
    draftReady = true
  }
  if (props.kind === 'habit' && props.habitId) void backfillHabit(props.habitId).then(finishDraft, finishDraft)
  else finishDraft()
  if (props.kind === 'task' && modern) void loadGoals()
}

/* 修复习惯编辑不回填：名称、备注、频率、每周次数从习惯定义/当日规则读回。 */
async function backfillHabit(habitId: string) {
  const habits = useHabitsStore()
  const daily = habits.getDailyHabits(props.date).find((habit) => habit.id === habitId)
  if (daily) {
    name.value = daily.name
    if (daily.note) note.value = daily.note
  }
  let definition = habits.habits.find((habit) => habit.id === habitId)
  if (!definition) {
    try {
      const items = await habits.loadList()
      definition = items.find((habit) => habit.id === habitId)
    } catch { /* 列表读不到时保留当日规则回填，不编造。 */ }
  }
  const rule = definition?.current_rule || definition?.scheduled_rule
  if (definition && !name.value) name.value = definition.name
  if (rule) {
    if (!name.value) name.value = rule.name
    if (rule.note) note.value = rule.note
    if (rule.frequency_kind === 'weekly' && !hasItemSettings('habit', habitId)) {
      freqType.value = 'weekly'
      freqCount.value = rule.weekly_target || 3
    }
  }
}

async function loadGoals() {
  try { goals.value = await useGoalsStore().list() } catch { goals.value = [] }
}

function pickStageDays(days: number) {
  stageCustom.value = false
  stageDays.value = days
  if (!loadedSettings.value?.stageStart) stageStart.value = today
}

function renew() {
  const next = renewStage({ start: stageStart.value, days: stageDays.value }, today, stageDays.value)
  stageStart.value = next.start
  stageDays.value = next.days
  stageCustom.value = ![7, 21, 30].includes(next.days)
  renewedNote.value = `已续期至 ${next.end}，还剩 ${next.remaining} 天`
}

function toggleSkip(date: string) {
  if (date < today) return
  skipDates.value = skipDates.value.includes(date)
    ? skipDates.value.filter((item) => item !== date)
    : [...skipDates.value, date].sort()
}

function pickFreqType(type: FrequencySetting['type']) {
  freqType.value = type
  if (type === 'interval' && intervalDays.value <= 1) intervalDays.value = 2
  if (type === 'daily') freqCount.value = Math.min(3, Math.max(1, freqCount.value))
  if (type === 'weekly') freqCount.value = Math.min(7, Math.max(1, freqCount.value))
  if (type === 'monthly') freqCount.value = Math.min(31, Math.max(1, freqCount.value))
}

/* 自定义间隔调到 1 自动切每日，不留「每 1 天一次」。 */
function stepInterval(delta: number) {
  const next = intervalDays.value + delta
  if (next <= 1) {
    freqType.value = 'daily'
    freqCount.value = 1
    intervalDays.value = 2
    return
  }
  intervalDays.value = Math.min(30, next)
}

function onAmountTargetChange() {
  amountTarget.value = round2(Math.max(0.01, Number(amountTarget.value) || 1))
  /* 今日量还没亲手改过时，预填跟着新目标走；改过就不再带着跑。 */
  if (!todayAmountDirty.value) todayAmount.value = amountTarget.value
}

function buildSettings(): ItemSettings {
  const base = loadedSettings.value ?? itemSettings(originalKind.value, originalId.value)
  const settings: ItemSettings = {
    ...base,
    expectMode: expectMode.value,
    stageStart: expectMode.value === 'stage' ? stageStart.value : base.stageStart,
    stageDays: expectMode.value === 'stage' ? stageDays.value : base.stageDays,
    skipDates: [...skipDates.value],
    habitType: habitType.value,
    frequency: normalizeFrequency(freqType.value === 'interval'
      ? { type: 'interval', count: 1, interval_days: intervalDays.value }
      : { type: freqType.value, count: habitType.value === 'continuous' && freqType.value === 'daily' ? 1 : freqCount.value, interval_days: null }),
    frequencyAnchor: freqType.value === 'interval'
      ? (base.frequency.type === 'interval' && base.frequency.interval_days === intervalDays.value && base.frequencyAnchor
        ? base.frequencyAnchor : today)
      : base.frequencyAnchor,
    amountTarget: round2(Math.max(0.01, Number(amountTarget.value) || 1)),
    multi: targetKind.value === 'habit'
      ? habitType.value === 'continuous' || (freqType.value === 'daily' && freqCount.value > 1)
      : multi.value,
    dailyTarget: targetKind.value === 'habit'
      ? (habitType.value === 'continuous'
        ? round2(Math.max(0.01, Number(amountTarget.value) || 1))
        : freqType.value === 'daily' ? freqCount.value : round2(Math.max(0.01, Number(amountTarget.value) || 1)))
      : round2(Math.max(0.01, Number(dailyTarget.value) || 1)),
    unit: unit.value.trim() || '次',
    remind: remind.value,
    icon: icon.value,
    note: note.value,
    planStart: planStart.value,
    planEnd: planEndDate.value,
  }
  /* 转回已结束的计划：按用户选择延长 / 不限 / 保持，绝不静默调整。 */
  if (returnPlanRemaining.value === 0 && planReturnChoice.value) {
    if (planReturnChoice.value === 'unlimited') {
      settings.planEnd = null
    } else if (planReturnChoice.value === 'keep') {
      settings.planStart = base.planStart
      settings.planEnd = base.planEnd
    } else {
      const days = planReturnChoice.value === 'extend7' ? 7 : planReturnChoice.value === 'extend21' ? 21 : 30
      settings.planStart = today
      settings.planEnd = extendPlanEnd(today, days)
    }
  } else if (returnPlanRemaining.value !== null && returnPlanRemaining.value > 0) {
    settings.planStart = base.planStart
    settings.planEnd = base.planEnd
  }
  return settings
}

async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (props.kind === 'profile') {
      saveDisplayName(name.value)
      clearDraft(draftKey.value); emit('done', 'local')
      return
    }
    if (!name.value.trim()) throw new Error('请填写名称')
    if (returnPlanRemaining.value === 0 && !planReturnChoice.value) {
      throw new Error('原计划已结束，请先选择延长、不限时间或保持原期限')
    }
    const settings = buildSettings()

    if (converting.value) {
      const from = originalKind.value
      const to = targetKind.value
      const { newId } = await convertItem({
        from, fromId: originalId.value, to,
        name: name.value.trim(), note: note.value,
        date: to === 'plan' ? (settings.planStart || props.date) : props.date,
        time: time.value || undefined, due: due.value || undefined,
        priority: priority.value, settings,
      })
      clearDraft(draftKey.value); emit('done', 'synced')
      showUndo(`已移至${kindLabels[to]}`, async () => {
        await convertItem({
          from: to, fromId: newId, to: from,
          name: name.value.trim(), note: note.value, date: props.date,
          time: time.value || undefined, due: due.value || undefined,
          priority: priority.value, settings,
        })
      })
      void router.push({ name: kindRoutes[to] })
      return
    }

    if (isTrio.value && targetKind.value === 'habit') {
      if (habitType.value === 'continuous' && !unit.value.trim()) throw new Error('请填写单位')
      const state = await saveHabitDraft({
        habitId: originalKind.value === 'habit' ? props.habitId : undefined,
        name: name.value.trim(), note: note.value,
        /* 服务端规则统一 daily：到期 / 休息 / 配额由本地频率四档判定，
           服务端 weekly 会把习惯从当日列表里排除，休息灰卡与欠账分母就无从显示。 */
        frequency: 'daily',
        weeklyTarget: null,
        icon: icon.value, remind: remind.value,
        effectiveFrom: props.date, settings,
      })
      if (props.habitId && originalKind.value === 'habit') {
        setDayMark('habit', props.habitId, props.date, dayMark.value === 'none' ? null : dayMark.value)
        /* 改了今日量只改今天；没改动保存不会替人打卡。 */
        if (showTodayAmount.value && todayAmountDirty.value) {
          /* 规则保存后月份数据标过期但仍在，serverDone 读到的是保存前打卡状态。 */
          const serverDone = useHabitsStore().getDailyHabits(props.date)
            .find((habit) => habit.id === props.habitId)?.completed ?? false
          try {
            await recordTodayAmount(props.habitId, props.date, Number(todayAmount.value) || 0, amountTarget.value, serverDone)
          } catch (cause) {
            throw new Error(`习惯规则已保存，但今日量打卡没有保存：${cause instanceof Error ? cause.message : '请联网后重试'}`)
          }
        }
      }
      clearDraft(draftKey.value); emit('done', state)
    } else if (isTrio.value && targetKind.value === 'plan') {
      const state = await savePlanDraft(
        originalKind.value === 'plan' ? props.plan?.id : undefined,
        { title: name.value.trim(), time: time.value || undefined },
        planStart.value || props.date,
        settings,
      )
      if (props.plan?.id && originalKind.value === 'plan') {
        setDayMark('plan', props.plan.id, props.date, dayMark.value === 'none' ? null : dayMark.value)
      }
      clearDraft(draftKey.value); emit('done', state)
    } else if (isTrio.value && targetKind.value === 'task' && props.coreTask) {
      const state = await saveCoreTask(props.coreTask, { title: name.value.trim(), priority: priority.value, due: due.value, note: note.value }, settings)
      if (goalLink.value && state === 'synced') await planningApi.link('goal-tasks', goalLink.value, props.coreTask.id)
      clearDraft(draftKey.value); emit('done', state)
    } else if (isTrio.value && targetKind.value === 'task' && modern && canWriteF3 && !props.task) {
      const state = await saveCoreTask(undefined, { title: name.value.trim(), priority: priority.value, due: due.value, note: note.value }, settings)
      clearDraft(draftKey.value); emit('done', state)
    } else if (isTrio.value && targetKind.value === 'task') {
      const state = await saveLegacyTask(props.task?.id, {
        title: name.value.trim(), priority: priority.value, status: props.task?.status || 'todo', due: due.value || undefined, note: note.value || undefined,
      }, settings)
      clearDraft(draftKey.value); emit('done', state)
    } else if (props.kind === 'goal') {
      const state = await saveGoalDraft(props.goal, { name: name.value.trim(), description: note.value, target: due.value })
      clearDraft(draftKey.value); emit('done', state)
    } else if (props.kind === 'long') {
      const state = await saveLongPlan(props.longPlan, {
        name: name.value.trim(), description: note.value || null, kind: planKind.value, start_date: start.value, end_date: end.value || null,
      })
      clearDraft(draftKey.value); emit('done', state)
    } else if (props.kind === 'milestone' && props.goalId) {
      const state = await saveMilestone(props.goalId, props.milestone, { name: name.value.trim(), description: note.value, expected: due.value })
      clearDraft(draftKey.value); emit('done', state)
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '没有保存'
    reportError(cause)
  } finally {
    busy.value = false
  }
}

async function destroy() {
  if (!confirmDelete.value) {
    confirmDelete.value = true
    return
  }
  busy.value = true
  error.value = ''
  try {
    if (props.kind === 'habit' && props.habitId) await removeEntity('habits', props.habitId)
    else if (props.kind === 'plan' && props.plan) await removeEntity('legacy-plans', props.plan.id)
    else if (props.kind === 'task' && (props.task || props.coreTask)) await removeEntity('tasks', (props.task || props.coreTask)!.id)
    else if (props.kind === 'goal' && props.goal) await removeEntity('goals', props.goal.id)
    else if (props.kind === 'long' && props.longPlan) await removeEntity('plans', props.longPlan.id)
    else if (props.kind === 'milestone' && props.milestone) await removeEntity('milestones', props.milestone.id)
    else return
    emit('done', 'synced')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '没有删除'
  } finally {
    busy.value = false
    confirmDelete.value = false
  }
}
</script>

<template>
  <BottomSheet :title="title" form @close="emit('close')">
    <p v-if="draftRestored" class="draft-notice" role="status">
      已恢复上次未保存的草稿，改动会自动存在本机。
      <button type="button" @click="discardDraft">放弃草稿</button>
    </p>
    <div class="field is-first">
      <label for="record-name">{{ nameLabel }}</label>
      <input id="record-name" v-model="name" type="text" maxlength="80" :placeholder="props.kind === 'profile' ? '填写昵称' : '填写名称'" />
    </div>

    <!-- 新建习惯名称下面就是二选一；编辑同一处可切换，数据保留（说明 41）。 -->
    <template v-if="isTrio && targetKind === 'habit'">
      <div class="field">
        <span class="lab">打卡类型</span>
        <div class="choice-row two kind-row">
          <button class="choice choice-rich" :class="{ sel: habitType === 'one_step' }" type="button" :aria-pressed="habitType === 'one_step'" @click="habitType = 'one_step'">
            <strong>一步到位</strong><small>点勾即完成，如早睡早起</small>
          </button>
          <button class="choice choice-rich" :class="{ sel: habitType === 'continuous' }" type="button" :aria-pressed="habitType === 'continuous'" @click="habitType = 'continuous'">
            <strong>持续量</strong><small>按量记录，如跑步公里、读书时长</small>
          </button>
        </div>
      </div>
      <template v-if="habitType === 'continuous'">
        <div class="field">
          <div class="amount-labels" :class="{ 'amount-labels--create': !showTodayAmount }">
            <span class="lab">目标量</span>
            <span v-if="showTodayAmount" class="lab">今日完成量</span>
            <span class="lab">单位</span>
          </div>
          <div class="amount-row" :class="{ 'amount-row--create': !showTodayAmount }">
            <div class="stepper target-stepper">
              <button class="step-btn" type="button" aria-label="减少目标" @click="amountTarget = stepTarget(Number(amountTarget) || 1, -1); onAmountTargetChange()">−</button>
              <input v-model.number="amountTarget" class="target-input" type="number" min="0.01" step="0.01" inputmode="decimal" aria-label="目标量数值" @change="onAmountTargetChange" />
              <button class="step-btn" type="button" aria-label="增加目标" @click="amountTarget = stepTarget(Number(amountTarget) || 1, 1); onAmountTargetChange()">+</button>
            </div>
            <div v-if="showTodayAmount" class="stepper target-stepper">
              <button class="step-btn" type="button" aria-label="减少今日完成量" @click="todayAmount = Math.max(0, round2((Number(todayAmount) || 0) - (amountTarget < 1 ? 0.1 : 1))); todayAmountDirty = true">−</button>
              <input v-model.number="todayAmount" class="target-input" type="number" min="0" step="0.01" inputmode="decimal" aria-label="今日完成量数值" @input="todayAmountDirty = true" />
              <button class="step-btn" type="button" aria-label="增加今日完成量" @click="todayAmount = round2((Number(todayAmount) || 0) + (amountTarget < 1 ? 0.1 : 1)); todayAmountDirty = true">+</button>
            </div>
            <input v-model="unit" class="unit-input amount-unit" type="text" maxlength="6" placeholder="如 千米" aria-label="单位" />
          </div>
          <div class="chip-row">
            <button v-for="chip in unitChips" :key="chip" class="unit-chip" :class="{ sel: unit === chip }" type="button" @click="unit = chip">{{ chip }}</button>
          </div>
          <p v-if="showTodayAmount" class="move-note">今日完成量默认按目标量预填，改了只改今天，明天仍按目标量；没改动保存不会替你打卡。</p>
        </div>
      </template>
    </template>

    <template v-if="isTrio">
      <div class="field">
        <span class="lab">类型</span>
        <div class="choice-row">
          <button v-for="kind in (['habit', 'plan', 'task'] as ItemKind[])" :key="kind" class="choice" :class="{ sel: targetKind === kind }" type="button" :aria-pressed="targetKind === kind" @click="targetKind = kind">{{ kindLabels[kind] }}</button>
        </div>
        <p v-if="converting" class="move-note">保存后将移至{{ kindLabels[targetKind] }}</p>
        <p v-if="returnPlanRemaining !== null && returnPlanRemaining > 0" class="move-note">原计划还剩 {{ returnPlanRemaining }} 天（至 {{ loadedSettings?.planEnd }}），期限保持不变。</p>
        <div v-if="returnPlanRemaining === 0" class="return-plan">
          <p class="move-note">原计划已结束（至 {{ loadedSettings?.planEnd }}），请选择如何处理期限：</p>
          <div class="choice-row wrap">
            <button class="choice" :class="{ sel: planReturnChoice === 'extend7' }" type="button" @click="planReturnChoice = 'extend7'">延长 7 天</button>
            <button class="choice" :class="{ sel: planReturnChoice === 'extend21' }" type="button" @click="planReturnChoice = 'extend21'">延长 21 天</button>
            <button class="choice" :class="{ sel: planReturnChoice === 'extend30' }" type="button" @click="planReturnChoice = 'extend30'">延长 30 天</button>
            <button class="choice" :class="{ sel: planReturnChoice === 'unlimited' }" type="button" @click="planReturnChoice = 'unlimited'">不限时间</button>
            <button class="choice" :class="{ sel: planReturnChoice === 'keep' }" type="button" @click="planReturnChoice = 'keep'">保持原期限</button>
          </div>
        </div>
      </div>
    </template>

    <template v-if="isTrio && targetKind === 'habit'">
      <div class="field">
        <span class="lab">图标</span>
        <div class="icon-grid">
          <button
            v-for="item in iconRows"
            :key="item.id"
            class="icon-opt"
            :class="{ sel: icon === item.id }"
            type="button"
            :aria-pressed="icon === item.id"
            @click="icon = item.id"
          >
            <HabitGlyph :id="item.id" :tint="item.tint === 'green' ? undefined : item.tint" />
            <span class="ilabel">{{ item.label }}</span>
          </button>
        </div>
        <button class="icon-toggle" type="button" :aria-expanded="iconsOpen" @click="iconsOpen = !iconsOpen">
          {{ iconsOpen ? '收起图标' : '展开所有图标' }}
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
    </template>

    <template v-if="isTrio && targetKind === 'plan'">
      <div class="field">
        <button class="picker-row" type="button" @click="picker = 'planStart'">
          <span class="picker-label">开始日期</span>
          <span class="picker-value">{{ planStart }}</span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
      <div class="field">
        <span class="lab">期限</span>
        <div class="choice-row wrap">
          <button v-for="days in [7, 21, 30]" :key="days" class="choice" :class="{ sel: !planUnlimited && !planCustom && planDays === days }" type="button" @click="planUnlimited = false; planCustom = false; planDays = days">{{ days }} 天</button>
          <button class="choice" :class="{ sel: !planUnlimited && planCustom }" type="button" @click="planUnlimited = false; planCustom = true">自定义</button>
          <button class="choice" :class="{ sel: planUnlimited }" type="button" @click="planUnlimited = true">不限时间</button>
        </div>
        <div v-if="planCustom && !planUnlimited" class="stepper days-stepper">
          <button class="step-btn" type="button" aria-label="少一天" :disabled="planDays <= 1" @click="planDays = Math.max(1, planDays - 1)">−</button>
          <span class="step-value">{{ planDays }}<small>天</small></span>
          <button class="step-btn" type="button" aria-label="多一天" @click="planDays = planDays + 1">+</button>
        </div>
        <p v-if="!planUnlimited" class="move-note">{{ planStart }} 至 {{ planEndDate }}，共 {{ planDays }} 天<template v-if="planEndDate && planEndDate >= today">，还剩 {{ remainingDays(planEndDate, today) }} 天</template></p>
        <p v-else class="move-note">不限时间，更像习惯。<button class="inline-link" type="button" @click="targetKind = 'habit'">改为习惯</button></p>
      </div>
      <div class="field">
        <button class="picker-row" type="button" @click="picker = 'planTime'">
          <span class="picker-label">时间</span>
          <span class="picker-value" :class="{ 'is-empty': !time }">{{ time || '不设时间' }}</span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
    </template>

    <template v-if="isTrio && targetKind === 'task'">
      <div class="field">
        <button class="picker-row" type="button" @click="picker = 'due'">
          <span class="picker-label">截止日期</span>
          <span class="picker-value" :class="{ 'is-empty': !due }">{{ due || '无' }}</span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
      <div class="field">
        <span class="lab">优先级</span>
        <div class="choice-row">
          <button class="choice" :class="{ sel: priority === 'high' }" type="button" :aria-pressed="priority === 'high'" @click="priority = 'high'">高</button>
          <button class="choice" :class="{ sel: priority === 'medium' }" type="button" :aria-pressed="priority === 'medium'" @click="priority = 'medium'">普通</button>
          <button class="choice" :class="{ sel: priority === 'low' }" type="button" :aria-pressed="priority === 'low'" @click="priority = 'low'">低</button>
        </div>
      </div>
      <div v-if="modern && coreTask" class="field">
        <button class="picker-row" type="button" @click="picker = 'goal'">
          <span class="picker-label">关联目标</span>
          <span class="picker-value" :class="{ 'is-empty': !goalLink }">{{ goals.find(item => item.id === goalLink)?.name || '不更改' }}</span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
    </template>

    <template v-if="isTrio && targetKind !== 'task'">
      <div class="field advanced">
        <button class="advanced-head" type="button" :aria-expanded="advancedOpen" @click="advancedOpen = !advancedOpen">
          <span>高级设置 · 打卡方式</span>
          <small class="advanced-summary">{{ advancedSummary }}</small>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
        <div v-if="advancedOpen" class="advanced-body">
          <span class="lab">打卡方式</span>
          <div class="expect-list" role="radiogroup" aria-label="打卡方式">
            <button class="expect-opt" :class="{ sel: expectMode === 'manual' }" type="button" role="radio" :aria-checked="expectMode === 'manual'" @click="expectMode = 'manual'">
              <strong>手动打卡</strong><small>每天自己点按完成</small>
            </button>
            <button class="expect-opt" :class="{ sel: expectMode === 'long' }" type="button" role="radio" :aria-checked="expectMode === 'long'" @click="expectMode = 'long'">
              <strong>长期预期</strong><small>持续自动完成打卡，例外再标注</small>
            </button>
            <button class="expect-opt" :class="{ sel: expectMode === 'stage' }" type="button" role="radio" :aria-checked="expectMode === 'stage'" @click="expectMode = 'stage'">
              <strong>阶段预期</strong><small>一段时间内自动完成打卡，例外再标注</small>
            </button>
          </div>
          <p class="expect-note">预期为日常习惯而设：系统先记为完成，未做到时再标注。灰色空心勾为预期，实心勾为实际打卡。</p>

          <template v-if="expectMode === 'stage'">
            <span class="lab">阶段天数</span>
            <div class="stage-row">
              <button v-for="days in [7, 21, 30]" :key="days" class="choice" :class="{ sel: !stageCustom && stageDays === days }" type="button" @click="pickStageDays(days)">{{ days }} 天</button>
              <button class="choice" :class="{ sel: stageCustom }" type="button" @click="stageCustom = true">自定义</button>
              <span v-if="stageCustom" class="stepper stage-stepper">
              <button class="step-btn" type="button" aria-label="少一天" :disabled="stageDays <= 1" @click="stageDays = Math.max(1, stageDays - 1)">−</button>
              <span class="step-value">{{ stageDays }}<small>天</small></span>
              <button class="step-btn" type="button" aria-label="多一天" @click="stageDays = stageDays + 1">+</button>
              </span>
            </div>
            <p class="move-note">{{ stageStart }} 至 {{ stageEndDate }}<template v-if="stageRemaining > 0">，还剩 {{ stageRemaining }} 天</template><template v-else>，已结束</template></p>
            <button class="renew-btn" type="button" @click="renew">续期 {{ stageDays }} 天</button>
            <p v-if="renewedNote" class="move-note" role="status">{{ renewedNote }}</p>
          </template>

          <span class="lab">例外日期</span>
          <p class="expect-note">提前标好要跳过的日子：不算未完成，也不打断连续。过去的日子不能再标。</p>
          <div class="skip-cal">
            <div class="skip-head">
              <button type="button" aria-label="上个月" @click="skipCursor = addMonths(skipCursor, -1)"><svg class="is-prev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg></button>
              <strong>{{ skipMonthLabel }}</strong>
              <button type="button" aria-label="下个月" @click="skipCursor = addMonths(skipCursor, 1)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg></button>
            </div>
            <div class="skip-grid" aria-label="例外日期小日历">
              <span v-for="label in ['一', '二', '三', '四', '五', '六', '日']" :key="label" class="skip-week">{{ label }}</span>
              <span v-for="blank in skipBlanks" :key="`blank-${blank}`" />
              <button
                v-for="day in skipMonthDays"
                :key="day"
                class="skip-day"
                :class="{ sel: skipDates.includes(day), past: day < today, 'is-today': day === today }"
                type="button"
                :disabled="day < today"
                :aria-pressed="skipDates.includes(day)"
                :aria-label="`${day}${skipDates.includes(day) ? '，已标跳过' : ''}`"
                @click="toggleSkip(day)"
              >{{ Number(day.slice(-2)) }}</button>
            </div>
            <p v-if="skipDates.length" class="move-note">已标跳过 {{ skipDates.length }} 天：{{ skipDates.join('、') }}</p>
          </div>

          <template v-if="targetKind === 'habit'">
            <span class="lab">打卡频率</span>
            <div class="choice-row wrap">
              <button class="choice" :class="{ sel: freqType === 'daily' }" type="button" :aria-pressed="freqType === 'daily'" @click="pickFreqType('daily')">每日</button>
              <button class="choice" :class="{ sel: freqType === 'weekly' }" type="button" :aria-pressed="freqType === 'weekly'" @click="pickFreqType('weekly')">每周</button>
              <button class="choice" :class="{ sel: freqType === 'monthly' }" type="button" :aria-pressed="freqType === 'monthly'" @click="pickFreqType('monthly')">每月</button>
              <button class="choice" :class="{ sel: freqType === 'interval' }" type="button" :aria-pressed="freqType === 'interval'" @click="pickFreqType('interval')">自定义间隔</button>
            </div>
            <div v-if="freqType === 'interval'" class="stepper days-stepper">
              <button class="step-btn" type="button" aria-label="间隔少一天" @click="stepInterval(-1)">−</button>
              <span class="step-value">每 {{ intervalDays }}<small>天一次</small></span>
              <button class="step-btn" type="button" aria-label="间隔多一天" :disabled="intervalDays >= 30" @click="stepInterval(1)">+</button>
            </div>
            <div v-else-if="freqType !== 'daily' || habitType === 'one_step'" class="stepper days-stepper">
              <button class="step-btn" type="button" aria-label="少一次" :disabled="freqCount <= 1" @click="freqCount = Math.max(1, freqCount - 1)">−</button>
              <span class="step-value">{{ freqCount }}<small>{{ freqType === 'daily' ? '次 / 天' : freqType === 'weekly' ? '次 / 周' : '次 / 月' }}</small></span>
              <button class="step-btn" type="button" aria-label="多一次" :disabled="freqCount >= freqLimits" @click="freqCount = Math.min(freqLimits, freqCount + 1)">+</button>
            </div>
            <p class="expect-note">休息日不算未完成、不进完成率分母；预期和提醒只在打卡日出现。改频率后连续周期重新起算，历史记录保留。</p>
          </template>

          <template v-if="originalId && (targetKind === 'habit' || targetKind === 'plan')">
            <span class="lab">打卡标记（{{ props.date }}）</span>
            <div class="choice-row">
              <button class="choice" :class="{ sel: dayMark === 'none' }" type="button" :aria-pressed="dayMark === 'none'" @click="dayMark = 'none'">正常</button>
              <button class="choice" :class="{ sel: dayMark === 'missed' }" type="button" :aria-pressed="dayMark === 'missed'" @click="dayMark = 'missed'">未完成</button>
              <button class="choice" :class="{ sel: dayMark === 'skipped' }" type="button" :aria-pressed="dayMark === 'skipped'" @click="dayMark = 'skipped'">跳过</button>
            </div>
            <p class="expect-note">跳过、未完成只在这里改，保存后生效；卡片上点勾只打卡。未来提前跳过在上面的例外日期里标。</p>
          </template>

          <template v-if="targetKind === 'plan'">
            <div class="switch-row">
              <div>
                <strong>每日多次</strong>
                <small>按数值记录进度</small>
              </div>
              <button class="switch" :class="{ on: multi }" type="button" role="switch" :aria-checked="multi" aria-label="每日多次" @click="multi = !multi"><i /></button>
            </div>
            <template v-if="multi">
              <span class="lab">每日目标</span>
              <div class="target-row">
                <div class="stepper target-stepper">
                  <button class="step-btn" type="button" aria-label="减少目标" @click="dailyTarget = stepTarget(Number(dailyTarget) || 1, -1)">−</button>
                  <input v-model.number="dailyTarget" class="target-input" type="number" min="0.01" step="0.01" inputmode="decimal" aria-label="每日目标数值" @change="dailyTarget = round2(Math.max(0.01, Number(dailyTarget) || 1))" />
                  <button class="step-btn" type="button" aria-label="增加目标" @click="dailyTarget = stepTarget(Number(dailyTarget) || 1, 1)">+</button>
                </div>
                <input v-model="unit" class="unit-input" type="text" maxlength="6" placeholder="单位" aria-label="单位" />
              </div>
              <div class="chip-row">
                <button v-for="chip in unitChips" :key="chip" class="unit-chip" :class="{ sel: unit === chip }" type="button" @click="unit = chip">{{ chip }}</button>
              </div>
            </template>
          </template>

          <span class="lab">提醒</span>
          <div class="remind-row">
            <button class="picker-row" type="button" @click="picker = 'remind'">
              <span class="picker-label">提醒时间</span>
              <span class="picker-value" :class="{ 'is-empty': !remind }">{{ remind || '不提醒' }}</span>
              <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
            </button>
            <button v-if="remind" class="inline-link" type="button" @click="remind = ''">不提醒</button>
          </div>
        </div>
      </div>
    </template>

    <div v-if="props.kind === 'goal' || props.kind === 'milestone'" class="field">
      <button class="picker-row" type="button" @click="picker = 'due'">
        <span class="picker-label">{{ props.kind === 'goal' ? '目标日期' : '预期日期' }}</span>
        <span class="picker-value" :class="{ 'is-empty': !due }">{{ due || '无' }}</span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
    </div>

    <template v-if="props.kind === 'long'">
      <div class="field">
        <span class="lab">类型</span>
        <div class="choice-row">
          <button class="choice" :class="{ sel: planKind === 'staged' }" type="button" :aria-pressed="planKind === 'staged'" @click="planKind = 'staged'">分阶段</button>
          <button class="choice" :class="{ sel: planKind === 'ongoing' }" type="button" :aria-pressed="planKind === 'ongoing'" @click="planKind = 'ongoing'">持续</button>
          <button class="choice" :class="{ sel: planKind === 'temporary' }" type="button" :aria-pressed="planKind === 'temporary'" @click="planKind = 'temporary'">临时</button>
        </div>
      </div>
      <div class="field">
        <button class="picker-row" type="button" @click="picker = 'start'">
          <span class="picker-label">开始</span>
          <span class="picker-value">{{ start }}</span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
      <div class="field">
        <button class="picker-row" type="button" @click="picker = 'end'">
          <span class="picker-label">结束</span>
          <span class="picker-value" :class="{ 'is-empty': !end }">{{ end || '无' }}</span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </div>
    </template>

    <div v-if="props.kind !== 'profile'" class="field">
      <label for="record-note">备注</label>
      <textarea id="record-note" v-model="note" maxlength="500" placeholder="备注" />
    </div>

    <p v-if="isTrio && targetKind !== 'task'" class="form-note">预期、频率、例外日期和提醒先保存在这台设备，并尝试同步；同步失败不会挡住保存。提醒不会推送通知。</p>
    <p v-if="props.kind === 'profile'" class="form-note">这是本机显示名，账号昵称仍是 {{ serverName || '未命名' }}。没有修改账号昵称的接口。</p>
    <p v-if="error" class="m-error form-error" role="alert">{{ error }}</p>

    <div v-if="habitId || plan || task || coreTask || goal || longPlan || milestone" class="edit-actions">
      <p v-if="confirmDelete" class="confirm-text">再次点删除才会提交。离线时不会删除。</p>
      <button
        class="danger-action"
        :class="{ 'is-confirm': confirmDelete }"
        type="button"
        :disabled="busy"
        @click="destroy"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2m3 0-1 13a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1L6 7" /></svg>
        {{ confirmDelete ? '确认删除' : '删除' }}
      </button>
    </div>

    <template #footer>
      <div class="sheet-foot-row">
        <button class="cancel" type="button" :disabled="busy" @click="emit('close')">取消</button>
        <button class="save" type="button" :disabled="saveDisabled" @click="save">{{ saveLabel }}</button>
      </div>
    </template>
  </BottomSheet>
  <CalendarSheet v-if="picker === 'due' || picker === 'start' || picker === 'end' || picker === 'planStart'" :value="picker === 'start' ? start : picker === 'end' ? end : picker === 'planStart' ? planStart : due" :today="date" @close="picker = ''" @pick="(value) => { if (picker === 'start') start = value; else if (picker === 'end') end = value; else if (picker === 'planStart') planStart = value; else due = value; picker = '' }" />
  <TimeSheet v-if="picker === 'planTime' || picker === 'remind'" :value="picker === 'remind' ? remind : time" @close="picker = ''" @pick="(value) => { if (picker === 'remind') remind = value; else time = value; picker = '' }" />
  <OptionSheet v-if="picker === 'goal'" title="关联目标" :selected="goalLink" :options="[{ id: '', label: '不更改' }, ...goals.map(item => ({ id: item.id, label: item.name }))]" @close="picker = ''" @pick="(id) => { goalLink = id; picker = '' }" />
</template>
<style scoped>
/* 原型 .sheet.form-sheet 字段体系：.field/.lab、input/textarea、.choice、.picker-row、
   .icon-grid、.stepper、.form-note、.edit-actions/.danger-action、.sheet-foot。 */
.field { margin-top: 14px; }
.field.is-first { margin-top: 6px; }
.field > label,
.field .lab {
  display: block;
  margin: 0 2px 6px;
  color: var(--ink-2);
  font-size: 13px;
  font-weight: 600;
}

.field input[type='text'] {
  width: 100%;
  height: 50px;
  padding: 0 16px;
  border: 1.5px solid var(--line);
  border-radius: 16px;
  outline: none;
  background: var(--surface);
  color: var(--ink);
  font-size: 15.5px;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background 0.15s ease;
}
.field textarea {
  width: 100%;
  min-height: 82px;
  padding: 13px 16px;
  border: 1.5px solid var(--line);
  border-radius: 16px;
  outline: none;
  background: var(--surface);
  color: var(--ink);
  font-size: 15px;
  line-height: 1.6;
  resize: vertical;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background 0.15s ease;
}
.field input[type='text']::placeholder,
.field textarea::placeholder { color: var(--ink-3); }
.field input[type='text']:focus,
.field textarea:focus {
  border-color: var(--primary);
  background: var(--card);
  box-shadow: 0 0 0 3px var(--primary-soft);
}

/* 选择行：标签左、当前值右、小箭头，所有行同高同圆角 */
.picker-row {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 52px;
  padding: 0 10px 0 16px;
  border: 1.5px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
  text-align: left;
  transition: border-color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
}
.picker-row:active { border-color: var(--primary); background: var(--done); }
.picker-row:focus-visible {
  outline: none;
  border-color: var(--primary);
  background: var(--card);
  box-shadow: 0 0 0 3px var(--primary-soft);
}
.picker-label {
  flex: none;
  color: var(--ink-2);
  font-size: 13.5px;
  font-weight: 600;
}
.picker-value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.picker-value.is-empty { color: var(--ink-3); font-weight: 500; }
.picker-row .chev {
  flex: none;
  width: 17px;
  height: 17px;
  color: var(--ink-3);
}

/* 分段选择：优先级 / 每日目标 / 长期计划类型 */
.choice-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}
.choice-row.two { grid-template-columns: repeat(2, 1fr); }
.choice {
  min-height: 47px;
  padding: 8px 6px;
  border: 1.5px solid var(--line);
  border-radius: 14px;
  background: var(--surface);
  color: var(--ink-2);
  font-size: 13.5px;
  font-weight: 600;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}
.choice.sel {
  border-color: var(--primary);
  background: var(--primary-soft);
  color: var(--primary-ink);
}
.choice:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}

/* 习惯图标：16 个预设，默认前两排，展开看全部 */
.icon-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
}
.icon-opt {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  min-height: 76px;
  padding: 8px 2px 6px;
  border: 1.5px solid transparent;
  border-radius: 16px;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.icon-opt :deep(.m-glyph) { width: 44px; height: 44px; }
.icon-opt :deep(.m-glyph svg) { width: 24px; height: 24px; }
.icon-opt .ilabel { color: var(--ink-2); font-size: 11.5px; }
.icon-opt.sel { border-color: var(--primary); background: var(--done); }
.icon-opt.sel .ilabel { color: var(--primary-ink); font-weight: 700; }
.icon-opt:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}
.icon-toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 2px;
  width: 100%;
  min-height: 36px;
  margin-top: 4px;
  padding: 6px;
  color: var(--primary);
  font-size: 12.5px;
  font-weight: 600;
}
.icon-toggle svg {
  width: 14px;
  height: 14px;
  transform: rotate(90deg);
  transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}
.icon-toggle[aria-expanded='true'] svg { transform: rotate(-90deg); }
.icon-toggle:active { color: var(--primary-ink); }

/* 每周次数步进 */
.stepper {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 50px;
  padding: 5px;
  border: 1.5px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
}
.step-btn {
  display: grid;
  flex: none;
  width: 40px;
  height: 40px;
  place-items: center;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--card);
  color: var(--primary-ink);
  font-size: 20px;
  font-weight: 600;
}
.step-btn:active { background: var(--primary-soft); }
.step-btn:disabled { opacity: 0.35; }
.step-value {
  color: var(--ink);
  font-size: 15.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  text-align: center;
}
.step-value small {
  margin-left: 4px;
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 500;
}

.form-note {
  margin-top: 16px;
  padding: 11px 13px;
  border: 1px solid var(--surface-2);
  border-radius: 14px;
  background: var(--surface);
  color: var(--ink-2);
  font-size: 12.5px;
  line-height: 1.65;
}
.form-error { margin: 14px 0 0; }

/* 删除：与表单分隔开的红色危险项，二次点按才提交 */
.edit-actions {
  display: grid;
  gap: 10px;
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--surface-2);
}
.confirm-text {
  margin: 0 8px;
  color: var(--ink-2);
  font-size: 13.5px;
  line-height: 1.75;
  text-align: center;
  overflow-wrap: anywhere;
}
.danger-action {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  width: 100%;
  min-height: 50px;
  padding: 12px;
  border: 1px solid var(--now-border);
  border-radius: 16px;
  background: var(--now-soft);
  color: var(--red);
  font-size: 15px;
  font-weight: 700;
}
.danger-action svg { width: 18px; height: 18px; }
.danger-action.is-confirm {
  min-height: 54px;
  border-color: var(--red);
  background: var(--red);
  color: var(--card);
  font-size: 15.5px;
  font-weight: 800;
}
.danger-action:disabled { opacity: 0.38; cursor: default; }
.danger-action:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--now-soft);
}

/* 底部固定：取消 104 + 保存占满 */
.sheet-foot-row { display: flex; gap: 10px; }
.sheet-foot-row .cancel {
  flex: 0 0 104px;
  min-height: 52px;
  padding: 13px;
  border-radius: 16px;
  background: var(--surface-2);
  color: var(--ink-2);
  font-size: 15px;
  font-weight: 600;
}
.sheet-foot-row .save {
  flex: 1;
  min-height: 52px;
  padding: 14px;
  border-radius: 16px;
  background: var(--primary);
  color: var(--on-primary);
  font-size: 15.5px;
  font-weight: 700;
}
.sheet-foot-row .save:active { transform: scale(0.99); }
.sheet-foot-row button:disabled { opacity: 0.38; cursor: default; }
.sheet-foot-row button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}


/* 类型转换 / 高级设置 */
.choice-row.wrap { grid-template-columns: repeat(auto-fit, minmax(76px, 1fr)); }
.move-note { margin: 8px 2px 0; color: var(--ink-2); font-size: 12.5px; line-height: 1.6; }
.inline-link { color: var(--primary); font-weight: 700; padding: 2px 4px; }
.return-plan { margin-top: 4px; }
.return-plan .choice-row { margin-top: 8px; }
.days-stepper { margin-top: 8px; }
/* 阶段天数与计数器一行，窄屏自动换行（同网页 ExpectationSettings）。 */
.stage-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.stage-row .choice { flex: 1 1 64px; }
.stage-stepper { flex: none; min-height: 47px; margin-top: 0; }
.stage-stepper .step-value { min-width: 52px; }
.advanced { border: 1.5px solid var(--line); border-radius: 16px; background: var(--surface); overflow: hidden; }
.advanced-head {
  display: flex; align-items: center; justify-content: space-between;
  width: 100%; min-height: 52px; padding: 0 16px;
  color: var(--ink); font-size: 14.5px; font-weight: 700; text-align: left;
}
.advanced-summary { margin-left: auto; margin-right: 8px; color: var(--ink-3); font-size: 12.5px; font-weight: 500; text-align: right; }
.advanced-head svg { width: 17px; height: 17px; color: var(--ink-3); transform: rotate(90deg); transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1); }
.advanced-head[aria-expanded='true'] svg { transform: rotate(-90deg); }
.advanced-body { padding: 2px 14px 16px; display: grid; gap: 10px; }
.advanced-body .lab { margin-top: 8px; }
.expect-list { display: grid; gap: 8px; }
.expect-opt {
  display: grid; gap: 2px; width: 100%; padding: 12px 14px;
  border: 1.5px solid var(--line); border-radius: 14px; background: var(--card); text-align: left;
}
.expect-opt strong { color: var(--ink); font-size: 14.5px; }
.expect-opt small { color: var(--ink-2); font-size: 12.5px; line-height: 1.5; }
.expect-opt.sel { border-color: var(--primary); background: var(--primary-soft); }
.expect-note { margin: 0 2px; color: var(--ink-2); font-size: 12.5px; line-height: 1.65; }
.renew-btn {
  min-height: 44px; padding: 10px 14px; border: 1.5px solid var(--primary);
  border-radius: 14px; color: var(--primary-ink); background: var(--primary-soft);
  font-size: 14px; font-weight: 700;
}
.skip-cal { width: min(360px, 100%); box-sizing: border-box; border: 1.5px solid var(--line); border-radius: 14px; background: var(--card); padding: 10px 12px 12px; }
.skip-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.skip-head strong { font-size: 13.5px; color: var(--ink); }
.skip-head button { display: grid; width: 36px; height: 36px; place-items: center; border-radius: 50%; color: var(--ink-2); }
.skip-head svg { width: 16px; height: 16px; }
.skip-head svg.is-prev { transform: rotate(180deg); }
.skip-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; }
.skip-week { text-align: center; color: var(--ink-3); font-size: 11.5px; padding: 2px 0; }
.skip-day {
  min-height: 38px; border: 1.5px dashed transparent; border-radius: 12px;
  color: var(--ink); font-size: 13.5px; font-variant-numeric: tabular-nums;
}
.skip-day.is-today { border-color: var(--primary); font-weight: 700; }
.skip-day.sel { border-color: var(--ink-3); border-style: dashed; background: var(--surface-2); color: var(--ink-2); text-decoration: line-through; }
.skip-day.past { color: var(--ink-3); opacity: 0.45; }
.switch-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 8px; }
.switch-row strong { display: block; color: var(--ink); font-size: 14.5px; }
.switch-row small { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12.5px; }
.switch {
  flex: none; width: 52px; height: 32px; padding: 3px; border-radius: 999px;
  background: var(--surface-2); border: 1.5px solid var(--line); transition: background 0.2s ease;
}
.switch i { display: block; width: 23px; height: 23px; border-radius: 50%; background: var(--card); box-shadow: var(--seg-shadow); transition: transform 0.2s ease; }
.switch.on { background: var(--primary); border-color: var(--primary); }
.switch.on i { transform: translateX(20px); }
.target-row { display: flex; gap: 8px; }
.target-row .target-stepper { min-width: 0; }
.target-stepper { flex: 1; }
.target-input {
  flex: 1; min-width: 0; border: 0; outline: none; background: transparent;
  color: var(--ink); font-size: 15.5px; font-weight: 700; text-align: center; font-variant-numeric: tabular-nums;
}
.unit-input {
  width: 84px; flex: none; height: 50px; padding: 0 12px;
  border: 1.5px solid var(--line); border-radius: 16px; outline: none;
  background: var(--card); color: var(--ink); font-size: 15px; text-align: center;
}
.unit-input:focus { border-color: var(--primary); box-shadow: 0 0 0 3px var(--primary-soft); }
.chip-row { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 5px; }
.unit-chip {
  min-height: 36px; padding: 6px 0; white-space: nowrap; border: 1.5px solid var(--line);
  border-radius: 999px; background: var(--card); color: var(--ink-2); font-size: 13px; font-weight: 600;
}
.unit-chip.sel { border-color: var(--primary); background: var(--primary-soft); color: var(--primary-ink); }
.remind-row { display: flex; align-items: center; gap: 6px; }
.remind-row .picker-row { flex: 1; background: var(--card); }

@media (prefers-reduced-motion: reduce) {
  .field input[type='text'],
  .field textarea,
  .picker-row,
  .choice,
  .icon-opt,
  .icon-toggle svg { transition: none; }
  .sheet-foot-row .save:active { transform: none; }
}
</style>

<style scoped>
.choice-rich { display: grid; gap: 2px; text-align: left; padding: 12px 14px; }
.choice-rich strong { color: var(--ink); font-size: 14.5px; }
.choice-rich small { color: var(--ink-2); font-size: 12px; line-height: 1.45; font-weight: 500; }
.today-unit {
  display: grid; flex: none; width: 84px; height: 50px; place-items: center;
  border: 1.5px solid var(--line); border-radius: 16px; background: var(--surface);
  color: var(--ink-2); font-size: 15px; font-weight: 600;
}
.draft-notice { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 6px 0 4px; padding: 9px 13px; border: 1px dashed var(--primary); border-radius: 12px; background: var(--primary-soft); color: var(--primary); font-size: 12.5px; line-height: 1.5; }
.draft-notice button { font-weight: 700; text-decoration: underline; padding: 2px; }
.kind-row { grid-template-columns: 2fr 3fr !important; }
.amount-labels, .amount-row { display: grid; grid-template-columns: minmax(0,1.15fr) minmax(0,1.15fr) minmax(0,.7fr); gap: 8px; align-items: center; }
.amount-labels--create, .amount-row--create { grid-template-columns: minmax(0,2fr) minmax(0,3fr); }
.amount-row .step-btn { width: 26px; flex: none; }
.amount-row .target-input { font-size: 14.5px; }
.amount-unit { width: auto; min-width: 0; padding: 0 6px; }
</style>
