import { defineStore } from 'pinia'
import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import { ApiError, ApiTransportError, requestLogin, requestLogout, requestRefresh, SessionRenewalUnavailableError, type CurrentUser } from '@/utils/authApi'
import { createAuthCoordinator } from '@/utils/authCoordinator'

interface AuthSession {
  id: number
  serverId: string | null
  user: CurrentUser
  token: string
  refreshAt: number | null
}

type Grant = Awaited<ReturnType<typeof requestLogin>>
type RestoreStatus = 'idle' | 'checking' | 'unavailable' | 'expired'
const localLogoutKey = 'lifeos.auth.local-logout'
const renewCooldownMs = 1000
const rotationGraceMs = 5_000
const sessionUpdateWaitMs = 5_000

function readClaims(token: string): { expiry: number; sessionId: string | null } {
  try {
    const parts = token.split('.')
    if (parts.length !== 3 || parts.some((part) => !part)) throw new Error()
    const { exp, sid } = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')))
    if (typeof exp !== 'number' || !Number.isFinite(exp * 1000) || exp <= 0) throw new Error()
    if (sid !== undefined && (typeof sid !== 'string' || !/^[0-9a-f]{32}$/.test(sid))) throw new Error()
    return { expiry: exp * 1000, sessionId: sid ?? null }
  } catch {
    throw new Error('登录状态响应无效')
  }
}

