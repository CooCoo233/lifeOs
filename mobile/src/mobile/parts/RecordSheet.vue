<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import CalendarSheet from '@/mobile/parts/CalendarSheet.vue'
import TimeSheet from '@/mobile/parts/TimeSheet.vue'
import OptionSheet from '@/mobile/parts/OptionSheet.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import { habitIconList, isHabitIcon } from '@/mobile/icons'
import { canWriteF3, f3Mode } from '@/config/api'
import { planningApi } from '@/utils/planningApi'
import { useGoalsStore } from '@/stores/goals'
import {
  removeEntity, saveCoreTask, saveGoalDraft, saveHabitDraft, saveLegacyTask, saveLongPlan, saveMilestone, savePlanDraft,
} from '@/mobile/actions'
import { saveDisplayName } from '@/mobile/profile'
import { reportError } from '@/mobile/feedback'
import type { GoalResource, MilestoneResource, PlanResource } from '@/types/planning'
import type { TaskResourceV2 } from '@/types/taskV2'
import type { PlanItem, Task } from '@/types'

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

const name = ref('')
const note = ref('')
const time = ref('')
const due = ref('')
const priority = ref<'high' | 'medium' | 'low'>('medium')
const frequency = ref<'daily' | 'weekly'>('daily')
const weekly = ref(3)
const icon = ref('star')
const remind = ref('')
const planKind = ref<'staged' | 'ongoing' | 'temporary'>('staged')
const start = ref(props.date)
const end = ref('')
const goalLink = ref('')
const iconsOpen = ref(false)
const picker = ref<'date' | 'time' | 'due' | 'start' | 'end' | 'priority' | 'frequency' | 'kind' | 'goal' | 'count' | ''>('')
const busy = ref(false)
const error = ref('')
const confirmDelete = ref(false)
const goals = ref<GoalResource[]>([])

const modern = f3Mode !== 'legacy'
const iconRows = computed(() => iconsOpen.value || habitIconList.findIndex((item) => item.id === icon.value) > 7
  ? habitIconList : habitIconList.slice(0, 8))

watch(() => props.title, reset, { immediate: true })

function reset() {
  name.value = props.plan?.title || props.task?.title || props.coreTask?.title || props.goal?.name || props.longPlan?.name || props.milestone?.name || props.serverName || ''
  note.value = props.task?.note || props.coreTask?.note || props.goal?.description || props.longPlan?.description || props.milestone?.description || ''
  time.value = props.plan?.time || ''
  due.value = props.task?.due || props.coreTask?.due || props.goal?.target_date || props.milestone?.expected_on || ''
  priority.value = props.task?.priority || props.coreTask?.priority || 'medium'
  icon.value = isHabitIcon(props.icon || '') ? props.icon || 'star' : 'star'
  remind.value = props.remind || ''
  start.value = props.longPlan?.start_date || props.date
  end.value = props.longPlan?.end_date || ''
  planKind.value = props.longPlan?.kind || 'staged'
  error.value = ''
  confirmDelete.value = false
  if (props.kind === 'task' && modern) void loadGoals()
}

async function loadGoals() {
  try { goals.value = await useGoalsStore().list() } catch { goals.value = [] }
}

const priorityLabel = computed(() => ({ high: '高', medium: '普通', low: '低' })[priority.value])
const kindLabel = computed(() => ({ staged: '分阶段', ongoing: '持续', temporary: '临时' })[planKind.value])

