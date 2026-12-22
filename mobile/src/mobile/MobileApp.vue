<script setup lang="ts">
import { computed, provide, ref, watch } from 'vue'
import { loadStoredTheme, themeId, themeSwitching } from '@/mobile/theme'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { bindQueue, online, queueItems } from '@/mobile/offline'
import { habitDaySummary, habitOverlay, localActualDone, retryQueueItem, watchOnlineReplay } from '@/mobile/actions'
import { bindLocalProfile, celebrateEnabled, settingsVersion } from '@/mobile/profile'
import { useAppStore } from '@/stores/app'
import { useHabitsStore } from '@/stores/habits'
import { CELEBRATE_PIECES, nextCelebrateLevel, shouldCelebrate, type CelebrateState } from '@/mobile/logic'
import { dismissUndo, pageError, reportError, undoToast } from '@/mobile/feedback'
import OverviewPage from '@/mobile/pages/OverviewPage.vue'
import HabitsPage from '@/mobile/pages/HabitsPage.vue'
import PlansPage from '@/mobile/pages/PlansPage.vue'
import TasksPage from '@/mobile/pages/TasksPage.vue'
import MePage from '@/mobile/pages/MePage.vue'
import HistoryPage from '@/mobile/pages/HistoryPage.vue'
import SettingsPage from '@/mobile/pages/SettingsPage.vue'
import ThemePage from '@/mobile/pages/ThemePage.vue'
import RecyclePage from '@/mobile/pages/RecyclePage.vue'
import SearchPage from '@/mobile/pages/SearchPage.vue'
import GoalPage from '@/mobile/pages/GoalPage.vue'
import FabButton from '@/mobile/parts/FabButton.vue'

loadStoredTheme()
const route = useRoute()
const auth = useAuthStore()
const app = useAppStore()
const habitsStore = useHabitsStore()
const createRequest = ref('')
provide('mobileCreate', createRequest)
watchOnlineReplay()
watch(() => auth.user?.id, (id) => {
  if (id === undefined) return
  bindQueue(id)
  bindLocalProfile(id, auth.nickname)
  void habitsStore.loadList().catch(() => { /* 定义列表读不到时庆祝分母只算当日列表。 */ })
}, { immediate: true })

const page = computed(() => {
  switch (route.name) {
    case 'habits': return HabitsPage
    case 'plans': return PlansPage
    case 'tasks':
    case 'goals':
    case 'long-term-plans': return TasksPage
    case 'me': return MePage
    case 'history': return HistoryPage
    case 'settings': return SettingsPage
    case 'appearance': return ThemePage
    case 'recycle-bin': return RecyclePage
    case 'search': return SearchPage
    case 'goal-detail': return GoalPage
    default: return OverviewPage
  }
})
const sub = computed(() => ['history', 'settings', 'appearance', 'recycle-bin', 'search', 'goal-detail', 'task-detail', 'plan-detail'].includes(String(route.name)))
const fab = computed(() => route.name === 'habits' ? 'habits' : route.name === 'plans' ? 'plans' : route.name === 'tasks' || route.name === 'goals' || route.name === 'long-term-plans' ? 'tasks' : '')
/* 系统推荐按页：任务页跟当前区段走（目标财务管理 / 长期学习成长 / 任务工作效率）。 */
const recoScope = computed(() => route.name === 'goals' ? 'goal' as const
  : route.name === 'long-term-plans' ? 'longterm' as const
  : route.name === 'tasks' ? 'task' as const
  : route.name === 'plans' ? 'plan' as const : 'habit' as const)

/* 全完成小庆祝（说明 41–42）：计入今日分母的习惯全部实际完成那一下飘彩带；
   只在从未全完补到全完时触发，播放期间反复取消再补满不重飘，设置可关。 */
