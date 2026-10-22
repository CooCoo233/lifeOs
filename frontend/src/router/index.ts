import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import type { NavItem } from '@/types'

/** 侧边栏导航配置，与路由配置分离，便于后续扩展 */
export const navItems: NavItem[] = [
  { path: '/dashboard', label: '总览', mark: '总' },
  { path: '/habits', label: '习惯', mark: '惯' },
  { path: '/plans', label: '每日计划', mark: '计' },
  { path: '/tasks', label: '任务', mark: '任' },
  { path: '/history', label: '历史记录', mark: '史' },
  { path: '/settings', label: '设置', mark: '设' },
]

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/dashboard' },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { title: '总览', description: '一次看清今天最重要的事，完成后就离开页面。' },
  },
  {
    path: '/habits',
    name: 'habits',
    component: () => import('@/views/HabitsView.vue'),
    meta: { title: '习惯', description: '少而精，长期坚持，把日常动作变成可持续的节奏。' },
  },
  {
    path: '/plans',
    name: 'plans',
    component: () => import('@/views/PlansView.vue'),
    meta: { title: '每日计划', description: '把一天安排清楚，按节奏完成最重要的事。' },
  },
  {
    path: '/tasks',
    name: 'tasks',
    component: () => import('@/views/TasksView.vue'),
    meta: { title: '任务', description: '关注优先级，让重要但不紧急的事情持续推进。' },
  },
  {
    path: '/history',
    name: 'history',
    component: () => import('@/views/HistoryView.vue'),
    meta: { title: '历史记录', description: '回看记录，让长期主义有据可查。' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { title: '设置', description: '管理个人偏好与数据选项。' },
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.afterEach((to) => {
  const title = typeof to.meta.title === 'string' ? to.meta.title : ''
  document.title = title ? `${title} · LifeOS` : 'LifeOS'
})