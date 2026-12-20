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
import { habitDaySummary, habitOverlay } from '@/mobile/actions'
import { settingsVersion } from '@/mobile/profile'
import { useDelayedFlag } from '@/mobile/delayed'
import type { DateString } from '@/types'

const app = useAppStore()
const habits = useHabitsStore()
const plans = usePlansStore()
const tasks = useTasksStore()
const router = useRouter()
const cursor = ref(app.currentDate)
const selected = ref(app.currentDate)
const loading = computed(() => !habits.isMonthReady(cursor.value) && !habits.getLoadError(cursor.value))
const skeleton = useDelayedFlag(() => loading.value)
watch(cursor, (date) => { void habits.loadMonth(date); void plans.loadMonth(date) }, { immediate: true })
const days = computed(() => getMonthDays(parseDateString(cursor.value).getUTCFullYear(), parseDateString(cursor.value).getUTCMonth()))
const blanks = computed(() => (getWeekday(days.value[0]) - app.weekStartsOn + 7) % 7)
const weekdayHead = computed(() => ['日', '一', '二', '三', '四', '五', '六'].map((_, i) => ['日', '一', '二', '三', '四', '五', '六'][(i + app.weekStartsOn) % 7]))
function rate(date: DateString): number | null {
  void settingsVersion.value
  if (!habits.isMonthReady(date) || !plans.isMonthReady(date)) return null
  /* 习惯分母与习惯页同一口径：休息日不进分母，每周 / 每月配额只认实际。 */
  const habitRows = habits.getDailyHabits(date)
  const habit = habitRows.length
    ? habitDaySummary(habitRows.map((row) => ({ id: row.id, completed: habitOverlay(row.id, date, row.completed) })), date, app.today)
    : habits.getDailySummary(date)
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

/* 以下为纯展示派生：三格统计与选中日记录，只读已加载的 store 数据。 */
const monthReady = computed(() => habits.isMonthReady(cursor.value) && plans.isMonthReady(cursor.value))
const isCurrentMonth = computed(() => cursor.value.slice(0, 7) === app.today.slice(0, 7))
const monthPrefix = computed(() => isCurrentMonth.value ? '本月' : `${Number(cursor.value.slice(5, 7))} 月`)
const checkDays = computed(() => monthReady.value
  ? days.value.filter((day) => day <= app.today && habits.getDailySummary(day).done > 0).length
  : null)
const monthDone = computed(() => {
  if (!monthReady.value) return null
  return days.value.filter((day) => day <= app.today).reduce((sum, day) => {
    const task = f3Mode === 'legacy' && tasks.ready ? tasks.getDailySummary(day).done : 0
    return sum + habits.getDailySummary(day).done + plans.getDailySummary(day).done + task
  }, 0)
})
const streak = computed(() => habits.getDailyHabits(app.today).reduce((best, item) => Math.max(best, item.streak), 0))
const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
const selectedLabel = computed(() => `${Number(selected.value.slice(5, 7))} 月 ${Number(selected.value.slice(-2))} 日 · ${weekdays[getWeekday(selected.value)]}${selected.value === app.today ? ' · 今天' : ''}`)
interface HistRecord { key: string; time: string; tone: string; icon: string; name: string; meta: string }
const records = computed<HistRecord[]>(() => {
  const date = selected.value
  if (date > app.today || !habits.isMonthReady(date) || !plans.isMonthReady(date)) return []
  const rows: HistRecord[] = []
  for (const habit of habits.getDailyHabits(date)) {
    if (habit.completed) rows.push({ key: `h${habit.id}`, time: '', tone: 'g', icon: 'm5 12.5 4.5 4.5L19 7.5', name: habit.name, meta: habit.streak > 1 ? `习惯打卡 · 连续 ${habit.streak} 天` : '习惯打卡' })
  }
  for (const plan of plans.getPlansByDate(date)) {
    if (plan.done) rows.push({ key: `p${plan.id}`, time: plan.time ?? '', tone: 'a', icon: 'M12 7v5l3.5 2M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18Z', name: plan.title, meta: '计划' })
  }
  if (f3Mode === 'legacy' && tasks.ready) {
    for (const task of tasks.getTasksByDate(date)) {
      if (task.status === 'done') rows.push({ key: `t${task.id}`, time: '', tone: 'b', icon: 'M4 6.5h16M4 12h16M4 17.5h10', name: task.title, meta: '任务' })
    }
  }
  return rows.sort((a, b) => (a.time || '99:99').localeCompare(b.time || '99:99'))
})
function shiftMonth(delta: number) {
  cursor.value = addMonths(cursor.value, delta)
  const day = Math.min(Number(selected.value.slice(-2)), days.value.length)
  selected.value = `${cursor.value.slice(0, 8)}${String(day).padStart(2, '0')}` as DateString
}
function dayLabel(day: DateString) {
  const base = `${Number(day.slice(5, 7))}月${Number(day.slice(-2))}日${day === app.today ? '，今天' : ''}`
  if (day > app.today) return `${base}，还没到`
  const value = rate(day)
  return value === null ? base : `${base}，完成率 ${value}%`
}
</script>

<template>
  <div data-testid="mobile-history">
    <header class="subpage-head">
      <RouterLink class="m-back" to="/me" aria-label="返回">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
      </RouterLink>
      <h1>历史记录</h1>
    </header>
    <section class="m-card hist-stats" aria-label="本月统计">
      <div class="stat"><span class="v">{{ checkDays ?? '—' }}<small> 天</small></span><span class="k">{{ monthPrefix }}打卡天数</span></div>
      <div class="stat"><span class="v">{{ streak }}<small> 天</small></span><span class="k">当前连续天数</span></div>
      <div class="stat"><span class="v">{{ monthDone ?? '—' }}<small> 项</small></span><span class="k">{{ monthPrefix }}完成</span></div>
    </section>
    <p v-if="habits.getLoadError(cursor)" class="m-error cal-error">{{ habits.getLoadError(cursor) }}</p>
    <div v-else-if="skeleton" class="m-skeleton cal-skeleton"><i /></div>
    <section v-else class="m-card cal-card">
      <div class="hist-head">
        <h2>{{ cursor.slice(0, 4) }} 年 {{ Number(cursor.slice(5, 7)) }} 月</h2>
        <div class="month-nav">
          <button type="button" aria-label="上个月" @click="shiftMonth(-1)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
          </button>
          <button type="button" aria-label="下个月" @click="shiftMonth(1)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9.5 5 7 7-7 7" /></svg>
          </button>
        </div>
      </div>
      <div class="weekday-row" aria-hidden="true"><span v-for="name in weekdayHead" :key="name">{{ name }}</span></div>
      <div class="heat-grid" role="group" :aria-label="`${cursor.slice(0, 4)}年${Number(cursor.slice(5, 7))}月完成热力图`">
        <span v-for="index in blanks" :key="`b${index}`" />
        <button
          v-for="day in days"
          :key="day"
          type="button"
          class="heat-day"
          :class="[day > app.today ? 'heat-future' : `heat-l${heatLevel(rate(day))}`, { 'is-today': day === app.today, sel: day === selected }]"
          :aria-pressed="day === selected"
          :aria-label="dayLabel(day)"
          @click="selected = day"
          @dblclick="open(day)"
        >
          <span>{{ Number(day.slice(-2)) }}</span><span class="hdot" aria-hidden="true" />
        </button>
      </div>
      <div class="heat-legend" aria-hidden="true">
        <span>少</span><i class="heat-l0" /><i class="heat-l1" /><i class="heat-l2" /><i class="heat-l3" /><i class="heat-l4" /><span>多</span>
      </div>
    </section>
    <template v-if="!habits.getLoadError(cursor) && !skeleton && (monthReady || selected > app.today)">
      <div class="m-sec">
        <h2>{{ selectedLabel }}</h2>
        <span v-if="records.length" class="count-pill">完成 {{ records.length }} 项</span>
        <button v-if="selected <= app.today" class="m-sec__more" type="button" @click="open(selected)">打开这一天</button>
      </div>
      <div v-if="selected > app.today" class="m-card day-empty">
        <strong>这一天还没到</strong>
        <p>到了那天，打卡和完成记录会出现在这里。</p>
      </div>
      <div v-else-if="records.length" class="m-card m-rows">
        <div v-for="row in records" :key="row.key" class="hist-row">
          <span class="ht">{{ row.time }}</span>
          <span class="tile" :class="`tone-${row.tone}`" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="row.icon" /></svg>
          </span>
          <span class="body"><span class="name">{{ row.name }}</span><span class="meta">{{ row.meta }}</span></span>
        </div>
      </div>
      <div v-else class="m-card day-empty">
        <strong>这一天没有记录</strong>
        <p>休息一天也没关系。颜色来自已经加载的习惯、计划和任务完成率，没有记录的日子保持空白。</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
/* 历史记录：三格统计 → 月历热力图 → 选中日记录（原型 .hist-* / .heat-* 取值） */
.subpage-head { display: flex; align-items: center; gap: 12px; padding: 8px 2px 18px; }
.subpage-head h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }

