import { apiRoutes, apiTimeoutMs, apiV2 } from '@/config/api'
import type { DailyHabit, DailyRecord, DateString, Habit, HabitInput, HabitRecord, HistorySnapshot, PlanInput, PlanItem, Task, TaskPatch, TaskResource, TaskWrite } from '@/types'
import type { PreferencesResource, PreferencesWrite, UserPreferences, WeekStart } from '@/types'
import type { HabitAudit, HabitCompletion, HabitDefinition, HabitRule, HabitRuleInput, HabitStats, HabitWeekSegment } from '@/types'
import { addDays, getWeekday, isValidDateString } from '@/utils/date'
import { getDailyCategoryCompletion } from '@/utils/stats'
import { readDailyBrief } from '@/utils/dailyBriefResponse'

interface ApiRequestOptions {
  method?: string
  cookie?: boolean
  logoutToken?: string
  activity?: boolean
  body?: object
  networkError?: string
  invalidResponse?: string
  expectedStatus?: number
  idempotencyKey?: string
  replayOnBearerChallenge?: boolean
  confirmedConflict?: boolean
  httpError?: (status: number, detail: string | undefined) => string
}

export type HttpErrorKind = 'authentication' | 'missing' | 'incompatible' | 'conflict'
  | 'expired' | 'validation' | 'unavailable' | 'server' | 'upgrade' | 'duplicate-snapshot' | 'rejected'

export class ApiTransportError extends Error {
  constructor(readonly kind: 'network' | 'timeout' | 'protocol', message: string) { super(message) }
}

function classifyHttp(path: string, method: string, status: number, detail?: string): HttpErrorKind {
  const snapshot = /^\/api\/(?:v[23]\/)?history\/snapshots(?:\/[^/]+)?$/.test(path)
  if (snapshot) {
    if (status === 404 && method === 'GET' && detail === '当天没有已保存的历史快照') return 'missing'
    if (status === 406 && ((method === 'GET' && detail === '此历史快照需要新版客户端读取')
      || (method === 'POST' && detail === '此日期需要新版客户端保存快照'))) return 'incompatible'
    if (status === 409 && method === 'POST' && detail === '当天已保存历史快照') return 'duplicate-snapshot'
  }
  if (status === 409 && /^\/api\/tasks(?:\/[^/]+)?$/.test(path)
    && (detail === '此任务状态需要新版客户端处理' || detail === '该任务须在新版客户端确认联动习惯')) return 'upgrade'
  if (status === 404 && path.startsWith('/api/v2/') && [
    '操作不存在', '资源不存在', '任务不存在', '阶段不存在', '安排不存在', '关联端点不存在',
  ].some((message) => message === detail)) return 'missing'
  switch (status) {
    case 401: return 'authentication'
    case 409: return 'conflict'
    case 410: return method === 'POST' && /^\/api\/(?:tasks|habits|plans)$/.test(path)
      && detail === '幂等键已过期' ? 'expired' : 'rejected'
    case 422: return 'validation'
    case 503: return 'unavailable'
    default: return status >= 500 ? 'server' : 'rejected'
  }
}

interface RequestSession {
  token: string
  shouldRefresh: boolean
  renew: (rejected?: boolean) => Promise<RequestSession | null>
  invalidate: () => void
}

let getActiveSession: () => RequestSession | null = () => null

export function setApiSessionProvider(provider: () => RequestSession | null): void {
  getActiveSession = provider
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly sessionMissing = false,
    readonly logoutConfirmed = false, readonly kind: HttpErrorKind = 'rejected',
    readonly detail?: string | Record<string, unknown>, readonly retryAfter?: string) {
    super(message)
  }
}

