<script setup lang="ts">
import { f3Mode } from '@/config/api'
import { Button, RadioGroup } from 'ant-design-vue'
import { computed, ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import { useAuthStore } from '@/stores/auth'
import { usePreferencesStore } from '@/stores/preferences'
import type { WeekStart } from '@/types'

const auth = useAuthStore()
const preferences = usePreferencesStore()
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
              <p class="settings__hint">当前账户 · <span>{{ auth.accessToken ? '已登录' : '未登录' }}</span>
                <template v-if="auth.username && auth.username !== auth.nickname"> · <span>{{ auth.username }}</span></template>
              </p>
            </div>
            <Button danger class="settings__logout" @click="logoutError = ''; logoutOpen = true">退出登录</Button>
          </div>
          <p class="settings__hint settings__profile-footer">退出后需要重新登录。</p>
        </SectionCard>
        <SectionCard title="日历偏好" subtitle="设置历史月历的第一列。" class="settings__calendar">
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
        <SectionCard title="数据管理" :subtitle="f3Mode !== 'legacy' ? '查看已删除的记录。' : undefined" class="settings__data">
          <div v-if="f3Mode !== 'legacy'" class="settings__recycle">
            <div><h4>回收站</h4><p class="settings__hint">查看已删除的项目及可用操作。</p></div>
            <RouterLink class="settings__recycle-link" :to="{ name: 'recycle-bin' }">打开回收站</RouterLink>
          </div>
          <p class="settings__hint">数据包导入与导出尚未开放。</p>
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
.settings__error { margin: 8px 0 0; color: var(--color-danger-deep); font-size: var(--font-size-sm); }
.settings__preference-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.settings__preference-actions .ant-btn-primary { min-height: 38px; border-radius: 12px; }
@container (max-width: 680px) { .settings__grid { grid-template-columns: minmax(0, 1fr); } }
@container (max-width: 450px) {
  .settings__account { flex-wrap: wrap; gap: 12px; }
  .settings__logout { margin-inline-start: 0; }
  .settings__preference :deep(.ant-radio-group) { justify-content: flex-start; margin: 0 0 8px; }
}
</style>
