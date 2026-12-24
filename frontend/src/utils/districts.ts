import type { CityCandidate } from './weatherApi'

/** 全国区县数据（小克 cn-districts.json）：省 -> 市 -> [区县, 纬, 经]，坐标已粗化 0.1°。 */
export type DistrictData = Record<string, Record<string, [string, number, number][]>>
export interface DistrictHit { province: string; city: string; district: string; latitude: number; longitude: number }

export const HOT_CITIES = [
  { label: '北京', province: '北京市', city: '北京市' },
  { label: '上海', province: '上海市', city: '上海市' },
  { label: '广州', province: '广东省', city: '广州市' },
  { label: '深圳', province: '广东省', city: '深圳市' },
  { label: '杭州', province: '浙江省', city: '杭州市' },
  { label: '成都', province: '四川省', city: '成都市' },
  { label: '南京', province: '江苏省', city: '南京市' },
  { label: '武汉', province: '湖北省', city: '武汉市' },
  { label: '西安', province: '陕西省', city: '西安市' },
  { label: '重庆', province: '重庆市', city: '重庆市' },
]

export const cutAdmin = (s: string) => s.replace(/(省|市|壮族自治区|回族自治区|维吾尔自治区|自治区)$/, '')

export function searchDistricts(data: DistrictData, query: string): DistrictHit[] {
  const words = query.trim().split(/\s+/).filter(Boolean)
  if (!words.length) return []
  const hits: DistrictHit[] = []
  for (const [province, cities] of Object.entries(data)) {
    for (const [city, rows] of Object.entries(cities)) {
      for (const [district, latitude, longitude] of rows) {
        if (words.every((w) => (province + city + district).includes(w))) {
          hits.push({ province, city, district, latitude, longitude })
        }
      }
    }
  }
  const last = words[words.length - 1]
  return hits.sort((a, b) => Number(b.district.startsWith(last)) - Number(a.district.startsWith(last))).slice(0, 30)
}

export function districtCandidate(hit: DistrictHit): CityCandidate {
  return {
    name: hit.district, admin1: hit.province, admin2: hit.city, admin3: hit.district,
    latitude: hit.latitude, longitude: hit.longitude, timezone: 'Asia/Shanghai',
  }
}

let cache: DistrictData | null = null
/** 区县数据 84KB，只在打开选城弹窗时懒加载，不进首屏包。 */
export async function loadDistricts(): Promise<DistrictData> {
  if (!cache) cache = (await import('@/data/cn-districts.json')).default as unknown as DistrictData
  return cache
}
