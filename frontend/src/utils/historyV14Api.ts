import { apiV2, snapshotPath } from '@/config/api'
import type { ArrangementEdit, ArrangementResource, DailySummaryResource, FrozenSnapshot,
  HistoryEventResource, HistoryEventsResource, HistorySnapshotResourceV2, HistorySnapshotResourceV3 } from '@/types/historyV14'
import { ApiError, readSnapshot, requestJson } from './apiClient'
import { arrayOf, decodeWire, invalidWire, isWireObject, queryPath, ref, resourcePath, wireRequest } from './wire'

const arrangements = `${apiV2}/arrangements`

function validateFrozenDay(daily: Record<string, unknown>) {
  const habitStats = daily.habits
  const habits = isWireObject(habitStats) && Array.isArray(habitStats.items)
    ? { ...habitStats, items: habitStats.items.map((item: unknown) => {
        // 冻结正文保存字段名，实时响应使用序列化别名。仅投影到现有校验，保留冻结原文。
        if (isWireObject(item) && !Object.hasOwn(item, 'createdAt') && Object.hasOwn(item, 'created_at_date')) {
          return { ...item, createdAt: item.created_at_date }
        }
        return item
      }) }
    : habitStats
  decodeWire<DailySummaryResource>({ ...daily, habits, source: 'live' }, ref('DailySummaryResource'))
}

function decodeSnapshot(value: unknown, day: string, maximum: 2 | 3): FrozenSnapshot {
  if (!isWireObject(value) || value.date !== day) return invalidWire()
  if (value.schema_version === 1) return readSnapshot(value, day)
  if (value.schema_version === 2) {
    const frozen = decodeWire<HistorySnapshotResourceV2>(value, ref('HistorySnapshotResourceV2'))
    return frozen.record.date === day ? frozen : invalidWire()
  }
  if (value.schema_version === 3 && maximum === 3) {
    const frozen = decodeWire<HistorySnapshotResourceV3>(value, ref('HistorySnapshotResourceV3'))
    const daily = frozen.daily_history
    if (frozen.record.date !== day || daily.date !== day || daily.source !== 'frozen') return invalidWire()
    validateFrozenDay(daily)
    return frozen
  }
  return invalidWire()
}

export const historyV14Api = {
  async getSnapshot(day: string, version: 2 | 3 = 3) {
    try {
      return decodeSnapshot(await requestJson<unknown>(resourcePath(snapshotPath(version), day), { expectedStatus: 200 }), day, version)
    } catch (error) {
      if (error instanceof ApiError && error.kind === 'missing') return null
      throw error
    }
  },
  async saveSnapshot(day: string, version: 2 | 3 = 3) {
    const value = await requestJson<unknown>(snapshotPath(version), {
      method: 'POST', body: { date: day }, expectedStatus: 201, replayOnBearerChallenge: false,
    })
    const result = decodeSnapshot(value, day, version)
    return result.schema_version === version ? result : invalidWire()
  },
  async dailySummary(day: string) {
    const result = await wireRequest<DailySummaryResource>(queryPath(`${apiV2}/daily-summary`, { date: day }), ref('DailySummaryResource'))
    return result.date === day ? result : invalidWire()
  },
  events: (startDate: string, endDate: string, filters: {
    subject_kind?: HistoryEventResource['subject_kind']; event_type?: string; cursor?: string; limit?: number
  } = {}) => wireRequest<HistoryEventsResource>(queryPath(`${apiV2}/history/events`, {
    start_date: startDate, end_date: endDate, ...filters,
  }), ref('HistoryEventsResource')),
  async arrangements(day: string) {
    const items = await wireRequest<ArrangementResource[]>(queryPath(arrangements, { date: day }), arrayOf(ref('ArrangementResource')))
    return items.every((item) => item.arrangement_date === day) ? items : invalidWire()
  },
  async arrangement(id: string) {
    const item = await wireRequest<ArrangementResource>(resourcePath(arrangements, id), ref('ArrangementResource'))
    return item.id === id ? item : invalidWire()
  },
  async editArrangement(id: string, changes: ArrangementEdit) {
    const item = await wireRequest<ArrangementResource>(resourcePath(arrangements, id), ref('ArrangementResource'), 'PATCH', changes)
    return item.id === id ? item : invalidWire()
  },
}
