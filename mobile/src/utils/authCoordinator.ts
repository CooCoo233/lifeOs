const channelName = 'lifeos.auth.session.v3'

export function createAuthCoordinator() {
  if (typeof window === 'undefined' || !navigator.locks?.request || typeof BroadcastChannel === 'undefined') return null
  try {
    const channel = new BroadcastChannel(channelName)
    let onChange = () => {}
    let onRevoke = (_sessionId: string) => {}
    let sessionVersion = 0
    const waiters = new Set<() => void>()
    channel.onmessage = ({ data }) => {
      if (data === 'session-changed') {
        sessionVersion += 1
        onChange()
        for (const resolve of waiters) resolve()
        waiters.clear()
      } else if (data?.type === 'session-revoked' && typeof data.sessionId === 'string'
        && /^[0-9a-f]{32}$/.test(data.sessionId)) onRevoke(data.sessionId)
    }
    return {
      async run<T>(action: () => Promise<T>): Promise<T> {
        return await navigator.locks.request(channelName, action)
      },
      notify() { channel.postMessage('session-changed') },
      notifyRevoked(sessionId: string) { channel.postMessage({ type: 'session-revoked', sessionId }) },
      sessionVersion() { return sessionVersion },
      waitForSessionUpdate(since: number, timeoutMs: number): Promise<boolean> {
        if (sessionVersion !== since) return Promise.resolve(true)
        return new Promise((resolve) => {
          let settled = false
          const finish = (updated: boolean) => {
            if (settled) return
            settled = true
            clearTimeout(timer)
            waiters.delete(ready)
            resolve(updated)
          }
          const ready = () => finish(true)
          const timer = setTimeout(() => finish(false), timeoutMs)
          waiters.add(ready)
        })
      },
      subscribe(change: () => void, revoke: (sessionId: string) => void) {
        onChange = change
        onRevoke = revoke
      },
      close() { channel.close() },
    }
  } catch {
    return null
  }
}
