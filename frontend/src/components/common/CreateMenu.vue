<script setup lang="ts">
import { computed, ref } from 'vue'
import { message } from 'ant-design-vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import HabitIconTile from '@/components/common/HabitIconTile.vue'
import { icons } from '@/assets/icons'
import { canWriteF3, f3Mode } from '@/config/api'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { useTaskV2Store } from '@/stores/taskV2'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { currentItemSettingsUserId, persistItemSettings, recoMarkerOf, saveRecoMarker, type RecoMarkerKind } from '@/stores/itemSettings'
import { showRecommendations } from '@/stores/localPrefs'
import { addDays, businessDate } from '@/utils/date'
import {
  addRecommendationFlow, legacyRecoMarkers, loadRecommendations, recoIsAdded, RecoUnconfirmedError,
  type RecoCatalog, type RecoDeps, type RecoItem, type RecoPage,
} from '@/utils/recommendations'

/**
 * 新建菜单：新建入口在前，「系统推荐」最后一项，点开在同一面板展开
 * 本页推荐（总菜单四模块一起摆），添加后留在面板里可连着加。
 * 页底不整区展示推荐；设置里可关入口。
 * 已添加只认现存条目身上的来源标识（删掉后可再加），不用名称匹配；
 * 关联习惯/阶段/里程碑按后端模板生成，每步查结果，部分失败如实列出。
 */
export interface CreateMenuItem { label: string; action: () => void }

const props = withDefaults(defineProps<{
  label: string
  ariaLabel?: string
  title?: string
  items: CreateMenuItem[]
  recoPages: RecoPage[]
  disabled?: boolean
  buttonClass?: string
}>(), { title: '新建', disabled: false, buttonClass: 'btn btn--primary' })

const open = ref(false)
const triggerButton = ref<HTMLButtonElement>()
defineExpose({ focus: () => triggerButton.value?.focus() })
const recoOpen = ref(false)
const catalog = ref<RecoCatalog>()
const busyId = ref('')
const recoToggle = ref<HTMLButtonElement>()
const existingIds = ref<Record<RecoPage, string[]>>({ habits: [], plans: [], tasks: [], goals: [], longterm: [] })
const existingRows = ref<Record<RecoPage, Array<{ id: string; name: string }>>>({ habits: [], plans: [], tasks: [], goals: [], longterm: [] })

const pageLabels: Record<RecoPage, string> = {
  habits: '习惯', plans: '计划', tasks: '任务', goals: '目标', longterm: '长期计划',
}
const markerKind: Record<RecoPage, RecoMarkerKind> = {
  habits: 'habit', plans: 'plan', tasks: 'task', goals: 'goal', longterm: 'longterm',
}
const showReco = computed(() => showRecommendations.value && props.recoPages.length > 0)

/** 现存（未删除）条目 id，实时读；读不到的页留空，不靠名称猜。 */
async function loadExisting(ownerId = currentItemSettingsUserId()) {
  const rows: Record<RecoPage, Array<{ id: string; name: string }>> = { habits: [], plans: [], tasks: [], goals: [], longterm: [] }
  try {
    const habits = useHabitsStore()
    await habits.loadList()
    rows.habits = habits.habits.filter((habit) => habit.status !== 'archived')
      .map((habit) => ({ id: habit.id, name: habit.scheduled_rule?.name ?? habit.name }))
  } catch { /* 读不到就不判已添加 */ }
  try {
    const plansStore = usePlansStore()
    await plansStore.loadMonth(businessDate())
    /* 计划推荐建的是今天的计划，已添加也只看今天：删掉今天这条可再加，
     * 明天是新的一天计划，不被昨天的挡住。 */
    rows.plans = plansStore.getPlansByDate(businessDate()).map((plan) => ({ id: plan.id, name: plan.title }))
  } catch { /* 同上 */ }
  if (f3Mode !== 'legacy') {
    const [goals, plans, tasks] = await Promise.allSettled([
      useGoalsStore().list(), useLongTermPlansStore().list(), useTaskV2Store().list(),
    ])
    if (goals.status === 'fulfilled') rows.goals = goals.value.map((row) => ({ id: row.id, name: row.name }))
    if (plans.status === 'fulfilled') rows.longterm = plans.value.map((row) => ({ id: row.id, name: row.name }))
    if (tasks.status === 'fulfilled') rows.tasks = tasks.value.map((row) => ({ id: row.id, name: row.title }))
  } else {
    try {
      const tasks = useTasksStore()
      await tasks.fetchTasks()
      rows.tasks = tasks.tasks.map((task) => ({ id: task.id, name: task.title }))
    } catch { /* 同上 */ }
  }
  existingRows.value = rows
  existingIds.value = Object.fromEntries(
    Object.entries(rows).map(([page, list]) => [page, list.map((row) => row.id)]),
  ) as Record<RecoPage, string[]>
  backfillLegacyMarkers(ownerId)
}

