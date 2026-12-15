<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { f3Mode } from '@/config/api'
import { addMonths, getMonthDays, getWeekday, parseDateString } from '@/utils/date'
import { heatLevel } from '@/mobile/logic'
import { useDelayedFlag } from '@/mobile/delayed'
import type { DateString } from '@/types'

const app = useAppStore()
const habits = useHabitsStore()
const plans = usePlansStore()
const tasks = useTasksStore()
const router = useRouter()
const cursor = ref(app.currentDate)
const loading = computed(() => !habits.isMonthReady(cursor.value) && !habits.getLoadError(cursor.value))
const skeleton = useDelayedFlag(() => loading.value)
watch(cursor, (date) => { void habits.loadMonth(date); void plans.loadMonth(date) }, { immediate: true })
const days = computed(() => getMonthDays(parseDateString(cursor.value).getUTCFullYear(), parseDateString(cursor.value).getUTCMonth()))
const blanks = computed(() => getWeekday(days.value[0]))
function rate(date: DateString): number | null {
  if (!habits.isMonthReady(date) || !plans.isMonthReady(date)) return null
  const habit = habits.getDailySummary(date)
  const plan = plans.getDailySummary(date)
  const task = f3Mode === 'legacy' && tasks.ready ? tasks.getDailySummary(date) : { done: 0, total: 0 }
  const total = habit.total + plan.total + task.total
  if (!total) return 0
  return Math.round((habit.done + plan.done + task.done) / total * 100)
}
function open(date: DateString) {
  app.setCurrentDate(date)
  void router.push('/dashboard')
}
</script>

<template>
  <div data-testid="mobile-history">
    <header class="m-subhead"><RouterLink class="m-icon-btn" to="/me" aria-label="返回">‹</RouterLink><h1>历史记录</h1></header>
    <div class="m-cal__nav">
      <button class="m-icon-btn" type="button" aria-label="上个月" @click="cursor = addMonths(cursor, -1)">‹</button>
      <strong>{{ cursor.slice(0, 4) }}年{{ Number(cursor.slice(5, 7)) }}月</strong>
      <button class="m-icon-btn" type="button" aria-label="下个月" @click="cursor = addMonths(cursor, 1)">›</button>
    </div>
    <p v-if="habits.getLoadError(cursor)" class="m-error">{{ habits.getLoadError(cursor) }}</p>
    <div v-else-if="skeleton" class="m-skeleton"><i /></div>
    <div v-else class="m-heat" aria-label="月历热力图">
      <span v-for="name in ['日','一','二','三','四','五','六']" :key="name" class="m-kicker" style="text-align:center">{{ name }}</span>
      <span v-for="index in blanks" :key="`b${index}`" />
      <button v-for="day in days" :key="day" type="button" :class="[`lv${heatLevel(rate(day))}`, { 'is-on': day === app.currentDate }]" @click="open(day)">{{ Number(day.slice(-2)) }}</button>
    </div>
    <p class="m-hint">颜色来自已经加载的习惯、计划和任务完成率。没有记录的日子保持空白。</p>
  </div>
</template>
