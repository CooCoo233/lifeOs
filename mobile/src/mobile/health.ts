import { apiRoutes } from '@/config/api'
import { ApiError, requestJson } from '@/utils/apiClient'
import { isValidDateString } from '@/utils/date'

export type HealthState = 'not_configured' | 'ready' | 'no_data' | 'error' | 'auth_failed'

export interface HealthDay {
  date: string
  steps: number | null
  sleep_secs: number | null
  sleep_score: number | null
  resting_hr: number | null
  avg_sleeping_hr: number | null
  synced_at: string
}

export interface HealthStatus {
  configured: boolean
  state: HealthState
  last_attempt_at: string | null
  last_success_at: string | null
  last_error: string | null
  data_through_date: string | null
}

export interface HealthData { status: HealthStatus; days: HealthDay[] }

const invalid = '健康数据响应无效，请重试'
const errors = {
  networkError: '无法连接健康服务，请稍后重试',
  invalidResponse: invalid,
  httpError: (_status: number, detail: string | undefined) => detail ?? '健康服务暂时不可用，请稍后重试',
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isNullableNumber(value: unknown): value is number | null {
  return value === null || (typeof value === 'number' && Number.isFinite(value))
}

function isNullableTime(value: unknown): value is string | null {
  return value === null || (typeof value === 'string' && Number.isFinite(Date.parse(value)))
}

function readStatus(value: unknown): HealthStatus {
  if (!isRecord(value) || typeof value.configured !== 'boolean'
    || !['not_configured', 'ready', 'no_data', 'error', 'auth_failed'].includes(value.state as string)
    || !isNullableTime(value.last_attempt_at) || !isNullableTime(value.last_success_at)
    || !(value.last_error === null || typeof value.last_error === 'string')
    || !(value.data_through_date === null
      || (typeof value.data_through_date === 'string' && isValidDateString(value.data_through_date)))) {
    throw new Error(invalid)
  }
  return value as unknown as HealthStatus
}

function readDay(value: unknown): HealthDay {
  if (!isRecord(value) || typeof value.date !== 'string' || !isValidDateString(value.date)
    || !isNullableNumber(value.steps) || !isNullableNumber(value.sleep_secs)
    || !isNullableNumber(value.sleep_score) || !isNullableNumber(value.resting_hr)
    || !isNullableNumber(value.avg_sleeping_hr)
    || typeof value.synced_at !== 'string' || !Number.isFinite(Date.parse(value.synced_at))) {
    throw new Error(invalid)
  }
  return value as unknown as HealthDay
}

export async function fetchHealth(days = 30): Promise<HealthData> {
  const value = await requestJson<unknown>(`${apiRoutes.health.list}?days=${days}`, { ...errors, expectedStatus: 200 })
  if (!isRecord(value) || !Array.isArray(value.days)) throw new Error(invalid)
  const list = value.days.map(readDay).sort((a, b) => a.date.localeCompare(b.date))
  if (new Set(list.map((day) => day.date)).size !== list.length) throw new Error(invalid)
  return { status: readStatus(value.status), days: list }
}

export async function syncHealth(): Promise<{ status: HealthStatus; syncedCount: number }> {
  const value = await requestJson<unknown>(apiRoutes.health.sync, { ...errors, method: 'POST', expectedStatus: 200 })
  if (!isRecord(value) || typeof value.synced_count !== 'number') throw new Error(invalid)
  return { status: readStatus(value.status), syncedCount: value.synced_count }
}

export { ApiError }

/** 秒 → “8 小时 23 分”；缺失返回 null，绝不冒充 0。 */
export function formatSleep(secs: number | null | undefined): string | null {
  if (secs === null || secs === undefined) return null
  const total = Math.round(secs / 60)
  const hours = Math.floor(total / 60)
  const minutes = total % 60
  return hours ? `${hours} 小时 ${minutes} 分` : `${minutes} 分`
}

export interface TrendPoint { x: number; y: number; value: number; date: string }

/**
 * 趋势折线分段：缺失日断开，不连到 0。
 * 返回每段连续点的坐标串（SVG polyline points）与全部有效点。
 */
export function trendSegments(
  days: HealthDay[],
  pick: (day: HealthDay) => number | null,
  width = 320,
  height = 72,
  pad = 6,
): { segments: string[]; points: TrendPoint[] } {
  const values = days.map(pick)
  const present = values.filter((value): value is number => value !== null)
  if (!present.length || days.length < 2) return { segments: [], points: [] }
  const min = Math.min(...present)
  const max = Math.max(...present)
  const span = max - min || 1
  const points: TrendPoint[] = []
  const segments: string[] = []
  let run: string[] = []
  values.forEach((value, index) => {
    if (value === null) {
      if (run.length > 1) segments.push(run.join(' '))
      run = []
      return
    }
    const x = pad + (index / (days.length - 1)) * (width - pad * 2)
    const y = height - pad - ((value - min) / span) * (height - pad * 2)
    points.push({ x, y, value, date: days[index].date })
    run.push(`${x.toFixed(1)},${y.toFixed(1)}`)
  })
  if (run.length > 1) segments.push(run.join(' '))
  return { segments, points }
}
