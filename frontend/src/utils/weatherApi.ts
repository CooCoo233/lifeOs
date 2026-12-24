import { requestJson } from './apiClient'

export interface WeatherCity { name: string; admin1: string | null; admin2: string | null; admin3?: string | null; admin4?: string | null; display_name?: string }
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

/** 常用城市：省、市与粗化坐标(0.1°)预置前端，点选即中，不走搜索接口（与后端预置一致）。 */
export const COMMON_CITIES: CityCandidate[] = [
  { name: '北京', admin1: '北京市', admin2: '北京市', latitude: 39.9, longitude: 116.4, timezone: 'Asia/Shanghai' },
  { name: '上海', admin1: '上海市', admin2: '上海市', latitude: 31.2, longitude: 121.5, timezone: 'Asia/Shanghai' },
  { name: '广州', admin1: '广东', admin2: '广州市', latitude: 23.1, longitude: 113.3, timezone: 'Asia/Shanghai' },
  { name: '深圳', admin1: '广东', admin2: '深圳市', latitude: 22.5, longitude: 114.1, timezone: 'Asia/Shanghai' },
  { name: '杭州', admin1: '浙江', admin2: '杭州市', latitude: 30.3, longitude: 120.2, timezone: 'Asia/Shanghai' },
  { name: '成都', admin1: '四川', admin2: '成都市', latitude: 30.7, longitude: 104.1, timezone: 'Asia/Shanghai' },
  { name: '南京', admin1: '江苏', admin2: '南京市', latitude: 32.1, longitude: 118.8, timezone: 'Asia/Shanghai' },
  { name: '武汉', admin1: '湖北', admin2: '武汉市', latitude: 30.6, longitude: 114.3, timezone: 'Asia/Shanghai' },
  { name: '西安', admin1: '陕西', admin2: '西安市', latitude: 34.3, longitude: 108.9, timezone: 'Asia/Shanghai' },
  { name: '重庆', admin1: '重庆市', admin2: '重庆市', latitude: 29.6, longitude: 106.5, timezone: 'Asia/Shanghai' },
]

const PROVINCE_ABBR: Record<string, string> = {
  北京: '京', 天津: '津', 上海: '沪', 重庆: '渝', 河北: '冀', 山西: '晋', 辽宁: '辽', 吉林: '吉',
  黑龙江: '黑', 江苏: '苏', 浙江: '浙', 安徽: '皖', 福建: '闽', 江西: '赣', 山东: '鲁', 河南: '豫',
  湖北: '鄂', 湖南: '湘', 广东: '粤', 海南: '琼', 四川: '川', 贵州: '黔', 云南: '滇', 陕西: '陕',
  甘肃: '甘', 青海: '青', 台湾: '台', 内蒙古: '蒙', 广西: '桂', 西藏: '藏', 宁夏: '宁', 新疆: '新',
  香港: '港', 澳门: '澳',
}
const stripAdmin = (v?: string | null) => (v ?? '').trim().replace(/(特别行政区|自治区|省|市)$/, '')
/** 县/区级显示：直辖市 渝-重庆-酉阳，普通省 湘-长沙-天心区；市级 湘-长沙。 */
export function cityDisplayName(city: WeatherCity | null | undefined): string {
  if (!city) return ''
  if (city.display_name) return city.display_name
  const province = stripAdmin(city.admin1)
  const abbr = PROVINCE_ABBR[province] ?? province
  const town = stripAdmin(city.admin2) || stripAdmin(city.name)
  const district = (city.admin3 ?? '').trim() || city.name.trim()
  const parts = [abbr, town]
  if (district && district !== town && district !== province) parts.push(district)
  return parts.filter(Boolean).join('-')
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

/** 无天气空状态的光阴线：一天从 5 点起算 24 小时，凌晨归深夜。u 为弧上位置 0–1，y 为印章纵坐标(px，轨高 80)。 */
export const IDLE_PERIODS = [
  { start: 5, name: '清晨', seal: '晨', at: 6.5 },
  { start: 8, name: '上午', seal: '朝', at: 9.5 },
  { start: 11, name: '中午', seal: '午', at: 12 },
  { start: 13, name: '下午', seal: '昼', at: 15.5 },
  { start: 18, name: '晚上', seal: '暮', at: 21 },
  { start: 24, name: '深夜', seal: '夜', at: 26.5 },
]
export function idleDayLine(hour: number): { index: number; name: string; seal: string; u: number; y: number } {
  const h = hour < 5 ? hour + 24 : hour
  let index = 0
  IDLE_PERIODS.forEach((p, i) => { if (h >= p.start) index = i })
  const u = Math.min(1, Math.max(0, (h - 5) / 24))
  return { index, name: IDLE_PERIODS[index].name, seal: IDLE_PERIODS[index].seal, u, y: 70 - 200 * u * (1 - u) }
}

/** 该日期之后今年还剩几天（不含当天，12 月 31 日为 0）。 */
export function yearRemaining(date: string): number {
  const [y, m, d] = date.split('-').map(Number)
  const cur = Date.UTC(y, m - 1, d)
  return Math.round((Date.UTC(y, 11, 31) - cur) / 86400000)
}
