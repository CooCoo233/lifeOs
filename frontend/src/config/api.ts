const apiPrefix = '/api'
const authPath = `${apiPrefix}/auth`
const habitsPath = `${apiPrefix}/habits`
const habitPath = (id: string) => `${habitsPath}/${encodeURIComponent(id)}`

export const apiRoutes = {
  auth: {
    login: `${authPath}/login`,
    register: `${authPath}/register`,
    me: `${authPath}/me`,
  },
  habits: {
    list: habitsPath,
    detail: habitPath,
    checkins: `${habitsPath}/checkins`,
    checkin: (id: string, date: string) => `${habitPath(id)}/checkins/${date}`,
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
