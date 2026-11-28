import type { useAuthStore } from '@/stores/auth'
import type { RouteLocationNormalized } from 'vue-router'

type RouteSession = Pick<ReturnType<typeof useAuthStore>, 'restoreSession' | 'isAuthenticated'>

type DetailMatch = (path: string) => boolean

export function safeWorkspaceRedirect(value: unknown, workspacePaths: ReadonlySet<string>, detail?: DetailMatch): string | undefined {
  if (typeof value !== 'string' || /[\u0000-\u0020\u007f\\]/u.test(value)) return
  const path = value.split(/[?#]/u, 1)[0]
  if (!workspacePaths.has(path) && !detail?.(path)) return
  try {
    decodeURI(value)
    return value
  } catch {
    return undefined
  }
}

export async function guardWorkspaceRoute(
  to: Pick<RouteLocationNormalized, 'meta' | 'fullPath'>,
  auth: RouteSession,
  workspacePaths: ReadonlySet<string>,
  detail?: DetailMatch,
) {
  await auth.restoreSession()
  const authenticated = auth.isAuthenticated
  if (to.meta.access === 'guest') return authenticated ? { name: 'dashboard', replace: true } : true
  if (to.meta.access === 'private' && !authenticated) {
    const redirect = safeWorkspaceRedirect(to.fullPath, workspacePaths, detail)
    return { name: 'login', query: redirect ? { redirect } : undefined, replace: true }
  }
}
