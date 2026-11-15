import { apiRoutes, apiTimeoutMs } from '@/config/api'
import type { DateString, Habit, HabitInput, HabitRecord, HistorySnapshot, PlanInput, PlanItem, Task, TaskPatch, TaskResource, TaskWrite } from '@/types'
import type { PreferencesResource, PreferencesWrite, UserPreferences, WeekStart } from '@/types'
import { isValidDateString } from '@/utils/date'

interface ApiRequestOptions {
  method?: string
  cookie?: boolean
  logoutToken?: string
  activity?: boolean
  body?: object
  networkError?: string
  invalidResponse?: string
  expectedStatus?: number
  httpError?: (status: number, detail: string | undefined) => string
}

interface RequestSession {
  token: string
  shouldRefresh: boolean
  renew: () => Promise<RequestSession | null>
  invalidate: () => void
}

let getActiveSession: () => RequestSession | null = () => null

export function setApiSessionProvider(provider: () => RequestSession | null): void {
  getActiveSession = provider
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly sessionMissing = false,
    readonly logoutConfirmed = false) {
    super(message)
  }
}

async function sendRequest(path: string, options: ApiRequestOptions): Promise<Response> {
  const { method = 'GET', body, cookie } = options
  const authPost = method === 'POST' && path.startsWith('/api/auth/')
  let session: RequestSession | null = null
  let renewed = false
  if (!authPost) {
    session = getActiveSession()
    if (session?.shouldRefresh) {
      session = await session.renew()
      renewed = true
    }
    if (!session) throw new ApiError(401, '请先登录')
  }

  const headers = new Headers()
  if (path === apiRoutes.auth.logout && options.logoutToken) {
    headers.set('Authorization', `Bearer ${options.logoutToken}`)
  }
  if (body !== undefined) headers.set('Content-Type', 'application/json')
  if (session && path !== apiRoutes.auth.me && options.activity !== false
      && typeof document !== 'undefined' && document.visibilityState === 'visible') {
    headers.set('X-LifeOS-Activity', '1')
  }
  const serializedBody = body === undefined ? undefined : JSON.stringify(body)
  async function send(current: RequestSession | null): Promise<Response> {
    if (current) headers.set('Authorization', `Bearer ${current.token}`)
    try {
      return await fetch(path, {
        method, headers, body: serializedBody, credentials: cookie ? 'same-origin' : 'omit',
        signal: AbortSignal.timeout(apiTimeoutMs),
      })
    } catch {
      throw new Error(options.networkError ?? '无法连接服务，请稍后重试')
    }
  }

  let response = await send(session)
  if (session && isBearerChallenge(response) && !renewed) {
    void response.body?.cancel().catch(() => {})
    session = await session.renew()
    if (!session) throw new ApiError(401, '登录已失效，请重新登录')
    response = await send(session)
  }
  if (session && isBearerChallenge(response)) session.invalidate()

  if (!response.ok) {
    const error = await response.json().catch(() => null)
    const detail = typeof error?.detail === 'string' ? error.detail : undefined
    const message = options.httpError?.(response.status, detail) ?? detail ?? '服务暂时不可用，请稍后重试'
    throw new ApiError(response.status, message, response.headers.get('X-LifeOS-Session') === 'missing',
      path === apiRoutes.auth.logout && response.status === 409 && confirmsLogout(response))
  }
  return response
}

function isBearerChallenge(response: Response): boolean {
  return response.status === 401 && /^Bearer(?:\s|$)/i.test(response.headers.get('WWW-Authenticate')?.trim() ?? '')
}

const invalidResponseMessage = '服务响应无效，请重试'

async function requestJson<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  return readJson<T>(await sendRequest(path, options), options)
}

async function readJson<T>(response: Response, options: ApiRequestOptions): Promise<T> {
  if (options.expectedStatus !== undefined && response.status !== options.expectedStatus) {
    throw new Error(options.invalidResponse ?? invalidResponseMessage)
  }
  return response.json().catch(() => {
    throw new Error(options.invalidResponse ?? invalidResponseMessage)
  })
}

