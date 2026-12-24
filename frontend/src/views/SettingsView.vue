<script setup lang="ts">
import { f3Mode } from '@/config/api'
import { Button, RadioGroup } from 'ant-design-vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { weatherApi, type WeatherData } from '@/utils/weatherApi'
import BaseModal from '@/components/common/BaseModal.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import { useAuthStore } from '@/stores/auth'
import { usePreferencesStore } from '@/stores/preferences'
import type { WeekStart } from '@/types'
import { themeChoices, themeId, applyTheme } from '@/theme/desktopTheme'
import {
  showBrief, setShowBrief, showCelebrate, setShowCelebrate,
  showRecommendations, setShowRecommendations,
} from '@/stores/localPrefs'

const auth = useAuthStore()
const weather = ref<WeatherData | null>(null)
onMounted(async () => { try { weather.value = await weatherApi.read() } catch { weather.value = null } })
async function disableWeather() { weather.value = await weatherApi.save({ enabled: false }) }
const preferences = usePreferencesStore()

// 点「主题外观」：平滑滚动到主题卡，到达后四张卡依次播一遍各自的悬浮预览
const previewIndex = ref(-1)
let previewTimers: ReturnType<typeof setTimeout>[] = []
function clearPreview() { previewTimers.forEach(clearTimeout); previewTimers = []; previewIndex.value = -1 }
onBeforeUnmount(clearPreview)
function goToTheme() {
  const target = document.getElementById('settings-theme')
  if (!target) return
  clearPreview()
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'center' })
  if (reduced) return
  // 等滚动大致到位（位置连续两帧不变或超时）再逐个触发预览
  let lastTop = Number.NaN, stable = 0
  const started = performance.now()
  const waitArrival = () => {
    const top = target.getBoundingClientRect().top
    stable = Math.abs(top - lastTop) < 0.5 ? stable + 1 : 0
    lastTop = top
    if ((stable >= 3 && performance.now() - started > 250) || performance.now() - started > 1600) {
      themeChoices.forEach((_, i) => {
        previewTimers.push(setTimeout(() => { previewIndex.value = i }, i * 1150))
      })
      previewTimers.push(setTimeout(clearPreview, themeChoices.length * 1150 + 250))
    } else {
      previewTimers.push(setTimeout(waitArrival, 50))
    }
  }
  previewTimers.push(setTimeout(waitArrival, 50))
}
function goToSection(id: string) {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  document.getElementById(id)?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'center' })
}
void preferences.load()

const draft = ref<WeekStart | null>(null)
const showSaveFeedback = ref(false)
const logoutOpen = ref(false)
const loggingOut = ref(false)
const logoutError = ref('')
const weekOptions = [
  { label: '周一', value: 1 },
  { label: '周日', value: 0 },
]

const weekStart = computed(() => draft.value ?? preferences.weekStartsOn)
const saveBusy = computed(() => ['saving', 'checking'].includes(preferences.saveState.kind))
const canChoose = computed(() => preferences.loadState.kind === 'ready' && !saveBusy.value)
const canSave = computed(() => {
  const state = preferences.saveState
  if (!canChoose.value || draft.value === null || state.kind === 'unknown') return false
  return draft.value !== preferences.weekStartsOn
    || (state.kind === 'verified' && !state.matchesRequested && state.requested === draft.value)
})
const preferenceError = computed(() => {
  const { loadState, saveState } = preferences
  if (saveState.kind === 'unknown') return saveState.message
  if (loadState.kind === 'error') return loadState.message
  if (showSaveFeedback.value && saveState.kind === 'error') return `保存失败。${saveState.message}`
  return undefined
})
const preferenceStatus = computed(() => {
  const state = preferences.saveState
  if (state.kind === 'saving') return '正在保存日历偏好…'
  if (state.kind === 'checking') return '保存结果未知，正在查询服务器…'
  if (preferences.loadState.kind === 'loading' || preferences.loadState.kind === 'idle') return '正在加载日历偏好…'
  if (showSaveFeedback.value && state.kind === 'saved') return '日历偏好已保存。'
  if (showSaveFeedback.value && state.kind === 'verified') {
    return state.matchesRequested ? '已核对，服务器当前设置与选择一致。' : '已核对，服务器尚未确认这次保存。'
  }
  if (draft.value !== null) return '当前选择尚未保存。'
  return undefined
})

