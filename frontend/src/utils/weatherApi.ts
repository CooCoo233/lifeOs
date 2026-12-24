import { requestJson } from './apiClient'

export interface WeatherCity { name: string; admin1: string | null; admin2: string | null }
export interface CityCandidate extends WeatherCity { latitude: number; longitude: number; timezone: string }
export interface WeatherDay { date: string; code: number; temp_max: number; temp_min: number; precip_prob: number | null }
export interface WeatherData {
  status: 'unselected' | 'disabled' | 'ready' | 'unavailable'
  city: WeatherCity | null
  current: { temperature: number; code: number; is_day: boolean } | null
  daily: WeatherDay[]
  updated_at: string | null
  stale: boolean
  attribution: string
}

export const weatherApi = {
  read: () => requestJson<WeatherData>('/api/weather'),
  refresh: () => requestJson<WeatherData>('/api/weather/refresh', { method: 'POST' }),
  cities: (q: string) => requestJson<{ cities: CityCandidate[] }>(`/api/weather/cities?q=${encodeURIComponent(q)}`),
  save: (body: Record<string, unknown>) => requestJson<WeatherData>('/api/weather/settings', { method: 'PUT', body }),
}

export function weatherLabel(code: number): string {
  if (code === 0) return '晴'
  if (code <= 2) return '多云'
  if (code === 3) return '阴'
  if (code === 45 || code === 48) return '雾'
  if (code >= 51 && code <= 57) return '毛毛雨'
  if (code >= 61 && code <= 67) return '雨'
  if (code >= 71 && code <= 77) return '雪'
  if (code >= 80 && code <= 82) return '阵雨'
  if (code === 85 || code === 86) return '阵雪'
  if (code >= 95) return '雷雨'
  return '多云'
}

export type WeatherKind = 'clear'|'partly'|'over'|'fog'|'driz'|'rain'|'snow'|'shower'|'sshower'|'storm'

/** Ten distinct kinds (WMO code), so 阴/多云、雷雨/毛毛雨 can differ visually. */
export function weatherKind(code: number): WeatherKind {
  if (code === 0) return 'clear'
  if (code <= 2) return 'partly'
  if (code === 3) return 'over'
  if (code === 45 || code === 48) return 'fog'
  if (code >= 51 && code <= 57) return 'driz'
  if (code >= 61 && code <= 67) return 'rain'
  if (code >= 71 && code <= 77) return 'snow'
  if (code >= 80 && code <= 82) return 'shower'
  if (code === 85 || code === 86) return 'sshower'
  if (code >= 95) return 'storm'
  return 'partly'
}

export function weatherIconKind(code: number, isDay: boolean): string {
  if (code >= 71 && code <= 77 || code === 85 || code === 86) return 'snow'
  if (code >= 51) return 'rain'
  if (code === 45 || code === 48) return 'fog'
  if (code === 0) return isDay ? 'sun' : 'moon'
  return 'cloud'
}

/** Forecast columns: the days after today, at most six. */
export function forecastAfter(daily: WeatherDay[], today: string, limit = 6): WeatherDay[] {
  return daily.filter((d) => d.date > today).slice(0, limit)
}

/**
 * Vertical temperature bar (8px wide, 34px scale in a 36px plot with a common baseline) scaled once across all shown days:
 * the coldest low touches the bottom, the warmest high touches the top,
 * and the filled segment is at least 6px tall.
 */
export function tempBar(day: WeatherDay, days: WeatherDay[]): { bottom: number; height: number } {
  const track = 34
  const lo = Math.min(...days.map((d) => d.temp_min))
  const hi = Math.max(...days.map((d) => d.temp_max))
  const range = Math.max(hi - lo, 1)
  const height = Math.min(track, Math.max(6, ((day.temp_max - day.temp_min) / range) * track))
  const bottom = Math.min(track - height, Math.max(0, ((day.temp_min - lo) / range) * track))
  return { bottom: Math.round(bottom * 10) / 10, height: Math.round(height * 10) / 10 }
}

/** Actionable tip replaces the greeting line; otherwise null (keep original). */
export function weatherTip(data: WeatherData, date: string): string | null {
  const day = data.daily.find((d) => d.date === date)
  if (!day) return null
  if ((day.precip_prob ?? 0) >= 60 || (day.code >= 51 && day.code < 71)) return '今天可能下雨，出门记得带伞，别淋湿啦。'
  if (day.code >= 71 && day.code <= 86) return '今天可能下雪，路上慢一点，注意保暖哦。'
  if (day.temp_max <= 5) return '今天有点冷，出门多穿一件，别着凉啦。'
  if (day.temp_max >= 35) return '今天很热，记得多喝水，别在太阳下久站。'
  return null
}
