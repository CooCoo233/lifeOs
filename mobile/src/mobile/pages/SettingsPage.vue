<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { f3Mode } from '@/config/api'
import { themeChoices, themeId } from '@/mobile/theme'
import { briefTime, celebrateEnabled, notifyEnabled, recoEnabled, saveLocalPrefs } from '@/mobile/profile'
import { offlineRefusal } from '@/mobile/actions'
import { pageError } from '@/mobile/feedback'
import { letterAvatar } from '@/mobile/logic'
import { shownName } from '@/mobile/profile'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import type { SyncWeatherCity } from '@/types/planning'
import TimeSheet from '@/mobile/parts/TimeSheet.vue'

const auth = useAuthStore()
const router = useRouter()
const password = ref(false)
const weatherOpen = ref(false)
const weather = ref<SyncWeatherCity>({ mode: 'auto', city: '' })
try {
  const saved = JSON.parse(localStorage.getItem('lifeos.sync.v1.weatherCity') || 'null') as SyncWeatherCity | null
  if (saved && (saved.mode === 'auto' || saved.mode === 'manual')) weather.value = { mode: saved.mode, city: saved.city || '' }
} catch { /* 天气城市只存本机，读不到就用自动。 */ }
const weatherDraft = ref<SyncWeatherCity>({ ...weather.value })
function openWeather() { weatherDraft.value = { ...weather.value }; weatherOpen.value = true }
function saveWeather() {
  weather.value = { mode: weatherDraft.value.mode, city: weatherDraft.value.city.trim() }
  try { localStorage.setItem('lifeos.sync.v1.weatherCity', JSON.stringify(weather.value)) } catch { /* 写不进去只留在本次会话。 */ }
  weatherOpen.value = false
}
const clock = ref(false)
const themeName = () => themeChoices.find((item) => item.id === themeId.value)?.name ?? '清新绿'
function toggleNotify() {
  notifyEnabled.value = !notifyEnabled.value
  saveLocalPrefs()
}
function toggleReco() {
  recoEnabled.value = !recoEnabled.value
  saveLocalPrefs()
}
function toggleCelebrate() {
  celebrateEnabled.value = !celebrateEnabled.value
  saveLocalPrefs()
}
function setBrief(value: string) {
  briefTime.value = value
  saveLocalPrefs()
  clock.value = false
}
async function logout() {
  const refused = offlineRefusal('logout')
  if (refused) { pageError.value = refused; return }
  await auth.logout()
  if (auth.logoutStatus === 'local-only') pageError.value = '本机已退出，但没能确认服务端会话已撤销。'
}
function exportLoaded() {
  const payload = {
    scope: 'browser-loaded-records',
    exportedAt: new Date().toISOString(),
    habits: useHabitsStore().habits,
    plans: usePlansStore().plans,
    tasks: useTasksStore().tasks,
  }
  const file = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = 'lifeos-loaded.json'
  link.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div data-testid="mobile-settings">
    <header class="subpage-head">
      <RouterLink class="m-back" to="/me" aria-label="返回">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
      </RouterLink>
      <h1>设置</h1>
    </header>

    <h2 class="set-label">账号</h2>
    <div class="m-card set-card">
      <button class="set-row" type="button" @click="router.push('/me')">
        <span class="avatar" aria-hidden="true">{{ letterAvatar(shownName(auth.nickname)) }}</span>
        <span class="body">
          <span class="name">{{ shownName(auth.nickname) }}</span>
          <span class="sub">个人账户 · LifeOS 个人工作空间</span>
        </span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
      <button class="set-row" type="button" @click="password = true">
        <span class="tile tone-s" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="10.5" width="14" height="9.5" rx="2" /><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" /></svg></span>
        <span class="body"><span class="name">修改密码</span></span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
    </div>

    <h2 class="set-label">通用</h2>
    <div class="m-card set-card">
      <RouterLink class="set-row" to="/settings/appearance">
        <span class="tile tone-g" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5" /><path d="M12 3.5a8.5 8.5 0 0 1 0 17Z" fill="currentColor" stroke="none" /></svg></span>
        <span class="body"><span class="name">主题外观</span></span>
        <span class="value">{{ themeName() }}</span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </RouterLink>
      <div class="set-row">
        <span class="tile tone-b" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 16v-5a6 6 0 0 1 12 0v5l1.5 3h-15Z" /><path d="M10 21a2.2 2.2 0 0 0 4 0" /></svg></span>
        <span class="body">
          <span class="name">提醒通知</span>
          <span class="sub">习惯和计划到点提醒</span>
        </span>
        <button class="switch" type="button" role="switch" :aria-checked="notifyEnabled" aria-label="提醒通知" @click="toggleNotify" />
      </div>
      <div class="set-row">
        <span class="tile tone-a" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5 14.2 8.8 20 9.4 15.7 13.2 16.9 19 12 16 7.1 19 8.3 13.2 4 9.4 9.8 8.8Z" /></svg></span>
        <span class="body">
          <span class="name">系统推荐</span>
          <span class="sub">新建菜单里的现成条目</span>
        </span>
        <button class="switch" type="button" role="switch" :aria-checked="recoEnabled" aria-label="系统推荐" @click="toggleReco" />
      </div>
      <div class="set-row">
        <span class="tile tone-g" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 21c6-1 13-8 14-14l-4-2C9 6 5 13 5 21Z" /><path d="M5 21c1-4 3-7 6-9" /></svg></span>
        <span class="body">
          <span class="name">全完成庆祝</span>
          <span class="sub">今日习惯全部打卡时飘一小阵彩带</span>
        </span>
        <button class="switch" type="button" role="switch" :aria-checked="celebrateEnabled" aria-label="全完成庆祝" @click="toggleCelebrate" />
      </div>
      <button class="set-row" type="button" @click="clock = true">
        <span class="tile tone-a" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6.5h13v13H6.5A2.5 2.5 0 0 1 4 17Z" /><path d="M17 9.5h2.5a1 1 0 0 1 1 1V17a2.5 2.5 0 0 1-2.5 2.5" /><path d="M7.5 10.5h6M7.5 14h6" /></svg></span>
        <span class="body"><span class="name">每日简报时间</span></span>
        <span class="value">{{ briefTime }}</span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
      <button class="set-row" type="button" @click="openWeather">
        <span class="tile tone-b" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="9" r="4" /><path d="M13.5 20.5h3.2a3.8 3.8 0 0 0 .6-7.5 5.5 5.5 0 0 0-10.4 1.2" /></svg></span>
        <span class="body">
          <span class="name">天气城市</span>
          <span class="sub">总览天气问候卡使用</span>
        </span>
        <span class="value">{{ weather.mode === 'auto' ? '自动定位' : (weather.city || '手动') }}</span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
    </div>
    <p class="set-note">提醒开关、简报时间和天气城市只保存在这台设备，不会改变服务器的简报，也不会发推送。</p>

    <h2 class="set-label">数据</h2>
    <div class="m-card set-card">
      <button class="set-row" type="button" @click="exportLoaded">
        <span class="tile tone-g" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11m0 0 4-4m-4 4-4-4" /><path d="M4.5 19.5h15" /></svg></span>
        <span class="body">
          <span class="name">导出已加载的数据</span>
          <span class="sub">习惯、计划和任务（JSON）</span>
        </span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
      <button class="set-row" type="button" @click="f3Mode === 'legacy' ? pageError = '当前工作区没有回收站接口。' : router.push('/settings/recycle-bin')">
        <span class="tile tone-a" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 6.5h15M9.5 6V4.5h5V6M7 6.5l.8 13h8.4l.8-13" /></svg></span>
        <span class="body">
          <span class="name">回收站</span>
          <span class="sub">已删除项目保留 30 天</span>
        </span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
    </div>

    <h2 class="set-label">关于</h2>
    <div class="m-card set-card">
      <div class="set-row">
        <span class="tile tone-b" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5" /><path d="M12 11v5.5M12 8h.01" /></svg></span>
        <span class="body">
          <span class="name">LifeOS</span>
          <span class="sub">手机布局 · 使用现有网页接口</span>
        </span>
        <span class="value">v1.0</span>
      </div>
    </div>

    <button class="logout-btn" type="button" @click="logout">退出登录</button>
    <BottomSheet v-if="password" title="修改密码" @close="password = false">
      <p class="sheet-text">账号服务没有修改密码的接口。这里不会提交，也不会显示修改成功。</p>
    </BottomSheet>
    <BottomSheet v-if="weatherOpen" title="天气城市" @close="weatherOpen = false">
      <div class="weather-opts" role="radiogroup" aria-label="天气城市方式">
        <button class="weather-opt" :class="{ 'is-on': weatherDraft.mode === 'auto' }" type="button" role="radio" :aria-checked="weatherDraft.mode === 'auto'" @click="weatherDraft.mode = 'auto'">
          <b>自动定位</b><span>按当前位置显示天气</span>
        </button>
        <button class="weather-opt" :class="{ 'is-on': weatherDraft.mode === 'manual' }" type="button" role="radio" :aria-checked="weatherDraft.mode === 'manual'" @click="weatherDraft.mode = 'manual'">
          <b>手动选择</b><span>固定用一个城市</span>
        </button>
      </div>
      <label v-if="weatherDraft.mode === 'manual'" class="weather-city">
        <span>城市</span>
        <input v-model="weatherDraft.city" type="text" maxlength="30" placeholder="如：上海" autocomplete="off">
      </label>
      <button class="weather-save" type="button" :disabled="weatherDraft.mode === 'manual' && !weatherDraft.city.trim()" @click="saveWeather">保存</button>
    </BottomSheet>
    <TimeSheet v-if="clock" :value="briefTime" @close="clock = false" @pick="setBrief" />
  </div>
</template>

<style scoped>
/* 设置：账号 / 通用 / 数据 / 关于分组（原型 .set-* / .switch / .logout-btn 取值） */
.subpage-head { display: flex; align-items: center; gap: 12px; padding: 8px 2px 18px; }
.subpage-head h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }
.set-label { margin: 22px 4px 8px; color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.subpage-head + .set-label { margin-top: 2px; }
.set-card { overflow: hidden; }
.set-row {
  display: flex; align-items: center; gap: 13px; width: 100%; min-height: 67px;
  padding: 12px 14px 12px 16px; text-align: left; transition: background 0.15s ease;
}
.set-row + .set-row { border-top: 1px solid var(--surface-2); }
button.set-row:active, a.set-row:active { background: var(--done); }
.avatar {
  display: grid; width: 42px; height: 42px; flex: none; place-items: center;
  border: 1px solid var(--primary-border); border-radius: 50%;
  background: var(--primary-soft); color: var(--primary-ink);
  font-size: 16px; font-weight: 700;
}
.tile { display: grid; width: 40px; height: 40px; flex: none; place-items: center; border-radius: 13px; }
.tile svg { width: 21px; height: 21px; }
.tone-g { background: var(--primary-soft); color: var(--primary); }
.tone-b { background: var(--tile-blue); color: var(--blue); }
.tone-a { background: var(--tile-amber); color: var(--amber); }
.tone-s { background: var(--surface-2); color: var(--ink-2); }
.body { flex: 1; min-width: 0; }
.name { display: block; font-size: 15.5px; font-weight: 600; line-height: 1.35; }
.sub { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12.5px; line-height: 1.4; }
.value { flex: none; color: var(--ink-2); font-size: 13.5px; font-variant-numeric: tabular-nums; }
.chev { width: 18px; height: 18px; flex: none; color: var(--ink-3); }
.set-note { margin: 10px 4px 0; color: var(--ink-3); font-size: 12.5px; line-height: 1.6; }

.switch {
  position: relative; width: 52px; height: 32px; flex: none;
  border: 1px solid var(--line); border-radius: 999px;
  background: var(--surface-2);
  transition: background 0.2s ease, border-color 0.2s ease;
}
.switch::after {
  content: ""; position: absolute; top: 3px; left: 3px; width: 24px; height: 24px;
  border-radius: 50%; background: #ffffff; box-shadow: 0 1px 4px rgba(28, 48, 65, 0.25);
  transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1);
}
.switch[aria-checked="true"] { border-color: var(--primary); background: var(--primary); }
.switch[aria-checked="true"]::after { transform: translateX(20px); }

