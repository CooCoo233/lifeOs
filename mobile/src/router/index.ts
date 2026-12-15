import { createMemoryHistory, createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { pinia } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { guardWorkspaceRoute, safeWorkspaceRedirect } from '@/router/workspaceGuard'
import { f3Mode } from '@/config/api'
import PhoneLayout from '@/layouts/PhoneLayout.vue'
import LoginView from '@/views/LoginView.vue'
import RouteSlot from '@/router/RouteSlot.vue'

function page(path: string, name: string, title: string): RouteRecordRaw {
  return { path, name, component: RouteSlot, meta: { title } }
}

const workspace: RouteRecordRaw[] = [
  page('dashboard', 'dashboard', '总览'),
  page('habits', 'habits', '习惯'),
  page('plans', 'plans', '每日计划'),
  page('tasks', 'tasks', '任务'),
  page('history', 'history', '历史记录'),
  page('settings', 'settings', '设置'),
]
if (f3Mode !== 'legacy') {
  workspace.splice(3, 0, page('goals', 'goals', '目标'), page('long-term-plans', 'long-term-plans', '长期计划'))
}
const phone: RouteRecordRaw[] = [
  page('me', 'me', '我的'),
  page('search', 'search', '搜索'),
  page('settings/appearance', 'appearance', '主题外观'),
]
const detail: RouteRecordRaw[] = f3Mode === 'legacy' ? [] : [
  page('goals/:id', 'goal-detail', '目标详情'),
  page('long-term-plans/:id', 'plan-detail', '长期计划详情'),
  page('tasks/:id', 'task-detail', '任务详情'),
  page('settings/recycle-bin', 'recycle-bin', '回收站'),
]
const workspacePaths = new Set<string>([
  '/dashboard', '/habits', '/plans', '/tasks', '/history', '/settings',
  ...(f3Mode === 'legacy' ? [] : ['/goals', '/long-term-plans']),
])

export const workspaceRedirect = (value: unknown) => safeWorkspaceRedirect(value, workspacePaths, matchesDetail)

function matchesDetail(path: string) {
  if (path === '/me' || path === '/search' || path === '/settings/appearance') return true
  if (path === '/settings/recycle-bin') return f3Mode !== 'legacy'
  if (!/^\/(?:goals|long-term-plans|tasks)\/[\w-]+$/u.test(path)) return false
  return detail.some(({ name }) => name === router.resolve(path).name)
}

export const router = createRouter({
  history: typeof window === 'undefined' ? createMemoryHistory() : createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: LoginView, meta: { title: '登录', access: 'guest' } },
    { path: '/register', name: 'register', component: LoginView, meta: { title: '注册', access: 'guest' } },
    {
      path: '/',
      component: PhoneLayout,
      redirect: '/dashboard',
      meta: { access: 'private' },
      children: [...workspace, ...detail, ...phone],
    },
    { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
  ],
})

router.beforeEach((to) => guardWorkspaceRoute(to, useAuthStore(pinia), workspacePaths, matchesDetail))

router.afterEach((to) => {
  const title = typeof to.meta.title === 'string' ? to.meta.title : ''
  document.title = title ? `${title} · LifeOS` : 'LifeOS'
})