.hist-stats { display: grid; grid-template-columns: 1fr 1fr 1fr; padding: 16px 6px; }
.stat { padding: 0 6px; text-align: center; }
.stat + .stat { border-left: 1px solid var(--surface-2); }
.stat .v { display: block; font-size: 20px; font-weight: 700; line-height: 1.2; font-variant-numeric: tabular-nums; }
.stat .v small { color: var(--ink-3); font-size: 12.5px; font-weight: 500; }
.stat .k { display: block; margin-top: 4px; color: var(--ink-2); font-size: 11.5px; }

.cal-error { margin-top: 14px; }
.cal-skeleton { margin-top: 14px; }
.cal-card { margin-top: 14px; padding: 14px 14px 13px; }
.hist-head { display: flex; align-items: center; justify-content: space-between; margin: 0 2px 12px; }
.hist-head h2 { font-size: 16.5px; font-weight: 700; font-variant-numeric: tabular-nums; }
.month-nav { display: flex; gap: 8px; }
.month-nav button {
  display: grid; width: 36px; height: 36px; place-items: center;
  border: 1px solid var(--line); border-radius: 50%;
  background: var(--surface); color: var(--ink-2);
}
.month-nav button svg { width: 17px; height: 17px; }
.month-nav button:active { background: var(--primary-soft); color: var(--primary-ink); }
.weekday-row { display: grid; grid-template-columns: repeat(7, 1fr); gap: 5px; margin-bottom: 6px; }
.weekday-row span { color: var(--ink-3); font-size: 11.5px; font-weight: 600; text-align: center; }
.heat-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 5px; }
.heat-day {
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
  height: 45px; border: 1.5px solid transparent; border-radius: 12px;
  color: var(--ink); font-size: 14px; font-weight: 600; line-height: 1.15;
  font-variant-numeric: tabular-nums; transition: box-shadow 0.15s ease;
}
.heat-day .hdot { width: 4px; height: 4px; border-radius: 50%; background: transparent; }
.heat-day.is-today { border-color: var(--primary); }
.heat-day.is-today .hdot { background: currentColor; }
.heat-day.sel { box-shadow: 0 0 0 2px var(--card), 0 0 0 4px var(--primary); }
.heat-l0 { background: var(--surface); color: var(--ink-3); }
.heat-l1 { background: color-mix(in srgb, var(--primary) 17%, var(--card)); }
.heat-l2 { background: color-mix(in srgb, var(--primary) 40%, var(--card)); }
.heat-l3 { background: color-mix(in srgb, var(--primary) 68%, var(--card)); }
.heat-l4 { background: var(--primary); color: var(--on-primary); }
.heat-future { background: transparent; color: var(--ink-3); opacity: 0.62; }
.heat-legend {
  display: flex; align-items: center; justify-content: flex-end; gap: 5px;
  margin-top: 12px; color: var(--ink-3); font-size: 11px;
}
.heat-legend i { width: 12px; height: 12px; border: 1px solid var(--line); border-radius: 4px; }

