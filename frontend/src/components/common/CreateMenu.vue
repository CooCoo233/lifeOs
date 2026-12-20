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
import { persistItemSettings } from '@/stores/itemSettings'
import { showRecommendations } from '@/stores/localPrefs'
import { addDays, businessDate } from '@/utils/date'
import {
  loadRecommendations, markRecoAdded, recoAddedIds,
  type RecoCatalog, type RecoItem, type RecoPage,
} from '@/utils/recommendations'

/**
 * 新建菜单：新建入口在前，「系统推荐」最后一项，点开在同一面板展开
 * 本页推荐（总菜单四模块一起摆），添加后留在面板里可连着加。
 * 页底不整区展示推荐；设置里可关入口。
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
const recoOpen = ref(false)
const catalog = ref<RecoCatalog>()
const added = ref<Set<string>>(new Set())
const busyId = ref('')
const recoToggle = ref<HTMLButtonElement>()
const existingNames = ref<Record<RecoPage, string[]>>({ habits: [], plans: [], tasks: [], goals: [], longterm: [] })

const pageLabels: Record<RecoPage, string> = {
  habits: '习惯', plans: '计划', tasks: '任务', goals: '目标', longterm: '长期计划',
}
const showReco = computed(() => showRecommendations.value && props.recoPages.length > 0)

async function loadExisting() {
  const names: Record<RecoPage, string[]> = { habits: [], plans: [], tasks: [], goals: [], longterm: [] }
  try {
    const habits = useHabitsStore()
    await habits.loadList()
    names.habits = habits.habits.map((habit) => habit.name)
  } catch { /* 读不到就不判重，添加时后端仍会校验 */ }
  try {
    const plansStore = usePlansStore()
    await plansStore.loadMonth(businessDate())
    names.plans = plansStore.getPlansByDate(businessDate()).map((plan) => plan.title)
  } catch { /* 同上 */ }
  if (f3Mode !== 'legacy') {
    const [goals, plans, tasks] = await Promise.allSettled([
      useGoalsStore().list(), useLongTermPlansStore().list(), useTaskV2Store().list(),
    ])
    if (goals.status === 'fulfilled') names.goals = goals.value.map((row) => row.name)
    if (plans.status === 'fulfilled') names.longterm = plans.value.map((row) => row.name)
    if (tasks.status === 'fulfilled') {
      names.tasks = (tasks.value as Array<{ title: string }>).map((row) => row.title)
    }
  } else {
    names.tasks = useTasksStore().tasks.map((task) => task.title)
  }
  existingNames.value = names
}

function show() {
  if (props.disabled) return
  open.value = true
  recoOpen.value = false
  added.value = recoAddedIds()
  void loadRecommendations().then((value) => { catalog.value = value })
  void loadExisting()
}

function choose(item: CreateMenuItem) {
  open.value = false
  item.action()
}

function alreadyHave(page: RecoPage, item: RecoItem): boolean {
  if (added.value.has(item.id)) return true
  const names = existingNames.value[page]
  return (item.similar.length ? item.similar : [item.name])
    .some((key) => names.some((name) => name.includes(key)))
}

async function createHabit(name: string, note: string, spec: {
  icon: string; kind: 'once' | 'amount'; target: number; unit: string
  freq: { type: 'daily' | 'weekly' | 'monthly' | 'interval'; n: number }; recoId?: string
}): Promise<string> {
  const habits = useHabitsStore()
  await habits.loadMonth(businessDate())
  let createdId = ''
  const ok = await habits.addHabit({
    name, note: note || null,
    frequency_kind: spec.freq.type === 'weekly' ? 'weekly' : 'daily',
    weekly_target: spec.freq.type === 'weekly' ? Math.min(spec.freq.n, 7) : null,
  }, (habit) => { createdId = habit.id })
  if (!ok) throw new Error('习惯没有创建成功，请重试')
  if (!createdId) {
    await habits.loadList()
    createdId = habits.habits.find((habit) => habit.name === name)?.id ?? ''
  }
  if (createdId) {
    persistItemSettings('habit', createdId, {
      icon: spec.icon, habit_type: spec.kind, multi: spec.kind === 'amount',
      dailyTarget: spec.target, unit: spec.unit, frequency: spec.freq,
      note, recoId: spec.recoId,
    })
  }
  return createdId
}