export const useAuthStore = defineStore('auth', () => {
  const coordinator = createAuthCoordinator()
  const supportsCookieSession = coordinator !== null
  const session = shallowRef<AuthSession | null>(null)
  const restoreStatus = ref<RestoreStatus>('idle')
  const logoutStatus = ref<'idle' | 'pending' | 'revoked' | 'local-only'>('idle')
  const user = computed(() => session.value?.user ?? null)
  const username = computed(() => user.value?.username ?? '')
  const nickname = computed(() => user.value?.nickname ?? '')
  const isAuthenticated = computed(() => session.value !== null)
  const accessToken = computed(() => session.value?.token ?? null)
  const sessionId = computed(() => session.value?.id ?? null)
  let nextSessionId = 0
  let generation = 0
  let initialized = !coordinator
  let localLogout = false
  let rejectedToken: string | undefined
  let retryRenewalAt = 0
  let pending: { generation: number; sessionId: number | undefined; promise: Promise<AuthSession | null> } | undefined

  try { localStorage.removeItem('lifeos.auth.session') } catch { /* Storage is optional. */ }
  try { localLogout = sessionStorage.getItem(localLogoutKey) === '1' } catch { /* Storage is optional. */ }

  function rememberLocalLogout(value: boolean): void {
    localLogout = value
    try {
      if (value) sessionStorage.setItem(localLogoutKey, '1')
      else sessionStorage.removeItem(localLogoutKey)
    } catch { /* The current page still keeps the logout state in memory. */ }
  }

  function clearSession(status: RestoreStatus): void {
    rejectedToken = undefined
    retryRenewalAt = 0
    restoreStatus.value = status
    session.value = null
  }

  function accept(grant: Grant, cookie: boolean): AuthSession {
    const { expiry, sessionId: serverId } = readClaims(grant.token)
    // Cookie 会话必须带 sid。无 Cookie 的短时内存会话在现行后端仍可能签发可撤销 sid，
    // 但不能据此启用 Cookie 续期；缺少 sid 的纯 Bearer 也仍可接受。
    if (cookie && !serverId) throw new Error('登录状态响应无效')
    const previous = session.value
    const sameSession = serverId !== null && previous?.serverId === serverId && previous.user.id === grant.user.id
    const remaining = grant.clock ? expiry - grant.clock.serverTime : 0
    const refreshAt = cookie && grant.clock && remaining > 0
      ? grant.clock.receivedAt + remaining - Math.min(60_000, remaining / 4)
      : null
    const current = {
      id: sameSession ? previous.id : ++nextSessionId, serverId, user: grant.user, token: grant.token, refreshAt,
    }
    restoreStatus.value = 'idle'
    rejectedToken = undefined
    retryRenewalAt = 0
    session.value = current
    return current
  }

  function withCookieLock<T>(action: () => Promise<T>): Promise<T> {
    return coordinator ? coordinator.run(action) : action()
  }

  function lostRotation(error: unknown): boolean {
    return error instanceof ApiTransportError && (error.kind === 'network' || error.kind === 'timeout')
  }

  async function refreshCookie(expected?: string): Promise<Grant> {
    const started = performance.now()
    try {
      return await requestRefresh(expected)
    } catch (error) {
      // The request may already have rotated the cookie. Replay it once inside the
      // caller's Web Lock, and only while the server grace window can still apply.
      if (!lostRotation(error) || performance.now() - started >= rotationGraceMs) throw error
      return requestRefresh(expected)
    }
  }

  function refresh(expected?: AuthSession): Promise<AuthSession | null> {
    if (!coordinator) return Promise.resolve(null)
    const active = coordinator
    const attempt = generation
    const owner = expected?.id ?? session.value?.id
    if (pending?.generation === attempt && pending.sessionId === owner) return pending.promise
    if (expected && performance.now() < retryRenewalAt) {
      return Promise.reject(new SessionRenewalUnavailableError())
    }
    const seenUpdates = active.sessionVersion()

    const flight = withCookieLock(async () => {
      if (attempt !== generation) return null
      if (expected && session.value?.id !== expected.id) return null
      if (expected && session.value?.token !== expected.token) return session.value
      initialized = true
      if (!session.value) restoreStatus.value = 'checking'
      let grant: Grant
      try {
        grant = await refreshCookie(expected?.serverId ?? undefined)
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 409) throw error
        // An explicit conflict did not change the cookie. Wait for another tab to
        // publish a new cookie, then adopt that cookie once. Never replay the old one.
        const updated = await active.waitForSessionUpdate(seenUpdates, sessionUpdateWaitMs)
        if (!updated || attempt !== generation || (expected && session.value?.id !== expected.id)) throw error
        grant = await requestRefresh()
      }
      return attempt === generation && (owner === undefined || session.value?.id === owner)
        ? accept(grant, true) : null
    })
    const promise = flight.catch((error: unknown) => {
      if (attempt !== generation || (owner !== undefined && session.value?.id !== owner)) return null
      initialized = true
      if (error instanceof ApiError && error.status === 401) {
        clearSession(error.sessionMissing && owner === undefined ? 'idle' : 'expired')
      } else if (error instanceof ApiError && error.status === 409) {
        clearSession('expired')
      } else if (session.value) {
        retryRenewalAt = performance.now() + renewCooldownMs
        throw new SessionRenewalUnavailableError()
      } else {
        clearSession('unavailable')
      }
      return null
    }).finally(() => {
      if (pending?.promise === promise) pending = undefined
    })
    pending = { generation: attempt, sessionId: owner, promise }
    return promise
  }

  function restoreSession(): Promise<unknown> | void {
    if (localLogout) return
    if (pending && !session.value) return pending.promise.catch(() => null)
    if (!initialized) return refresh()
  }

  function getRequestSession() {
    const current = session.value
    if (!current) return null
    return {
      token: current.token,
      shouldRefresh: rejectedToken === current.token
        || retryRenewalAt > 0 || (current.refreshAt !== null && performance.now() >= current.refreshAt),
      async renew(rejected = false) {
        if (session.value?.id !== current.id) return null
        if (session.value.token !== current.token) {
          if (rejectedToken === session.value.token || retryRenewalAt > 0) throw new SessionRenewalUnavailableError()
          return getRequestSession()
        }
        if (!supportsCookieSession || !current.serverId) {
          clearSession('expired')
          return null
        }
        if (rejected) rejectedToken = current.token
        const updated = await refresh(current)
        if (updated?.id !== current.id || session.value?.id !== current.id) return null
        if (rejectedToken === session.value.token || retryRenewalAt > 0) throw new SessionRenewalUnavailableError()
        return getRequestSession()
      },
      invalidate() {
        if (session.value !== current) return
        if (!current.serverId) clearSession('expired')
        else {
          rejectedToken = current.token
          retryRenewalAt = performance.now() + renewCooldownMs
        }
      },
    }
  }

  async function login(username: string, password: string, rememberMe: boolean): Promise<boolean> {
    const attempt = ++generation
    initialized = true
    return withCookieLock(async () => {
      if (attempt !== generation) return false
      const grant = await requestLogin(username, password, supportsCookieSession, supportsCookieSession && rememberMe)
      if (attempt !== generation) return false
      accept(grant, supportsCookieSession)
      rememberLocalLogout(false)
      logoutStatus.value = 'idle'
      coordinator?.notify()
      return true
    })
  }

  async function logout(): Promise<void> {
    const current = session.value
    const attempt = ++generation
    initialized = true
    if (current) rememberLocalLogout(true)
    clearSession('idle')
    if (!current?.serverId) {
      logoutStatus.value = current ? 'local-only' : 'idle'
      return
    }
    const serverId = current.serverId
    logoutStatus.value = 'pending'
    try {
      await withCookieLock(async () => {
        await requestLogout(serverId, current.token)
        coordinator?.notifyRevoked(serverId)
      })
      if (attempt === generation) logoutStatus.value = 'revoked'
    } catch {
      if (attempt === generation) logoutStatus.value = 'local-only'
      console.warn('本地已退出，无法确认服务端会话撤销。')
    }
  }

  coordinator?.subscribe(() => {
    if (!localLogout) void refresh().catch(() => {
      // The active session is kept. The next protected request can retry renewal.
    })
  }, (serverId) => {
    if (session.value?.serverId !== serverId) return
    generation += 1
    initialized = true
    clearSession('expired')
  })
  onScopeDispose(() => coordinator?.close())

  return { user, username, nickname, accessToken, sessionId, isAuthenticated, supportsCookieSession,
    restoreStatus, logoutStatus, login, logout, restoreSession, getRequestSession }
})