watch(() => auth.sessionId, () => {
  draft.value = null
  showSaveFeedback.value = false
}, { flush: 'sync' })

function changeWeekStart(value: unknown): void {
  if (!canChoose.value || (value !== 0 && value !== 1)) return
  draft.value = value === preferences.weekStartsOn ? null : value
  showSaveFeedback.value = false
}

async function saveWeekStart(): Promise<void> {
  if (!canSave.value || draft.value === null) return
  const session = auth.sessionId
  showSaveFeedback.value = true
  const saved = await preferences.saveWeekStart(draft.value)
  if (auth.sessionId === session && (saved || verifiedSelection())) draft.value = null
}

function verifiedSelection(): boolean {
  const state = preferences.saveState
  return state.kind === 'verified' && state.matchesRequested && state.requested === draft.value
}

async function retryPreferences(): Promise<void> {
  const session = auth.sessionId
  if (preferences.saveState.kind === 'unknown') showSaveFeedback.value = true
  await preferences.reload()
  if (auth.sessionId === session && verifiedSelection()) draft.value = null
}

async function logout(): Promise<void> {
  if (loggingOut.value) return
  loggingOut.value = true
  logoutError.value = ''
  try {
    await auth.logout()
    logoutOpen.value = false
  } catch (error) {
    logoutError.value = error instanceof Error ? error.message : '退出失败，请重试。'
  } finally {
    loggingOut.value = false
  }
}
</script>

