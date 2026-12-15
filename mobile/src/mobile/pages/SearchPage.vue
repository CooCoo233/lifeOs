<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { f3Mode } from '@/config/api'
import { matchesQuery, splitHighlight, type SearchDoc, type SearchKind } from '@/mobile/logic'
import type { RouteLocationRaw } from 'vue-router'

const router = useRouter()
const habits = useHabitsStore()
const plans = usePlansStore()
const tasks = useTasksStore()
const query = ref('')
const scope = ref<SearchKind | 'all'>('all')
const docs = ref<SearchDoc[]>([])
const error = ref('')
const recent = ref<string[]>([])
const scopes: Array<{ id: SearchKind | 'all'; label: string }> = [
  { id: 'all', label: '全部' }, { id: 'task', label: '任务' }, { id: 'habit', label: '习惯' },
  { id: 'plan', label: '计划' }, { id: 'goal', label: '目标' }, { id: 'milestone', label: '里程碑' },
]
try {
  const saved = JSON.parse(sessionStorage.getItem('lifeos.mobile.recent-search') || '[]') as unknown
  if (Array.isArray(saved)) recent.value = saved.filter((item): item is string => typeof item === 'string').slice(0, 8)
} catch { /* 最近搜索只在本次会话。 */ }

const milestoneGoals = ref<Record<string, string>>({})
async function load() {
  error.value = ''
  try {
    await habits.loadList()
    const next: SearchDoc[] = [
      ...habits.habits.map((habit) => ({ id: habit.id, kind: 'habit' as const, title: habit.name, note: habit.note || '' })),
      ...plans.plans.map((plan) => ({ id: plan.id, kind: 'plan' as const, title: plan.title, note: '' })),
      ...tasks.tasks.map((task) => ({ id: task.id, kind: 'task' as const, title: task.title, note: task.note || '' })),
    ]
    if (f3Mode !== 'legacy') {
      const goalRows = await useGoalsStore().list()
      const longRows = await useLongTermPlansStore().list()
      next.push(...goalRows.map((goal) => ({ id: goal.id, kind: 'goal' as const, title: goal.name, note: goal.description || '' })))
      next.push(...longRows.map((plan) => ({ id: plan.id, kind: 'long-plan' as const, title: plan.name, note: plan.description || '' })))
      const links: Record<string, string> = {}
      for (const goal of goalRows.slice(0, 20)) {
        const rows = await useGoalsStore().milestones(goal.id)
        for (const row of rows) {
          next.push({ id: row.id, kind: 'milestone', title: row.name, note: row.description || '' })
          links[row.id] = goal.id
        }
      }
      milestoneGoals.value = links
    }
    docs.value = next
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '搜索数据没有读全' }
}
void load()
const results = computed(() => docs.value.filter((doc) => (scope.value === 'all' || doc.kind === scope.value) && matchesQuery(doc, query.value)))
function remember() {
  const text = query.value.trim()
  if (!text) return
  recent.value = [text, ...recent.value.filter((item) => item !== text)].slice(0, 8)
  sessionStorage.setItem('lifeos.mobile.recent-search', JSON.stringify(recent.value))
}
function open(doc: SearchDoc) {
  remember()
  const to: RouteLocationRaw = doc.kind === 'habit' ? { name: 'habits', query: { edit: doc.id } }
    : doc.kind === 'plan' ? { name: 'plans', query: { edit: doc.id } }
    : doc.kind === 'task' ? { name: 'tasks', query: { edit: doc.id } }
    : doc.kind === 'goal' ? { name: 'goal-detail', params: { id: doc.id } }
    : doc.kind === 'long-plan' ? { name: 'long-term-plans', query: { edit: doc.id } }
    : { name: 'goal-detail', params: { id: milestoneGoals.value[doc.id] || doc.id }, query: { milestone: doc.id } }
  void router.push(to)
}
const kindLabel: Record<SearchKind, string> = { task: '任务', habit: '习惯', plan: '计划', goal: '目标', milestone: '里程碑', 'long-plan': '长期计划' }
</script>

<template>
  <div data-testid="mobile-search">
    <header class="m-subhead"><button class="m-icon-btn" type="button" aria-label="返回" @click="router.back()">‹</button><h1>搜索</h1></header>
    <input v-model="query" class="m-input m-search" type="search" placeholder="搜索标题和备注" aria-label="搜索">
    <div class="m-pills">
      <button v-for="item in scopes" :key="item.id" type="button" :class="{ 'is-on': scope === item.id }" @click="scope = item.id">{{ item.label }}</button>
    </div>
    <p v-if="!query && recent.length" class="m-kicker">最近搜索</p>
    <div v-if="!query" class="m-pills"><button v-for="item in recent" :key="item" type="button" @click="query = item">{{ item }}</button></div>
    <p v-if="error" class="m-error">{{ error }}</p>
    <p v-else-if="query && !results.length" class="m-kicker">没有匹配。只搜索这台设备已经读到的标题和备注。</p>
    <button v-for="doc in results" :key="doc.kind + doc.id" class="m-row" type="button" @click="open(doc)">
      <span class="m-row__main">
        <strong class="m-row__title"><template v-for="(part, index) in splitHighlight(doc.title, query)" :key="index"><mark v-if="part.hit" class="m-hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></strong>
        <small class="m-row__meta">{{ kindLabel[doc.kind] }} <template v-for="(part, index) in splitHighlight(doc.note, query)" :key="`n${index}`"><mark v-if="part.hit" class="m-hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></small>
      </span>
    </button>
  </div>
</template>
