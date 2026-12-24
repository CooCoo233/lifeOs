<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { useAppStore } from '@/stores/app'
import { themeId } from '@/theme/desktopTheme'
import { businessHour, formatWeekday, getWeekday, parseDateString } from '@/utils/date'
import {
  cityDisplayName, forecastAfter, idleDayLine, IDLE_PERIODS, tempBar, weatherApi, weatherKind, weatherLabel, weatherTip, yearRemaining,
  type CityCandidate, type WeatherData, type WeatherDay, type WeatherKind,
} from '@/utils/weatherApi'
import {
  HOT_CITIES, cutAdmin, districtCandidate, loadDistricts, searchDistricts,
  type DistrictData, type DistrictHit,
} from '@/utils/districts'

const props = defineProps<{ userName: string; date: string; description?: string }>()
const app = useAppStore()
const weather = ref<WeatherData | null>(null)
const loading = ref(true)
const pickerOpen = ref(false)
const query = ref('')
/* 区县分级选择（小克）：全国 -> 省 -> 市 -> 区县，搜区县直达；数据懒加载 */
const districts = ref<DistrictData | null>(null)
const pickProvince = ref<string | null>(null)
const pickCity = ref<string | null>(null)
const searchHits = computed<DistrictHit[]>(() =>
  districts.value && query.value.trim() ? searchDistricts(districts.value, query.value) : [])
const pickItems = computed<string[]>(() => {
  const d = districts.value
  if (!d) return []
  if (!pickProvince.value) return Object.keys(d)
  if (!pickCity.value) return Object.keys(d[pickProvince.value])
  return d[pickProvince.value][pickCity.value].map((row) => row[0])
})
function openLevel(province: string | null, city: string | null) {
  pickProvince.value = province
  pickCity.value = city
  if (province && !city && districts.value && Object.keys(districts.value[province]).length === 1) {
    pickCity.value = Object.keys(districts.value[province])[0]
  }
  query.value = ''
}
function pickItem(item: string) {
  if (!pickProvince.value) return openLevel(item, null)
  if (!pickCity.value) return openLevel(pickProvince.value, item)
  const row = districts.value![pickProvince.value][pickCity.value].find((r) => r[0] === item)!
  void choose(districtCandidate({
    province: pickProvince.value, city: pickCity.value, district: row[0], latitude: row[1], longitude: row[2],
  }))
}
const confirmOff = ref(false)
const confirmFromPicker = ref(false)

const presentation = computed(() => {
  const hour = businessHour(app.now)
  if (hour < 6 || hour >= 23) return { period: 'night', greeting: '夜深了', line: '今天已经很努力了，早点休息，明天再慢慢来。' }
  if (hour >= 18) return { period: 'night', greeting: '晚上好', line: '一天慢慢收尾，把剩下的时间留给自己。' }
  if (hour >= 14) return { period: 'day', greeting: '下午好', line: '下午的时光还长，按自己的节奏一件件来。' }
  if (hour >= 11) return { period: 'day', greeting: '中午好', line: '先好好吃顿饭，休息一下再继续。' }
  return { period: 'day', greeting: '上午好', line: '新的一天开始了，先从最想完成的那件小事做起。' }
})
const dateLabel = computed(() => {
  const date = parseDateString(props.date)
  return `${date.getUTCMonth() + 1} 月 ${date.getUTCDate()} 日 · ${formatWeekday(props.date)}`
})
// 真实今天是 app.today；app.currentDate 是用户选中的工作日期，不能拿来判未来/过去。
const isToday = computed(() => props.date === app.today)
const isPast = computed(() => props.date < app.today)
const day = computed(() => weather.value?.daily.find((d) => d.date === props.date) ?? null)
const ready = computed(() => weather.value?.status === 'ready' && !isPast.value && day.value)
const forecast = computed(() => (weather.value ? forecastAfter(weather.value.daily, app.today) : []))
const tip = computed(() => (weather.value && isToday.value ? weatherTip(weather.value, props.date) : null))
const desc = computed(() => props.description || (isPast.value ? '回头看看那天做了什么。' : tip.value || presentation.value.line))

// 今日（或选中未来日）的天气种类与昼夜
const kind = computed<WeatherKind>(() => {
  const code = isToday.value && weather.value?.current ? weather.value.current.code : day.value?.code ?? 3
  return weatherKind(code)
})
const isDay = computed(() => (isToday.value ? weather.value?.current?.is_day ?? presentation.value.period === 'day' : true))
// 超 2 小时后端撤掉 current：只给区间，天上不演天气
const tooOld = computed(() => !!ready.value && isToday.value && !weather.value?.current)
const live = computed(() => !!ready.value && !tooOld.value)
const frozen = computed(() => live.value && !!weather.value?.stale) // 数据稍旧：天空定格褪色
const wet = computed(() => live.value && ['driz', 'rain', 'shower', 'storm'].includes(kind.value))
const cold = computed(() => live.value && ['snow', 'sshower'].includes(kind.value))
const gloom = computed(() => live.value && ['over', 'driz', 'rain', 'snow', 'storm', 'fog'].includes(kind.value))
const updatedLabel = computed(() => {
  if (!weather.value?.updated_at) return ''
  const time = new Date(weather.value.updated_at).toLocaleTimeString('zh-CN', {
    hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Shanghai',
  })
  return `更新于 ${time}`
})
/* ---- 无天气空状态 v3：光阴线 + 日历页（未选城/失败/关闭/过去） ---- */
const idle = computed(() => !loading.value && !ready.value)
// 入口不能只认 unselected：已关闭（disabled）或读取失败（weather 为 null）时
// 用户同样需要能重新选城，否则卡上没有任何入口（设置页文案也承诺了可重选）。
// v6 入口占住“今日天气”的栏位：未选城/读取失败是半开的小窗，已关闭是合拢的窗。
const slotState = computed<'pick' | 'off' | null>(() => {
  if (!idle.value || isPast.value || weather.value?.status === 'unavailable') return null
  return weather.value?.status === 'disabled' ? 'off' : 'pick'
})
const idleLine = computed(() => idleDayLine(businessHour(app.now)))
const idleU = computed(() => (isPast.value ? 1 : idleLine.value.u))
const MONTH_CN = ['一月', '二月', '三月', '四月', '五月', '六月', '七月', '八月', '九月', '十月', '十一月', '十二月']
const leaf = computed(() => {
  const d = parseDateString(props.date)
  const left = yearRemaining(props.date)
  return {
    month: MONTH_CN[d.getUTCMonth()], day: d.getUTCDate(), weekday: formatWeekday(props.date),
    note: isPast.value ? '已经走过的一天' : left === 0 ? '今年的最后一天' : `今年还剩 ${left} 天`,
  }
})
const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
function plotStyle(d: WeatherDay) {
  const bar = tempBar(d, forecast.value)
  return { bottom: `${bar.bottom}px`, height: `${bar.height}px` }
}
function stemStyle(d: WeatherDay) {
  return { height: `${tempBar(d, forecast.value).bottom}px` }
}