async function requestNoContent(path: string, options: ApiRequestOptions = {}): Promise<void> {
  const response = await sendRequest(path, options)
  if (response.status !== 204) throw new Error(options.invalidResponse ?? invalidResponseMessage)
}

type Credentials = { username: string; password: string; cookie_session?: boolean; remember_me?: boolean }
export type CurrentUser = { id: number; username: string; nickname: string }

function isCurrentUser(value: unknown): value is CurrentUser {
  if (!value || typeof value !== 'object') return false
  const user = value as Partial<CurrentUser>
  return typeof user.id === 'number' && typeof user.username === 'string' && Boolean(user.username)
    && typeof user.nickname === 'string' && Boolean(user.nickname)
}

const invalidLoginResponse = '登录响应无效，请重试'
const invalidRegistrationResponse = '注册响应无效，请重试'

export interface AuthClock {
  serverTime: number
  receivedAt: number
}

async function requestAuthJson<T>(path: string, options: ApiRequestOptions) {
  const response = await sendRequest(path, options)
  const receivedAt = performance.now()
  const serverTime = Date.parse(response.headers.get('Date') ?? '')
  const clock: AuthClock | null = Number.isFinite(serverTime) ? { serverTime, receivedAt } : null
  return { data: await readJson<T>(response, options), clock }
}

function authPostOptions(credentials: Credentials, invalidResponse: string): ApiRequestOptions {
  return {
    method: 'POST',
    body: credentials,
    invalidResponse,
    httpError: (status, detail) => {
      const expected = [401, 409, 422].includes(status)
      return expected && detail !== undefined ? detail : '服务暂时不可用，请稍后重试'
    },
  }
}

export function requestLogin(username: string, password: string, cookie: boolean, rememberMe: boolean) {
  return requestGrant(apiRoutes.auth.login, {
    ...authPostOptions({ username, password, cookie_session: cookie, remember_me: rememberMe }, invalidLoginResponse),
    cookie,
  })
}

export function requestRefresh(sessionId?: string) {
  return requestGrant(apiRoutes.auth.refresh, {
    method: 'POST', cookie: true, body: { session_id: sessionId },
    httpError: (_status, detail) => detail ?? '暂时无法恢复登录',
  })
}

function confirmsLogout(response: Response): boolean {
  const outcome = response.headers.get('X-LifeOS-Logout')
  return outcome === 'revoked' || outcome === 'already-revoked'
}

export async function requestLogout(sessionId: string, token: string): Promise<void> {
  try {
    const response = await sendRequest(apiRoutes.auth.logout, {
      method: 'POST', cookie: true, logoutToken: token, body: { session_id: sessionId },
    })
    if (response.status !== 204 || !confirmsLogout(response)) throw new Error('无法确认服务端会话撤销')
  } catch (error) {
    if (!(error instanceof ApiError && error.logoutConfirmed)) throw error
  }
}

async function requestGrant(path: string, options: ApiRequestOptions): Promise<{ token: string; user: CurrentUser; clock: AuthClock | null }> {
  const { data: result, clock } = await requestAuthJson<{
    access_token?: unknown
    token_type?: unknown
    user?: unknown
  } | null>(path, options)
  if (result?.token_type !== 'bearer' || typeof result.access_token !== 'string' || !isCurrentUser(result.user)) {
    throw new Error(invalidLoginResponse)
  }
  return { token: result.access_token, user: result.user, clock }
}

export async function requestRegistration(username: string, nickname: string, password: string, confirmPassword: string): Promise<void> {
  const credentials = { username, nickname, password, confirm_password: confirmPassword }
  const result = await requestJson<unknown>(apiRoutes.auth.register, authPostOptions(credentials, invalidRegistrationResponse))
  if (!isCurrentUser(result) || result.username !== username || result.nickname !== nickname) {
    throw new Error(invalidRegistrationResponse)
  }
}

