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

/**
 * 带基线与业务日期的草稿：打开表单的初始化回填与基线相同，不存草稿并清旧；
 * 真改动才存。恢复时基线或日期不一致（数据已变、跨天）直接丢弃，
 * 旧格式草稿（无基线/日期）同样不恢复。调用方负责把键按账号隔离，
 * 且今日完成量、打卡标记这类当天值不要放进快照。
 */
interface ScopedDraft<T> { baseline: T; date: string; value: T }

function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, entry]) => entry !== undefined)
      .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    return `{${entries.map(([key, entry]) => `${JSON.stringify(key)}:${canonical(entry)}`).join(',')}}`
  }
  return JSON.stringify(value) ?? 'null'
}

export function syncScopedDraft<T>(key: string, value: T, baseline: T, date: string): boolean {
  if (canonical(value) === canonical(baseline)) {
    clearDraft(key)
    return false
  }
  saveDraft(key, { baseline, date, value } satisfies ScopedDraft<T>)
  return true
}

export function loadScopedDraft<T>(key: string, baseline: T, date: string): T | undefined {
  const saved = loadDraft<ScopedDraft<T>>(key)
  if (!saved || typeof saved !== 'object' || saved.date !== date
    || !saved.baseline || typeof saved.baseline !== 'object'
    || !saved.value || typeof saved.value !== 'object'
    || canonical(saved.baseline) !== canonical(baseline)
    || canonical(saved.value) === canonical(baseline)) {
    clearDraft(key)
    return undefined
  }
  return saved.value
}
