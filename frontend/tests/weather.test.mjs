import assert from 'node:assert/strict'
import { mkdtemp, readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import vue from '@vitejs/plugin-vue'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')
const [banner, api, settings] = await Promise.all([
  read('../src/components/dashboard/WelcomeBanner.vue'),
  read('../src/utils/weatherApi.ts'),
  read('../src/views/SettingsView.vue'),
])

const root = fileURLToPath(new URL('../', import.meta.url))
const vite = await createServer({
  root, configFile: false, envFile: false, plugins: [vue()],
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-weather-')),
  resolve: { alias: { '@': join(root, 'src') } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
})
after(() => vite.close())
const { forecastAfter, tempBar, weatherKind } = await vite.ssrLoadModule('/src/utils/weatherApi.ts')

test('天气窗：整卡窗、今日独立栏、逐日胶囊、地景 64、min-height 214', () => {
  assert.match(banner, /min-height: 214px; padding: 18px 24px 60px/)
  assert.match(banner, /grid-template-columns: minmax\(250px, 320px\) 200px minmax\(0, 1fr\)/)
  assert.match(banner, /font-size: 46px; font-weight: 600/)
  assert.match(banner, /width: 64px; height: 64px/)
  assert.match(banner, /height: 64px; pointer-events: none/)
  assert.match(banner, /linear-gradient\(var\(--wx-sun\), var\(--color-primary\)\)/)
  assert.match(banner, /天气数据 Open-Meteo\.com/)
  assert.match(banner, /更新于/)
  assert.match(banner, /窗外的天气就在这儿/)
  assert.match(banner, /选到区县/)
  assert.doesNotMatch(banner, /welcome__orb/)
})


test('诚实降级：stale 定格褪色、超2h 只给区间、无天气只留地景、窄屏', () => {
  assert.match(banner, /welcome--old \.wx-sky \{ opacity: \.35; filter: grayscale\(1\); \}/)
  assert.match(banner, /animation-play-state: paused/)
  assert.match(banner, /tooOld/)
  assert.match(banner, /今日区间/)
  assert.match(banner, /v-if="live" class="wx-sky"/)
  assert.match(banner, /welcome__day--selected/)
  assert.match(banner, /@container \(max-width: 899px\)/)
  assert.match(banner, /@container \(max-width: 640px\)/)
  assert.match(banner, /prefers-reduced-motion: reduce/)
  assert.match(settings, /关闭天气/)
})

test('十种天气独立种类，粒子固定种子不随刷新重随机', () => {
  assert.equal(weatherKind(0),'clear'); assert.equal(weatherKind(2),'partly')
  assert.equal(weatherKind(3),'over'); assert.equal(weatherKind(45),'fog')
  assert.equal(weatherKind(51),'driz'); assert.equal(weatherKind(63),'rain')
  assert.equal(weatherKind(73),'snow'); assert.equal(weatherKind(80),'shower')
  assert.equal(weatherKind(85),'sshower'); assert.equal(weatherKind(95),'storm')
  assert.match(banner, /function seeded/)
  assert.doesNotMatch(banner, /Math\.random/)
})


test('降水概率 >=40% 才标数字，温暖提示只替换 desc', () => {
  assert.match(banner, /precip_prob \?\? 0\) >= 40/)
  assert.match(api, /weatherTip/)
  assert.match(api, /is_day/)
})

test('forecastAfter 只取今天之后最多 6 天', () => {
  const daily = Array.from({ length: 8 }, (_, i) => ({
    date: `2026-12-${24 + i}`, code: 0, temp_min: i, temp_max: i + 8, precip_prob: null,
  }))
  const days = forecastAfter(daily, '2026-12-24')
  assert.equal(days.length, 6)
  assert.equal(days[0].date, '2026-12-25')
  assert.equal(days[5].date, '2026-12-30')
})

test('tempBar 统一定标：最低贴底、最高贴顶、填充最短 6', () => {
  const days = [
    { date: 'a', code: 0, temp_min: 0, temp_max: 10, precip_prob: null },
    { date: 'b', code: 0, temp_min: 5, temp_max: 5, precip_prob: null },
    { date: 'c', code: 0, temp_min: 8, temp_max: 10, precip_prob: null },
  ]
  assert.deepEqual(tempBar(days[0], days), { bottom: 0, height: 34 })
  const flat = tempBar(days[1], days)
  assert.equal(flat.height, 6)
  assert.ok(flat.bottom >= 0 && flat.bottom + flat.height <= 34)
  const top = tempBar(days[2], days)
  assert.equal(top.bottom + top.height, 34)
})

test('v2 雨天窗台：只有夜幕猫打伞，绿草抖动溅水、暖阳雁站立、清海鱼贴水面', () => {
  assert.match(banner, /wx-shake/)
  assert.match(banner, /wx-splash/)
  assert.match(banner, /wx-ripple/)
  assert.match(banner, /standingGeese/)
  assert.match(banner, /wet\.value \|\| cold\.value/)
  // 伞只出现在 night 场景：umb 调用仅一处
  assert.equal((banner.match(/\$\{umb\(/g) || []).length, 1)
})

test('v2 温度条共同基线：plot 36 高、底边基线、茎连到基线', () => {
  assert.match(banner, /\.welcome__plot \{[^}]*width: 100%; height: 36px/)
  assert.match(banner, /border-bottom: 1\.5px solid/)
  assert.match(banner, /welcome__plot-stem/)
  const days = [
    { date: 'a', code: 0, temp_min: 0, temp_max: 10, precip_prob: null },
    { date: 'c', code: 0, temp_min: 8, temp_max: 10, precip_prob: null },
  ]
  assert.deepEqual(tempBar(days[0], days), { bottom: 0, height: 34 })
  const top = tempBar(days[1], days)
  assert.equal(top.bottom + top.height, 34)
})

test('v3 空状态：光阴线+日历页，未选城入口、关闭不劝、过去整弧无印章', async () => {
  const { idleDayLine, yearRemaining } = await vite.ssrLoadModule('/src/utils/weatherApi.ts')
  assert.match(banner, /welcome__idle/)
  assert.match(banner, /窗外的天气就在这儿/)
  assert.match(banner, /已经走过的一天/)
  assert.match(banner, /今年还剩/)
  assert.match(banner, /welcome__seal/)
  // 六时段印章与位置：清晨靠左、深夜靠右、凌晨归深夜
  assert.equal(idleDayLine(6).seal, '晨')
  assert.equal(idleDayLine(9).seal, '朝')
  assert.equal(idleDayLine(12).seal, '午')
  assert.equal(idleDayLine(15).seal, '昼')
  assert.equal(idleDayLine(20).seal, '暮')
  assert.equal(idleDayLine(1).seal, '夜')
  assert.ok(idleDayLine(6).u < idleDayLine(15).u && idleDayLine(15).u < idleDayLine(1).u)
  assert.equal(yearRemaining('2026-12-24'), 7)
  assert.equal(yearRemaining('2026-12-31'), 0)
  assert.equal(yearRemaining('2024-02-28'), 307)
})

test('选城弹窗：省市区分级 + 搜区县，常用城市跳到区县层', async () => {
  const { searchDistricts, districtCandidate, HOT_CITIES } = await vite.ssrLoadModule('/src/utils/districts.ts')
  const data = (await import('../src/data/cn-districts.json', { with: { type: 'json' } })).default
  assert.equal(Object.keys(data).length, 31)
  assert.deepEqual(HOT_CITIES.map((c) => c.label),
    ['北京','上海','广州','深圳','杭州','成都','南京','武汉','西安','重庆'])
  const hits = searchDistricts(data, '长沙 天心')
  assert.equal(hits[0].district, '天心区')
  assert.equal(hits[0].province, '湖南省')
  assert.ok(searchDistricts(data, '雨花').length >= 2)
  const cand = districtCandidate(hits[0])
  assert.equal(cand.name, '天心区'); assert.equal(cand.admin3, '天心区')
  assert.ok(Number.isFinite(cand.latitude))
  assert.match(banner, /选到区县，天气按这一带显示。/)
  assert.match(banner, /搜区县，如 雨花、长沙 天心/)
  assert.match(banner, /city-picker__path/)
  assert.doesNotMatch(banner, /COMMON_CITIES/)
})

test('v6 入口：占今日天气栏的小窗，未选城半开、已关闭合拢、hover 推开', () => {
  assert.match(banner, /welcome__slot/)
  assert.match(banner, /选个城市/)
  assert.match(banner, /窗外的天气就在这儿/)
  assert.match(banner, /推开窗/)
  assert.match(banner, /开启天气/)
  assert.match(banner, /welcome__slot--off/)
  assert.match(banner, /scaleX\(\.42\)/)
  assert.match(banner, /scaleX\(\.18\)/)
  assert.match(banner, /welcome__idle--with-slot/)
  assert.doesNotMatch(banner, /welcome__entry/)
})

test('v6 关闭天气：卡上 quit 入口 + 弹窗确认删城市，朦胧底逐日', () => {
  assert.match(banner, /welcome__quit/)
  assert.match(banner, /关闭后会删除已存的城市和位置/)
  assert.match(banner, /确认关闭/)
  assert.match(banner, /backdrop-filter: blur\(6px\)/)
  assert.match(banner, /text-shadow: 0 0 4px var\(--color-surface\)/)
})

test('县区显示名：直辖市渝-重庆-酉阳，普通省湘-长沙-天心区', async () => {
  const { cityDisplayName } = await vite.ssrLoadModule('/src/utils/weatherApi.ts')
  assert.equal(cityDisplayName({ name: '酉阳', admin1: '重庆市', admin2: '重庆市' }), '渝-重庆-酉阳')
  assert.equal(cityDisplayName({ name: '天心区', admin1: '湖南', admin2: '长沙市' }), '湘-长沙-天心区')
  assert.equal(cityDisplayName({ name: '重庆', admin1: '重庆市', admin2: '重庆市' }), '渝-重庆')
  assert.match(banner, /cityDisplayName\(weather\.city\)/)
})

test('总览进度环预期半透明段 + 彩带等总进度100%', async () => {
  const dash = await read('../src/views/DashboardView.vue')
  assert.match(dash, /ring__expected/)
  assert.match(dash, /stroke-opacity: \.32/)
  assert.doesNotMatch(dash, /ring__expected[^}]*stroke-dasharray: [^;]*4 3/)
  assert.match(dash, /百分比只算实际完成/)
  assert.match(dash, /预期 \{\{ overallProgress\.expected \}\}/)
  assert.match(dash, /overall__cats[\s\S]*?dot--expected/)
  assert.doesNotMatch(dash, /环上半透明段|实际完成未知|预期与实际分开统计/)
  assert.match(dash, /总览彩带等总进度 100%/)
  assert.match(dash, /overallProgress\.value\.done >= overallProgress\.value\.total/)
})
