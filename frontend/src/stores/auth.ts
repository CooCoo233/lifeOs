import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { requestCurrentUser, requestLogin } from '@/utils/authApi'

interface AuthSession {
  username: string
  token: string
  expiresAt: number
}

const sessionKey = 'lifeos.auth.session'

function makeSession(username: string, token: string): AuthSession | null {
  try {
    // 读取 JWT 的有效期供界面使用；签名校验由后端负责。
    const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
    const { exp } = JSON.parse(atob(payload))
    const expiresAt = typeof exp === 'number' ? exp * 1000 : 0
    if (Number.isFinite(expiresAt) && expiresAt > Date.now()) {
      return { username, token, expiresAt }
    }
  } catch {
    return null
  }
  return null
}

function readStoredToken(): string | null {
  try {
    const stored = JSON.parse(localStorage.getItem(sessionKey) ?? 'null')
    if (typeof stored?.token === 'string' && stored.token) return stored.token
  } catch {
    // 浏览器禁用存储时，仍可在当前页面登录。
  }
  writeStoredToken(null)
  return null
}

function writeStoredToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(sessionKey, JSON.stringify({ token }))
    else localStorage.removeItem(sessionKey)
  } catch {
    // 浏览器存储不可用时，当前页面的会话仍然有效。
  }
}

export const useAuthStore = defineStore('auth', () => {
  const session = shallowRef<AuthSession | null>(null)
  const restoreStatus = ref<'idle' | 'checking' | 'unavailable' | 'expired'>('idle')
  const username = computed(() => session.value?.username ?? '')
  const accessToken = computed(() => session.value?.token ?? null)
  let pendingToken = readStoredToken()
  let expiryTimer: ReturnType<typeof setTimeout> | undefined

  function logout(): void {
    clearTimeout(expiryTimer)
    session.value = null
    pendingToken = null
    restoreStatus.value = 'idle'
    writeStoredToken(null)
  }

  function expireSession(): void {
    logout()
    restoreStatus.value = 'expired'
  }

  function invalidateSession(token: string): void {
    if (accessToken.value === token) expireSession()
  }

  function scheduleExpiry(): void {
    clearTimeout(expiryTimer)
    if (!session.value) return
    const remaining = session.value.expiresAt - Date.now()
    if (remaining <= 0) expireSession()
    else expiryTimer = setTimeout(scheduleExpiry, Math.min(remaining, 2_147_483_647))
  }

  async function restoreSession(): Promise<void> {
    const token = pendingToken
    if (!token || restoreStatus.value === 'checking') return
    restoreStatus.value = 'checking'

    try {
      const user = await requestCurrentUser(token)
      // 如果期间完成了新的登录或退出，忽略之前的请求结果。
      if (pendingToken !== token) return
      const next = user && makeSession(user.username, token)
      if (!next) {
        expireSession()
        return
      }
      pendingToken = null
      session.value = next
      restoreStatus.value = 'idle'
      scheduleExpiry()
    } catch {
      if (pendingToken === token) restoreStatus.value = 'unavailable'
    }
  }

  async function login(username: string, password: string, autoLogin: boolean): Promise<void> {
    const token = await requestLogin(username, password)
    const next = makeSession(username, token)
    if (!next) throw new Error('登录会话已失效，请重试')
    pendingToken = null
    session.value = next
    restoreStatus.value = 'idle'
    scheduleExpiry()
    writeStoredToken(autoLogin ? token : null)
  }

  void restoreSession()
  return { username, accessToken, restoreStatus, restoreSession, login, logout, invalidateSession }
})
