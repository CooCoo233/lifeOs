import { apiV2 } from '@/config/api'
import type { EntityKind, PurgeReceipt, PurgeRequest, RecycleItem, RestoreRequest } from '@/types/recycleBin'
import { requestNoContent } from './apiClient'
import { arrayOf, decodeWire, field, invalidWire, nullable, resourcePath, shape, wireRequest } from './wire'

const bin = `${apiV2}/recycle-bin`
const id = field('string')
const number = field('integer')
const flag = field('boolean')
export const entityKinds = ['goals', 'milestones', 'plans', 'phases', 'tasks', 'habits',
  'task-templates', 'occurrences', 'arrangements', 'legacy-plans'] as const
const entityKind = { enum: [...entityKinds] }
const item = shape({
  id, kind: entityKind, name: id, revision: number, deleted_at: nullable(number),
  eligible_at: nullable({ type: 'string', format: 'date-time' }),
  can_purge: flag, can_soft_delete: flag, can_restore: flag, name_conflict: flag, blockers: arrayOf(id),
  references: arrayOf(shape({ type: id, count: number, field: id }, ['field'])),
  restore_warnings: arrayOf(shape({ type: id, id, state: { const: 'in_recycle_bin' } })),
})
export const purgeReceiptSchema = shape({
  operation_id: id, kind: entityKind, id, purged: { const: true }, occurrence: field('object'),
}, ['occurrence'])

export function decodeRestoreReceipt(value: unknown, kind: EntityKind, key: string, body: RestoreRequest) {
  const schema = kind === 'tasks' || kind === 'occurrences'
    ? shape({ event_id: id, task_revision: number })
    : kind === 'habits' ? shape({ habit_id: id, revision: number }) : shape({ id, revision: number })
  const receipt = decodeWire<Record<string, unknown>>(value, schema)
  const matches = kind === 'tasks' || kind === 'occurrences'
    ? receipt.event_id === body.operation_id && receipt.task_revision === body.expected_revision + 1
    : (receipt.habit_id ?? receipt.id) === key && receipt.revision === body.expected_revision + 1
  return matches ? { operation_id: body.operation_id } : invalidWire()
}

export const recycleBinApi = {
  list: () => wireRequest<RecycleItem[]>(bin, arrayOf(item)),
  async impact(kind: EntityKind, key: string) {
    const result = await wireRequest<RecycleItem>(`${resourcePath(`${apiV2}/${kind}`, key)}/delete-impact`, item)
    return result.id === key && result.kind === kind ? result : invalidWire()
  },
  remove: (kind: EntityKind, key: string) =>
    requestNoContent(resourcePath(`${apiV2}/${kind}`, key), { method: 'DELETE', replayOnBearerChallenge: false }),
  restore: (kind: EntityKind, key: string, body: RestoreRequest) => requestNoContent(`${resourcePath(`${bin}/${kind}`, key)}/restore`,
    { method: 'POST', body, replayOnBearerChallenge: false }),
  async purge(kind: EntityKind, key: string, body: PurgeRequest) {
    const result = await wireRequest<PurgeReceipt>(`${resourcePath(`${bin}/${kind}`, key)}/purge`, purgeReceiptSchema, 'POST', body)
    return result.operation_id === body.operation_id && result.id === key && result.kind === kind ? result : invalidWire()
  },
}
