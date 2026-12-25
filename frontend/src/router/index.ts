import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import { icons, type IconComponent } from '@/assets/icons'
import { pinia } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { guardWorkspaceRoute, safeWorkspaceRedirect } from '@/router/workspaceGuard'
import { f3Mode } from '@/config/api'

const workspaceRoutes: Array<RouteRecordRaw & { meta: { title: string; icon: IconComponent } }> = [
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { title: '总览', icon: icons.dashboard, description: '把日子过成想要的样子。', date: true },
  },
  {
    path: '/habits',
    name: 'habits',
    component: () => import('@/views/HabitsView.vue'),
    meta: {
      title: '习惯',
      heading: '习惯',
      icon: icons.habits,
      date: true,
    },
  },
  {
    path: '/plans',
    name: 'plans',
    component: () => import('@/views/PlansView.vue'),
    meta: {
      title: '计划',
      heading: '每日计划',
      icon: icons.plans,
      date: true,
    },
  },
  {
    path: '/tasks',
    name: 'tasks',
    component: f3Mode === 'legacy' ? () => import('@/views/TasksView.vue') : () => import('@/views/TaskV2ListView.vue'),
    meta: { title: '任务', icon: icons.tasks, description: f3Mode === 'legacy' ? '记录任务、截止日期和完成情况。' : '可查看独立任务及已关联的任务。点击任务名称进入详情。' },
  },
  {
    path: '/health',
    name: 'health',
    component: () => import('@/views/HealthView.vue'),
    meta: { title: '健康数据', heading: '健康数据', icon: icons.circle, description: '手环数据接通后，这里会显示真实记录。' },
  },
  {
    path: '/history',
    name: 'history',
    component: () => import('@/views/HistoryView.vue'),
    meta: { title: '历史记录', icon: icons.history, description: '按日期查看实时记录与已保存快照。', date: f3Mode === 'legacy' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { title: '设置', icon: icons.settings, description: '管理你的账户、偏好和个人工作空间。' },
  },
]

if (f3Mode !== 'legacy') workspaceRoutes.splice(4, 0,
  { path: '/goals', name: 'goals', component: () => import('@/views/GoalsView.vue'),
    meta: { title: '目标', heading: '目标', icon: icons.goals, description: '查看目标进度、里程碑和关联计划。' } },
  { path: '/long-term-plans', name: 'long-term-plans', component: () => import('@/views/LongTermPlansView.vue'),
    meta: { title: '长期计划', heading: '长期计划', icon: icons.longTerm, description: '计划可独立使用，按需设置阶段、关联任务和习惯。' } },
)
const detailRoutes: RouteRecordRaw[] = [
  { path: '/profile', name: 'profile', component: () => import('@/views/ProfileView.vue'), meta: { title: '个人主页' } },
  ...(f3Mode === 'legacy' ? [] : [
  { path: '/goals/:id', name: 'goal-detail', component: () => import('@/views/GoalDetailView.vue'), meta: { title: '目标详情' } },
  { path: '/long-term-plans/:id', name: 'plan-detail', component: () => import('@/views/PlanDetailView.vue'), meta: { title: '长期计划详情' } },
  { path: '/tasks/:id', name: 'task-detail', component: () => import('@/views/TaskDetailView.vue'), meta: { title: '任务详情' } },
  { path: '/settings/recycle-bin', name: 'recycle-bin', component: () => import('@/views/RecycleBinView.vue'), meta: { title: '回收站' } },
  ]),
]
export const planningTabs = [
  { path: '/tasks', label: '任务', disabled: false },
  { path: '/goals', label: '目标', disabled: f3Mode === 'legacy' },
  { path: '/long-term-plans', label: '长期计划', disabled: f3Mode === 'legacy' },
] as const
export const matchesWorkspacePath = (path: string, root: string) =>
  path === root || path.startsWith(root + '/')
export const isPlanningPath = (path: string) =>
  planningTabs.some((tab) => matchesWorkspacePath(path, tab.path))

/* 侧边栏不展示序号/快捷键提示 */
export const navItems = workspaceRoutes.map(({ path, meta }) => ({
  path, label: meta.title, icon: meta.icon,
}))
const workspacePaths = new Set<string>(workspaceRoutes.map(({ path }) => path))
export const workspaceRedirect = (value: unknown) => safeWorkspaceRedirect(value, workspacePaths, matchesDetail)

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { title: '登录', access: 'guest' },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/LoginView.vue'),
    meta: { title: '注册', access: 'guest' },
  },
  {
    path: '/',
    component: () => import('@/layouts/AppLayout.vue'),
    redirect: '/dashboard',
    meta: { access: 'private' },
    children: [...workspaceRoutes, ...detailRoutes],
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

function matchesDetail(path: string) {
  if (path === '/profile') return true
  if (path === '/settings/recycle-bin') return f3Mode !== 'legacy'
  if (!/^\/(?:goals|long-term-plans|tasks)\/[\w-]+$/u.test(path)) return false
  return detailRoutes.some(({ name }) => name === router.resolve(path).name)
}

router.beforeEach((to) => guardWorkspaceRoute(to, useAuthStore(pinia), workspacePaths, matchesDetail))

/* 懒加载 chunk 失败（发版后旧页面引用已失效文件等）会让内容区空白卡死：
   自动刷新一次到目标路径，sessionStorage 记录防循环（DeepSeek 编写，Muse 集成）。 */
const CHUNK_RELOAD_KEY = 'lifeos:chunk-reload'
const isChunkLoadError = (error: unknown) => {
  const e = error as { name?: string; message?: string } | null
  return e?.name === 'ChunkLoadError'
    || /Failed to fetch dynamically imported module|ChunkLoadError|Loading chunk|Importing a module script failed|error loading dynamically imported module/i.test(e?.message ?? '')
}

router.afterEach((to) => {
  const title = typeof to.meta.title === 'string' ? to.meta.title : ''
  document.title = title ? `${title} · LifeOS` : 'LifeOS'
  try { sessionStorage.removeItem(CHUNK_RELOAD_KEY) } catch { /* 存储不可用时忽略 */ }
})

router.onError((error, to) => {
  if (!isChunkLoadError(error) || !to) return
  const now = Date.now()
  try {
    const raw = sessionStorage.getItem(CHUNK_RELOAD_KEY)
    const last = raw ? JSON.parse(raw) as { path: string; ts: number } : null
    if (last && last.path === to.fullPath && now - last.ts < 30_000) return
    sessionStorage.setItem(CHUNK_RELOAD_KEY, JSON.stringify({ path: to.fullPath, ts: now }))
  } catch { /* 存储异常时仍刷新一次 */ }
  window.location.assign(to.fullPath)
})