/** 旧版添加的条目没有来源标识：按精确同名补上，之后只认标识，改名不放行。 */
function backfillLegacyMarkers(ownerId?: number) {
  if (!catalog.value) return
  for (const page of Object.keys(existingRows.value) as RecoPage[]) {
    const templates = catalog.value[page].flatMap((group) => group.items)
    for (const row of legacyRecoMarkers(templates, existingRows.value[page],
      (id) => recoMarkerOf(markerKind[page], id))) {
      saveRecoMarker(markerKind[page], row.id, row.recoId, ownerId)
    }
  }
}

function show() {
  if (props.disabled) return
  open.value = true
  recoOpen.value = false
  const ownerId = currentItemSettingsUserId()
  void loadRecommendations().then((value) => { catalog.value = value; backfillLegacyMarkers(ownerId) })
  void loadExisting()
}

function choose(item: CreateMenuItem) {
  open.value = false
  item.action()
}

function alreadyHave(page: RecoPage, item: RecoItem): boolean {
  return recoIsAdded(item.id, existingIds.value[page], (id) => recoMarkerOf(markerKind[page], id))
}

function recoDeps(ownerId = currentItemSettingsUserId()): RecoDeps {
  const checked = <T extends { kind: string }>(result: T, label: string): T => {
    if (result.kind === 'confirmed') return result
    if (result.kind === 'unconfirmed') throw new RecoUnconfirmedError(`${label}结果未确认，请到对应页面核对`)
    throw new Error(`${label}没有成功，请重试`)
  }
  return {
    async findHabitByRecoId(recoId, name) {
      const habits = useHabitsStore()
      await habits.loadList()
      const alive = habits.habits.filter((habit) => habit.status !== 'archived')
      const marked = alive.find((habit) => recoMarkerOf('habit', habit.id) === recoId)
      if (marked) return marked.id
      /* 用户自己建的同名习惯直接复用并补上标识，不再造一条重复的。 */
      const sameName = alive.find((habit) => habit.name === name)
      if (sameName) saveRecoMarker('habit', sameName.id, recoId, ownerId)
      return sameName?.id ?? ''
    },
    async createHabit(spec) {
      const habits = useHabitsStore()
      await habits.loadMonth(businessDate())
      const before = new Set(habits.habits.map((habit) => habit.id))
      let createdId = ''
      const ok = await habits.addHabit({
        name: spec.name, note: spec.note || null,
        frequency_kind: spec.freq.type === 'weekly' ? 'weekly' : 'daily',
        weekly_target: spec.freq.type === 'weekly' ? spec.freq.n : null,
      }, (habit) => { createdId = habit.id })
      if (!ok) throw new Error('习惯没有创建成功，请重试')
      if (!createdId) {
        await habits.loadList()
        createdId = habits.habits.find((habit) => !before.has(habit.id))?.id ?? ''
      }
      if (createdId) {
        persistItemSettings('habit', createdId, {
          icon: spec.icon, habit_type: spec.kind, multi: spec.kind === 'amount',
          dailyTarget: spec.target, unit: spec.unit, frequency: spec.freq,
          note: spec.note, recoId: spec.recoId,
        }, ownerId)
      }
      return createdId
    },
    async createPlan(item) {
      const plansStore = usePlansStore()
      await plansStore.loadMonth(businessDate())
      let createdId = ''
      const ok = await plansStore.addPlan(
        businessDate(), { title: item.name, time: item.plan?.time },
        (plan) => { createdId = plan.id },
      )
      if (!ok) throw new Error('计划没有创建成功，请重试')
      return createdId
    },
    async createTask(item) {
      const due = addDays(businessDate(), item.task?.dueOffsetDays ?? 0)
      const note = item.task?.note || item.desc || '系统推荐 · 工作效率'
      if (canWriteF3) {
        const result = checked(await useTaskV2Store().create({
          title: item.name, note, due, priority: 'medium',
        }), '任务创建')
        return (result as { value: { id: string } }).value.id
      }
      if (f3Mode === 'legacy') {
        const tasks = useTasksStore()
        await tasks.fetchTasks()
        const before = new Set(tasks.tasks.map((task) => task.id))
        const ok = await tasks.addTask({
          title: item.name, priority: 'medium', status: 'todo', due, note,
        })
        if (!ok) throw new Error('任务没有创建成功，请重试')
        return tasks.tasks.find((task) => !before.has(task.id))?.id ?? ''
      }
      throw new Error('当前模式只读，不能添加推荐')
    },
    async createGoal(item) {
      if (!canWriteF3) throw new Error('当前模式只读，不能添加推荐')
      const result = checked(await useGoalsStore().creation.submit({
        name: item.name, description: item.desc || null,
        time_type: 'long', start_date: businessDate(),
      }), '目标创建')
      return (result as { value: { id: string } }).value.id
    },
    async createLongterm(item) {
      if (!canWriteF3) throw new Error('当前模式只读，不能添加推荐')
      const result = checked(await useLongTermPlansStore().creation.submit({
        name: item.name, description: item.desc || null,
        kind: 'staged', start_date: businessDate(), enable_phases: false,
      }), '长期计划创建')
      return (result as { value: { id: string } }).value.id
    },
    async createMilestone(goalId, threshold, habitIds) {
      checked(await useGoalsStore().milestoneCreation(goalId).submit({
        name: threshold.name,
        threshold_kind: threshold.kind, threshold_value: threshold.value,
        threshold_unit: threshold.unit ?? null,
        threshold_sources: habitIds.map((id) => ({ kind: 'habit' as const, id })),
        include_history: true,
      }), `里程碑「${threshold.name}」创建`)
    },
    async createPhase(planId, threshold, habitIds, position) {
      checked(await useLongTermPlansStore().phaseCreation(planId).submit({
        name: threshold.name, start_date: businessDate(), position,
        threshold_kind: threshold.kind, threshold_value: threshold.value,
        threshold_unit: threshold.unit ?? null,
        threshold_sources: habitIds.map((id) => ({ kind: 'habit' as const, id })),
        include_history: true,
      }), `阶段「${threshold.name}」创建`)
    },
    async linkGoalHabit(goalId, habitId) {
      checked(await useGoalsStore().relation('goal-habits', goalId, habitId, true), '习惯关联')
    },
    async linkPlanHabit(planId, habitId) {
      checked(await useLongTermPlansStore().relation('plan-habits', planId, habitId, { phase_id: null }), '习惯关联')
    },
    saveMarker(page, id, recoId) {
      saveRecoMarker(markerKind[page], id, recoId, ownerId)
    },
  }
}