const celebrating = ref(false)
let celebrateTimer = 0
let prevCelebrate: CelebrateState | null = null
let triggerCount = 0
let lastTriggerAt = 0
const celebrateLevel = ref(1)
const todayHabitSummary = computed<CelebrateState>(() => {
  void settingsVersion.value
  if (!habitsStore.isMonthReady(app.today)) return { done: 0, total: 0 }
  const daily = habitsStore.getDailyHabits(app.today)
  const seen = new Set(daily.map((habit) => habit.id))
  const merged = daily.map((habit) => ({ id: habit.id, completed: habit.completed }))
  /* 服务端 weekly 规则的习惯不在当日列表里，合并定义列表，分母才与习惯页一致。 */
  for (const definition of habitsStore.habits) {
    if (seen.has(definition.id)) continue
    const rule = definition.current_rule || definition.scheduled_rule
    if (!rule || rule.status !== 'active') continue
    merged.push({ id: definition.id, completed: habitsStore.isHabitCompletedOn(definition.id, app.today) })
  }
  const rows = merged.map((habit) => ({
    id: habit.id, completed: habitOverlay(habit.id, app.today, habit.completed || localActualDone(habit.id, app.today)),
  }))
  const summary = habitDaySummary(rows, app.today, app.today)
  return { done: summary.done, total: summary.total }
})
watch(() => route.fullPath, () => { triggerCount = 0; lastTriggerAt = 0; celebrateLevel.value = 1 })
watch(todayHabitSummary, (next) => {
  const fire = shouldCelebrate(prevCelebrate, next, celebrating.value, celebrateEnabled.value)
  prevCelebrate = next
  if (!fire) return
  const nextLevel = nextCelebrateLevel(triggerCount, lastTriggerAt, Date.now())
  triggerCount = nextLevel.count; lastTriggerAt = nextLevel.lastAt; celebrateLevel.value = nextLevel.level
  celebrating.value = true
  window.clearTimeout(celebrateTimer)
  celebrateTimer = window.setTimeout(() => { celebrating.value = false }, nextLevel.level >= 5 ? 4500 : 3200)
})
const allConfetti = Array.from({ length: CELEBRATE_PIECES[4] }, (_, index) => ({
  left: `${(index * 61 + 17) % 100}%`,
  delay: `${((index * 37) % 160) / 100}s`,
  drift: `${((index * 53) % 90) - 45}px`,
  spin: `${((index * 97) % 540) - 270}deg`,
  tone: index % 4,
  fall: `${1.7 + ((index * 29) % 140) / 100}s`,
}))
const confetti = computed(() => allConfetti.slice(0, CELEBRATE_PIECES[celebrateLevel.value - 1]))
const tabs = [
  { path: '/dashboard', label: '总览', icon: 'grid' },
  { path: '/habits', label: '习惯', icon: 'check' },
  { path: '/plans', label: '计划', icon: 'cal' },
  { path: '/tasks', label: '任务', icon: 'list' },
  { path: '/me', label: '我的', icon: 'user' },
] as const
function tabOn(path: string) {
  if (path === '/tasks') return ['tasks', 'goals', 'long-term-plans', 'goal-detail', 'task-detail', 'plan-detail'].includes(String(route.name))
  return route.path === path
}
async function undo() {
  const current = undoToast.value
  dismissUndo()
  if (!current?.run) return
  try { await current.run() } catch (error) { reportError(error) }
}
</script>

