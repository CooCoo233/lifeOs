import { defineStore } from 'pinia'
import { computed } from 'vue'
import { historyV14Api } from '@/utils/historyV14Api'
import { ObsoleteReadError, useVersionedCache } from './versionedCache'
import { planningApi } from '@/utils/planningApi'
import { assertF3Write, useVersionedWorkspace } from './versionedWorkspace'
import { useAuthStore } from './auth'
import { invalidWire } from '@/utils/wire'

export const useLiveHistoryStore = defineStore('liveHistoryV14', () => {
  const queries = useVersionedCache()
  const workspace = useVersionedWorkspace()
  const auth = useAuthStore()
  const day = (date: string) => queries.read(['daily-summary', date], () => historyV14Api.dailySummary(date))
  const events = (start: string, end: string, filters: Parameters<typeof historyV14Api.events>[2]) =>
    queries.read(['audit', start, end, JSON.stringify(filters)], () => historyV14Api.events(start, end, filters))
  const completionDays = (start: string, end: string) => queries.read(['audit', 'completion-days', start, end], async () => {
    const owner = auth.sessionId
    const dates = new Set<string>()
    const seen = new Set<string>()
    let cursor: string | undefined
    do {
      if (auth.sessionId !== owner) throw new ObsoleteReadError()
      const page = await historyV14Api.events(start, end, { subject_kind: 'task', event_type: 'task.complete', limit: 100, cursor })
      for (const event of page.items) {
        if (event.subject_kind !== 'task' || event.event_type !== 'task.complete'
          || event.business_date < start || event.business_date > end) invalidWire()
        dates.add(event.business_date)
      }
      cursor = page.next_cursor ?? undefined
      if (cursor) {
        if (seen.has(cursor)) invalidWire()
        seen.add(cursor)
      }
    } while (cursor)
    return dates
  })
  type Owner = 'goals' | 'plans'
  type Filters = Parameters<typeof planningApi.samples>[2]
  const samples = (kind: Owner, id: string, filters: Filters = {}) =>
    queries.read(['frozen', 'progress', kind, id, JSON.stringify(filters)], () => planningApi.samples(kind, id, filters))
  const saveSample = (kind: Owner, id: string, date: string) => {
    assertF3Write()
    return workspace.observeWrite(
      () => planningApi.saveSample(kind, id),
      () => planningApi.samples(kind, id, { start_date: date, end_date: date, period: 'day' }),
      { kind: 'progress-sample', sample: { kind, id } },
    )
  }
  return { day, events, completionDays, samples, saveSample, version: computed(() => queries.version) }
})