async function addRecommendation(page: RecoPage, item: RecoItem) {
  if (busyId.value || alreadyHave(page, item)) return
  busyId.value = item.id
  try {
    const result = await addRecommendationFlow(page, item, recoDeps())
    if (result.failures.length) {
      message.warning(`已添加「${item.name}」，但有没完成的部分：${result.failures.join('；')}`)
    } else {
      message.success(`已添加「${item.name}」，可编辑可删`)
    }
  } catch (cause) {
    message.error(cause instanceof Error ? cause.message : '添加失败，请重试')
  } finally {
    busyId.value = ''
    void loadExisting()
    /* 添加按钮变「已添加」禁用后焦点会掉到 body，Escape 就关不掉面板；
     * 把焦点还给系统推荐开关，键盘用户能继续操作/关闭。 */
    recoToggle.value?.focus({ preventScroll: true })
  }
}
</script>

<template>
  <button ref="triggerButton" :class="buttonClass" type="button" :aria-label="ariaLabel || label"
    :disabled="disabled" @click="show">
    <BaseIcon :icon="icons.plus" :size="15" />{{ label }}
  </button>
  <BaseModal :open="open" :title="title" :width="560" @update:open="open = $event">
    <p class="create-menu__sub">想往生活里添点什么？</p>
    <div class="create-menu">
      <button v-for="item in items" :key="item.label" type="button"
        class="btn btn--ghost create-menu__item" @click="choose(item)">{{ item.label }}</button>
      <button v-if="showReco" ref="recoToggle" type="button" class="btn btn--ghost create-menu__item"
        :aria-expanded="recoOpen" @click="recoOpen = !recoOpen">
        系统推荐 — 不知道从哪开始，先看看这些
      </button>
    </div>
    <div v-if="showReco && recoOpen" class="reco-panel">
      <h3 class="reco-panel__title">系统推荐</h3>
      <p v-if="!catalog" class="reco-panel__hint">正在读取推荐…</p>
      <template v-else>
        <template v-for="page in recoPages" :key="page">
          <div v-if="recoPages.length > 1" class="reco-page">{{ pageLabels[page] }}</div>
          <template v-for="group in catalog[page]" :key="page + group.module">
            <div class="reco-module">{{ group.module }}</div>
            <div v-for="item in group.items" :key="item.id" class="reco-row">
              <HabitIconTile :icon="item.icon" :size="36" />
              <span class="reco-row__grow">
                <span class="reco-row__name" :title="item.name">{{ item.name }}</span>
                <span class="reco-row__note" :title="item.desc">{{ item.desc }}</span>
              </span>
              <button v-if="alreadyHave(page, item)" type="button" class="reco-add" disabled>已添加</button>
              <button v-else type="button" class="reco-add" :disabled="Boolean(busyId)"
                :aria-label="`添加推荐：${item.name}`" @click="addRecommendation(page, item)">
                {{ busyId === item.id ? '添加中…' : '添加' }}
              </button>
            </div>
          </template>
        </template>
      </template>
    </div>
  </BaseModal>