const habitErrors = {
  networkError: '无法连接习惯服务，请稍后重试',
  invalidResponse: '习惯服务响应无效',
  httpError: (status: number, detail: string | undefined) => detail ?? (
    status === 422 ? '请检查习惯名称、备注和日期' : '习惯服务暂时不可用，请稍后重试'
  ),
}

function requestHabitJson<T>(path: string, method = 'GET', body?: object): Promise<T> {
  return requestJson<T>(path, { ...habitErrors, method, body })
}

export const habitsApi = {
  list: () => requestHabitJson<Habit[]>(apiRoutes.habits.list),
  create: (input: HabitInput, createdAt: DateString) =>
    requestHabitJson<Habit>(apiRoutes.habits.list, 'POST', { ...input, createdAt }),
  update: (id: string, input: HabitInput) =>
    requestHabitJson<Habit>(apiRoutes.habits.detail(id), 'PUT', input),
  remove: (id: string) =>
    requestNoContent(apiRoutes.habits.detail(id), { ...habitErrors, method: 'DELETE' }),
  listCheckins: (start: DateString, end: DateString) =>
    requestHabitJson<HabitRecord[]>(`${apiRoutes.habits.checkins}?${new URLSearchParams({ start_date: start, end_date: end })}`),
  setCheckin: (id: string, date: DateString, completed: boolean) =>
    requestHabitJson<HabitRecord>(apiRoutes.habits.checkin(id, date), 'PUT', { completed }),
}

export const plansApi = {
  list: (start: DateString, end: DateString) => {
    const query = new URLSearchParams({ start_date: start, end_date: end })
    return requestJson<PlanItem[]>(`${apiRoutes.plans.list}?${query}`)
  },
  create: (date: DateString, input: PlanInput) =>
    requestJson<PlanItem>(apiRoutes.plans.list, { method: 'POST', body: { date, ...input } }),
  update: (id: string, input: PlanInput) =>
    requestJson<PlanItem>(apiRoutes.plans.detail(id), {
      method: 'PATCH', body: { title: input.title, time: input.time ?? null },
    }),
  setDone: (id: string, done: boolean) =>
    requestJson<PlanItem>(apiRoutes.plans.detail(id), { method: 'PATCH', body: { done } }),
  remove: (id: string) => requestNoContent(apiRoutes.plans.detail(id), { method: 'DELETE' }),
}

const taskErrors = {
  networkError: '无法连接任务服务，请稍后重试',
  invalidResponse: '任务服务响应无效，请重试',
}

function isUtcTimestamp(value: unknown): value is string {
  return typeof value === 'string' && value.endsWith('Z') && Number.isFinite(Date.parse(value))
}

function readTask(value: unknown, expectedId?: string): Task {
  if (!value || typeof value !== 'object') throw new Error(taskErrors.invalidResponse)
  const { id, title, priority, status, due, note, created_at, updated_at } = value as Partial<TaskResource>
  if (typeof id !== 'string' || !id || (expectedId !== undefined && id !== expectedId)
    || typeof title !== 'string' || !title.trim()
    || (priority !== 'high' && priority !== 'medium' && priority !== 'low')
    || (status !== 'todo' && status !== 'doing' && status !== 'done')
    || (due !== null && (typeof due !== 'string' || !isValidDateString(due)))
    || (note !== null && typeof note !== 'string')
    || !isUtcTimestamp(created_at) || !isUtcTimestamp(updated_at)) {
    throw new Error(taskErrors.invalidResponse)
  }
  return { id, title, priority, status, due: due ?? undefined, note: note ?? undefined }
}

