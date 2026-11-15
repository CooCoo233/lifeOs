<script setup lang="ts">
import { Button, RadioGroup } from 'ant-design-vue'
import { computed, ref, watch } from 'vue'
import { icons } from '@/assets/icons'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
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
      <SectionCard title="当前账户">
        <template #action>
          <BaseBadge :tone="auth.accessToken ? 'success' : 'neutral'">
            {{ auth.accessToken ? '已登录' : '未登录' }}
          </BaseBadge>
        </template>
        <p class="settings__hint">查看当前登录的 LifeOS 账户信息。</p>
        <dl class="settings__account">
          <div v-if="auth.nickname">
            <dt>昵称</dt>
            <dd>{{ auth.nickname }}</dd>
          </div>
          <div>
            <dt>用户名</dt>
            <dd>{{ auth.username }}</dd>
          </div>
        </dl>
      </SectionCard>

      <SectionCard title="日历偏好">
        <template #action><BaseIcon :symbol-id="icons.calendar" :size="20" class="settings__icon" /></template>
        <p class="settings__hint">调整历史记录月历的显示顺序。</p>
        <fieldset class="settings__preference">
          <legend>周起始日</legend>
          <RadioGroup
            name="week-start"
            :value="weekStart"
            :options="weekOptions"
            :disabled="!canChoose"
            aria-describedby="week-start-hint"
            @update:value="changeWeekStart"
          />
          <p id="week-start-hint" class="settings__hint">保存后应用到此账号的历史月历。</p>
          <p v-if="preferences.confirmed" class="settings__current">
            {{ preferences.confirmed.updatedAt === null ? '默认设置' : '当前设置' }}为{{ preferences.weekStartsOn === 1 ? '周一' : '周日' }}起始
          </p>
          <p v-if="preferenceStatus" class="settings__hint" role="status">{{ preferenceStatus }}</p>
          <p v-if="preferenceError" class="settings__error" role="alert">{{ preferenceError }}</p>
          <div class="settings__preference-actions">
            <Button type="primary" :loading="preferences.saveState.kind === 'saving'" :disabled="!canSave" @click="saveWeekStart">
              保存日历偏好
            </Button>
            <Button v-if="preferences.loadState.kind === 'error'" @click="retryPreferences">重试读取日历偏好</Button>
          </div>
        </fieldset>
      </SectionCard>

      <SectionCard title="会话管理" class="settings__session">
        <p class="settings__hint">退出后将返回登录页，未保存的选择会清空。</p>
        <Button danger class="settings__logout" @click="logoutError = ''; logoutOpen = true">退出登录</Button>
      </SectionCard>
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
.settings {
  container-type: inline-size;
}

.settings__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.settings__hint {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.settings__icon {
  color: var(--color-primary-deep);
}

.settings__account {
  display: grid;
  gap: var(--space-3);
  margin: var(--space-4) 0 0;
}

.settings__account > div {
  display: grid;
  grid-template-columns: minmax(4rem, 1fr) minmax(0, 3fr);
  align-items: baseline;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  background: var(--color-surface-2);
  border-radius: var(--radius-sm);
}

.settings__account dt {
  color: var(--color-text-secondary);
}

.settings__account dd {
  margin: 0;
  font-weight: var(--font-weight-semibold);
  overflow-wrap: anywhere;
}

.settings__preference {
  min-width: 0;
  margin: var(--space-4) 0 0;
  padding: 0;
  border: 0;
}

.settings__preference legend {
  margin-bottom: var(--space-2);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
}

.settings__preference .settings__hint,
.settings__current {
  margin-top: var(--space-2);
}

.settings__error {
  margin: var(--space-2) 0 0;
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

.settings__preference-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.settings__current {
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
}

.settings__session {
  grid-column: 1 / -1;
}

.settings__logout {
  margin-top: var(--space-3);
}

@container (max-width: 680px) {
  .settings__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
