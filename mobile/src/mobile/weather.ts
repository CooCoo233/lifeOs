import { ref } from 'vue'

export type WeatherScene = 'sunny' | 'cloudy' | 'overcast' | 'rain' | 'snow' | 'fog' | 'rain-night' | 'snow-night'
export interface DayWeather { date: string; scene: WeatherScene; label: string; low: number; high: number }
export interface WeatherData { city: string; currentTemp: number | null; currentLabel: string; days: DayWeather[] }

const CACHE_KEY = 'lifeos.sync.v1.weatherCache'
const CITY_KEY = 'lifeos.sync.v1.weatherCity'
const TTL = 45 * 60 * 1000

export const weather = ref<WeatherData | null>(null)

const TIPS: Record<string, string> = {
  sunny: '阳光暖暖的，出去动一动，心情会更好哦',
  cloudy: '云朵软软的，适合慢慢走一走',
  overcast: '天色沉沉的，给自己留一点空白也好',
  rain: '出门记得带伞，别淋湿啦',
  snow: '下雪啦，路上慢一点，注意保暖',
  fog: '雾蒙蒙的，出门多留意路况哦',
}
export function weatherTip(scene: WeatherScene): string {
  return TIPS[scene.replace('-night', '')] ?? '照顾好自己哦'
}

function sceneOf(code: number, isDay: boolean): { scene: WeatherScene; label: string } {
  if (code === 0 || code === 1) return { scene: 'sunny', label: '晴' }
  if (code === 2) return { scene: 'cloudy', label: '多云' }
  if (code === 3) return { scene: 'overcast', label: '阴' }
  if (code === 45 || code === 48) return { scene: 'fog', label: '雾' }
  if ((code >= 71 && code <= 77) || code === 85 || code === 86)
    return { scene: isDay ? 'snow' : 'snow-night', label: '雪' }
  return { scene: isDay ? 'rain' : 'rain-night', label: '雨' }
}

async function coords(): Promise<{ lat: number; lon: number; city: string } | null> {
  let pref: { mode?: string; city?: string } = {}
  try { pref = JSON.parse(localStorage.getItem(CITY_KEY) || '{}') } catch { /* ignore */ }
  if (pref.mode === 'manual' && pref.city) {
    const r = await fetch(`https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(pref.city)}&count=1&language=zh`)
    const j = await r.json()
    const hit = j?.results?.[0]
    if (hit) return { lat: hit.latitude, lon: hit.longitude, city: hit.name }
    return null
  }
  return new Promise((resolve) => {
    if (!navigator.geolocation) { resolve(null); return }
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: Math.round(p.coords.latitude * 10) / 10, lon: Math.round(p.coords.longitude * 10) / 10, city: '当前位置' }),
      () => resolve(null),
      { timeout: 4000, maximumAge: 3600_000 },
    )
  })
}

let loading = false
export async function loadWeather(): Promise<void> {
  if (loading) return
  try {
    const cached = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null')
    if (cached && Date.now() - cached.at < TTL) { weather.value = cached.data; return }
  } catch { /* ignore */ }
  loading = true
  try {
    const c = await coords()
    if (!c) return
    const r = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${c.lat}&longitude=${c.lon}&current=temperature_2m,weather_code,is_day&daily=weather_code,temperature_2m_max,temperature_2m_min&forecast_days=8&timezone=Asia%2FShanghai`)
    if (!r.ok) return
    const j = await r.json()
    const isDay = j.current?.is_day === 1
    const days: DayWeather[] = (j.daily?.time ?? []).map((date: string, i: number) => {
      const s = sceneOf(j.daily.weather_code[i], true)
      return { date, scene: s.scene, label: s.label, low: Math.round(j.daily.temperature_2m_min[i]), high: Math.round(j.daily.temperature_2m_max[i]) }
    })
    const cur = sceneOf(j.current?.weather_code ?? 0, isDay)
    const data: WeatherData = {
      city: c.city,
      currentTemp: typeof j.current?.temperature_2m === 'number' ? Math.round(j.current.temperature_2m) : null,
      currentLabel: cur.label,
      days,
    }
    weather.value = data
    localStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), data }))
  } catch { /* 静默回退时间场景 */ } finally { loading = false }
}