/** 业务请求尚未获准执行，稍后可以重新尝试续期。 */
export class SessionRenewalUnavailableError extends Error {
  constructor() {
    super('暂时无法续期，请稍后重试。')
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
  if (options.idempotencyKey) headers.set('Idempotency-Key', options.idempotencyKey)
  if (session && path !== apiRoutes.auth.me && options.activity !== false
      && typeof document !== 'undefined' && document.visibilityState === 'visible') {
    headers.set('X-LifeOS-Activity', '1')
  }
  const serializedBody = body === undefined ? undefined : JSON.stringify(body)
  async function send(current: RequestSession | null): Promise<Response> {
    if (current) headers.set('Authorization', `Bearer ${current.token}`)
    const signal = AbortSignal.timeout(apiTimeoutMs)
    try {
      return await fetch(path, {
        method, headers, body: serializedBody, credentials: cookie ? 'same-origin' : 'omit',
        signal,
      })
    } catch (error) {
      if (signal.aborted || (error instanceof Error && error.name === 'TimeoutError')) {
        throw new ApiTransportError('timeout', '请求超时，请稍后重试')
      }
      throw new ApiTransportError('network', options.networkError ?? '无法连接服务，请稍后重试')
    }
  }

  let response = await send(session)
  if (session && isBearerChallenge(response) && !renewed) {
    void response.body?.cancel().catch(() => {})
    session = await session.renew(true)
    if (!session) throw new ApiError(401, '登录已失效，请重新登录')
    if (options.replayOnBearerChallenge === false) throw new ApiError(401, '认证已续期，请先读取最新状态')
    response = await send(session)
  }
  if (session && isBearerChallenge(response)) session.invalidate()

  if (!response.ok) {
    const error = await response.json().catch(() => null)
    const detail = typeof error?.detail === 'string' ? error.detail : undefined
    const structured = isRecord(error?.detail) ? error.detail : undefined
    const retryAfter = response.headers.get('Retry-After')
    const message = options.httpError?.(response.status, detail) ?? detail ?? (response.status >= 500 ? '后端未连接，请检查启动终端（后端可能未启动或数据库需迁移）' : '服务暂时不可用，请稍后重试')
    throw new ApiError(response.status, message, response.headers.get('X-LifeOS-Session') === 'missing',
      path === apiRoutes.auth.logout && response.status === 409 && confirmsLogout(response),
      classifyHttp(path.split('?')[0], method, response.status, detail), detail ?? structured,
      retryAfter && (/^\d+$/.test(retryAfter) || Number.isFinite(Date.parse(retryAfter))) ? retryAfter : undefined)
  }
  return response
}

function isBearerChallenge(response: Response): boolean {
  return response.status === 401 && /^Bearer(?:\s|$)/i.test(response.headers.get('WWW-Authenticate')?.trim() ?? '')
}

const invalidResponseMessage = '服务响应无效，请重试'

export async function requestJson<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  return readJson<T>(await sendRequest(path, options), options)
}

export const dailyBriefApi = {
  async get() {
    const response = await sendRequest(apiRoutes.dailyBrief.current, { activity: false })
    return readDailyBrief(await readJson<unknown>(response, { expectedStatus: 200 }), response.status)
  },
  async retry() {
    const response = await sendRequest(apiRoutes.dailyBrief.retry, { method: 'POST', replayOnBearerChallenge: false })
    return readDailyBrief(await readJson<unknown>(response, {}), response.status)
  },
}

async function readJson<T>(response: Response, options: ApiRequestOptions): Promise<T> {
  if (options.expectedStatus !== undefined && response.status !== options.expectedStatus) {
    throw new ApiTransportError('protocol', options.invalidResponse ?? invalidResponseMessage)
  }
  return response.json().catch((error: unknown) => {
    if (error instanceof Error && ['AbortError', 'TimeoutError'].includes(error.name)) {
      throw new ApiTransportError('timeout', options.invalidResponse ?? '读取响应超时，请稍后重试')
    }
    throw new ApiTransportError('protocol', options.invalidResponse ?? invalidResponseMessage)
  })
}

