import { computed, onMounted, onScopeDispose, shallowRef, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { dailyBriefApi } from '@/utils/apiClient'
import { timeUntilBriefDayEnds, type DailyBrief } from '@/utils/dailyBriefResponse'

type State = { kind: 'loading' | 'error' | 'unknown' | 'expired' }
  | { kind: 'response'; brief: DailyBrief }

// A request may outlive the dashboard or its session in this tab.
const retryInFlight = shallowRef(false)

export function useDailyBrief() {
  const auth = useAuthStore()
  const state = shallowRef<State>({ kind: 'loading' })
  const operation = shallowRef<'get' | 'post'>()
  let generation = 0
  let expiry: number | undefined
  let timer: ReturnType<typeof setTimeout> | undefined

  function clearExpiry() {
    clearTimeout(timer)
    expiry = undefined
  }

  function checkExpiry() {
    if (expiry === undefined) return
    clearTimeout(timer)
    const remaining = expiry - performance.now()
    if (remaining <= 0) {
      expiry = undefined
      state.value = { kind: 'expired' }
    } else {
      timer = setTimeout(checkExpiry, remaining)
    }
  }

  const retryAvailable = computed(() => state.value.kind === 'response'
    && state.value.brief.status === 'unavailable' && state.value.brief.retryAvailable)
  const retryBusy = computed(() => retryInFlight.value)

  async function request(method: 'get' | 'post') {
    checkExpiry()
    if (auth.sessionId === null || operation.value
      || (method === 'post' && (!retryAvailable.value || retryInFlight.value))) return
    const current = ++generation
    operation.value = method
    if (method === 'post') retryInFlight.value = true
    try {
      const brief = await dailyBriefApi[method === 'get' ? 'get' : 'retry']()
      if (current !== generation) return
      clearExpiry()
      state.value = { kind: 'response', brief }
      expiry = performance.now() + timeUntilBriefDayEnds(brief.date, brief.serverTime)
      checkExpiry()
    } catch {
      if (current !== generation) return
      clearExpiry()
      state.value = { kind: method === 'post' ? 'unknown' : 'error' }
    } finally {
      if (method === 'post') retryInFlight.value = false
      if (current === generation) operation.value = undefined
    }
  }

  watch(() => auth.sessionId, (session) => {
    generation++
    clearExpiry()
    operation.value = undefined
    state.value = { kind: 'loading' }
    if (session !== null) void request('get')
  }, { immediate: true, flush: 'sync' })

  onMounted(() => {
    document.addEventListener('visibilitychange', checkExpiry)
    window.addEventListener('focus', checkExpiry)
  })
  onScopeDispose(() => {
    generation++
    clearExpiry()
    document.removeEventListener('visibilitychange', checkExpiry)
    window.removeEventListener('focus', checkExpiry)
  })

  return { state, operation, retryAvailable, retryBusy, refresh: () => request('get'), retry: () => request('post') }
}
