import { defineStore } from 'pinia'
import { shallowReactive, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { snapshotCapability } from '@/config/api'
import type { DateString } from '@/types'
import type { FrozenSnapshot } from '@/types/historyV14'
import { ApiError, historySnapshotsApi } from '@/utils/apiClient'
import { historyV14Api } from '@/utils/historyV14Api'

type LookupReason = 'lookup' | 'conflict' | 'verify'
type SnapshotState =
  | { kind: 'loading' | 'saving' | 'checking' }
  | { kind: 'missing'; error?: string }
  | { kind: 'saved'; snapshot: FrozenSnapshot; notice?: string }
  | { kind: 'incompatible'; error: string }
  | { kind: 'error'; reason: LookupReason; error: string }

function message(error: unknown): string {
  return error instanceof Error ? error.message : '历史快照暂不可用，请稍后重试'
}

export const useHistorySnapshotsStore = defineStore('historySnapshots', () => {
  const auth = useAuthStore()
  const api = snapshotCapability === 3
    ? { get: historyV14Api.getSnapshot, create: historyV14Api.saveSnapshot }
    : historySnapshotsApi
  const states = shallowReactive(new Map<DateString, SnapshotState>())
  let generation = 0

  watch(() => auth.sessionId, () => {
    generation += 1
    states.clear()
  }, { flush: 'sync' })

  function getState(date: DateString): SnapshotState | undefined {
    return states.get(date)
  }

  async function lookup(date: DateString, reason: LookupReason, owner: number): Promise<void> {
    states.set(date, { kind: reason === 'lookup' ? 'loading' : 'checking' })
    try {
      const snapshot = await api.get(date)
      if (owner !== generation) return
      if (snapshot) {
        states.set(date, {
          kind: 'saved', snapshot,
          notice: reason === 'conflict' ? '该日期已有快照，已读取原快照。'
            : reason === 'verify' ? '已核对：快照已保存。' : undefined,
        })
      } else if (reason === 'conflict') {
        states.set(date, { kind: 'error', reason, error: '该日期已有快照，但暂未读到原快照，请重试查询。' })
      } else {
        states.set(date, {
          kind: 'missing',
          error: reason === 'verify' ? '保存未确认，查询后未发现快照。可以重新保存。' : undefined,
        })
      }
    } catch (error) {
      if (owner !== generation) return
      if (error instanceof ApiError && error.kind === 'incompatible') {
        states.set(date, { kind: 'incompatible', error: error.message })
        return
      }
      states.set(date, {
        kind: 'error', reason,
        error: reason === 'lookup' ? message(error) : `无法核对保存结果：${message(error)}`,
      })
    }
  }

  async function loadSnapshot(date: DateString, recheck = false): Promise<void> {
    const state = states.get(date)
    if (!auth.sessionId || (state && (!recheck || (state.kind !== 'error' && state.kind !== 'missing')))) return
    await lookup(date, state?.kind === 'error' ? state.reason : 'lookup', generation)
  }

  async function saveSnapshot(date: DateString): Promise<void> {
    if (!auth.sessionId || states.get(date)?.kind !== 'missing') return
    const owner = generation
    states.set(date, { kind: 'saving' })
    try {
      const snapshot = await api.create(date)
      if (owner === generation) states.set(date, { kind: 'saved', snapshot, notice: '快照已保存。' })
    } catch (error) {
      if (owner !== generation) return
      if (error instanceof ApiError && error.kind === 'incompatible') {
        states.set(date, { kind: 'incompatible', error: error.message })
      } else if (error instanceof ApiError && error.kind === 'validation') {
        states.set(date, { kind: 'missing', error: `无法保存该日期的快照：${error.message}。请选择有效的非未来日期。` })
      } else {
        // A failed response does not prove that the server did not commit.
        await lookup(date, error instanceof ApiError && error.kind === 'duplicate-snapshot' ? 'conflict' : 'verify', owner)
      }
    }
  }

  return { getState, loadSnapshot, saveSnapshot }
})
