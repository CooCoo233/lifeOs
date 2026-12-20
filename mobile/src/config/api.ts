const apiPrefix = '/api'
const authPath = `${apiPrefix}/auth`
const habitsPath = `${apiPrefix}/habits`
const plansPath = `${apiPrefix}/plans`
const tasksPath = `${apiPrefix}/tasks`
const snapshotsPath = `${apiPrefix}/history/snapshots`
export const apiV2 = `${apiPrefix}/v2`
export function resolveF3Mode(value: unknown): 'legacy' | 'core' | 'read' {
  return value === 'core' || value === 'read' ? value : 'legacy'
}
export const f3Mode = resolveF3Mode(import.meta.env?.VITE_LIFEOS_F3_MODE)
export const canWriteF3 = f3Mode === 'core'
export const snapshotCapability = import.meta.env?.VITE_LIFEOS_SNAPSHOT_API === 'v3' ? 3 : 1
export const snapshotPath = (version: 1 | 2 | 3) =>
  version === 1 ? snapshotsPath : `${apiPrefix}/v${version}/history/snapshots`
const habitPath = (id: string) => `${habitsPath}/${encodeURIComponent(id)}`

export const apiRoutes = {
  dailyBrief: { current: `${apiPrefix}/daily-brief`, retry: `${apiPrefix}/daily-brief/retry` },
  preferences: `${apiPrefix}/me/preferences`,
  health: { list: `${apiPrefix}/me/health`, sync: `${apiPrefix}/me/health/sync` },
  history: {
    snapshots: snapshotsPath,
    snapshot: (date: string) => `${snapshotsPath}/${encodeURIComponent(date)}`,
  },
  auth: {
    login: `${authPath}/login`,
    register: `${authPath}/register`,
    me: `${authPath}/me`,
    refresh: `${authPath}/refresh`,
    logout: `${authPath}/logout`,
  },
  habits: {
    list: habitsPath,
    detail: habitPath,
    checkins: `${habitsPath}/checkins`,
    checkin: (id: string, date: string) => `${habitPath(id)}/checkins/${date}`,
    stats: `${habitsPath}/stats`,
    weekly: `${habitsPath}/weekly-progress`,
    rule: (id: string) => `${habitPath(id)}/rule`,
    rules: (id: string) => `${habitPath(id)}/rules`,
    scheduledRule: (id: string, date: string) => `${habitPath(id)}/rules/${date}`,
    transition: (id: string, action: 'archive' | 'restore') => `${habitPath(id)}/${action}`,
    plans: (id: string) => `${habitPath(id)}/plans`,
    plan: (id: string, planId: string) => `${habitPath(id)}/plans/${encodeURIComponent(planId)}`,
  },
  plans: {
    list: plansPath,
    detail: (id: string) => `${plansPath}/${encodeURIComponent(id)}`,
  },
  tasks: {
    list: tasksPath,
    detail: (id: string) => `${tasksPath}/${encodeURIComponent(id)}`,
  },
} as const

export const apiTimeoutMs = 15_000
export const apiEnvPrefix = 'LIFEOS_'

/** 仅由 Vite 服务端调用。浏览器请求始终使用同源路径。 */
export function createApiProxy(env: Record<string, string>, mode: string) {
  const target = mode === 'live'
    ? env.LIFEOS_PRODUCTION_API_TARGET?.trim()
    : env.LIFEOS_API_TARGET?.trim() || 'http://127.0.0.1:8000'

  if (!target) throw new Error('live 模式需要设置 LIFEOS_PRODUCTION_API_TARGET')

  return { [apiPrefix]: { target, changeOrigin: true } }
}