/* ---- 十种动态图标（照 Lucide 线条风格改画，静态字符串无用户数据） ---- */
const CL = 'M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9'
const CU = 'M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2'
const sunSvg = (x: number, y: number, r: number) =>
  `<g class="wx-s"><circle cx="${x}" cy="${y}" r="${r}"/><g class="wx-spin">${[0, 45, 90, 135, 180, 225, 270, 315]
    .map((a) => `<path d="M${x} ${y - r - 2}v-2" transform="rotate(${a} ${x} ${y})"/>`).join('')}<circle cx="${x}" cy="${y}" r="${r + 4}" stroke="none"/></g></g>`
const MOON = '<path class="wx-s wx-bob" d="M21 12.5a9 9 0 1 1-9.5-9.5c.4 0 .6.5.4.8a6 6 0 0 0 8.3 8.3c.3-.2.8 0 .8.4"/>'
const lines = (cls: string, d: string[]) =>
  d.map((p, i) => `<path class="wx-w ${cls}" style="animation-delay:-${(i * 0.37).toFixed(2)}s" d="${p}"/>`).join('')
function iconSvg(k: WeatherKind, dayTime: boolean): string {
  const small = dayTime ? sunSvg(8, 7, 3) : `<g transform="scale(.6)">${MOON}</g>`
  const behind = `${small}<path class="wx-c wx-bob" d="${CL}" transform="translate(4 4) scale(.82)"/>`
  const g: Record<WeatherKind, string> = {
    clear: dayTime ? sunSvg(12, 12, 4.5) : MOON,
    partly: behind,
    over: `<path class="wx-slide" d="${CL}" transform="translate(5 -3) scale(.7)"/><path class="wx-c wx-bob" d="${CL}" transform="translate(-1 2)"/>`,
    fog: `<path class="wx-bob" d="${CU}"/><path class="wx-slide" d="M6 17h10"/><path class="wx-slide" style="animation-delay:-2s" d="M8 21h10"/>`,
    driz: `<path d="${CU}"/>` + lines('wx-fall', ['M8 15v1', 'M12 17v1', 'M16 15v1', 'M8 20v1', 'M16 20v1']),
    rain: `<path d="${CU}"/>` + lines('wx-fall', ['M8 14v5', 'M12 16v5', 'M16 14v5']),
    snow: `<path d="${CU}"/>` + lines('wx-flake', ['M8 15h.01', 'M12 18h.01', 'M16 15h.01', 'M9 20h.01', 'M15 21h.01']),
    shower: behind + lines('wx-fall', ['M9 21l-1 2', 'M14 21l-1 2', 'M19 21l-1 2']),
    sshower: behind + lines('wx-flake', ['M9 22h.01', 'M14 21h.01', 'M19 22h.01']),
    storm: `<path d="${CU}"/><path class="wx-s wx-zap" d="M13 11l-4 6h6l-4 6"/>` + lines('wx-fall', ['M6 16v3', 'M19 16v3']),
  }
  return `<svg class="wx-ic" viewBox="0 0 24 24" aria-hidden="true">${g[k]}</svg>`
}

/* ---- 天空粒子：固定种子一次生成，数据刷新不重随机，画面不跳 ---- */
function seeded(seed: number) {
  let s = seed
  return () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648 }
}
interface Particle { style: Record<string, string> }
function makeParts(n: number, cls: string, durMin: number, durMax: number, seed: number): (Particle & { cls: string })[] {
  const rnd = seeded(seed)
  return Array.from({ length: n }, () => {
    const dur = durMin + rnd() * (durMax - durMin)
    const style: Record<string, string> = {
      left: `${(rnd() * 103).toFixed(1)}%`,
      animationDuration: `${dur.toFixed(2)}s`,
      animationDelay: `-${(rnd() * durMax).toFixed(2)}s`,
    }
    if (cls === 'snow') { const w = 3 + rnd() * 4; style.width = `${w.toFixed(1)}px`; style.aspectRatio = '1' }
    return { cls, style }
  })
}
const RAIN = makeParts(90, 'rain', 1.2, 1.9, 11)
const DRIZ = makeParts(70, 'driz', 2.8, 4.6, 22)
const SNOWP = makeParts(70, 'snow', 9, 16, 33)
const STORMP = makeParts(120, 'rain', 1, 1.5, 44)
const BURST_RAIN = makeParts(80, 'rain', 1.1, 1.6, 55)
const BURST_SNOW = makeParts(60, 'snow', 7, 12, 66)
const STARS = (() => {
  const rnd = seeded(77)
  return Array.from({ length: 24 }, () => ({
    left: `${(rnd() * 100).toFixed(1)}%`, top: `${(4 + rnd() * 66).toFixed(1)}%`,
    animationDelay: `-${(rnd() * 3).toFixed(2)}s`,
  }))
})()
const CLOUDS = (() => {
  const rnd = seeded(88)
  return Array.from({ length: 7 }, (_, i) => ({
    top: `${Math.round(-30 + rnd() * 80)}px`, width: `${Math.round(110 + rnd() * 110)}px`,
    animationDuration: `${Math.round(45 + rnd() * 30)}s`, animationDelay: `-${Math.round((i * 60) / 7)}s`,
  }))
})()
const particles = computed(() => {
  switch (kind.value) {
    case 'driz': return DRIZ
    case 'rain': return RAIN
    case 'snow': return SNOWP
    case 'storm': return STORMP
    case 'shower': return BURST_RAIN
    case 'sshower': return BURST_SNOW
    default: return []
  }
})
const cloudCount = computed(() => ({ partly: 3, over: 7, driz: 3, rain: 4, snow: 3, shower: 3, sshower: 3, storm: 6 } as Partial<Record<WeatherKind, number>>)[kind.value] ?? 0)
const showOrb = computed(() => ['clear', 'partly', 'shower', 'sshower'].includes(kind.value))
const orbSvg = computed(() => isDay.value
  ? `<svg class="wx-orb" viewBox="0 0 24 24" fill="none" stroke-width=".8" stroke-linecap="round"><g class="wx-orb-fill">${sunSvg(12, 12, 5)}</g></svg>`
  : `<svg class="wx-orb" viewBox="0 0 24 24" fill="none"><g transform="translate(5 5) scale(.6)" class="wx-orb-fill">${MOON}</g></svg>`)

