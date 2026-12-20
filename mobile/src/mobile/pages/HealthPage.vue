<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useAppStore } from '@/stores/app'
import { formatBusinessTimestamp } from '@/utils/date'
import {
  ApiError, fetchHealth, formatSleep, syncHealth, trendSegments,
  type HealthData, type HealthDay,
} from '@/mobile/health'

const emit = defineEmits<{ back: [] }>()
const app = useAppStore()
const data = ref<HealthData | null>(null)
const loading = ref(true)
const loadError = ref('')
const syncing = ref(false)
const syncNote = ref('')
const cooldown = ref(0)
const range = ref<7 | 30>(7)
let timer: ReturnType<typeof setInterval> | undefined

const today = computed<HealthDay | null>(() => data.value?.days.find((day) => day.date === app.today) ?? null)
const latest = computed<HealthDay | null>(() => data.value?.days.at(-1) ?? null)
const state = computed(() => data.value?.status.state ?? null)
const stateLabel = computed(() => ({
  not_configured: '未配置',
  ready: '已同步',
  no_data: '暂无数据',
  error: '同步失败',
  auth_failed: '授权失效',
}[state.value ?? 'no_data']))
const sleepText = computed(() => formatSleep(today.value?.sleep_secs))
const windowDays = computed(() => (data.value?.days ?? []).slice(-range.value))

const trends = computed(() => [
  { key: 'sleep', name: '睡眠', tone: 'var(--blue)', unit: '小时', pick: (d: HealthDay) => (d.sleep_secs === null ? null : d.sleep_secs / 3600), format: (v: number) => v.toFixed(1) },
  { key: 'steps', name: '步数', tone: 'var(--primary)', unit: '步', pick: (d: HealthDay) => d.steps, format: (v: number) => `${Math.round(v)}` },
  { key: 'hr', name: '静息心率', tone: 'var(--amber)', unit: '次/分', pick: (d: HealthDay) => d.resting_hr, format: (v: number) => `${Math.round(v)}` },
].map((item) => {
  const values = windowDays.value.map(item.pick).filter((v): v is number => v !== null)
  return {
    ...item,
    ...trendSegments(windowDays.value, item.pick),
    average: values.length ? values.reduce((sum, v) => sum + v, 0) / values.length : null,
    count: values.length,
  }
}))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    data.value = await fetchHealth(30)
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '健康数据读取失败，请重试'
  } finally {
    loading.value = false
  }
}

function startCooldown(seconds: number) {
  cooldown.value = seconds
  clearInterval(timer)
  timer = setInterval(() => {
    cooldown.value -= 1
    if (cooldown.value <= 0) clearInterval(timer)
  }, 1000)
}

async function sync() {
  if (syncing.value || cooldown.value > 0) return
  syncing.value = true
  syncNote.value = ''
  try {
    const result = await syncHealth()
    await load()
    syncNote.value = result.syncedCount > 0 ? `已同步 ${result.syncedCount} 天数据` : '已同步，暂无新数据'
  } catch (error) {
    if (error instanceof ApiError && error.status === 429) {
      const seconds = Number(error.retryAfter)
      if (Number.isFinite(seconds) && seconds > 0) startCooldown(Math.ceil(seconds))
      syncNote.value = '同步太频繁，稍后再试'
    } else {
      syncNote.value = error instanceof Error ? error.message : '同步失败，请稍后重试'
      await load()
    }
  } finally {
    syncing.value = false
  }
}

