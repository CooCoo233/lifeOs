import { defineStore } from 'pinia'
import { ref, shallowReactive, watch } from 'vue'
import { useAuthStore } from './auth'
import { createBusinessCacheSync } from './businessCacheSync'

export type QueryFamily = 'task' | 'habit' | 'plan' | 'goal' | 'arrangement' | 'daily-plan'
  | 'daily-summary' | 'audit' | 'edges' | 'progress' | 'recycle' | 'template' | 'frozen'
export type QueryKey = readonly [QueryFamily, string, ...string[]]
type Entry = { key: QueryKey; value?: unknown; pending?: Promise<unknown> }
export type Mutation = {
  kind: 'task' | 'habit' | 'plan' | 'goal' | 'relation' | 'arrangement' | 'template' | 'recycle' | 'progress-sample'
  days?: readonly string[]
  habitDays?: readonly string[]
  /** Absence of complete reverse references marks the whole affected query family stale. */
  datesComplete?: boolean
  sample?: { kind: 'goals' | 'plans'; id: string }
}

const families: Record<Mutation['kind'], readonly QueryFamily[]> = {
  task: ['task', 'plan', 'goal', 'edges', 'progress', 'daily-plan', 'daily-summary', 'audit'],
  habit: ['habit', 'task', 'plan', 'goal', 'edges', 'progress', 'daily-summary', 'audit'],
  plan: ['plan', 'goal', 'task', 'edges', 'progress', 'daily-summary', 'audit'],
  goal: ['goal', 'edges', 'progress', 'daily-summary', 'audit'],
  relation: ['plan', 'goal', 'task', 'habit', 'edges', 'progress', 'daily-summary', 'audit'],
  arrangement: ['arrangement', 'daily-plan', 'daily-summary', 'audit'],
  template: ['template', 'task', 'plan', 'goal', 'edges', 'progress', 'daily-plan', 'daily-summary', 'audit'],
  recycle: ['recycle', 'task', 'habit', 'plan', 'goal', 'edges', 'progress', 'arrangement',
    'template', 'daily-plan', 'daily-summary', 'audit'],
  'progress-sample': [],
}

export class ObsoleteReadError extends Error {}

export const useVersionedCache = defineStore('versionedQueries', () => {
  const auth = useAuthStore()
  const entries = shallowReactive(new Map<string, Entry>())
  const version = ref(0)
  let refreshHabits: (() => void) | undefined
  const sync = createBusinessCacheSync('v14', () => auth.sessionId, () => false, async () => {
    for (const [name, entry] of entries) {
      if (entry.key[0] !== 'frozen') entries.delete(name)
    }
    version.value += 1
  })
  watch(() => auth.sessionId, () => entries.clear(), { flush: 'sync' })

  function registerHabitRefresh(refresh: () => void) {
    refreshHabits = refresh
    return () => { if (refreshHabits === refresh) refreshHabits = undefined }
  }

  function read<T>(key: QueryKey, load: () => Promise<T>): Promise<T> {
    if (!auth.sessionId || !auth.user) return Promise.reject(new ObsoleteReadError())
    const owner = auth.sessionId
    const name = JSON.stringify(key)
    const existing = entries.get(name)
    if (existing?.pending) return existing.pending as Promise<T>
    if (existing) return Promise.resolve(existing.value as T)
    const entry: Entry = { key }
    const isCurrent = () => auth.sessionId === owner && entries.get(name) === entry
    const pending = Promise.resolve().then(() => {
      if (!isCurrent()) throw new ObsoleteReadError()
      return load()
    }).then((value) => {
      if (!isCurrent()) throw new ObsoleteReadError()
      entries.set(name, { key, value })
      return value
    }).catch((error: unknown) => {
      if (!isCurrent()) throw new ObsoleteReadError()
      entries.delete(name)
      throw error
    })
    entry.pending = pending
    entries.set(name, entry)
    return pending
  }

  function invalidate(change: Mutation) {
    const affected = new Set(families[change.kind])
    if (change.habitDays?.length) affected.add('habit')
    const days = new Set([...(change.days ?? []), ...(change.habitDays ?? [])])
    for (const [name, { key: [family, scope, kind, id] }] of entries) {
      if (change.sample && family === 'frozen' && scope === 'progress' && kind === change.sample.kind && id === change.sample.id) {
        entries.delete(name)
        continue
      }
      if (!affected.has(family)) continue
      if (change.datesComplete && ['daily-plan', 'daily-summary', 'arrangement'].includes(family)
        && scope !== 'detail' && !days.has(scope)) continue
      entries.delete(name)
    }
    version.value += 1
    sync.notify()
    if (affected.has('task')) sync.notify('tasks')
    if (affected.has('habit')) {
      if (refreshHabits) refreshHabits()
      else sync.notify('habits')
    }
    if (change.kind === 'recycle') sync.notify('plans')
  }

  return { read, invalidate, version, registerHabitRefresh }
})