/* ---- 窗台地景 v2：雨天四主题分别处理，只有夜幕的猫打伞（静态字符串） ---- */
const groundSvg = computed(() => {
  const P = 'var(--color-primary)', S = 'var(--wx-sun)', F = 'var(--color-surface)', T = 'var(--color-text)', W = 'var(--wx-wet)'
  const drops = (xs: number[], y: number) => wet.value
    ? xs.map((x, i) => `<circle class="wx-splash" style="animation-delay:-${(i * 0.23).toFixed(2)}s" cx="${x}" cy="${y}" r="2" fill="${W}"/>`).join('') : ''
  const ripples = (pts: [number, number][]) => wet.value
    ? pts.map(([x, y], i) => `<ellipse class="wx-ripple" style="animation-delay:-${(i * 0.55).toFixed(2)}s" cx="${x}" cy="${y}" rx="18" ry="4.5" fill="none" stroke="${W}" stroke-width="1.6"/>`).join('') : ''
  const umb = (x: number) => wet.value
    ? `<path d="M${x} 14V46" stroke="${T}" stroke-width="2"/><path d="M${x - 50} 16q28-30 56 0z" fill="${S}"/>` : ''
  const standingGeese = [1010, 1052, 1094].map((x, i) =>
    `<g transform="translate(${x} 0)"><g class="wx-bob" style="animation-delay:-${i}s" fill="${P}" stroke="${P}" stroke-linecap="round"><ellipse cy="45" rx="13" ry="7"/><path d="M8 43q8-3 8-13" fill="none" stroke-width="4"/><circle cx="17" cy="29" r="3.5"/><path d="M20 30l6 2M-3 51v6M5 51v6" stroke-width="2"/></g></g>`).join('')
  const scenes: Record<string, string> = {
    fresh: `<path d="M0 50Q200 24 430 46T900 44T1360 34V64H0Z" fill="${P}" opacity=".22"/><path d="M0 58Q300 40 640 56T1360 50V64H0Z" fill="${P}" opacity=".45"/>${[900, 1010, 1230].map((x, i) => `<g class="wx-sway${wet.value ? ' wx-shake' : ''}" style="animation-delay:-${(i * 0.3).toFixed(1)}s" stroke="${P}" stroke-width="3" fill="${P}"><path d="M${x} 54V32" fill="none"/><path d="M${x} 36q-16 0-17-14q16 0 17 14zM${x} 32q2-15 18-14q-2 15-18 14z"/></g>`).join('')}${drops([884, 918, 994, 1028, 1214, 1248], 18)}${ripples([[955, 57], [1140, 58]])}`,
    night: `<path d="M0 52h180V38l40-14 40 14v14h420V42h120v10h180V34l60-16 60 16v12h260v18H0Z" fill="${P}" opacity=".3"/>${[210, 740, 1052, 1090].map((x) => `<rect x="${x}" y="42" width="10" height="10" fill="${S}"/>`).join('')}<g fill="${T}"><path d="M1196 46q0-18 14-18l2-8 6 6h6l6-6 1 10q5 5 3 16z"/><path class="wx-sway" d="M1197 46q-16 0-14-20" fill="none" stroke="${T}" stroke-width="4" stroke-linecap="round"/></g><path d="M1150 46h120" stroke="${P}" stroke-width="3"/>${umb(1240)}${ripples([[640, 58], [880, 58]])}`,
    warm: `<path d="M0 46Q240 20 520 48T1050 36T1360 42V64H0Z" fill="${P}" opacity=".25"/><path d="M0 58Q380 38 760 56T1360 52V64H0Z" fill="${P}" opacity=".5"/>${wet.value || cold.value ? standingGeese : `<g class="wx-geese" fill="none" stroke="${P}" stroke-width="2.5" stroke-linecap="round"><path d="M1000 24q7-9 13 0q6-9 13 0M1038 14q5-7 10 0q5-7 10 0M1066 28q4-6 8 0q4-6 8 0"/></g>`}${[1180, 1194, 1208].map((x, i) => `<g class="wx-sway" style="animation-delay:-${(i * 0.6).toFixed(1)}s"><path d="M${x} 56q-2-18 4-30" fill="none" stroke="${P}" stroke-width="2"/><ellipse cx="${x + 4}" cy="26" rx="3" ry="8" fill="${P}"/></g>`).join('')}${ripples([[940, 58], [1140, 58], [1290, 58]])}`,
    sea: `${wet.value ? '' : `<g class="wx-jump"><path d="M1190 36q14-16 30-2l10-8v18l-10-6q-16 12-30-2z" fill="${S}"/><circle cx="1199" cy="34" r="2" fill="${F}"/></g>`}${[[40, 0.3], [50, 0.55]].map(([y, o], i) => `<path class="wx-wave" style="animation-duration:${7 - i * 2}s" d="M0 ${y}q30-12 60 0${'t60 0'.repeat(24)}V64H0Z" fill="${P}" opacity="${o}"/>`).join('')}${wet.value ? `<g class="wx-slide" opacity=".9"><path d="M1190 56q14-10 30-1l9-6v13l-9-5q-16 9-30-1z" fill="${S}"/><circle cx="1198" cy="55" r="1.6" fill="${F}"/></g>` : ''}${ripples([[1010, 44], [1075, 52], [1140, 42], [1270, 48], [1320, 40], [920, 50]])}`,
  }
  return `<svg class="wx-ground" viewBox="0 0 1360 64" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">${scenes[themeId.value] ?? scenes.fresh}</svg>`
})

