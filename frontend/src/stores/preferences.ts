import { defineStore } from 'pinia'
import { computed, shallowRef, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import type { UserPreferences, WeekStart } from '@/types'
import { ApiError, preferencesApi } from '@/utils/apiClient'

type LoadState =
  | { kind: 'idle' | 'loading' | 'ready' }
  | { kind: 'error'; message: string }

type UnconfirmedSave = { kind: 'unknown'; requested: WeekStart; message: string }
type SaveState =
  | { kind: 'idle' | 'saving' | 'saved' }
  | { kind: 'error'; message: string }
  | UnconfirmedSave
  | { kind: 'checking'; requested: WeekStart }
  | { kind: 'verified'; requested: WeekStart; matchesRequested: boolean }

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '偏好服务暂不可用，请稍后重试'
}

export const usePreferencesStore = defineStore('preferences', () => {
  const auth = useAuthStore()
  const confirmed = shallowRef<UserPreferences | null>(null)
  const loadState = shallowRef<LoadState>({ kind: 'idle' })
  const saveState = shallowRef<SaveState>({ kind: 'idle' })
  const weekStartsOn = computed<WeekStart>(() => confirmed.value?.weekStartsOn ?? 1)
  let pendingRead: Promise<boolean> | undefined

  function read(force: boolean): Promise<boolean> {
    const owner = auth.sessionId
    if (owner === null || saveState.value.kind === 'saving') return Promise.resolve(false)
    if (pendingRead) return pendingRead

    const unknown = saveState.value.kind === 'unknown' ? saveState.value : undefined
    if (!force && !unknown && loadState.value.kind === 'ready') return Promise.resolve(true)

    const flight = preferencesApi.get().then((result) => {
      if (auth.sessionId !== owner) return false
      confirmed.value = result
      loadState.value = { kind: 'ready' }
      if (unknown) {
        saveState.value = {
          kind: 'verified',
          requested: unknown.requested,
          matchesRequested: result.updatedAt !== null && result.weekStartsOn === unknown.requested,
        }
      }
      return true
    }, (error: unknown) => {
      if (auth.sessionId !== owner) return false
      const message = errorMessage(error)
      loadState.value = { kind: 'error', message }
      if (unknown) {
        saveState.value = { ...unknown, message: `保存结果仍未确认：${message}` }
      }
      return false
    }).finally(() => {
      if (pendingRead === flight) pendingRead = undefined
    })
    pendingRead = flight
    loadState.value = { kind: 'loading' }
    if (unknown) saveState.value = { kind: 'checking', requested: unknown.requested }
    return flight
  }

  const load = (): Promise<boolean> => read(false)
  const reload = (): Promise<boolean> => read(true)

  async function saveWeekStart(requested: WeekStart): Promise<boolean> {
    const owner = auth.sessionId
    if (owner === null || pendingRead || loadState.value.kind !== 'ready') return false
    const { kind } = saveState.value
    if (kind === 'saving' || kind === 'checking' || kind === 'unknown') return false

    saveState.value = { kind: 'saving' }
    try {
      const result = await preferencesApi.update(requested)
      if (auth.sessionId !== owner) return false
      confirmed.value = result
      saveState.value = { kind: 'saved' }
      return true
    } catch (error) {
      if (auth.sessionId !== owner) return false
      const message = errorMessage(error)
      if (error instanceof ApiError && (error.status === 401 || error.status === 422)) {
        saveState.value = { kind: 'error', message }
      } else {
        // 超时或异常响应可能发生在服务器提交之后，先读回核对。
        saveState.value = { kind: 'unknown', requested, message }
        await reload()
      }
      return false
    }
  }

  watch(() => auth.sessionId, (id) => {
    pendingRead = undefined
    confirmed.value = null
    loadState.value = { kind: 'idle' }
    saveState.value = { kind: 'idle' }
    if (id !== null) void load()
  }, { immediate: true, flush: 'sync' })

  return { confirmed, weekStartsOn, loadState, saveState, load, reload, saveWeekStart }
})
