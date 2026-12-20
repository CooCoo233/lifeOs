/**
 * 编辑草稿：只存前端 localStorage，按条目 key 隔离，体积小（表单字段）。
 * 误关重开恢复；保存成功由调用方 clear。7 天过期，避免陈年草稿。
 */
const PREFIX = 'lifeos.draft.v1.'
const MAX_AGE = 7 * 24 * 3600 * 1000

export function loadDraft<T>(key: string): T | undefined {
  try {
    const raw = localStorage.getItem(PREFIX + key)
    if (!raw) return undefined
    const parsed = JSON.parse(raw) as { at: number; value: T }
    if (!parsed || Date.now() - parsed.at > MAX_AGE) {
      localStorage.removeItem(PREFIX + key)
      return undefined
    }
    return parsed.value
  } catch { return undefined }
}

export function saveDraft(key: string, value: unknown): void {
  try { localStorage.setItem(PREFIX + key, JSON.stringify({ at: Date.now(), value })) } catch { /* 存不下就不存 */ }
}

export function clearDraft(key: string): void {
  try { localStorage.removeItem(PREFIX + key) } catch { /* ignore */ }
}
