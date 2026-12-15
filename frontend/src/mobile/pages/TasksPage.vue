<script setup lang="ts">
import { computed, inject, onMounted, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MobileTop from '@/mobile/parts/MobileTop.vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import GoalMeta from '@/mobile/parts/GoalMeta.vue'
import { useAppStore } from '@/stores/app'
import { useTasksStore } from '@/stores/tasks'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useTaskV2Store } from '@/stores/taskV2'
import { f3Mode } from '@/config/api'
import { groupTasks } from '@/mobile/logic'
import { badgeFor } from '@/mobile/offline'
import { removeEntity, setTaskDone, taskOverlay } from '@/mobile/actions'
import { reportError, showUndo } from '@/mobile/feedback'
import { useEdgeSpring } from '@/mobile/spring'
import type { GoalResource, PlanResource } from '@/types/planning'
import type { TaskResourceV2 } from '@/types/taskV2'
import type { Task } from '@/types'

const app = useAppStore()
const legacyTasks = useTasksStore()
const goalsStore = useGoalsStore()
const longStore = useLongTermPlansStore()
const taskV2 = useTaskV2Store()
const route = useRoute()
const router = useRouter()
const modern = f3Mode !== 'legacy'
const createRequest = inject<Ref<string>>('mobileCreate', ref(''))
const localSegment = ref<'task' | 'goal' | 'long'>('task')
const segment = computed(() => route.name === 'goals' ? 'goal' : route.name === 'long-term-plans' ? 'long' : localSegment.value)
const editor = ref<'task' | 'goal' | 'long' | ''>('')
const task = ref<Task>()
const coreTask = ref<TaskResourceV2>()
const goal = ref<GoalResource>()
const longPlan = ref<PlanResource>()
const goals = ref<GoalResource[]>([])
const longs = ref<PlanResource[]>([])
const coreTasks = ref<TaskResourceV2[]>([])
const error = ref('')
const doneOpen = ref(true)
const hint = ref(false)
const reduced = ref(window.matchMedia('(prefers-reduced-motion: reduce)').matches)
const edges = ref<{ left: number; right: number } | null>(null)
const spring = useEdgeSpring(edges, reduced)
const track = ref<HTMLElement>()
const labels = ['任务', '目标', '长期计划']
function dueText(due?: string | null) {
  if (!due) return '没有截止日期'
  return due === app.today ? '今天' : due
}

const legacyGroups = computed(() => groupTasks(
  legacyTasks.tasks.map((item) => ({ ...item, done: taskOverlay(item.id, item.status === 'done'), life: undefined, status: item.status })),
  app.today,
))
const coreGroups = computed(() => groupTasks(
  coreTasks.value.map((item) => ({
    ...item,
    done: taskOverlay(item.id, item.outcome === 'completed' || item.status === 'completed'),
  })),
  app.today,
))
const legacyHasTasks = computed(() => legacyGroups.value.due.length + legacyGroups.value.doing.length + legacyGroups.value.done.length > 0)
const coreHasTasks = computed(() => coreGroups.value.due.length + coreGroups.value.doing.length + coreGroups.value.done.length > 0)

function measure() {
  const root = track.value
  const index = segment.value === 'goal' ? 1 : segment.value === 'long' ? 2 : 0
  const cell = root?.querySelectorAll<HTMLElement>('button')[index]
  if (!root || !cell) return
  const box = root.getBoundingClientRect()
  const item = cell.getBoundingClientRect()
  edges.value = { left: item.left - box.left, right: item.right - box.left }
}
watch(segment, () => requestAnimationFrame(measure))
onMounted(() => {
  measure()
  if (!sessionStorage.getItem('lifeos.mobile.task-hint') && !reduced.value) {
    hint.value = true
    sessionStorage.setItem('lifeos.mobile.task-hint', '1')
  }
  void load()
})
async function load() {
  error.value = ''
  try {
    if (modern) {
      goals.value = await goalsStore.list()
      longs.value = await longStore.list()
      coreTasks.value = await taskV2.list()
    } else await legacyTasks.fetchTasks()
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '没有读到列表' }
}
function choose(index: number) {
  const next = index === 1 ? 'goal' : index === 2 ? 'long' : 'task'
  localSegment.value = next
  if (!modern) return
  void router.push(next === 'goal' ? '/goals' : next === 'long' ? '/long-term-plans' : '/tasks')
}
watch(createRequest, (value) => {
  if (value === 'task' || value === 'goal' || value === 'long') {
    editor.value = value
    task.value = undefined
    coreTask.value = undefined
    goal.value = undefined
    longPlan.value = undefined
    createRequest.value = ''
  }
})
async function toggleLegacy(item: Task, done: boolean) {
  try {
    const state = await setTaskDone(item.id, !done)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : '已更新任务', () => setTaskDone(item.id, done))
  } catch (cause) { reportError(cause) }
}
async function toggleCore(item: TaskResourceV2, done: boolean) {
  try {
    const state = await setTaskDone(item.id, !done, item)
    if (state !== 'cleared') showUndo(state === 'queued' ? '已记在本机，联网后同步' : '已更新任务', () => setTaskDone(item.id, done))
    if (state === 'synced') await load()
  } catch (cause) { reportError(cause) }
}
async function destroy(kind: 'tasks' | 'goals' | 'plans', id: string) {
  try {
    await removeEntity(kind, id)
    showUndo('已删除', async () => { throw new Error('请到回收站恢复。离线时不会假装已经恢复。') })
    await load()
  } catch (cause) { reportError(cause) }
}
const pillStyle = computed(() => ({ left: `${spring.left.value}px`, width: `${Math.max(0, spring.right.value - spring.left.value)}px` }))
</script>