/** 派生习惯自动关联：已有同名就复用，不造重复条目。 */
async function ensureDerivedHabit(item: RecoItem): Promise<string> {
  const derive = item.derive
  if (!derive) return ''
  const habits = useHabitsStore()
  await habits.loadList()
  const existing = habits.habits.find((habit) => habit.name.includes(derive.key))
  if (existing) return existing.id
  return createHabit(derive.name, derive.note, {
    icon: derive.icon, kind: derive.kind, target: derive.target, unit: derive.unit,
    freq: { type: 'daily', n: 1 },
  })
}

async function addRecommendation(page: RecoPage, item: RecoItem) {
  if (busyId.value || alreadyHave(page, item)) return
  busyId.value = item.id
  try {
    let msg = `已添加「${item.name}」，可编辑可删`
    if (page === 'habits' && item.habit) {
      await createHabit(item.name, item.habit.note, {
        icon: item.icon, kind: item.habit.kind, target: item.habit.target,
        unit: item.habit.unit, freq: item.habit.freq, recoId: item.id,
      })
    } else if (page === 'plans') {
      const plansStore = usePlansStore()
      await plansStore.loadMonth(businessDate())
      const ok = await plansStore.addPlan(businessDate(), { title: item.name, time: item.plan?.time })
      if (!ok) throw new Error('计划没有创建成功，请重试')
      msg = `已添加计划「${item.name}」，在计划页可改可删`
    } else if (page === 'tasks') {
      const due = addDays(businessDate(), item.task?.dueOffsetDays ?? 0)
      if (canWriteF3) {
        const result = await useTaskV2Store().create({
          title: item.name, note: item.task?.note || '系统推荐 · 工作效率', due, priority: 'medium',
        })
        if (result.kind === 'rejected') throw new Error('任务没有创建成功，请重试')
      } else if (f3Mode === 'legacy') {
        const ok = await useTasksStore().addTask({
          title: item.name, priority: 'medium', status: 'todo', due,
          note: item.task?.note || '系统推荐 · 工作效率',
        })
        if (!ok) throw new Error('任务没有创建成功，请重试')
      } else {
        throw new Error('当前模式只读，不能添加推荐')
      }
    } else if (page === 'goals') {
      if (!canWriteF3) throw new Error('当前模式只读，不能添加推荐')
      const habitId = await ensureDerivedHabit(item)
      const goals = useGoalsStore()
      const result = await goals.creation.submit({
        name: item.name, description: '目标 10000 元 · 记账习惯已自动关联',
        time_type: 'long', start_date: businessDate(),
      })
      if (result.kind !== 'confirmed') throw new Error('目标创建结果未确认，请到目标页核对')
      const goalId = result.value.id
      for (const milestone of ['累计记账 30 次', '存到 5000 元', '存到 10000 元']) {
        await goals.milestoneCreation(goalId).submit({ name: milestone })
      }
      if (habitId) await goals.relation('goal-habits', goalId, habitId, true)
      msg = '已添加目标，记账习惯已关联'
    } else if (page === 'longterm') {
      if (!canWriteF3) throw new Error('当前模式只读，不能添加推荐')
      const habitId = await ensureDerivedHabit(item)
      const plans = useLongTermPlansStore()
      const result = await plans.creation.submit({
        name: item.name, description: '系统推荐 · 学习成长，习惯已自动关联',
        kind: 'staged', start_date: businessDate(),
        end_date: addDays(businessDate(), 89), enable_phases: false,
      })
      if (result.kind !== 'confirmed') throw new Error('长期计划创建结果未确认，请到长期计划页核对')
      const planId = result.value.id
      await plans.phaseCreation(planId).submit({ name: '累计打卡 30 次', start_date: businessDate(), position: 0 })
      await plans.phaseCreation(planId).submit({ name: '累计打卡 60 次', start_date: businessDate(), position: 1 })
      if (habitId) await plans.relation('plan-habits', planId, habitId, { phase_id: null })
      msg = '已添加长期计划，习惯已关联'
    }
    markRecoAdded(item.id)
    added.value = new Set([...added.value, item.id])
    existingNames.value = {
      ...existingNames.value,
      [page]: [...existingNames.value[page], item.name],
    }
    message.success(msg)
  } catch (cause) {
    message.error(cause instanceof Error ? cause.message : '添加失败，请重试')
  } finally {
    busyId.value = ''
    /* 添加按钮变「已添加」禁用后焦点会掉到 body，Escape 就关不掉面板；
     * 把焦点还给系统推荐开关，键盘用户能继续操作/关闭。 */
    recoToggle.value?.focus({ preventScroll: true })
  }
}
</script>

<template>
  <button :class="buttonClass" type="button" :aria-label="ariaLabel || label"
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
.create-menu__item { justify-content: flex-start; min-height: 44px; text-align: start; }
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