<template>
  <div class="settings">
    <div class="settings__grid">
      <div class="settings__column">
        <SectionCard title="账户资料" subtitle="查看当前登录账号。" class="settings__profile">
          <div class="settings__account">
            <span class="settings__avatar" aria-hidden="true">{{ (auth.nickname || auth.username)?.slice(0, 1).toUpperCase() }}</span>
            <div>
              <strong>{{ auth.nickname || auth.username }}</strong>
              <p class="settings__hint">当前账户<template v-if="auth.username && auth.username !== auth.nickname"> · <span>{{ auth.username }}</span></template></p>
            </div>
            <Button danger class="settings__logout" @click="logoutError = ''; logoutOpen = true">退出登录</Button>
          </div>
          <dl class="settings__stats" aria-label="账户概览">
            <div><dt>当前主题</dt><dd>{{ themeChoices.find((t) => t.id === themeId)?.name }}</dd></div>
            <div><dt>每日简报</dt><dd>{{ showBrief ? '显示' : '已隐藏' }}</dd></div>
            <div><dt>每周起始</dt><dd>{{ preferences.weekStartsOn === 1 ? '周一' : '周日' }}</dd></div>
            <div><dt>登录状态</dt><dd>{{ auth.accessToken ? '已登录' : '未登录' }}</dd></div>
          </dl>
          <nav class="settings__entries" aria-label="个人主页入口">
            <RouterLink v-if="f3Mode !== 'legacy'" :to="{ name: 'recycle-bin' }">回收站<small>已删除的项目</small></RouterLink>
            <a href="#settings-theme" @click.prevent="goToTheme">主题外观<small>四种主题与简报开关</small></a>
            <a href="#settings-calendar" @click.prevent="goToSection('settings-calendar')">日历偏好<small>每周起始日</small></a>
            <a href="#settings-data" @click.prevent="goToSection('settings-data')">数据管理<small>数据来源与回收站</small></a>
          </nav>
          <p class="settings__hint settings__profile-footer">退出后需要重新登录。</p>
        </SectionCard>
        <SectionCard id="settings-calendar" title="日历偏好" subtitle="设置历史月历的第一列。" class="settings__calendar">
          <fieldset class="settings__preference">
            <legend>每周起始日</legend>
            <RadioGroup name="week-start" :value="weekStart" :options="weekOptions" :disabled="!canChoose"
              aria-describedby="week-start-hint" @update:value="changeWeekStart" />
            <p id="week-start-hint" class="settings__hint">业务日期、统计与已保存快照保持原口径。</p>
            <div class="settings__preference-footer">
              <div>
                <p v-if="preferences.confirmed" class="settings__current">
                  {{ preferences.confirmed.updatedAt === null ? '默认设置' : '当前设置' }}为{{ preferences.weekStartsOn === 1 ? '周一' : '周日' }}起始
                </p>
                <p v-if="preferenceStatus" class="settings__hint" role="status">{{ preferenceStatus }}</p>
                <p v-if="preferenceError" class="settings__error" role="alert">{{ preferenceError }}</p>
              </div>
              <div class="settings__preference-actions">
                <Button type="primary" :loading="preferences.saveState.kind === 'saving'" :disabled="!canSave" @click="saveWeekStart">保存日历偏好</Button>
                <Button v-if="preferences.loadState.kind === 'error'" @click="retryPreferences">重试读取日历偏好</Button>
              </div>
            </div>
          </fieldset>
        </SectionCard>
      </div>
      <div class="settings__column">
        <SectionCard id="settings-data" title="数据管理" :subtitle="f3Mode !== 'legacy' ? '查看已删除的记录。' : undefined" class="settings__data">
          <div v-if="f3Mode !== 'legacy'" class="settings__recycle">
            <div><h4>回收站</h4><p class="settings__hint">查看已删除的项目及可用操作。</p></div>
            <RouterLink class="settings__recycle-link" :to="{ name: 'recycle-bin' }">打开回收站</RouterLink>
          </div>
          <div class="settings__source"><h4>数据来源</h4>
            <p class="settings__hint">习惯、计划和任务均保存在当前账号，重新登录后仍可查看。</p></div>
          <p class="settings__hint">数据包导入与导出尚未开放。</p>
        </SectionCard>
        <SectionCard id="settings-weather" title="天气" subtitle="手动选择城市，网页与手机共用同一设置。">
          <p class="settings__hint">
            <template v-if="weather?.city">当前城市：{{ weather.city.name }}（{{ [weather.city.admin1, weather.city.admin2].filter(Boolean).join(' · ') }}）。在总览问候卡点城市名可更换。</template>
            <template v-else-if="weather?.status === 'disabled'">天气已关闭。在总览问候卡可重新选择城市。</template>
            <template v-else>尚未选择城市。在总览问候卡点「选择城市看天气」。</template>
          </p>
          <Button v-if="weather?.city" @click="disableWeather">关闭天气</Button>
        </SectionCard>
        <SectionCard id="settings-theme" title="主题外观" subtitle="悬停可预览每种主题的感觉。" class="settings__theme">
          <div class="theme-grid" role="group" aria-label="选择主题">
            <button v-for="(theme, index) in themeChoices" :key="theme.id" type="button" class="theme-card"
              :class="{ 'theme-card--sel': themeId === theme.id, 'theme-card--previewing': previewIndex === index }" :data-hover-theme="theme.id"
              :aria-pressed="themeId === theme.id" @click="applyTheme(theme.id)">
              <strong>{{ theme.name }}</strong><small>{{ theme.hint }}{{ themeId === theme.id ? ' · 当前' : '' }}</small>
            </button>
          </div>
          <label class="settings__switch">
            <span>在总览显示每日简报<small>新闻资讯，关掉后总览不再展示</small></span>
            <input type="checkbox" :checked="showBrief" @change="setShowBrief(($event.target as HTMLInputElement).checked)" />
          </label>
          <label class="settings__switch">
            <span>全完成庆祝<small>今日打卡全部完成时飘一小阵彩带</small></span>
            <input type="checkbox" :checked="showCelebrate" @change="setShowCelebrate(($event.target as HTMLInputElement).checked)" />
          </label>
          <label class="settings__switch">
            <span>系统推荐入口<small>新建菜单最后一项，按页推荐；关掉后不再出现</small></span>
            <input type="checkbox" :checked="showRecommendations" @change="setShowRecommendations(($event.target as HTMLInputElement).checked)" />
          </label>
        </SectionCard>
        <SectionCard title="关于 LifeOS" subtitle="把习惯、计划与任务放在同一个地方。" class="settings__about">
          <div><span>版本</span><span>LifeOS V1.0</span></div>
        </SectionCard>
      </div>
    </div>
    <BaseModal v-model:open="logoutOpen" title="退出登录" :width="440" :mask-closable="false" :closable="!loggingOut" :keyboard="!loggingOut">
      <p>确定退出当前账户？已保存的任务、快照和日历偏好仍保留在账户中。</p>
      <p v-if="logoutError" role="alert">{{ logoutError }}</p>
      <template #footer>
        <Button :disabled="loggingOut" @click="logoutOpen = false">取消</Button>
        <Button danger type="primary" :loading="loggingOut" :disabled="loggingOut" @click="logout">确认退出</Button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.settings { container-type: inline-size; }
