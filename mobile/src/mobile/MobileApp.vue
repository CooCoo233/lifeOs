<script setup lang="ts">
import { computed, provide, ref, watch } from 'vue'
import { loadStoredTheme, themeId, themeSwitching } from '@/mobile/theme'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { bindQueue, online, queueItems } from '@/mobile/offline'
import { retryQueueItem, watchOnlineReplay } from '@/mobile/actions'
import { bindLocalProfile } from '@/mobile/profile'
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
const createRequest = ref('')
provide('mobileCreate', createRequest)
watchOnlineReplay()
watch(() => auth.user?.id, (id) => {
  if (id === undefined) return
  bindQueue(id)
  bindLocalProfile(id, auth.nickname)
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
  if (!current) return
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
      <div v-if="undoToast" class="m-toast" role="status"><span>{{ undoToast.text }}</span><button type="button" @click="undo">撤销</button></div>
      <component :is="page" />
    </div>
    <FabButton v-if="fab" :page="fab" @create="createRequest = $event" />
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
