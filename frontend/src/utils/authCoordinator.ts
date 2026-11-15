const channelName = 'lifeos.auth.session.v3'

export function createAuthCoordinator() {
  if (typeof window === 'undefined' || !navigator.locks?.request || typeof BroadcastChannel === 'undefined') return null
  try {
    const channel = new BroadcastChannel(channelName)
    return {
      async run<T>(action: () => Promise<T>): Promise<T> {
        return await navigator.locks.request(channelName, action)
      },
      notify() { channel.postMessage('session-changed') },
      notifyRevoked(sessionId: string) { channel.postMessage({ type: 'session-revoked', sessionId }) },
      subscribe(onChange: () => void, onRevoke: (sessionId: string) => void) {
        channel.onmessage = ({ data }) => {
          if (data === 'session-changed') onChange()
          else if (data?.type === 'session-revoked' && typeof data.sessionId === 'string'
            && /^[0-9a-f]{32}$/.test(data.sessionId)) onRevoke(data.sessionId)
        }
      },
      close() { channel.close() },
    }
  } catch {
    return null
  }
}
