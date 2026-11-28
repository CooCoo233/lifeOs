import { onScopeDispose, watch } from 'vue'

type Resource = 'habits' | 'plans' | 'tasks' | 'v14'

const focusMaxAgeMs = 15_000
const changeIntervalMs = 500

/** 通知只表示该模块有变化；接收方始终按自己的会话重新读取。 */
export function createBusinessCacheSync(
  resource: Resource,
  getSession: () => number | null,
  isWriting: () => boolean,
  refresh: () => Promise<void>,
) {
  if (typeof window === 'undefined' || typeof document === 'undefined') return { notify(_target?: Resource) {} }
  let channel: BroadcastChannel | undefined
  try {
    if (typeof BroadcastChannel !== 'undefined') channel = new BroadcastChannel('lifeos.cache.' + resource)
  } catch { /* 焦点校验也适用于无法打开频道的浏览器。 */ }

  let dirty = false
  let lastCheck = performance.now()
  let timer: ReturnType<typeof setTimeout> | undefined
  let flight: symbol | undefined
  let disposed = false

  function schedule(): void {
    if (disposed || !dirty || timer !== undefined || flight !== undefined || getSession() === null
      || isWriting() || document.visibilityState !== 'visible') return
    timer = setTimeout(() => {
      timer = undefined
      if (!dirty || getSession() === null || isWriting() || document.visibilityState !== 'visible') return
      dirty = false
      const current = Symbol()
      flight = current
      lastCheck = performance.now()
      void refresh().finally(() => {
        if (flight !== current) return
        flight = undefined
        schedule()
      })
    }, Math.max(0, changeIntervalMs - (performance.now() - lastCheck)))
  }

  function onForeground(): void {
    if (getSession() === null || document.visibilityState !== 'visible') return
    if (performance.now() - lastCheck >= focusMaxAgeMs) dirty = true
    schedule()
  }

  function reset(): void {
    clearTimeout(timer)
    timer = undefined
    flight = undefined
    dirty = false
    lastCheck = performance.now()
  }

  if (channel) {
    channel.onmessage = ({ data }) => {
      if (data !== 'invalidate' || getSession() === null) return
      dirty = true
      schedule()
    }
  }
  window.addEventListener('focus', onForeground)
  document.addEventListener('visibilitychange', onForeground)
  watch(getSession, reset, { flush: 'sync' })
  watch(isWriting, schedule)
  onScopeDispose(() => {
    disposed = true
    reset()
    channel?.close()
    window.removeEventListener('focus', onForeground)
    document.removeEventListener('visibilitychange', onForeground)
  })

  return {
    notify(target: Resource = resource) {
      let outgoing: BroadcastChannel | undefined
      try {
        if (target !== resource && typeof BroadcastChannel !== 'undefined') {
          outgoing = new BroadcastChannel('lifeos.cache.' + target)
        }
        (outgoing ?? channel)?.postMessage('invalidate')
      } catch { /* 已完成的写入不受通知影响。 */ }
      finally { outgoing?.close() }
      if (target === resource && resource !== 'v14') {
        try {
          outgoing = new BroadcastChannel('lifeos.cache.v14')
          outgoing.postMessage('invalidate')
          outgoing.close()
        } catch { /* 前台刷新仍可察觉变更。 */ }
      }
    },
  }
}