async function load() {
  loading.value = true
  try { weather.value = await weatherApi.read() } catch { weather.value = null }
  loading.value = false
}
onMounted(load)

async function choose(city: CityCandidate) {
  weather.value = await weatherApi.save({
    enabled: true, city_name: city.name, admin1: city.admin1, admin2: city.admin2, admin3: city.admin3 ?? null,
    latitude: city.latitude, longitude: city.longitude,
  })
  confirmOff.value = false
  pickerOpen.value = false
}
async function disable() {
  weather.value = await weatherApi.save({ enabled: false })
  confirmOff.value = false
  pickerOpen.value = false
}
function openPicker() {
  confirmOff.value = false; pickerOpen.value = true
  if (!districts.value) void loadDistricts().then((d) => { districts.value = d })
}
function openConfirmOff(fromPicker: boolean) {
  confirmFromPicker.value = fromPicker; confirmOff.value = true; pickerOpen.value = true
}
function cancelConfirmOff() {
  confirmOff.value = false
  if (!confirmFromPicker.value) pickerOpen.value = false
}
</script>

<template>
  <section class="welcome" :class="[`welcome--${presentation.period}`, { 'welcome--gloom': gloom, 'welcome--old': frozen }]"
    :data-period="presentation.period" data-testid="welcome-banner">
    <!-- 天空：只在有可信天气时演；未选城/失败/关闭/过去/超2h 只留地景 -->
    <div v-if="live" class="wx-sky" aria-hidden="true">
      <span v-if="showOrb" v-html="orbSvg" />
      <template v-if="!isDay && showOrb">
        <i v-for="(s, i) in STARS" :key="i" class="wx-star" :style="s" />
      </template>
      <svg v-for="(c, i) in CLOUDS.slice(0, cloudCount)" :key="`c${i}`" class="wx-cloud" viewBox="0 0 24 20" :style="c">
        <path :d="CL" />
      </svg>
      <template v-if="kind === 'fog'">
        <i v-for="i in 7" :key="`f${i}`" class="wx-fog" :style="{ top: `${(i - 1) * 28}px`, animationDelay: `-${(i - 1) * 3}s` }" />
      </template>
      <div v-if="kind === 'shower' || kind === 'sshower'" class="wx-burst">
        <i v-for="(p, i) in particles" :key="i" class="wx-p" :class="`wx-p--${p.cls}`" :style="p.style" />
      </div>
      <template v-else>
        <i v-for="(p, i) in particles" :key="i" class="wx-p" :class="`wx-p--${p.cls}`" :style="p.style" />
      </template>
      <template v-if="kind === 'storm'">
        <i class="wx-flash" />
        <svg class="wx-bolt" viewBox="0 0 20 60"><path d="M12 0L2 32h7L5 60l14-36h-8l6-24z" /></svg>
      </template>
    </div>
    <span v-html="groundSvg" />

    <div class="welcome__grid" :class="{ 'welcome__grid--plain': loading }">
      <div class="welcome__text">
        <h1 class="welcome__title">{{ isPast ? '那天的记录' : `${presentation.greeting}，${userName}` }}</h1>
        <p class="welcome__desc">{{ desc }}</p>
        <div class="welcome__chips">
          <span v-if="ready" class="welcome__chip">{{ dateLabel }}</span>
          <button v-if="!loading && !isPast && weather?.status === 'unavailable' && weather.city" type="button"
            class="welcome__chip welcome__chip--muted" @click="openPicker">{{ weather.city?.name }} ▾</button>
          <button v-if="!loading && !isPast && weather?.status === 'unavailable' && weather.city" type="button"
            class="welcome__quit" @click="openConfirmOff(false)">
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 2h11v12h-11zM8 2v12" /></svg>关闭天气
          </button>
          <span class="welcome__chip welcome__chip--muted" title="网页端尚未接通手环睡眠数据">昨夜睡眠 · 未接通</span>
          <slot />
        </div>
      </div>

      <template v-if="ready && weather && day">
        <div class="welcome__today" data-testid="weather-block">
          <span v-if="!tooOld" class="welcome__today-icon" v-html="iconSvg(kind, isDay)" />
          <span v-else aria-hidden="true" />
          <div>
            <strong v-if="isToday && weather.current" class="welcome__temp" :class="{ 'is-stale': weather.stale }">
              {{ Math.round(weather.current.temperature) }}°
            </strong>
            <strong v-else class="welcome__temp welcome__temp--range">
              {{ Math.round(day.temp_min) }}° – {{ Math.round(day.temp_max) }}°
            </strong>
            <div class="welcome__today-sub">
              <template v-if="tooOld">今日区间</template>
              <template v-else-if="!isToday">预报 · {{ weatherLabel(day.code) }}</template>
              <template v-else>{{ weatherLabel(day.code) }} · {{ Math.round(day.temp_min) }}°/{{ Math.round(day.temp_max) }}°</template>
            </div>
          </div>
          <div class="welcome__meta">
            <button type="button" class="welcome__city" @click="openPicker">{{ weather.city?.name }} ▾</button>
            <button type="button" class="welcome__quit" @click="openConfirmOff(false)">
              <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 2h11v12h-11zM8 2v12" /></svg>关闭天气
            </button>
            <span v-if="weather.stale"> {{ updatedLabel }}</span>
          </div>
        </div>

        <div class="welcome__days" data-testid="weather-forecast" aria-label="未来几天天气">
          <div v-for="d in forecast" :key="d.date" class="welcome__day"
            :class="{ 'welcome__day--selected': !isToday && d.date === props.date }">
            <span>{{ WEEKDAYS[getWeekday(d.date)] }}</span>
            <span class="welcome__day-icon" v-html="iconSvg(weatherKind(d.code), true)" />
            <span class="welcome__precip">{{ (d.precip_prob ?? 0) >= 40 ? `${Math.round(d.precip_prob ?? 0)}%` : '' }}</span>
            <b>{{ Math.round(d.temp_max) }}°</b>
            <span class="welcome__plot"><u class="welcome__plot-stem" :style="stemStyle(d)" /><i :style="plotStyle(d)" /></span>
            <span>{{ Math.round(d.temp_min) }}°</span>
          </div>
        </div>
      </template>

      <button v-if="idle && slotState" type="button" class="welcome__slot"
        :class="{ 'welcome__slot--off': slotState === 'off' }" data-testid="weather-city-entry" @click="openPicker">
        <i aria-hidden="true">
          <svg class="welcome__win" viewBox="0 0 48 48">
            <rect class="welcome__win-view" x="8" y="6" width="32" height="34" rx="3" />
            <path d="M9 34q9-9 17-3t13-4" />
            <rect class="welcome__win-leaf welcome__win-leaf--l" x="8" y="6" width="16" height="34" />
            <rect class="welcome__win-leaf welcome__win-leaf--r" x="24" y="6" width="16" height="34" />
            <rect x="8" y="6" width="32" height="34" rx="3" />
            <path d="M4 43h40" />
          </svg>
        </i>
        <span v-if="slotState === 'off'"><b>推开窗</b><small>开启天气</small></span>
        <span v-else><b>选个城市</b><small>窗外的天气就在这儿</small></span>
      </button>

      <div v-if="idle" class="welcome__idle" :class="{ 'welcome__idle--with-slot': slotState }"
        data-testid="weather-idle">
        <div class="welcome__day-line">
          <div class="welcome__track" aria-hidden="true">
            <svg class="welcome__track-todo" viewBox="0 0 100 80" preserveAspectRatio="none">
              <path vector-effect="non-scaling-stroke" d="M0 70Q50-30 100 70" />
            </svg>
            <svg viewBox="0 0 100 80" preserveAspectRatio="none"
              :style="{ clipPath: `inset(-10px ${(1 - idleU) * 100}% -10px -10px)` }">
              <path vector-effect="non-scaling-stroke" d="M0 70Q50-30 100 70" />
            </svg>
            <span v-if="!isPast" class="welcome__seal"
              :style="{ left: `${idleLine.u * 100}%`, top: `${idleLine.y}px` }">{{ idleLine.seal }}</span>
          </div>
          <div class="welcome__hours" aria-hidden="true">
            <span v-for="(period, i) in IDLE_PERIODS" :key="period.name"
              :class="{ 'is-now': !isPast && i === idleLine.index }"
              :style="{ left: `${((period.at - 5) / 24) * 100}%` }">{{ period.name }}</span>
          </div>
        </div>
        <div class="welcome__leaf">
          {{ leaf.month }}<b>{{ leaf.day }}</b>{{ leaf.weekday }}<br>{{ leaf.note }}
        </div>
      </div>
    </div>

    <a v-if="ready" class="welcome__attribution" href="https://open-meteo.com/" target="_blank" rel="noreferrer">天气数据 Open-Meteo.com</a>

    <BaseModal v-model:open="pickerOpen" title="选择城市" :width="420">
      <div v-if="confirmOff" class="city-picker">
        <p class="city-picker__desc">关闭后会删除已存的城市和位置。</p>
        <div class="city-picker__footer">
          <button type="button" class="city-picker__link" @click="cancelConfirmOff">先不关</button>
          <button type="button" class="city-picker__confirm" @click="disable">确认关闭</button>
        </div>
      </div>
      <div v-else class="city-picker">
        <p class="city-picker__desc">选到区县，天气按这一带显示。</p>
        <input v-model="query" class="city-picker__search" type="text" placeholder="搜区县，如 雨花、长沙 天心" autocomplete="off">
        <div class="city-picker__common" aria-label="常用城市">
          <button v-for="hot in HOT_CITIES" :key="hot.label" type="button"
            @click="openLevel(hot.province, hot.city)">{{ hot.label }}</button>
        </div>
        <div class="city-picker__path">
          <template v-if="query.trim()">{{ searchHits.length ? '点一下直接选定' : '没找到，换个写法试试' }}</template>
          <template v-else>
            <button type="button" @click="openLevel(null, null)">全国</button>
            <template v-if="pickProvince">› <button type="button" @click="openLevel(pickProvince, null)">{{ cutAdmin(pickProvince) }}</button></template>
            <template v-if="pickCity && pickCity !== pickProvince">› <span>{{ pickCity }}</span></template>
          </template>
        </div>
        <div v-if="query.trim()" class="city-picker__list city-picker__list--found">
          <button v-for="hit in searchHits" :key="`${hit.province}-${hit.city}-${hit.district}`" type="button"
            @click="choose(districtCandidate(hit))">
            {{ hit.district }} <small>{{ hit.province }}{{ hit.city === hit.province ? '' : ` · ${hit.city}` }}</small>
          </button>
        </div>
        <div v-else class="city-picker__list">
          <button v-for="item in pickItems" :key="item" type="button"
            :class="{ 'is-current': pickCity && weather?.city?.name === item }"
            @click="pickItem(item)">{{ pickProvince ? item : cutAdmin(item) }}</button>
        </div>
        <div class="city-picker__footer">
          <span>{{ weather?.city ? `已选 ${cityDisplayName(weather.city)}` : '还没有选择' }}</span>
          <button v-if="weather?.status === 'ready' || weather?.status === 'unavailable'"
            type="button" class="city-picker__link" @click="openConfirmOff(true)">关闭天气</button>
          <button type="button" class="city-picker__cancel" @click="pickerOpen = false">取消</button>
        </div>
      </div>
    </BaseModal>
  </section>