export const tasksApi = {
  async list(activity = true): Promise<Task[]> {
    const result = await requestJson<unknown>(apiRoutes.tasks.list, { ...taskErrors, activity, expectedStatus: 200 })
    if (!Array.isArray(result)) throw new Error(taskErrors.invalidResponse)
    const tasks = result.map((item: unknown) => readTask(item))
    if (new Set(tasks.map((task) => task.id)).size !== tasks.length) throw new Error(taskErrors.invalidResponse)
    return tasks
  },
  async create(input: TaskWrite): Promise<Task> {
    return readTask(await requestJson<unknown>(apiRoutes.tasks.list, {
      ...taskErrors, method: 'POST', expectedStatus: 201, body: input,
    }))
  },
  async update(id: string, input: TaskPatch): Promise<Task> {
    return readTask(await requestJson<unknown>(apiRoutes.tasks.detail(id), {
      ...taskErrors, method: 'PATCH', expectedStatus: 200, body: input,
    }), id)
  },
  remove: (id: string) => requestNoContent(apiRoutes.tasks.detail(id), { ...taskErrors, method: 'DELETE' }),
}

const snapshotErrors = {
  networkError: '无法连接历史快照服务，请稍后重试',
  invalidResponse: '历史快照响应无效，请重试',
}

function readSnapshot(value: unknown, date: DateString): HistorySnapshot {
  const snapshot = value as Partial<HistorySnapshot> | null
  const record = snapshot?.record
  const summary = snapshot?.summary
  if (!snapshot || typeof snapshot.id !== 'string' || !snapshot.id || snapshot.date !== date
    || snapshot.schema_version !== 1 || !isUtcTimestamp(snapshot.created_at)
    || record?.date !== date || !Array.isArray(record.habits)
    || !Array.isArray(record.plans) || !Array.isArray(record.tasks)
    || !(['habits', 'plans', 'tasks', 'overall'] as const).every((key) => {
      const entry = summary?.[key]
      return entry && [entry.done, entry.total, entry.rate].every((n) => Number.isInteger(n) && n >= 0)
        && entry.done <= entry.total && entry.rate <= 100
    })) {
    throw new Error(snapshotErrors.invalidResponse)
  }
  return snapshot as HistorySnapshot
}

export const historySnapshotsApi = {
  async get(date: DateString): Promise<HistorySnapshot | null> {
    try {
      return readSnapshot(await requestJson<unknown>(apiRoutes.history.snapshot(date), {
        ...snapshotErrors, expectedStatus: 200,
      }), date)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null
      throw error
    }
  },
  async create(date: DateString): Promise<HistorySnapshot> {
    return readSnapshot(await requestJson<unknown>(apiRoutes.history.snapshots, {
      ...snapshotErrors, method: 'POST', expectedStatus: 201, body: { date },
    }), date)
  },
}

const preferenceErrors = {
  networkError: '无法连接偏好服务，请稍后重试',
  invalidResponse: '偏好服务响应无效，请重试',
}
const preferenceTimestamp = /^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?Z$/

function readPreferences(value: unknown, allowDefault: boolean): UserPreferences {
  const resource = value as Partial<PreferencesResource> | null
  const weekStart = resource?.week_start
  const updatedAt = resource?.updated_at
  if (weekStart === 0 || weekStart === 1) {
    if (isUtcTimestamp(updatedAt) && preferenceTimestamp.test(updatedAt) && isValidDateString(updatedAt.slice(0, 10))) {
      return { weekStartsOn: weekStart, updatedAt }
    }
    if (allowDefault && weekStart === 1 && updatedAt === null) {
      return { weekStartsOn: weekStart, updatedAt }
    }
  }
  throw new Error(preferenceErrors.invalidResponse)
}

export const preferencesApi = {
  async get(): Promise<UserPreferences> {
    return readPreferences(await requestJson<unknown>(apiRoutes.preferences, {
      ...preferenceErrors, expectedStatus: 200, activity: false,
    }), true)
  },
  async update(weekStart: WeekStart): Promise<UserPreferences> {
    const body: PreferencesWrite = { week_start: weekStart }
    return readPreferences(await requestJson<unknown>(apiRoutes.preferences, {
      ...preferenceErrors, expectedStatus: 200, method: 'PATCH', body,
    }), false)
  },
}
