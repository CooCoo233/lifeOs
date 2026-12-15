import { apiV2 } from '@/config/api'
import type { GeneratedOccurrences, GenerateOccurrences, Occurrence, TemplateEdit,
  TemplateEditResult, TemplateResource } from '@/types/recurrence'
import { readV2CreateReceipt, requestCreate, requestNoContent } from './apiClient'
import { arrayOf, decodeWire, field, invalidWire, nullable, ref, resourcePath, shape, wireRequest } from './wire'

const templates = `${apiV2}/task-templates`
const id = field('string')
const number = field('integer')
const date = { type: 'string', format: 'date' }
const occurrence = shape({
  task_id: id, template_id: id, slot_key: id, template_revision: number,
  rule_snapshot: field('object'), instance_overridden: field('boolean'), revision: number,
  life: { enum: ['not_started', 'in_progress', 'on_hold', 'archived'] },
  outcome: { enum: ['open', 'pending', 'completed', 'skipped'] },
  scheduled_date: nullable(date), due: nullable(date), completed_at: nullable(number), deleted_at: nullable(number),
  title: id, description: nullable(id), note: nullable(id), priority: { enum: ['high', 'medium', 'low'] },
})
const editResult = shape({
  template: ref('TemplateResource'), modified_task_ids: arrayOf(id), preserved_task_ids: arrayOf(id),
  modified_count: number, preserved_count: number, occurrence, effective_on: date,
}, ['occurrence', 'effective_on'])
const generated = shape({ occurrences: arrayOf(occurrence), created_task_ids: arrayOf(id) })
function readGenerated(value: unknown, templateId: string) {
  const result = decodeWire<GeneratedOccurrences>(value, generated)
  const ids = new Set(result.occurrences.map(item => item.task_id))
  return result.occurrences.every(item => item.template_id === templateId)
    && ids.size === result.occurrences.length
    && new Set(result.created_task_ids).size === result.created_task_ids.length
    && result.created_task_ids.every(taskId => ids.has(taskId)) ? result : invalidWire()
}

export const recurrenceApi = {
  list: () => wireRequest<TemplateResource[]>(templates, arrayOf(ref('TemplateResource'))),
  async get(templateId: string) {
    const result = await wireRequest<TemplateResource>(resourcePath(templates, templateId), ref('TemplateResource'))
    return result.id === templateId ? result : invalidWire()
  },
  async edit(templateId: string, body: TemplateEdit) {
    const result = await wireRequest<TemplateEditResult>(resourcePath(templates, templateId),
      body.state === undefined ? editResult : ref('TemplateResource'), 'PATCH', body)
    const template = 'template' in result ? result.template : result
    return template.id === templateId ? result : invalidWire()
  },
  remove: (templateId: string) => requestNoContent(resourcePath(templates, templateId), {
    method: 'DELETE', replayOnBearerChallenge: false,
  }),
  async occurrences(templateId: string) {
    const result = await wireRequest<Occurrence[]>(`${resourcePath(templates, templateId)}/occurrences`, arrayOf(occurrence))
    return result.every((item) => item.template_id === templateId) ? result : invalidWire()
  },
  generate: (templateId: string, body: GenerateOccurrences, key: string) => requestCreate(
    `${resourcePath(templates, templateId)}/occurrences`, { replayOnBearerChallenge: false }, body, key,
    value => readGenerated(value, templateId), 200,
  ),
  generatedReceipt: (templateId: string, key: string) => readV2CreateReceipt(key, value => readGenerated(value, templateId)),
}