onMounted(load)
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <div data-testid="mobile-health">
    <header class="subpage-head">
      <button class="m-back" type="button" aria-label="返回" @click="emit('back')">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
      </button>
      <h1>健康数据</h1>
      <span v-if="state" class="health-badge" :class="`state-${state}`">{{ stateLabel }}</span>
    </header>

    <p v-if="loading" class="health-note">正在读取健康数据…</p>
    <section v-else-if="loadError" class="m-card health-hero">
      <b>读不到健康数据</b>
      <p>{{ loadError }}</p>
      <button class="sync-btn" type="button" @click="load">重新读取</button>
    </section>
    <template v-else-if="data">
      <section v-if="state === 'not_configured'" class="m-card health-hero">
        <b>健康同步尚未配置</b>
        <p>在后端配置好 Intervals 密钥后，这里会显示手环的睡眠、步数和静息心率。</p>
      </section>
      <section v-else-if="state === 'auth_failed'" class="m-card health-hero">
        <b>授权已失效</b>
        <p>Intervals 密钥可能已更新，请在后端重新配置。已有数据仍保留在下方。</p>
      </section>
      <section v-else-if="state === 'error'" class="m-card health-hero">
        <b>上次同步失败</b>
        <p>已有数据仍保留，稍后可手动同步重试。</p>
      </section>
      <section v-else-if="state === 'no_data'" class="m-card health-hero">
        <b>暂无健康数据</b>
        <p>同步后，手环记录会出现在这里。</p>
      </section>

      <section class="m-card sleep-card">
        <span class="card-label">昨夜睡眠</span>
        <template v-if="sleepText">
          <b class="sleep-value">{{ sleepText }}</b>
          <span v-if="today?.sleep_score !== null && today?.sleep_score !== undefined" class="sleep-score">评分 {{ Math.round(today.sleep_score) }}</span>
        </template>
        <template v-else>
          <b class="sleep-value muted">未记录</b>
          <span class="sleep-score">今晨同步后显示，不拿昨天冒充</span>
        </template>
      </section>

      <div class="health-grid">
        <section class="m-card health-card">
          <span class="card-label">今日步数</span>
          <b class="metric">{{ today?.steps !== null && today?.steps !== undefined ? today.steps.toLocaleString() : '—' }}<small v-if="today?.steps !== null && today?.steps !== undefined"> 步</small></b>
        </section>
        <section class="m-card health-card">
          <span class="card-label">静息心率</span>
          <b class="metric">{{ today?.resting_hr !== null && today?.resting_hr !== undefined ? Math.round(today.resting_hr) : '—' }}<small v-if="today?.resting_hr !== null && today?.resting_hr !== undefined"> 次/分</small></b>
        </section>
      </div>

      <section class="m-card trend-card">
        <div class="trend-head">
          <b>趋势</b>
          <div class="range-switch" role="tablist" aria-label="趋势范围">
            <button type="button" :class="{ active: range === 7 }" @click="range = 7">7 天</button>
            <button type="button" :class="{ active: range === 30 }" @click="range = 30">30 天</button>
          </div>
        </div>
        <div v-for="trend in trends" :key="trend.key" class="trend-row">
          <div class="trend-meta">
            <span>{{ trend.name }}</span>
            <small v-if="trend.average !== null">均 {{ trend.format(trend.average) }} {{ trend.unit }} · {{ trend.count }} 天有记录</small>
            <small v-else>暂无记录</small>
          </div>
          <svg v-if="trend.points.length" class="trend-chart" viewBox="0 0 320 72" preserveAspectRatio="none" aria-hidden="true">
            <polyline v-for="(segment, index) in trend.segments" :key="index" :points="segment" fill="none" :stroke="trend.tone" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />
            <circle v-for="point in trend.points" :key="point.date" :cx="point.x" :cy="point.y" r="3" :fill="trend.tone" />
          </svg>
          <p v-else class="trend-empty">这段时间没有记录</p>
        </div>
      </section>

      <p class="health-note">
        华为手环 · 经 Intervals.icu
        <template v-if="data.status.data_through_date"> · 数据截至 {{ data.status.data_through_date }}</template>
        <template v-if="data.status.last_success_at"> · 上次同步 {{ formatBusinessTimestamp(data.status.last_success_at, 'minute') }}</template>
        <template v-else-if="latest"> · 最近记录 {{ latest.date }}</template>
      </p>
      <button class="sync-btn wide" type="button" :disabled="syncing || cooldown > 0" @click="sync">
        {{ syncing ? '同步中…' : cooldown > 0 ? `${cooldown} 秒后可再同步` : '手动同步' }}
      </button>
      <p v-if="syncNote" class="health-note" role="status">{{ syncNote }}</p>
    </template>
  </div>
</template>

<style scoped>
.subpage-head { display: flex; align-items: center; gap: 12px; padding: 8px 2px 18px; }
.subpage-head h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }
.health-badge { margin-left: auto; padding: 3px 10px; border-radius: 999px; background: var(--surface-2); color: var(--ink-2); font-size: 12px; font-weight: 700; }
.health-badge.state-ready { background: var(--primary-soft); color: var(--primary-ink); }
.health-badge.state-error, .health-badge.state-auth_failed { background: var(--tile-amber); color: var(--amber); }
.health-hero { padding: 22px; margin-bottom: 14px; text-align: center; }
.health-hero b { display: block; font-size: 16.5px; }
.health-hero p { max-width: 300px; margin: 7px auto 0; color: var(--ink-2); font-size: 13.5px; line-height: 1.75; }
.card-label { display: block; color: var(--ink-2); font-size: 12.5px; font-weight: 600; }
.sleep-card { padding: 20px 22px; }
.sleep-value { display: block; margin-top: 6px; font-size: 32px; font-weight: 800; letter-spacing: -0.01em; font-variant-numeric: tabular-nums; }
.sleep-value.muted { color: var(--ink-3); }
.sleep-score { display: block; margin-top: 5px; color: var(--ink-2); font-size: 13px; }
.health-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; }
.health-card { padding: 16px 18px; }
.metric { display: block; margin-top: 6px; font-size: 24px; font-weight: 800; font-variant-numeric: tabular-nums; }
.metric small { color: var(--ink-3); font-size: 12.5px; font-weight: 500; }
.trend-card { margin-top: 12px; padding: 18px 20px 8px; }
.trend-head { display: flex; align-items: center; justify-content: space-between; }
.trend-head b { font-size: 15.5px; }
.range-switch { display: flex; padding: 3px; border-radius: 999px; background: var(--surface-2); }
.range-switch button { min-height: 32px; padding: 5px 14px; border-radius: 999px; color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.range-switch button.active { background: var(--surface); color: var(--ink); box-shadow: 0 1px 4px rgb(0 0 0 / 0.12); }
.trend-row { padding: 14px 0 10px; }
.trend-row + .trend-row { border-top: 1px solid var(--surface-2); }
.trend-meta { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; font-size: 13.5px; font-weight: 600; }
.trend-meta small { color: var(--ink-3); font-size: 11.5px; font-weight: 500; text-align: right; }
.trend-chart { display: block; width: 100%; height: 72px; margin-top: 8px; }
.trend-empty { margin-top: 10px; color: var(--ink-3); font-size: 12.5px; }
.health-note { margin: 16px 4px 0; color: var(--ink-3); font-size: 12.5px; line-height: 1.65; text-align: center; }
.sync-btn { min-height: 44px; margin-top: 14px; padding: 10px 22px; border-radius: 999px; background: var(--primary-soft); color: var(--primary-ink); font-size: 14px; font-weight: 700; }
.sync-btn.wide { display: block; width: 100%; margin-top: 16px; }
.sync-btn:disabled { opacity: 0.55; }
</style>
