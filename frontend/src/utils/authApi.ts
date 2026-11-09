import { apiRoutes } from '@/config/api'
import { ApiError, requestJson } from '@/utils/apiClient'

type Credentials = { username: string; password: string }
type CurrentUser = { id: number; username: string }

const invalidLoginResponse = '登录响应无效，请重试'
const invalidRegistrationResponse = '注册响应无效，请重试'

function postAuth<T>(path: 'login' | 'register', credentials: Credentials, invalidResponse: string): Promise<T> {
  return requestJson<T>(apiRoutes.auth[path], {
    method: 'POST',
    body: credentials,
    invalidResponse,
    httpError: (status, detail) => {
      const expected = [401, 409, 422].includes(status)
      return expected && detail !== undefined ? detail : '服务暂时不可用，请稍后重试'
    },
  })
}

export async function requestCurrentUser(token: string): Promise<CurrentUser | null> {
  const invalidResponse = '登录状态响应无效'
  try {
    const user = await requestJson<Partial<CurrentUser> | null>(apiRoutes.auth.me, {
      token,
      invalidResponse,
      httpError: () => '暂时无法验证登录状态',
    })
    if (typeof user?.id !== 'number' || typeof user.username !== 'string' || !user.username) {
      throw new Error(invalidResponse)
    }
    return { id: user.id, username: user.username }
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

export async function requestLogin(username: string, password: string): Promise<string> {
  const result = await postAuth<{
    access_token?: unknown
    token_type?: unknown
  } | null>('login', { username, password }, invalidLoginResponse)
  if (result?.token_type !== 'bearer' || typeof result.access_token !== 'string') {
    throw new Error(invalidLoginResponse)
  }
  return result.access_token
}

export async function requestRegistration(username: string, password: string, confirmPassword: string): Promise<void> {
  const credentials = { username, password, confirm_password: confirmPassword }
  const result = await postAuth<{ username?: unknown } | null>('register', credentials, invalidRegistrationResponse)
  if (result?.username !== username) throw new Error(invalidRegistrationResponse)
}