.settings__grid { display: grid; grid-template-columns: minmax(0, 1.87fr) minmax(0, 1fr); align-items: start; gap: 19px; }
.settings__column { display: grid; gap: 18px; min-width: 0; }
.settings__column :deep(.panel) { border-radius: var(--radius-lg); border-color: var(--color-line); box-shadow: none; padding: 21px 22px; }
.settings__column :deep(.panel-title) { font-size: 18px; }
.settings__column :deep(.panel-subtitle) { margin-top: 7px; }
.settings__profile { min-height: 254px; }
.settings__calendar { min-height: 278px; }
.settings__data { min-height: 285px; }
.settings__about { min-height: 240px; }
.settings__hint, .settings__current { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.settings__account { display: flex; align-items: center; gap: 20px; margin-block: 24px 32px; overflow-wrap: anywhere; }
.settings__avatar { display: grid; place-items: center; flex: 0 0 63px; height: 63px; border-radius: 50%; background: var(--color-primary-soft); color: var(--color-primary-deep); font-size: 28px; font-weight: 700; }
.settings__account strong { font-size: 19px; }
.settings__profile-footer, .settings__about div { padding-top: 17px; border-top: 1px solid var(--color-line); }
.settings__logout { margin-inline-start: auto; min-width: 126px; border-color: var(--color-line); }
.settings__recycle { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin: 32px 0; }
.settings__recycle h4 { font-size: var(--font-size-base); margin-bottom: 8px; }
.settings__recycle-link { flex: none; padding: 5px 14px; border-radius: 12px; background: var(--color-surface-3); }
.settings__about div { display: flex; gap: 36%; margin-top: 30px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.settings__preference { position: relative; min-width: 0; margin: 24px 0 0; padding: 30px 0 0; border: 0; }
.settings__preference legend { position: absolute; top: 0; font-size: var(--font-size-base); font-weight: var(--font-weight-semibold); }
.settings__preference :deep(.ant-radio-group) { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 10px; margin-top: -32px; }
.settings__preference :deep(.ant-radio-wrapper) { align-items: center; min-height: 36px; margin: 0; padding: 0 17px; border: 1px solid var(--color-line); border-radius: 12px; }
.settings__preference :deep(.ant-radio-wrapper-checked) { background: var(--color-primary-soft); border-color: var(--color-primary-soft); }
.settings__preference-footer { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-top: 26px; padding-top: 14px; border-top: 1px solid var(--color-line); }
.theme-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 16px; }
.theme-card { display: grid; gap: 2px; padding: 14px; text-align: start; cursor: pointer;
  background: var(--color-surface-2); border: 1px solid var(--color-line); border-radius: var(--radius-md); color: var(--color-text); }
.theme-card small { color: var(--color-text-secondary); }
.theme-card--sel { border-color: var(--color-primary); background: var(--color-primary-soft); }
.settings__switch { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--color-line); }
.settings__switch small { display: block; color: var(--color-text-secondary); }
.settings__switch input { width: 20px; height: 20px; accent-color: var(--color-primary); }
.settings__error { margin: 8px 0 0; color: var(--color-danger-deep); font-size: var(--font-size-sm); }
.settings__preference-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.settings__preference-actions .ant-btn-primary { min-height: 38px; border-radius: 12px; }
@container (max-width: 680px) { .settings__grid { grid-template-columns: minmax(0, 1fr); } }
@container (max-width: 450px) {
  .settings__account { flex-wrap: wrap; gap: 12px; }
  .settings__logout { margin-inline-start: 0; }
  .settings__preference :deep(.ant-radio-group) { justify-content: flex-start; margin: 0 0 8px; }
}

