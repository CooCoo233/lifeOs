import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import { icons } from '@/assets/icons'
import { pinia } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { guardWorkspaceRoute, safeWorkspaceRedirect } from '@/router/workspaceGuard'

const workspaceRoutes = [
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { title: '总览', icon: icons.dashboard, description: '一次看清今天最重要的事，完成后就离开页面。' },
  },
  {
    path: '/habits',
    name: 'habits',
    component: () => import('@/views/HabitsView.vue'),
    meta: {
      title: '习惯',
      heading: '习惯养成',
      icon: icons.habits,
      description: '少而精，长期坚持，把日常动作变成可持续的节奏。',
    },
  },
  {
    path: '/plans',
    name: 'plans',
    component: () => import('@/views/PlansView.vue'),
    meta: {
      title: '每日计划',
      heading: '每日计划',
      icon: icons.plans,
      description: '把一天安排清楚，按节奏完成最重要的事。',
    },
  },
  {
    path: '/tasks',
    name: 'tasks',
    component: () => import('@/views/TasksView.vue'),
    meta: { title: '任务', icon: icons.tasks, description: '关注优先级，让重要但不紧急的事情持续推进。' },
  },
  {
    path: '/history',
    name: 'history',
    component: () => import('@/views/HistoryView.vue'),
    meta: { title: '历史记录', icon: icons.history, description: '回看记录，让长期主义有据可查。' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { title: '设置', icon: icons.settings, description: '管理个人偏好与数据选项。' },
  },
] satisfies RouteRecordRaw[]

export const navItems = workspaceRoutes.map(({ path, meta }) => ({ path, label: meta.title, icon: meta.icon }))
const workspacePaths = new Set<string>(workspaceRoutes.map(({ path }) => path))
export const workspaceRedirect = (value: unknown) => safeWorkspaceRedirect(value, workspacePaths)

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
    children: workspaceRoutes,
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => guardWorkspaceRoute(to, useAuthStore(pinia), workspacePaths))

router.afterEach((to) => {
  const title = typeof to.meta.title === 'string' ? to.meta.title : ''
  document.title = title ? `${title} · LifeOS` : 'LifeOS'
})
