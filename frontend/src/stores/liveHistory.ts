import { defineStore } from 'pinia'
import { computed } from 'vue'
import { historyV14Api } from '@/utils/historyV14Api'
import { useVersionedCache } from './versionedCache'
import { planningApi } from '@/utils/planningApi'
import { assertF3Write, useVersionedWorkspace } from './versionedWorkspace'

export const useLiveHistoryStore = defineStore('liveHistoryV14', () => {
  const queries = useVersionedCache()
  const workspace = useVersionedWorkspace()
  // Call only for an explicitly requested business day. The monthly legacy calendar remains independent.
  const day = (date: string) => queries.read(['daily-summary', date], () => historyV14Api.dailySummary(date))
  const events = (start: string, end: string, filters: Parameters<typeof historyV14Api.events>[2]) =>
    queries.read(['audit', start, end, JSON.stringify(filters)], () => historyV14Api.events(start, end, filters))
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
  return { day, events, samples, saveSample, version: computed(() => queries.version) }
})
