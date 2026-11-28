import { computed, onScopeDispose, shallowRef } from 'vue'
import { businessDate } from '@/utils/date'

/** One clock for the app. The selected work date can remain independent of it. */
export function useBusinessClock() {
  const now = shallowRef(new Date())
  const today = computed(() => businessDate(now.value))

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    let timer: number | undefined
    const minute = 60_000
    function refresh() {
      window.clearTimeout(timer)
      now.value = new Date()
      if (!document.hidden) timer = window.setTimeout(refresh, minute - (now.value.getTime() % minute))
    }
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    refresh()
    onScopeDispose(() => {
      window.clearTimeout(timer)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
    })
  }

  return { now, today }
}