export async function requestNoContent(path: string, options: ApiRequestOptions = {}): Promise<void> {
  const response = await sendRequest(path, options)
  const length = response.headers.get('Content-Length')
  if (response.status !== 204 || (length !== null && length !== '0')
    || (response.body !== null && (await response.arrayBuffer()).byteLength !== 0)) {
    throw new ApiTransportError('protocol', options.invalidResponse ?? invalidResponseMessage)
  }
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

const planReadErrors = { invalidResponse: '计划服务响应无效，请重试' }

async function requestReadList<T>(
  path: string,
  options: ApiRequestOptions,
  isItem: (value: unknown) => value is T,
): Promise<T[]> {
  const value = await requestJson<unknown>(path, { ...options, expectedStatus: 200 })
  if (!Array.isArray(value) || !value.every(isItem)) {
    throw new Error(options.invalidResponse ?? invalidResponseMessage)
  }
  return value
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isResourceId(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0
}

function isWorkDate(value: unknown): value is DateString {
  return typeof value === 'string' && isValidDateString(value)
}

function isTitle(value: unknown, max: number): value is string {
  if (typeof value !== 'string') return false
  const length = [...value.trim()].length
  return length > 0 && length <= max
}

function isHabit(value: unknown): value is Habit {
  return isRecord(value) && isResourceId(value.id) && isTitle(value.name, 30)
    && isWorkDate(value.createdAt)
    && (value.note === undefined || (typeof value.note === 'string' && [...value.note].length <= 60))
}

function isCompletedCheckin(value: unknown): value is HabitRecord {
  // 范围 GET 只返回已完成行；取消打卡的 false 只会出现在 PUT 响应中。
  return isCheckin(value) && value.completed
}

function isCheckin(value: unknown): value is HabitRecord {
  return isRecord(value) && isResourceId(value.habitId) && isWorkDate(value.date)
    && typeof value.completed === 'boolean'
}

function isPlanRevision(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 1
}

function isPlan(value: unknown): value is PlanItem {
  return isRecord(value) && isResourceId(value.id) && isTitle(value.title, 40)
    && isWorkDate(value.date) && typeof value.done === 'boolean'
    && (value.revision === undefined || isPlanRevision(value.revision))
    && (value.time === undefined || (typeof value.time === 'string' && value.time.length === 5
      && /^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(value.time)))
}

/** 传输或契约错误不能证明写入未发生。 */
export class UnconfirmedWriteError extends Error {}

async function businessWrite<T>(request: () => Promise<T>, confirmedConflict = false): Promise<T> {
  try {
    return await request()
  } catch (error) {
    if (error instanceof SessionRenewalUnavailableError) throw error
    if (error instanceof ApiError && (error.kind === 'upgrade' || [401, 404, 422].includes(error.status)
      || (confirmedConflict && [403, 409].includes(error.status)))) throw error
    throw new UnconfirmedWriteError(error instanceof Error ? error.message : '服务响应无效', { cause: error })
  }
}

function requestWriteResource<T>(path: string, options: ApiRequestOptions, read: (value: unknown) => T): Promise<T> {
  return businessWrite(async () => read(await requestJson<unknown>(path, options)), options.confirmedConflict)
}

export type CreateReceipt<T> = { resource: T; replayed: boolean }

export class CreateProtocolUnavailableError extends Error {
  constructor() {
    super('后端未确认支持创建防重，不能重试原请求。')
  }
}

export async function readV2CreateReceipt<T>(key: string, read: (value: unknown) => T): Promise<T> {
  const value = await requestJson<unknown>(`${apiV2}/create-operations/${encodeURIComponent(key)}`, { expectedStatus: 200 })
  return read(value)
}

export function requestCreate<T>(path: string, errors: ApiRequestOptions, body: object, key: string,
  read: (value: unknown) => T, expectedStatus = 201): Promise<CreateReceipt<T>> {
  return (async () => {
    try {
      const options = { ...errors, method: 'POST', expectedStatus, body, idempotencyKey: key }
      const response = await sendRequest(path, options)
      const status = response.headers.get('Idempotency-Status')
      if (response.status === expectedStatus && status !== 'created' && status !== 'replayed') {
        void response.body?.cancel().catch(() => {})
        throw new CreateProtocolUnavailableError()
      }
      return { resource: read(await readJson<unknown>(response, options)), replayed: status === 'replayed' }
    } catch (error) {
      if (error instanceof ApiError || error instanceof CreateProtocolUnavailableError
          || error instanceof SessionRenewalUnavailableError) throw error
      throw new UnconfirmedWriteError(error instanceof Error ? error.message : invalidResponseMessage, { cause: error })
    }
  })()
}

function validateWriteResource<T>(value: unknown, valid: (value: unknown) => value is T, matches: (item: T) => boolean, message: string): T {
  if (!valid(value) || !matches(value)) throw new Error(message)
  return value
}

function removeResource(path: string, errors: ApiRequestOptions): Promise<void> {
  return businessWrite(() => requestNoContent(path, { ...errors, method: 'DELETE' }))
}

export const habitsApi = {
  list: () => requestReadList(apiRoutes.habits.list, habitErrors, isHabit),
  create: (input: HabitInput, createdAt: DateString) =>
    requestWriteResource(apiRoutes.habits.list, { ...habitErrors, method: 'POST', expectedStatus: 201, body: { ...input, createdAt } },
      (value) => validateWriteResource(value, isHabit, (habit) => habit.createdAt === createdAt && matchesHabitInput(habit, input), habitErrors.invalidResponse)),
  createOnce: (body: HabitInput & { createdAt: DateString }, key: string) =>
    requestCreate(apiRoutes.habits.list, habitErrors, body, key,
      (value) => validateWriteResource(value, isHabit, (habit) =>
        habit.createdAt === body.createdAt && matchesHabitInput(habit, body), habitErrors.invalidResponse)),
  update: (id: string, input: HabitInput) =>
    requestWriteResource(apiRoutes.habits.detail(id), { ...habitErrors, method: 'PUT', expectedStatus: 200, body: input },
      (value) => validateWriteResource(value, isHabit, (habit) => habit.id === id && matchesHabitInput(habit, input), habitErrors.invalidResponse)),
  remove: (id: string) =>
    removeResource(apiRoutes.habits.detail(id), habitErrors),
  listCheckins: (start: DateString, end: DateString) => {
    const query = new URLSearchParams({ start_date: start, end_date: end })
    return requestReadList(`${apiRoutes.habits.checkins}?${query}`, habitErrors, isCompletedCheckin)
  },
  setCheckin: (id: string, date: DateString, body: { completed: boolean; operation_id?: string; expected_revision: number; state?: string; value?: number }) =>
    requestWriteResource(apiRoutes.habits.checkin(id, date), { ...habitErrors, method: 'PUT', expectedStatus: 200, body },
      (value) => validateWriteResource(value, isCheckin,
        (item) => item.habitId === id && item.date === date && item.completed === body.completed, habitErrors.invalidResponse)),
}

export function matchesHabitInput(habit: Habit, input: HabitInput): boolean {
  return habit.name === input.name.trim() && habit.note === (input.note?.trim() || undefined)
}

function isHabitRule(value: unknown, omitNull = false): value is HabitRule {
  if (!isRecord(value)) return false
  const { effective_from, name, note, status, frequency_kind, weekly_target, created_at } = value
  return isWorkDate(effective_from) && isTitle(name, 30)
    && (note === null || (omitNull && note === undefined) || (typeof note === 'string' && [...note].length <= 60))
    && (status === 'active' || status === 'paused' || status === 'archived')
    && (frequency_kind === 'daily' ? weekly_target === null || (omitNull && weekly_target === undefined)
      : frequency_kind === 'weekly' && integerIn(weekly_target, 1, 7))
    && (created_at === null || (omitNull && created_at === undefined) || isStrictUtcTimestamp(created_at))
}

function integerIn(value: unknown, min: number, max = Number.MAX_SAFE_INTEGER): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= min && value <= max
}

function isHabitDefinition(value: unknown): value is HabitDefinition {
  if (!isHabit(value) || !isRecord(value)) return false
  const { current_rule, scheduled_rule, status } = value
  if (scheduled_rule !== undefined && !isHabitRule(scheduled_rule, true)) return false
  const valid = status === 'draft' ? current_rule === undefined && scheduled_rule !== undefined
    : isHabitRule(current_rule, true) && current_rule.status === status
      && (scheduled_rule === undefined || scheduled_rule.effective_from > current_rule.effective_from)
  const shown = (current_rule ?? scheduled_rule) as HabitRule | undefined
  return valid && shown !== undefined && shown.name === value.name && (shown.note ?? undefined) === value.note
}

function isHabitAudit(value: unknown): value is HabitAudit {
  if (!isCheckin(value) || !isRecord(value)) return false
  const { created_at, updated_at } = value
  return (created_at === null || isStrictUtcTimestamp(created_at)) && (updated_at === null || isStrictUtcTimestamp(updated_at))
    && !(typeof created_at === 'string' && typeof updated_at === 'string' && Date.parse(created_at) > Date.parse(updated_at))
}

function isHabitCompletion(value: unknown, done: number, total: number): value is HabitCompletion {
  return isRecord(value) && value.done === done && value.total === total
    && (total === 0 ? value.rate === null : integerIn(value.rate, 0, 100))
}

function readHabitStats(value: unknown, start: DateString, end: DateString): HabitStats {
  const invalid = () => new Error(habitErrors.invalidResponse)
  if (!isRecord(value) || !Array.isArray(value.days) || value.days.length === 0) throw invalid()
  let date = start
  let done = 0
  let total = 0
  for (const [index, day] of value.days.entries()) {
    if (!isRecord(day) || day.date !== date || date > end || !Array.isArray(day.items)) throw invalid()
    const ids = new Set<string>()
    let finished = 0
    for (const item of day.items) {
      if (!isRecord(item) || !isResourceId(item.habit_id) || ids.has(item.habit_id) || !isWorkDate(item.createdAt)
        || !isHabitRule(item.rule) || item.rule.status !== 'active' || item.rule.frequency_kind !== 'daily'
        || item.createdAt > item.rule.effective_from || item.rule.effective_from > date
        || typeof item.completed !== 'boolean' || !integerIn(item.streak, item.completed ? 1 : 0, item.completed ? 365 : 0)) throw invalid()
      ids.add(item.habit_id)
      if (item.completed) finished++
    }
    if (!isHabitCompletion(day.completion, finished, day.items.length)) throw invalid()
    done += finished
    total += day.items.length
    if (date === end && index !== value.days.length - 1) throw invalid()
    if (index !== value.days.length - 1) date = addDays(date, 1)
  }
  if (date !== end || !isHabitCompletion(value.completion, done, total)) throw invalid()
  return value as unknown as HabitStats
}

function isHabitWeek(value: unknown): value is HabitWeekSegment {
  if (!isRecord(value)) return false
  const { habit_id, week_start, start_date, end_date, partial, rule_changed, rule, target, done, completed_dates } = value
  return isResourceId(habit_id) && isWorkDate(week_start) && getWeekday(week_start) === 1
    && isWorkDate(start_date) && isWorkDate(end_date) && start_date >= week_start && start_date <= end_date
    && (week_start >= '9999-12-27' || end_date <= addDays(week_start, 6))
    && typeof partial === 'boolean' && typeof rule_changed === 'boolean'
    && isHabitRule(rule) && rule.status === 'active' && rule.frequency_kind === 'weekly' && rule.effective_from <= start_date
    && integerIn(target, 1, 7) && target === rule.weekly_target && Array.isArray(completed_dates)
    && completed_dates.every((day, index) => isWorkDate(day) && day >= start_date && day <= end_date
      && (index === 0 || day > completed_dates[index - 1])) && done === Math.min(target, completed_dates.length)
}

type HabitCreation = Pick<HabitInput, 'name'> & Partial<HabitRuleInput>
const h = apiRoutes.habits
const habitRange = (start: DateString, end: DateString) => new URLSearchParams({ start_date: start, end_date: end })
const habitRead = (path: string) => requestJson<unknown>(path, { ...habitErrors, expectedStatus: 200 })
const readRule = (value: unknown) => validateWriteResource(value, isHabitRule, () => true, habitErrors.invalidResponse)
const habitWriteOptions = { ...habitErrors, confirmedConflict: true }

export const habitHistoryApi = {
  async definitions() {
    const items = await requestReadList(`${h.list}?include_rules=true`, habitErrors, isHabitDefinition)
    if (new Set(items.map(({ id }) => id)).size !== items.length) throw new Error(habitErrors.invalidResponse)
    return items
  },
  async detail(id: string) {
    return validateWriteResource(await habitRead(h.detail(id)), isHabitDefinition, (item) => item.id === id, habitErrors.invalidResponse)
  },
  async rule(id: string, date: DateString) {
    const rule = readRule(await habitRead(`${h.rule(id)}?${new URLSearchParams({ date })}`))
    if (rule.effective_from > date) throw new Error(habitErrors.invalidResponse)
    return rule
  },
  async rules(id: string) {
    const items = await requestReadList(h.rules(id), habitErrors, (value): value is HabitRule => isHabitRule(value))
    if (!items.length || items.some((item, index) => index && item.effective_from <= items[index - 1].effective_from)) throw new Error(habitErrors.invalidResponse)
    return items
  },
  create: (body: HabitCreation, key: string) => requestCreate(h.list, habitErrors, body, key,
    (value) => validateWriteResource(value, isHabit, (item) => item.name === body.name
      && item.note === (body.note || undefined), habitErrors.invalidResponse)),
  saveRule: (id: string, input: Omit<HabitRuleInput, 'createdAt'>, replace: boolean) => {
    const { effective_from, ...fields } = input
    if (!effective_from) throw new Error('请选择生效日期')
    return requestWriteResource(replace ? h.scheduledRule(id, effective_from) : h.rules(id), {
      ...habitWriteOptions, method: replace ? 'PATCH' : 'POST', expectedStatus: replace ? 200 : 201,
      body: replace ? fields : input,
    }, (value) => validateWriteResource(value, isHabitRule, (rule) => rule.effective_from === effective_from
      && rule.name === fields.name && rule.note === (fields.note || null) && rule.status === fields.status
      && rule.frequency_kind === fields.frequency_kind && rule.weekly_target === fields.weekly_target, habitErrors.invalidResponse))
  },
  transition: (id: string, action: 'archive' | 'restore', date?: DateString) => requestWriteResource(h.transition(id, action), {
    ...habitWriteOptions, method: 'POST', expectedStatus: 201, body: date ? { effective_from: date } : {},
  }, (value) => validateWriteResource(value, isHabitRule, (rule) => (!date || rule.effective_from === date)
    && rule.status === (action === 'archive' ? 'archived' : 'active'), habitErrors.invalidResponse)),
  async stats(start: DateString, end: DateString) {
    return readHabitStats(await habitRead(`${h.stats}?${habitRange(start, end)}`), start, end)
  },
  async weekly(date: DateString) {
    const rows = await requestReadList(`${h.weekly}?${habitRange(date, date)}`, habitErrors, isHabitWeek)
    const monday = getWeekday(date) === 1 ? date : addDays(date, -((getWeekday(date) + 6) % 7))
    const keys = new Set(rows.map((row) => `${row.habit_id}:${row.start_date}`))
    if (keys.size !== rows.length || rows.some((row) => row.week_start !== monday)) throw new Error(habitErrors.invalidResponse)
    return rows
  },
  async audit(date: DateString) {
    const rows = await requestReadList(`${h.checkins}?${habitRange(date, date)}&include_incomplete=true`, habitErrors, isHabitAudit)
    if (rows.some((row) => row.date !== date) || new Set(rows.map(({ habitId }) => habitId)).size !== rows.length) throw new Error(habitErrors.invalidResponse)
    return rows
  },
  checkin: (id: string, date: DateString, body: {
    completed: boolean
    operation_id?: string
    expected_revision: number
    state?: 'actual' | 'expected' | 'missed' | 'skipped'
    value?: number
  }) => requestWriteResource(`${h.checkin(id, date)}?include_audit=true`, {
    ...habitWriteOptions, method: 'PUT', expectedStatus: 200, body,
  }, (value) => validateWriteResource(value, isHabitAudit, (row) => row.habitId === id && row.date === date
    && row.completed === body.completed, habitErrors.invalidResponse)),
  async links(id: string) {
    const rows = await requestReadList(h.plans(id), habitErrors, isResourceId)
    if (new Set(rows).size !== rows.length) throw new Error(habitErrors.invalidResponse)
    return rows
  },
  link: (id: string, plan: string, linked: boolean) => businessWrite(() => requestNoContent(h.plan(id, plan), {
    ...habitWriteOptions, method: linked ? 'PUT' : 'DELETE',
  }), true),
  deleteDraft: (id: string) => businessWrite(() => requestNoContent(h.detail(id), { ...habitWriteOptions, method: 'DELETE' }), true),
}

export function matchesPlanInput(plan: PlanItem, input: PlanInput): boolean {
  return plan.title === input.title.trim() && plan.time === input.time
}

function planWriteBody(fields: object, revision?: number) {
  return revision === undefined ? fields : { ...fields, expected_revision: revision }
}

function writePlan(path: string, method: 'POST' | 'PATCH', body: object, matches: (plan: PlanItem) => boolean) {
  return requestWriteResource(path, {
    ...planReadErrors, method, body, expectedStatus: method === 'POST' ? 201 : 200,
    confirmedConflict: method === 'PATCH',
  }, (value) => validateWriteResource(value, isPlan, matches, planReadErrors.invalidResponse))
}

export const plansApi = {
  list: (start: DateString, end: DateString) => {
    const query = new URLSearchParams({ start_date: start, end_date: end })
    return requestReadList(`${apiRoutes.plans.list}?${query}`, planReadErrors, isPlan)
  },
  create: (date: DateString, input: PlanInput) =>
    writePlan(apiRoutes.plans.list, 'POST', { date, ...input }, (plan) => plan.date === date && !plan.done && matchesPlanInput(plan, input)),
  createOnce: (body: PlanInput & { date: DateString }, key: string) =>
    requestCreate(apiRoutes.plans.list, planReadErrors, body, key,
      (value) => validateWriteResource(value, isPlan, (plan) =>
        plan.date === body.date && !plan.done && matchesPlanInput(plan, body), planReadErrors.invalidResponse)),
  update: (id: string, input: PlanInput, date: DateString, revision?: number) =>
    writePlan(apiRoutes.plans.detail(id), 'PATCH', planWriteBody({ title: input.title, time: input.time ?? null }, revision),
      (plan) => plan.id === id && plan.date === date && matchesPlanInput(plan, input)),
  setDone: (id: string, done: boolean, date: DateString, revision?: number) =>
    writePlan(apiRoutes.plans.detail(id), 'PATCH', planWriteBody({ done }, revision),
      (plan) => plan.id === id && plan.date === date && plan.done === done),
  remove: (id: string) => removeResource(apiRoutes.plans.detail(id), planReadErrors),
}

const taskErrors = {
  networkError: '无法连接任务服务，请稍后重试',
  invalidResponse: '任务服务响应无效，请重试',
}

const utcTimestampPattern = /^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?Z$/

function isUtcTimestamp(value: unknown): value is string {
  return typeof value === 'string' && value.endsWith('Z') && Number.isFinite(Date.parse(value))
}

function readTask(value: unknown, expectedId?: string): Task {
  if (!isRecord(value)) throw new Error(taskErrors.invalidResponse)
  const { id, title, priority, status, due, note, created_at, updated_at } = value as Partial<TaskResource>
  if (!isResourceId(id) || (expectedId !== undefined && id !== expectedId)
    || !isTitle(title, 40)
    || (priority !== 'high' && priority !== 'medium' && priority !== 'low')
    || (status !== 'todo' && status !== 'doing' && status !== 'done')
    || (due !== null && (typeof due !== 'string' || !isValidDateString(due)))
    || (note !== null && (typeof note !== 'string' || [...note].length > 60))
    || !isStrictUtcTimestamp(created_at) || !isStrictUtcTimestamp(updated_at)) {
    throw new Error(taskErrors.invalidResponse)
  }
  return { id, title, priority, status, due: due ?? undefined, note: note ?? undefined }
}

function isStrictUtcTimestamp(value: unknown): boolean {
  return isUtcTimestamp(value) && utcTimestampPattern.test(value) && isValidDateString(value.slice(0, 10))
}

export function matchesTaskPatch(task: Task, input: TaskPatch): boolean {
  return (input.title === undefined || task.title === input.title.trim())
    && (input.priority === undefined || task.priority === input.priority)
    && (input.status === undefined || task.status === input.status)
    && (input.due === undefined || task.due === (input.due ?? undefined))
    && (input.note === undefined || task.note === (input.note?.trim() || undefined))
}

function writeTask(path: string, options: ApiRequestOptions, input: TaskPatch, id?: string): Promise<Task> {
  return requestWriteResource(path, { ...taskErrors, ...options, body: input }, (value) => {
    const task = readTask(value, id)
    if (!matchesTaskPatch(task, input)) throw new Error(taskErrors.invalidResponse)
    return task
  })
}

export const tasksApi = {
  async list(activity = true): Promise<Task[]> {
    const result = await requestJson<unknown>(apiRoutes.tasks.list, { ...taskErrors, activity, expectedStatus: 200 })
    if (!Array.isArray(result)) throw new Error(taskErrors.invalidResponse)
    const tasks = result.map((item: unknown) => readTask(item))
    if (new Set(tasks.map((task) => task.id)).size !== tasks.length) throw new Error(taskErrors.invalidResponse)
    return tasks
  },
  create: (input: TaskWrite) => writeTask(apiRoutes.tasks.list, { method: 'POST', expectedStatus: 201 }, input),
  createOnce: (input: TaskWrite, key: string) =>
    requestCreate(apiRoutes.tasks.list, taskErrors, input, key, (value) => {
      const task = readTask(value)
      if (!matchesTaskPatch(task, input)) throw new Error(taskErrors.invalidResponse)
      return task
    }),
  update: (id: string, input: TaskPatch) => writeTask(apiRoutes.tasks.detail(id), { method: 'PATCH', expectedStatus: 200 }, input, id),
  remove: (id: string) => removeResource(apiRoutes.tasks.detail(id), taskErrors),
}

const snapshotErrors = {
  networkError: '无法连接历史快照服务，请稍后重试',
  invalidResponse: '历史快照响应无效，请重试',
}

function isSnapshotHabit(item: unknown): item is DailyHabit {
  if (!isRecord(item) || !isHabit(item)) return false
  const { completed, streak } = item as Partial<DailyHabit>
  return typeof completed === 'boolean' && typeof streak === 'number'
    && Number.isInteger(streak) && streak >= 0 && streak <= 365 && completed === (streak > 0)
}

function isSnapshotTask(item: unknown, date: DateString): item is Task {
  return isRecord(item) && isResourceId(item.id) && isTitle(item.title, 40) && item.due === date
    && (item.note === undefined || (typeof item.note === 'string' && [...item.note].length <= 60))
    && (item.priority === 'high' || item.priority === 'medium' || item.priority === 'low')
    && (item.status === 'todo' || item.status === 'doing' || item.status === 'done')
}

function isSnapshotRecord(record: unknown, date: DateString): record is DailyRecord {
  return isRecord(record) && record.date === date
    && Array.isArray(record.habits) && record.habits.every(isSnapshotHabit)
    && Array.isArray(record.plans) && record.plans.every((plan: unknown) => isPlan(plan) && plan.date === date)
    && Array.isArray(record.tasks) && record.tasks.every((task: unknown) => isSnapshotTask(task, date))
    && [record.habits, record.plans, record.tasks].every((items) =>
      new Set(items.map(({ id }) => id)).size === items.length)
}

const snapshotId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i

export function readSnapshot(value: unknown, date: DateString): HistorySnapshot {
  if (!isRecord(value) || typeof value.id !== 'string' || !snapshotId.test(value.id)
    || !isWorkDate(value.date) || value.date !== date || value.schema_version !== 1
    || !isStrictUtcTimestamp(value.created_at) || !isSnapshotRecord(value.record, date) || !isRecord(value.summary)) {
    throw new Error(snapshotErrors.invalidResponse)
  }
  const categories = getDailyCategoryCompletion(value.record)
  const done = categories.habits.done + categories.plans.done + categories.tasks.done
  const total = categories.habits.total + categories.plans.total + categories.tasks.total
  const expected = { ...categories, overall: { done, total } }
  const summary = value.summary
  if (!(['habits', 'plans', 'tasks', 'overall'] as const).every((key) => {
    const entry = summary[key]
    const counts = expected[key]
    // v1 使用整数半入取整，避免浮点数把 23/40 的 57.5% 算成 57%。
    const rate = counts.total ? Math.floor((200 * counts.done + counts.total) / (2 * counts.total)) : 0
    return isRecord(entry) && entry.done === counts.done && entry.total === counts.total && entry.rate === rate
  })) throw new Error(snapshotErrors.invalidResponse)
  return value as unknown as HistorySnapshot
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

function readPreferences(value: unknown, allowDefault: boolean): UserPreferences {
  const resource = value as Partial<PreferencesResource> | null
  const weekStart = resource?.week_start
  const updatedAt = resource?.updated_at
  if (weekStart === 0 || weekStart === 1) {
    if (isUtcTimestamp(updatedAt) && utcTimestampPattern.test(updatedAt) && isValidDateString(updatedAt.slice(0, 10))) {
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