.m-sec { justify-content: flex-start; gap: 8px; }
.m-sec__more { margin-left: auto; }
.count-pill {
  padding: 2px 8px; border-radius: 999px;
  background: var(--primary-soft); color: var(--primary-ink);
  font-size: 11.5px; font-weight: 700; font-variant-numeric: tabular-nums;
}
.hist-row { display: flex; align-items: center; gap: 12px; min-height: 64px; padding: 11px 14px 11px 16px; }
.hist-row + .hist-row { border-top: 1px solid var(--surface-2); }
.hist-row .ht { width: 40px; flex: none; color: var(--ink-2); font-size: 12.5px; font-weight: 600; font-variant-numeric: tabular-nums; }
.hist-row .tile { display: grid; width: 38px; height: 38px; flex: none; place-items: center; border-radius: 50%; }
.hist-row .tile svg { width: 20px; height: 20px; }
.tone-g { background: var(--primary-soft); color: var(--primary); }
.tone-b { background: var(--tile-blue); color: var(--blue); }
.tone-a { background: var(--tile-amber); color: var(--amber); }
.hist-row .body { flex: 1; min-width: 0; }
.hist-row .name { display: block; font-size: 14.5px; font-weight: 600; line-height: 1.35; overflow-wrap: anywhere; }
.hist-row .meta { display: block; margin-top: 1px; color: var(--ink-2); font-size: 12px; }
.day-empty { padding: 26px 22px; text-align: center; }
.day-empty strong { display: block; font-size: 16.5px; }
.day-empty p { max-width: 300px; margin: 7px auto 0; color: var(--ink-2); font-size: 13.5px; line-height: 1.75; }

@media (prefers-reduced-motion: reduce) {
  .heat-day { transition: none; }
}
</style>