</template>

<style scoped>
.welcome {
  --wx-sky: var(--color-blue-soft);
  --wx-sun: var(--color-amber);
  --wx-wet: var(--color-blue);
  position: relative; isolation: isolate; container-type: inline-size; flex: none;
  min-height: 214px; padding: 18px 24px 60px; border: 1px solid var(--color-line);
  border-radius: var(--radius-panel); box-shadow: 0 1px 3px rgba(16, 24, 40, 0.04); overflow: hidden;
  background: linear-gradient(var(--wx-sky), var(--color-surface) 85%);
}
.welcome--gloom {
  background: linear-gradient(color-mix(in srgb, var(--color-text-secondary) 30%, var(--wx-sky)), var(--color-surface) 90%);
}
.welcome--old .wx-sky { opacity: .35; filter: grayscale(1); }
.welcome--old .wx-sky :deep(*), .welcome--old :deep(.wx-ground *) { animation-play-state: paused !important; }

.wx-sky { position: absolute; inset: 0; z-index: -1; pointer-events: none; overflow: hidden; }
:deep(.wx-ground) {
  position: absolute; left: 0; bottom: 0; z-index: -1; width: 100%; height: 64px; pointer-events: none;
}
.welcome__grid {
  display: grid; align-items: center; gap: 20px;
  grid-template-columns: minmax(250px, 320px) 200px minmax(0, 1fr);
}
.welcome__grid--plain { grid-template-columns: minmax(250px, 560px); }
.welcome__text { display: grid; gap: 7px; min-width: 0; }
.welcome__title {
  font-family: Georgia, 'Songti SC', 'STSong', 'SimSun', serif;
  font-size: 28px; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere;
}
.welcome__desc {
  font-size: 14px; color: var(--color-text-secondary);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.welcome__chips { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 5px; }
.welcome__chip {
  padding: 4px 12px; border-radius: var(--radius-pill);
  background: color-mix(in srgb, var(--color-surface) 74%, transparent);
  border: 1px solid var(--color-line-soft); color: var(--color-primary-deep);
  font-size: 12px; font-weight: var(--font-weight-medium); white-space: nowrap;
}
.welcome__chip--muted { color: var(--color-text-secondary); }
.welcome__chip--pick { border-style: dashed; border-color: var(--color-primary); cursor: pointer; }

/* 今日独立栏：大图标 + 大温度，紧挨问候 */
.welcome__today { display: grid; grid-template-columns: auto 1fr; gap: 0 10px; align-items: center; }
.welcome__today-icon :deep(.wx-ic) { width: 64px; height: 64px; display: block; }
.welcome__temp { font-size: 46px; font-weight: 600; line-height: 1.05; white-space: nowrap; }
.welcome__temp--range { font-size: 26px; }
.welcome__temp.is-stale { color: var(--color-text-secondary); }
.welcome__today-sub { font-size: 13px; color: var(--color-text-secondary); white-space: nowrap; }
.welcome__meta { grid-column: 1 / -1; font-size: 12px; color: var(--color-text-secondary); }
.welcome__city {
  border: 0; background: none; padding: 0; cursor: pointer;
  font: inherit; font-weight: 700; color: var(--color-primary);
}

/* 逐日：温度条同一标尺、共同基线，茎把条连回基线 */
.welcome__days {
  display: grid; grid-template-columns: repeat(6, 1fr); padding: 8px 6px; border-radius: 20px;
  background: color-mix(in srgb, var(--color-surface) 46%, transparent);
  -webkit-backdrop-filter: blur(6px); backdrop-filter: blur(6px);
  box-shadow: 0 0 18px 8px color-mix(in srgb, var(--color-surface) 34%, transparent);
}
.welcome__days, .welcome__today, .welcome__slot, .welcome__leaf, .welcome__hours {
  text-shadow: 0 0 4px var(--color-surface), 0 0 10px var(--color-surface);
}
.welcome__day {
  display: grid; justify-items: center; font-size: 12px; line-height: 18px;
  border-radius: 12px; color: var(--color-text-secondary);
}
.welcome__day--selected { background: radial-gradient(closest-side, var(--color-primary-soft) 60%, transparent); }
.welcome__day-icon :deep(.wx-ic) { width: 26px; height: 26px; display: block; }
.welcome__precip { font-size: 11px; color: var(--wx-wet); height: 14px; line-height: 14px; }
.welcome__plot {
  position: relative; width: 100%; height: 36px; margin: 2px 0;
  border-bottom: 1.5px solid color-mix(in srgb, var(--color-text-secondary) 45%, transparent);
}
.welcome__plot-stem {
  position: absolute; bottom: 0; left: calc(50% - 1px); width: 2px;
  background: var(--color-primary); opacity: .25;
}
.welcome__plot i {
  position: absolute; left: calc(50% - 4px); width: 8px; border-radius: 9px;
  background: linear-gradient(var(--wx-sun), var(--color-primary));
}
/* 无天气：光阴线 + 日历页 */
.welcome__idle { grid-column: 2 / -1; display: flex; gap: 28px; align-items: center; min-width: 0; }
.welcome__day-line { flex: 1; min-width: 0; }
.welcome__track { position: relative; height: 80px; }
.welcome__track svg {
  position: absolute; inset: 0; width: 100%; height: 80px; fill: none;
  stroke: var(--color-primary); stroke-width: 2.5; stroke-linecap: round;
}
.welcome__track-todo { stroke-dasharray: 3 7; opacity: .55; }
.welcome__seal {
  position: absolute; width: 30px; height: 30px; margin: -15px; display: grid; place-items: center;
  border-radius: 8px; background: var(--color-primary); color: var(--color-surface);
  font: 700 15px Georgia, 'Songti SC', serif;
  box-shadow: 0 0 0 6px color-mix(in srgb, var(--color-primary) 16%, transparent);
}
.welcome__hours { position: relative; height: 20px; font-size: 12px; color: var(--color-text-secondary); }
.welcome__hours span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
.welcome__hours .is-now { color: var(--color-text); font-weight: 700; }
/* v6 入口：去框去底融入背景，小窗关着合拢、hover 推开 */
.welcome__idle--with-slot { grid-column: auto; }
.welcome__slot {
  display: flex; align-items: center; gap: 12px; width: 100%; min-height: 88px; padding: 12px;
  border: 0; border-radius: 14px; background: none; color: var(--color-text);
  font: inherit; text-align: left; cursor: pointer; transition: background .18s;
}
.welcome__slot:hover, .welcome__slot:focus-visible {
  background: radial-gradient(closest-side, var(--color-primary-soft), transparent);
}
.welcome__slot:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.welcome__slot i {
  flex: none; display: grid; place-items: center; width: 56px; height: 56px; color: var(--color-primary);
}
.welcome__win {
  width: 56px; height: 56px; fill: none; stroke: currentColor; stroke-width: 1.8;
  stroke-linecap: round; stroke-linejoin: round;
}
.welcome__win-view { fill: var(--color-primary-soft); stroke: none; }
.welcome__win-leaf {
  fill: var(--color-surface); transform-box: fill-box;
  transition: transform .45s cubic-bezier(.2, .6, .3, 1);
}
.welcome__win-leaf--l { transform-origin: left center; transform: scaleX(.42); }
.welcome__win-leaf--r { transform-origin: right center; transform: scaleX(.42); }
.welcome__slot--off .welcome__win-leaf { transform: none; }
.welcome__slot:hover .welcome__win-leaf, .welcome__slot:focus-visible .welcome__win-leaf { transform: scaleX(.18); }
.welcome__slot b {
  display: block; font: 700 18px/1.4 Georgia, 'Songti SC', serif;
}
.welcome__slot small { display: block; font-size: 12px; line-height: 1.5; color: var(--color-text-secondary); }
.welcome__quit {
  display: inline-flex; align-items: center; gap: 4px; margin-left: 8px; min-height: 28px;
  padding: 2px 10px; border: 0; border-radius: 99px; cursor: pointer;
  background: color-mix(in srgb, var(--color-surface) 62%, transparent);
  font: inherit; font-size: 12px; color: var(--color-text-secondary);
}
.welcome__quit:hover { background: var(--color-primary-soft); color: var(--color-text); }
.welcome__quit:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.welcome__quit svg {
  width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linejoin: round;
}
.welcome__leaf {
  flex: none; width: 136px; text-align: center; padding-left: 20px;
  color: var(--color-text-secondary); font-size: 12px;
}
.welcome__leaf b {
  display: block; font: 700 56px/1.15 Georgia, 'Songti SC', serif; color: var(--color-text);
}
.welcome__attribution {
  position: absolute; right: 12px; bottom: 4px; font-size: 11px; color: var(--color-text);
  background: color-mix(in srgb, var(--color-surface) 80%, transparent);
  padding: 0 6px; border-radius: 6px; text-decoration: none;
}

/* 图标动画 */
:deep(.wx-ic) {
  fill: none; stroke: var(--color-primary); stroke-width: 1.8;
  stroke-linecap: round; stroke-linejoin: round; overflow: visible;
}
:deep(.wx-ic .wx-s) { stroke: var(--wx-sun); }
:deep(.wx-ic .wx-w) { stroke: var(--wx-wet); }
:deep(.wx-ic .wx-c) { fill: var(--color-surface); }
:deep(.wx-spin) { transform-box: fill-box; transform-origin: center; animation: wx-spin 14s linear infinite; }
:deep(.wx-bob) { animation: wx-bob 4s ease-in-out infinite; }
:deep(.wx-slide) { animation: wx-bob-x 4s ease-in-out infinite; }
:deep(.wx-fall) { animation: wx-fall 1.1s linear infinite; }
:deep(.wx-flake) { animation: wx-fall 2.6s linear infinite; }
:deep(.wx-zap) { animation: wx-zap 6s infinite; }
@keyframes wx-spin { to { transform: rotate(360deg); } }
@keyframes wx-bob { 50% { transform: translateY(-1.5px); } }
@keyframes wx-bob-x { 50% { transform: translateX(3px); } }
@keyframes wx-fall { 0% { transform: translateY(-2px); opacity: 0; } 30% { opacity: 1; } 100% { transform: translateY(4px); opacity: 0; } }
@keyframes wx-zap { 0%, 70%, 100% { opacity: .35; } 74% { opacity: 1; } }

/* 天空 */
.wx-p { position: absolute; top: -20px; animation: wx-drop linear infinite; }
.wx-p--rain { width: 2px; height: 16px; border-radius: 2px; background: var(--wx-wet); opacity: .5; }
.wx-p--driz { width: 2px; height: 6px; background: var(--wx-wet); opacity: .45; }
.wx-p--snow { border-radius: 50%; background: var(--wx-wet); opacity: .55; animation-name: wx-snow; }
.wx-burst { position: absolute; inset: 0; animation: wx-burst 7s ease-in-out infinite; }
@keyframes wx-drop { to { transform: translate(-54px, 450px); } }
@keyframes wx-snow { 33% { transform: translate(16px, 150px); } 66% { transform: translate(-12px, 300px); } to { transform: translate(8px, 450px); } }
@keyframes wx-burst { 50% { opacity: .15; } }
.wx-cloud { position: absolute; fill: var(--color-surface); opacity: .85; animation: wx-drift linear infinite; }
.welcome--gloom .wx-cloud { fill: color-mix(in srgb, var(--color-text-secondary) 35%, var(--color-surface)); }
@keyframes wx-drift { from { transform: translateX(-180px); } to { transform: translateX(1400px); } }
.wx-fog {
  position: absolute; left: -30%; width: 90%; height: 26px; border-radius: 50%;
  background: radial-gradient(closest-side, color-mix(in srgb, var(--color-text-secondary) 45%, transparent), transparent);
  animation: wx-fog 14s ease-in-out infinite alternate;
}
@keyframes wx-fog { to { transform: translateX(75%); } }
:deep(.wx-orb) { position: absolute; right: 28px; top: -34px; width: 130px; height: 130px; stroke: var(--wx-sun); }
:deep(.wx-orb-fill) { fill: var(--wx-sun); }
.wx-star {
  position: absolute; width: 4px; height: 4px; border-radius: 50%;
  background: var(--wx-sun); animation: wx-burst 3s infinite;
}
.wx-flash { position: absolute; inset: 0; background: var(--wx-sun); opacity: 0; animation: wx-flash 7s infinite; }
.wx-bolt { position: absolute; left: 52%; top: 0; width: 60px; fill: var(--wx-sun); opacity: 0; animation: wx-flash 7s infinite; }
@keyframes wx-flash { 0%, 80%, 86%, 100% { opacity: 0; } 82% { opacity: .45; } }

/* 地景动画 */
:deep(.wx-sway) { transform-box: fill-box; transform-origin: 50% 100%; animation: wx-sway 3.5s ease-in-out infinite; }
@keyframes wx-sway { 0%, 100% { transform: rotate(-7deg); } 50% { transform: rotate(7deg); } }
:deep(.wx-wave) { animation: wx-wave 6s linear infinite; }
@keyframes wx-wave { to { transform: translateX(-120px); } }
:deep(.wx-jump) { animation: wx-jump 5s ease-in-out infinite; }
@keyframes wx-jump { 0%, 55%, 100% { transform: translateY(24px); } 72% { transform: translateY(-16px); } }
:deep(.wx-geese) { animation: wx-geese 18s linear infinite; }
:deep(.wx-shake) { animation-duration: .9s; }
:deep(.wx-splash) { animation: wx-splash 1s ease-out infinite; }
@keyframes wx-splash { 0% { opacity: 0; transform: translateY(0); } 30% { opacity: 1; } 100% { opacity: 0; transform: translateY(-9px); } }
:deep(.wx-ripple) { transform-box: fill-box; transform-origin: center; animation: wx-ripple 2.4s ease-out infinite; }
@keyframes wx-ripple { 0% { transform: scale(.15); opacity: .9; } 100% { transform: scale(1); opacity: 0; } }
@keyframes wx-geese { from { transform: translateX(-500px); } to { transform: translateX(260px); } }

.city-picker { display: grid; gap: 12px; }
.city-picker__desc { margin: 0; color: var(--color-text-secondary); font-size: 13px; }
.city-picker__common { display: flex; flex-wrap: wrap; gap: 8px; }
.city-picker__common button {
  height: 32px; padding: 0 14px; border-radius: 99px; cursor: pointer; font-size: 13px;
  border: 1px solid var(--color-line); background: var(--color-surface); color: var(--color-text);
  transition: border-color .15s, background .15s, color .15s;
}
.city-picker__common button:hover { border-color: var(--color-primary); color: var(--color-primary-deep, var(--color-primary)); }
.city-picker__common button.is-current {
  border-color: var(--color-primary); background: var(--color-primary-soft, var(--color-surface));
  color: var(--color-primary-deep, var(--color-primary)); font-weight: 600;
}
.city-picker__common button:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.city-picker__search {
  height: 40px; padding: 0 12px; border: 1px solid var(--color-line);
  border-radius: 12px; background: var(--color-surface); color: var(--color-text);
}
.city-picker__path { display: flex; gap: 4px; align-items: center; min-height: 28px; font-size: 13px; color: var(--color-text-secondary); white-space: nowrap; }
.city-picker__path button { border: 0; background: none; padding: 4px; color: var(--color-primary); cursor: pointer; font: inherit; }
.city-picker__cancel, .city-picker__confirm {
  height: 38px; padding: 0 16px; border-radius: 12px; cursor: pointer;
  border: 1px solid var(--color-line); background: var(--color-surface); color: var(--color-text);
}
.city-picker__list {
  height: 264px; overflow: auto; display: grid; grid-template-columns: repeat(3, 1fr);
  gap: 6px; align-content: start;
}
.city-picker__list--found { grid-template-columns: 1fr; }
.city-picker__list button {
  min-height: 40px; padding: 4px 6px; font-size: 14px; line-height: 1.35;
  border: 1px solid var(--color-line-soft); border-radius: 12px; cursor: pointer;
  background: var(--color-surface); color: var(--color-text);
}
.city-picker__list--found button { text-align: left; padding: 8px 12px; }
.city-picker__list button.is-current { background: var(--color-primary-soft); border-color: var(--color-primary); }
.city-picker__list small { color: var(--color-text-secondary); font-size: 12px; }
@media (max-width: 480px) { .city-picker__list { grid-template-columns: repeat(2, 1fr); } .city-picker__list--found { grid-template-columns: 1fr; } }
.city-picker__footer {
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px;
  margin-top: 4px; padding-top: 12px; border-top: 1px solid var(--color-line);
  font-size: 12px; color: var(--color-text-secondary);
}
.city-picker__link {
  border: 0; background: none; font: inherit; color: var(--color-text-secondary);
  text-decoration: underline; text-underline-offset: 3px; min-height: 32px; cursor: pointer; padding: 0 4px;
}
.city-picker__link:hover { color: var(--color-text); }
.city-picker__link:focus-visible, .city-picker__cancel:focus-visible, .city-picker__confirm:focus-visible {
  outline: 2px solid var(--color-primary); outline-offset: 2px;
}

@container (max-width: 899px) {
  .welcome__idle, .welcome__idle--with-slot { grid-column: 1 / -1; }
  .welcome__grid { grid-template-columns: 1fr 200px; }
  .welcome__days { grid-column: 1 / -1; }
  .welcome__grid--plain { grid-template-columns: minmax(0, 1fr); }
}
@container (max-width: 640px) {
  .welcome__idle { gap: 12px; }
  .welcome__leaf { width: 84px; padding-left: 10px; }
  .welcome__leaf b { font-size: 36px; }
  .welcome { padding: 16px 14px 66px; }
  .welcome__grid { grid-template-columns: 1fr; gap: 10px; }
  .welcome__title { font-size: 24px; }
  .welcome__days { grid-template-columns: repeat(4, 1fr); }
  .welcome__day:nth-child(n + 5) { display: none; }
  :deep(.wx-orb) { width: 80px; height: 80px; right: 8px; top: -8px; }
}
@media (prefers-reduced-motion: reduce) {
  .welcome *, .welcome :deep(*) { animation: none !important; }
}
</style>