<template>
  <div data-testid="mobile-tasks">
    <MobileTop title="任务" />
    <div ref="track" class="m-seg" role="tablist">
      <i class="m-seg__pill" :style="pillStyle" />
      <button v-for="(label, index) in labels" :key="label" class="m-seg__btn" :class="{ 'is-on': (segment === 'task' ? 0 : segment === 'goal' ? 1 : 2) === index }" type="button" @click="choose(index)">{{ label }}</button>
    </div>
    <p v-if="!modern && segment !== 'task'" class="m-card">当前工作区没有{{ segment === 'goal' ? '目标' : '长期计划' }}接口，这里不会显示示例数据。</p>
    <p v-if="error" class="m-error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
    <template v-if="segment === 'task' && !modern">
      <EmptyState v-if="!legacyHasTasks" title="还没有任务" body="未开始、还没到截止日期的任务也会留在进行中。" action="新建任务" @act="editor = 'task'" />
      <h2 v-if="legacyGroups.due.length" class="m-group">今天到期</h2>
      <SwipeRow v-for="(item, index) in legacyGroups.due" :key="item.id" :hint="hint && index === 0" :actions="[{ id: 'complete', label: '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="task = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleLegacy(item, item.done)">
        <div class="m-task" :class="{ 'is-done': item.done }">
          <div class="m-task__body"><strong>{{ item.title }}</strong><small class="m-row__meta"><span>{{ dueText(item.due) }}</span><span class="m-chip" :class="item.priority === 'high' ? 'is-high' : ''">{{ item.priority === 'high' ? '高优先级' : item.priority === 'low' ? '低优先级' : '普通' }}</span></small></div>
          <button class="m-pencil" type="button" aria-label="编辑" @click.stop="task = item; editor = 'task'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button>
          <button class="m-check" :class="{ 'is-on': item.done }" type="button" @click.stop="toggleLegacy(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button>
        </div>
      </SwipeRow>
      <h2 v-if="legacyGroups.doing.length" class="m-group">进行中</h2>
      <SwipeRow v-for="item in legacyGroups.doing" :key="item.id" :actions="[{ id: 'complete', label: '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="task = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleLegacy(item, item.done)">
        <div class="m-task"><div class="m-task__body"><strong>{{ item.title }}</strong><small class="m-row__meta"><span>{{ dueText(item.due) }}</span><span class="m-chip" :class="item.priority === 'high' ? 'is-high' : ''">{{ item.priority === 'high' ? '高优先级' : item.priority === 'low' ? '低优先级' : '普通' }}</span></small></div><button class="m-pencil" type="button" aria-label="编辑" @click.stop="task = item; editor = 'task'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button><button class="m-check" type="button" @click.stop="toggleLegacy(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button></div>
      </SwipeRow>
      <h2 v-if="legacyGroups.done.length" class="m-group"><button type="button" @click="doneOpen = !doneOpen">已完成 {{ doneOpen ? '收起' : '展开' }}</button></h2>
      <SwipeRow v-for="item in doneOpen ? legacyGroups.done : []" :key="item.id" :actions="[{ id: 'complete', label: '取消', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="task = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleLegacy(item, item.done)">
        <div class="m-row is-done"><button class="m-check is-on" type="button" @click.stop="toggleLegacy(item, item.done)"><i /></button><div class="m-row__main"><strong class="m-row__title">{{ item.title }}</strong></div></div>
      </SwipeRow>
    </template>
    <template v-else-if="segment === 'task'">
      <EmptyState v-if="!coreHasTasks" title="还没有任务" body="未开始、还没到截止日期的任务也会留在进行中。" action="新建任务" @act="editor = 'task'" />
      <h2 v-if="coreGroups.due.length" class="m-group">今天到期</h2>
      <SwipeRow v-for="(item, index) in coreGroups.due" :key="item.id" :hint="hint && index === 0" :actions="[{ id: 'complete', label: '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="coreTask = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleCore(item, item.done)">
        <div class="m-task" :class="{ 'is-done': item.done }"><div class="m-task__body"><strong>{{ item.title }}</strong><small class="m-row__meta"><span class="m-chip">{{ item.priority === 'high' ? '高优先级' : '普通' }}</span></small></div><button class="m-check" :class="{ 'is-on': item.done }" type="button" @click.stop="toggleCore(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button></div>
      </SwipeRow>
      <h2 v-if="coreGroups.doing.length" class="m-group">进行中</h2>
      <SwipeRow v-for="item in coreGroups.doing" :key="item.id" :actions="[{ id: 'complete', label: '完成', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]" @open="coreTask = item; editor = 'task'" @action="(id) => id === 'delete' ? destroy('tasks', item.id) : toggleCore(item, item.done)">
        <div class="m-task"><div class="m-task__body"><strong>{{ item.title }}</strong><small class="m-row__meta">{{ item.life === 'not_started' ? '未开始' : '进行中' }}{{ item.due ? ` · ${item.due}` : ' · 没有截止日期' }}</small></div><button class="m-pencil" type="button" aria-label="编辑" @click.stop="coreTask = item; editor = 'task'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg></button><button class="m-check" type="button" @click.stop="toggleCore(item, item.done)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg></button></div>
      </SwipeRow>
      <h2 v-if="coreGroups.done.length" class="m-group"><button type="button" @click="doneOpen = !doneOpen">已完成 {{ doneOpen ? '收起' : '展开' }}</button></h2>
      <article v-for="item in doneOpen ? coreGroups.done : []" :key="item.id" class="m-row is-done"><strong class="m-row__title">{{ item.title }}</strong></article>
    </template>
    <template v-else-if="segment === 'goal' && modern">
      <EmptyState v-if="!goals.length" title="还没有目标" body="目标用来收纳一组想完成的事。" action="新建目标" @act="editor = 'goal'" />
      <RouterLink v-for="item in goals" :key="item.id" class="m-card" :to="`/goals/${item.id}`" style="display:block">
        <strong>{{ item.name }}</strong>
        <GoalMeta :id="item.id" />
        <p class="m-kicker">{{ item.target_date || '没有目标日期' }}</p>
        <button class="m-text-btn" type="button" @click.prevent="goal = item; editor = 'goal'">编辑</button>
      </RouterLink>
    </template>
    <template v-else-if="segment === 'long' && modern">
      <EmptyState v-if="!longs.length" title="还没有长期计划" body="一段持续去做的安排可以从这里开始。" action="新建长期计划" @act="editor = 'long'" />
      <article v-for="item in longs" :key="item.id" class="m-card">
        <strong>{{ item.name }}</strong>
        <p class="m-kicker">{{ item.start_date }} → {{ item.end_date || '未设结束' }} · {{ item.kind === 'staged' ? '分阶段' : item.kind === 'ongoing' ? '持续' : '临时' }}</p>
        <button class="m-text-btn" type="button" @click="longPlan = item; editor = 'long'">编辑</button>
      </article>
    </template>
    <RecordSheet v-if="editor === 'task'" kind="task" title="任务" :date="app.today" :task="task" :core-task="coreTask" @close="editor = ''" @done="editor = ''; load()" />
    <RecordSheet v-if="editor === 'goal'" kind="goal" title="目标" :date="app.today" :goal="goal" @close="editor = ''" @done="editor = ''; load()" />
    <RecordSheet v-if="editor === 'long'" kind="long" title="长期计划" :date="app.today" :long-plan="longPlan" @close="editor = ''" @done="editor = ''; load()" />
  </div>
</template>