</template>

<style scoped>
.create-menu__sub { margin-bottom: 14px; color: var(--color-text-secondary); font-size: 13.5px; }
.create-menu { display: flex; flex-direction: column; gap: 10px; }
.create-menu__item {
  justify-content: flex-start; min-height: 48px; padding: 10px 14px; text-align: start;
  border: 1px solid var(--color-line); border-radius: var(--radius-md);
  background: var(--color-surface-2); color: var(--color-text); font-weight: 600;
}
.create-menu__item:hover { border-color: var(--color-line-strong); background: var(--color-surface-3); }
.reco-panel { margin-top: 14px; border-top: 1px dashed var(--color-line); padding-top: 14px; }
.reco-panel__title { font-size: 15px; font-weight: 700; }
.reco-panel__hint { color: var(--color-text-secondary); font-size: 13px; margin-top: 8px; }
.reco-page { font-size: 14px; font-weight: 700; margin: 16px 0 2px; }
.reco-module { font-size: 13px; font-weight: 700; color: var(--color-text-secondary); margin: 12px 0 8px; }
.reco-row {
  display: grid; grid-template-columns: 36px minmax(0, 1fr) auto; align-items: center; gap: 11px;
  padding: 10px 2px; border-bottom: 1px solid var(--color-line-soft);
}
.reco-row:last-child { border-bottom: 0; }
.reco-row__grow { display: grid; min-width: 0; }
.reco-row__name, .reco-row__note {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 22px;
}
.reco-row__name { font-weight: 600; }
.reco-row__note { font-size: 12.5px; color: var(--color-text-secondary); line-height: 18px; }
.reco-add {
  border: 1px solid var(--color-primary-border); background: var(--color-primary-soft);
  color: var(--color-primary-deep); border-radius: 10px; padding: 6px 14px;
  font: inherit; font-weight: 700; min-height: 36px; white-space: nowrap; cursor: pointer;
}
.reco-add:disabled {
  border-color: var(--color-line); background: var(--color-surface-3);
  color: var(--color-text-muted); cursor: default;
}
</style>