async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (props.kind === 'profile') {
      saveDisplayName(name.value)
      emit('done', 'local')
      return
    }
    if (!name.value.trim()) throw new Error('请填写名称')
    if (props.kind === 'habit') {
      const state = await saveHabitDraft({
        habitId: props.habitId, name: name.value.trim(), note: note.value, frequency: frequency.value,
        weeklyTarget: frequency.value === 'weekly' ? weekly.value : null, icon: icon.value, remind: remind.value,
        effectiveFrom: props.date,
      })
      emit('done', state)
    } else if (props.kind === 'plan') {
      const state = await savePlanDraft(props.plan?.id, { title: name.value.trim(), time: time.value || undefined }, props.date)
      emit('done', state)
    } else if (props.kind === 'task' && props.coreTask) {
      const state = await saveCoreTask(props.coreTask, { title: name.value.trim(), priority: priority.value, due: due.value, note: note.value })
      if (goalLink.value && state === 'synced') await planningApi.link('goal-tasks', goalLink.value, props.coreTask.id)
      emit('done', state)
    } else if (props.kind === 'task' && modern && canWriteF3 && !props.task) {
      const state = await saveCoreTask(undefined, { title: name.value.trim(), priority: priority.value, due: due.value, note: note.value })
      emit('done', state)
    } else if (props.kind === 'task') {
      const state = await saveLegacyTask(props.task?.id, {
        title: name.value.trim(), priority: priority.value, status: props.task?.status || 'todo', due: due.value || undefined, note: note.value || undefined,
      })
      emit('done', state)
    } else if (props.kind === 'goal') {
      const state = await saveGoalDraft(props.goal, { name: name.value.trim(), description: note.value, target: due.value })
      emit('done', state)
    } else if (props.kind === 'long') {
      const state = await saveLongPlan(props.longPlan, {
        name: name.value.trim(), description: note.value || null, kind: planKind.value, start_date: start.value, end_date: end.value || null,
      })
      emit('done', state)
    } else if (props.kind === 'milestone' && props.goalId) {
      const state = await saveMilestone(props.goalId, props.milestone, { name: name.value.trim(), description: note.value, expected: due.value })
      emit('done', state)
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
  <BottomSheet :title="title" @close="emit('close')">
    <label class="m-kicker">名称<input v-model="name" class="m-input" maxlength="80" /></label>
    <template v-if="props.kind === 'habit'">
      <div class="m-icon-grid">
        <button v-for="item in iconRows" :key="item.id" type="button" :class="{ 'is-on': icon === item.id }" @click="icon = item.id">
          <HabitGlyph :id="item.id" :tint="item.tint === 'green' ? undefined : item.tint" />{{ item.label }}
        </button>
      </div>
      <button class="m-text-btn" type="button" @click="iconsOpen = !iconsOpen">{{ iconsOpen ? '收起图标' : '展开所有图标' }}</button>
      <button class="m-field" type="button" @click="picker = 'frequency'"><span>每日目标</span><strong>{{ frequency === 'daily' ? '每天' : `每周 ${weekly} 次` }}</strong></button>
      <button class="m-field" type="button" @click="picker = 'time'"><span>提醒</span><strong>{{ remind || '不提醒' }}</strong></button>
      <p class="m-hint">图标和提醒只保存在这台设备，不会推送通知。</p>
    </template>
    <button v-if="props.kind === 'plan'" class="m-field" type="button" @click="picker = 'time'"><span>时间</span><strong>{{ time || '不设时间' }}</strong></button>
    <p v-if="props.kind === 'plan'" class="m-hint">每日计划接口只保存一个时间。</p>
    <template v-if="props.kind === 'task'">
      <button class="m-field" type="button" @click="picker = 'due'"><span>截止日期</span><strong>{{ due || '无' }}</strong></button>
      <button class="m-field" type="button" @click="picker = 'priority'"><span>优先级</span><strong>{{ priorityLabel }}</strong></button>
      <button v-if="modern && coreTask" class="m-field" type="button" @click="picker = 'goal'"><span>关联目标</span><strong>{{ goals.find(item => item.id === goalLink)?.name || '不更改' }}</strong></button>
    </template>
    <template v-if="props.kind === 'goal' || props.kind === 'milestone'">
      <button class="m-field" type="button" @click="picker = 'due'"><span>{{ props.kind === 'goal' ? '目标日期' : '预期日期' }}</span><strong>{{ due || '无' }}</strong></button>
    </template>
    <template v-if="props.kind === 'long'">
      <button class="m-field" type="button" @click="picker = 'kind'"><span>类型</span><strong>{{ kindLabel }}</strong></button>
      <button class="m-field" type="button" @click="picker = 'start'"><span>开始</span><strong>{{ start }}</strong></button>
      <button class="m-field" type="button" @click="picker = 'end'"><span>结束</span><strong>{{ end || '无' }}</strong></button>
    </template>
    <textarea v-if="props.kind !== 'profile' && props.kind !== 'plan'" v-model="note" class="m-area" maxlength="500" placeholder="备注" />
    <p v-if="props.kind === 'profile'" class="m-hint">这是本机显示名，账号昵称仍是 {{ serverName || '未命名' }}。没有修改账号昵称的接口。</p>
    <p v-if="error" class="m-error" role="alert">{{ error }}</p>
    <p v-if="confirmDelete" class="m-error">再次点删除才会提交。离线时不会删除。</p>
    <template #footer>
      <div class="m-actions">
        <button class="m-primary" type="button" :disabled="busy" @click="save">保存</button>
        <button v-if="habitId || plan || task || coreTask || goal || longPlan || milestone" class="m-danger" type="button" :disabled="busy" @click="destroy">{{ confirmDelete ? '确认删除' : '删除' }}</button>
      </div>
    </template>
  </BottomSheet>
  <CalendarSheet v-if="picker === 'due' || picker === 'start' || picker === 'end'" :value="picker === 'start' ? start : picker === 'end' ? end : due" :today="date" @close="picker = ''" @pick="(value) => { if (picker === 'start') start = value; else if (picker === 'end') end = value; else due = value; picker = '' }" />
  <TimeSheet v-if="picker === 'time'" :value="props.kind === 'habit' ? remind : time" @close="picker = ''" @pick="(value) => { if (props.kind === 'habit') remind = value; else time = value; picker = '' }" />
  <OptionSheet v-if="picker === 'priority'" title="优先级" :selected="priority" :options="[{ id: 'high', label: '高' }, { id: 'medium', label: '普通' }, { id: 'low', label: '低' }]" @close="picker = ''" @pick="(id) => { if (id === 'high' || id === 'low' || id === 'medium') priority = id; picker = '' }" />
  <OptionSheet v-if="picker === 'frequency'" title="每日目标" :selected="frequency" :options="[{ id: 'daily', label: '每天' }, { id: 'weekly', label: '每周几次' }]" @close="picker = ''" @pick="(id) => { frequency = id === 'weekly' ? 'weekly' : 'daily'; picker = id === 'weekly' ? 'count' : '' }" />
  <OptionSheet v-if="picker === 'kind'" title="类型" :selected="planKind" :options="[{ id: 'staged', label: '分阶段' }, { id: 'ongoing', label: '持续' }, { id: 'temporary', label: '临时' }]" @close="picker = ''" @pick="(id) => { if (id === 'ongoing' || id === 'temporary' || id === 'staged') planKind = id; picker = '' }" />
  <OptionSheet v-if="picker === 'goal'" title="关联目标" :selected="goalLink" :options="[{ id: '', label: '不更改' }, ...goals.map(item => ({ id: item.id, label: item.name }))]" @close="picker = ''" @pick="(id) => { goalLink = id; picker = '' }" />
  <BottomSheet v-if="picker === 'count'" title="每周次数" stacked @close="picker = ''">
    <div class="m-actions">
      <button class="m-ghost" type="button" @click="weekly = Math.max(1, weekly - 1)">少一次</button>
      <strong>{{ weekly }}</strong>
      <button class="m-ghost" type="button" @click="weekly = Math.min(7, weekly + 1)">多一次</button>
    </div>
  </BottomSheet>
</template>