<template>
  <div class="m-app" :class="{ 'is-sub': sub, 'has-fab': Boolean(fab), 'lifeos-theme-switching': themeSwitching }" :data-lifeos-theme="themeId === 'fresh' ? undefined : themeId" data-testid="mobile-shell">
    <div class="m-scroll">
      <p v-if="!online" class="m-offline" role="status">当前离线，操作会先记在本机</p>
      <p v-for="item in queueItems.filter(row => row.status === 'failed')" :key="item.id" class="m-error">
        {{ item.label }} 同步失败。{{ item.error }}
        <button type="button" @click="retryQueueItem(item.id)">点按重试</button>
      </p>
      <p v-if="pageError" class="m-error" role="alert">{{ pageError }} <button type="button" @click="pageError = ''">关闭</button></p>
      <div v-if="undoToast" class="m-toast" role="status"><span>{{ undoToast.text }}</span><button v-if="undoToast.run" type="button" @click="undo">撤销</button></div>
      <component :is="page" />
    </div>
    <FabButton v-if="fab" :page="fab" :reco-scope="recoScope" @create="createRequest = $event" />
    <div v-if="celebrating" class="celebrate" :class="{ full: celebrateLevel >= 5 }" role="status" aria-live="polite">
      <i
        v-for="(piece, index) in confetti" :key="index" class="confetti" :class="`tone-${piece.tone}`"
        :style="{ left: piece.left, animationDelay: piece.delay, '--drift': piece.drift, '--spin': piece.spin, '--fall': piece.fall }"
      />
      <p class="celebrate-text">{{ celebrateLevel >= 5 ? '不是哥们还玩上了？' : '今日打卡全部完成，辛苦啦' }}</p>
    </div>
    <nav v-if="!sub" class="m-tabs" aria-label="主导航">
      <RouterLink v-for="tab in tabs" :key="tab.path" class="m-tab" :class="{ 'is-on': tabOn(tab.path) }" :to="tab.path" :aria-current="tabOn(tab.path) ? 'page' : undefined">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">
          <template v-if="tab.icon === 'grid'"><rect x="3.5" y="3.5" width="7" height="7" rx="1.8" /><rect x="13.5" y="3.5" width="7" height="7" rx="1.8" /><rect x="3.5" y="13.5" width="7" height="7" rx="1.8" /><rect x="13.5" y="13.5" width="7" height="7" rx="1.8" /></template>
          <template v-else-if="tab.icon === 'check'"><rect x="3.5" y="3.5" width="17" height="17" rx="4" /><path d="m8.2 12.4 2.7 2.7 5-5.6" /></template>
          <template v-else-if="tab.icon === 'cal'"><rect x="3.5" y="5" width="17" height="16" rx="3" /><path d="M3.5 10h17M8 3v4M16 3v4" /></template>
          <template v-else-if="tab.icon === 'list'"><path d="m3.5 6.5 1.6 1.6 3-3.2M3.5 13l1.6 1.6 3-3.2M3.5 19.5l1.6 1.6 3-3.2M12 6.5h8.5M12 13h8.5M12 19.5h8.5" /></template>
          <template v-else><circle cx="12" cy="8" r="4" /><path d="M4.5 20.5c1.4-3.4 4.2-5 7.5-5s6.1 1.6 7.5 5" /></template>
        </svg>
        {{ tab.label }}
      </RouterLink>
    </nav>
  </div>
</template>

<style scoped>
/* 全完成彩带：36 片纯 CSS transform 飘落，不挡操作，约 3 秒自收。 */
.celebrate {
  position: fixed; inset: 0; z-index: 40; overflow: hidden; pointer-events: none;
}
.confetti {
  position: absolute; top: -16px; width: 8px; height: 13px; border-radius: 2px;
  opacity: 0; animation: confetti-fall var(--fall, 2.8s) ease-in forwards;
}
.confetti.tone-0 { background: var(--primary); }
.confetti.tone-1 { background: var(--amber); }
.confetti.tone-2 { background: var(--blue); }
.confetti.tone-3 { background: var(--primary-soft); }
@keyframes confetti-fall {
  0% { opacity: 0; transform: translate3d(0, 0, 0) rotate(0deg); }
  12% { opacity: 1; }
  100% { opacity: 0; transform: translate3d(var(--drift), 112vh, 0) rotate(var(--spin)); }
}
.celebrate.full .confetti { width: 11px; height: 17px; }
.celebrate.full .celebrate-text { top: 42%; font-size: 20px; padding: 14px 24px; }
.celebrate-text {
  position: absolute; top: 18%; left: 50%; transform: translateX(-50%);
  padding: 10px 20px; border-radius: 999px;
  background: var(--primary); color: var(--on-primary);
  font-size: 15px; font-weight: 700; white-space: nowrap;
  box-shadow: var(--fab-shadow);
}
@media (prefers-reduced-motion: reduce) {
  /* 减少动态效果：纸屑静态停在上方，文案照常。 */
  .confetti { animation: none; opacity: 0.85; top: 10px; }
}
</style>