.logout-btn {
  width: 100%; min-height: 54px; margin-top: 26px; padding: 14px;
  border: 1px solid var(--now-border); border-radius: 16px;
  background: var(--now-soft); color: var(--red);
  font-size: 15.5px; font-weight: 700;
}
.logout-btn:active { transform: scale(0.99); }
.sheet-text { color: var(--ink-2); font-size: 14px; line-height: 1.75; }

.weather-opts { display: grid; gap: 10px; }
.weather-opt { display: block; width: 100%; padding: 14px 16px; border: 1px solid var(--line); border-radius: 16px; background: var(--surface); text-align: left; }
.weather-opt b { display: block; font-size: 15px; }
.weather-opt span { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12.5px; }
.weather-opt.is-on { border-color: var(--primary); background: var(--primary-soft); }
.weather-city { display: block; margin-top: 14px; }
.weather-city span { display: block; margin-bottom: 6px; color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.weather-city input { width: 100%; min-height: 50px; padding: 12px 14px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); font-size: 15.5px; }
.weather-save { width: 100%; min-height: 52px; margin-top: 16px; border-radius: 16px; background: var(--primary); color: var(--on-primary); font-size: 15.5px; font-weight: 700; }
.weather-save:disabled { opacity: 0.38; cursor: default; }

@media (prefers-reduced-motion: reduce) {
  .set-row, .switch, .switch::after { transition: none; }
  .logout-btn:active { transform: none; }
}
</style>