/* 精修：账户行底卡、主题卡色样预览、控件悬停 */
.settings__account { padding: 16px 18px; background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft); border-radius: var(--radius-lg); }
.settings__avatar { box-shadow: inset 0 0 0 1px var(--color-primary-border), 0 4px 14px rgba(var(--color-primary-rgb), .16); }
.theme-card { padding-top: 34px; transition: border-color var(--motion-fast) ease, transform var(--motion-fast) ease; }
.theme-card:hover, .theme-card--previewing { border-color: var(--color-line-strong); transform: translateY(-2px); box-shadow: 0 8px 22px rgba(var(--color-overlay-rgb), .12); }
.theme-card::before { content: ''; position: absolute; inset: 12px auto auto 14px; width: 34px; height: 14px;
  border-radius: var(--radius-pill); box-shadow: inset 0 0 0 1px rgba(0,0,0,.06); }
.theme-card[data-hover-theme='fresh']::before { background: linear-gradient(100deg, #e7f6ee, #7fce9f 55%, #147d4c); }
.theme-card[data-hover-theme='night']::before { background:
  radial-gradient(3px 3px at 30% 45%, #c8ffb4, transparent 70%),
  radial-gradient(2.5px 2.5px at 68% 60%, #aef096, transparent 70%),
  linear-gradient(100deg, #12181f, #2b3746); }
.theme-card[data-hover-theme='warm']::before { background: linear-gradient(100deg, #fae9da, #f0a460 55%, #b0581e); }
.theme-card[data-hover-theme='sea']::before { background: linear-gradient(100deg, #e0eff9, #6ab6e8 55%, #1d74b8); }
.theme-card--sel { box-shadow: 0 3px 12px rgba(var(--color-primary-rgb), .14); }
/* 每张卡固定自身主题外观：局部覆写令牌，不随当前主题变（值同 variables.css 各主题） */
.theme-card[data-hover-theme='fresh'] {
  --color-surface-2: #f0f8f4; --color-line: #d7e9dd; --color-line-strong: #b9d8c4;
  --color-text: #1c3041; --color-text-secondary: #526778;
  --color-primary: #147d4c; --color-primary-soft: #e7f6ee; --color-primary-rgb: 20, 125, 76;
  --color-overlay-rgb: 28, 48, 65;
}
.theme-card[data-hover-theme='night'] {
  --color-surface-2: #151d27; --color-line: #2b3746; --color-line-strong: #3a4757;
  --color-text: #e9eff4; --color-text-secondary: #aebac6;
  --color-primary: #3fb97f; --color-primary-soft: #1c3329; --color-primary-rgb: 63, 185, 127;
  --color-overlay-rgb: 0, 0, 0;
}
.theme-card[data-hover-theme='warm'] {
  --color-surface-2: #f7f0e4; --color-line: #e6d8c3; --color-line-strong: #ddc9ab;
  --color-text: #3d2c20; --color-text-secondary: #6f5846;
  --color-primary: #b0581e; --color-primary-soft: #fae9da; --color-primary-rgb: 176, 88, 30;
  --color-overlay-rgb: 61, 44, 32;
}
.theme-card[data-hover-theme='sea'] {
  --color-surface-2: #eef5f9; --color-line: #d3e2ec; --color-line-strong: #c2d6e4;
  --color-text: #173247; --color-text-secondary: #48657c;
  --color-primary: #1d74b8; --color-primary-soft: #e0eff9; --color-primary-rgb: 29, 116, 184;
  --color-overlay-rgb: 23, 50, 71;
}
.settings__switch { cursor: pointer; border-radius: var(--radius-md); }
.settings__switch input { cursor: pointer; }
.settings__preference :deep(.ant-radio-wrapper) { cursor: pointer; transition: background-color var(--motion-fast) ease, border-color var(--motion-fast) ease; }
.settings__preference :deep(.ant-radio-wrapper:hover) { border-color: var(--color-primary-border); background: var(--color-surface-2); }
.settings__recycle-link { transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease; }
.settings__recycle-link:hover { background: var(--color-primary-soft); color: var(--color-primary-deep); }
@media (prefers-reduced-motion: reduce) { .theme-card { transition: none; } .theme-card:hover, .theme-card--previewing { transform: none; } }


/* 模拟器规格：个人主页头卡 72 头像、四统计、入口双栏；开关行 48x28 */
.settings__avatar { flex-basis: 72px; height: 72px; font-size: 32px; }
.settings__stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 0 0 16px; }
.settings__stats div { padding: 12px; text-align: center; background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); }
.settings__stats dt { color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.settings__stats dd { margin: 4px 0 0; font-weight: var(--font-weight-semibold); }
.settings__entries { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 16px; }
.settings__entries a { padding: 12px 14px; background: var(--color-surface-2); border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md); font-weight: var(--font-weight-medium);
  transition: background-color var(--motion-fast) ease, border-color var(--motion-fast) ease; }
.settings__entries a:hover { background: var(--color-primary-soft); border-color: var(--color-primary-border); color: var(--color-primary-deep); }
.settings__entries small { display: block; margin-top: 2px; color: var(--color-text-secondary); font-weight: 400; }
.settings__source { padding-block: 14px; border-top: 1px solid var(--color-line); }
.settings__source h4 { margin-bottom: 6px; font-size: var(--font-size-base); }
.settings__switch input { appearance: none; position: relative; flex: none; width: 48px; height: 28px; margin: 0;
  border-radius: var(--radius-pill); background: var(--color-surface-3); box-shadow: inset 0 0 0 1px var(--color-line);
  transition: background-color var(--motion-fast) ease; }
.settings__switch input::after { content: ''; position: absolute; top: 3px; left: 3px; width: 22px; height: 22px;
  border-radius: 50%; background: var(--color-surface); box-shadow: var(--shadow-sm);
  transition: transform var(--motion-fast) ease; }
.settings__switch input:checked { background: var(--color-primary); box-shadow: none; }
.settings__switch input:checked::after { transform: translateX(20px); }
.settings__switch input:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
@container (max-width: 450px) { .settings__stats { grid-template-columns: 1fr 1fr; } }

</style>

<style>
/* 模拟器规格：弹窗圆角 20 */
.lifeos-modal .ant-modal-content { border-radius: 20px; overflow: hidden; }

/* 组D对齐：分组卡圆角 18 柔和阴影；主题四卡色样定位与 hover 气质预览承载 */
.settings__column :deep(.panel) { border-radius: 18px; box-shadow: 0 6px 24px rgba(var(--color-overlay-rgb), .06); }
.theme-card { position: relative; overflow: hidden; border-radius: 16px; min-height: 84px; }
.theme-card:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.settings__stats div, .settings__entries a, .settings__account { border-radius: 16px; }
.settings__switch { padding: 14px 4px 2px; }

</style>
