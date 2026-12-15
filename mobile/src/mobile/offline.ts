import { computed, ref } from 'vue'

export type QueueType = 'habit-checkin' | 'plan-done' | 'task-done' | 'habit-save' | 'plan-save' | 'task-save' | 'goal-save' | 'long-save' | 'milestone-save'
export type QueueStatus = 'pending' | 'failed'
type Json = string | number | boolean | null

export interface QueueItem {
  id: string
  type: QueueType
  key: string
  label: string
  mode: 'legacy' | 'core'
  payload: Record<string, Json>
  status: QueueStatus
  error?: string
}

const types = new Set<QueueType>(['habit-checkin', 'plan-done', 'task-done', 'habit-save', 'plan-save', 'task-save', 'goal-save', 'long-save', 'milestone-save'])
const storageKey = (userId: number) => `lifeos.mobile.queue.v1.${userId}`

export const queueItems = ref<QueueItem[]>([])
export const online = ref(typeof navigator === 'undefined' ? true : navigator.onLine)
let boundUser = 0

function isJson(value: unknown): value is Json {
  return value === null || typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean'
}

function parseItem(value: unknown): QueueItem | undefined {
  if (!value || typeof value !== 'object') return
  const item = value as Partial<QueueItem>
  if (typeof item.id !== 'string' || typeof item.key !== 'string' || typeof item.label !== 'string') return
  if (item.type === undefined || !types.has(item.type)) return
  if (item.mode !== 'legacy' && item.mode !== 'core') return
  if (item.status !== 'pending' && item.status !== 'failed') return
  if (!item.payload || typeof item.payload !== 'object' || Array.isArray(item.payload)) return
  if (!Object.values(item.payload).every(isJson)) return
  return {
    id: item.id, type: item.type, key: item.key, label: item.label, mode: item.mode,
    payload: item.payload, status: item.status, error: typeof item.error === 'string' ? item.error : undefined,
  }
}

function persist() {
  if (!boundUser) return
  try { localStorage.setItem(storageKey(boundUser), JSON.stringify(queueItems.value)) } catch { /* 队列写失败时仍留在内存。 */ }
}

export function bindQueue(userId: number) {
  boundUser = userId
  try {
    const raw = localStorage.getItem(storageKey(userId))
    const parsed = raw ? JSON.parse(raw) as unknown : []
    queueItems.value = Array.isArray(parsed) ? parsed.flatMap((item) => {
      const valid = parseItem(item)
      return valid ? [valid] : []
    }) : []
  } catch {
    queueItems.value = []
  }
}

export function enqueue(item: Omit<QueueItem, 'status' | 'error'>): QueueItem {
  const next: QueueItem = { ...item, status: 'pending', error: undefined }
  queueItems.value = [...queueItems.value.filter((row) => row.key !== item.key || row.type !== item.type), next]
  persist()
  return next
}

export function patchQueue(id: string, patch: Partial<Pick<QueueItem, 'status' | 'error' | 'payload'>>) {
  queueItems.value = queueItems.value.map((item) => item.id === id ? { ...item, ...patch } : item)
  persist()
}

export function dropQueue(id: string) {
  queueItems.value = queueItems.value.filter((item) => item.id !== id)
  persist()
}

export function dropByKey(type: QueueType, key: string) {
  queueItems.value = queueItems.value.filter((item) => item.type !== type || item.key !== key)
  persist()
}

export function queueFor(type: QueueType, key: string): QueueItem | undefined {
  return queueItems.value.find((item) => item.type === type && item.key === key)
}

export function badgeFor(key: string): '' | 'pending' | 'failed' {
  const rows = queueItems.value.filter((item) => item.key === key)
  if (rows.some((item) => item.status === 'failed')) return 'failed'
  if (rows.length) return 'pending'
  return ''
}

export const queueCount = computed(() => queueItems.value.length)

export function setOnline(value: boolean) {
  online.value = value
}
