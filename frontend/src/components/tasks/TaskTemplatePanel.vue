<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import SectionCard from '@/components/common/SectionCard.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import EditConflictReview from '@/components/common/EditConflictReview.vue'
import { canWriteF3 } from '@/config/api'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { isOrderedFormDateRange, useFormSubmission, validateFormName } from '@/composables/useFormSubmission'
import { editFieldChanges, useEditConflict } from '@/composables/useEditConflict'
import { useAuthStore } from '@/stores/auth'
import { useVersionedWorkspace, useWorkspaceQuery, workspaceError } from '@/stores/versionedWorkspace'
import type { Occurrence, TemplateEdit, TemplateResource } from '@/types/recurrence'
import { isValidDateString, businessDate } from '@/utils/date'

const workspace = useVersionedWorkspace()
const auth = useAuthStore()
const props = defineProps<{ directlyOpen?: boolean }>()
const expanded = ref(Boolean(props.directlyOpen))
const id = ref('')
const catalog = useWorkspaceQuery(() => expanded.value ? 'catalog' : '', workspace.templates)
const template = useWorkspaceQuery(() => id.value, () => workspace.template(id.value))
const occurrences = useWorkspaceQuery(() => id.value, () => workspace.occurrences(id.value))
const rows = computed(() => occurrences.data.value?.filter(item => item.deleted_at == null))
const frequencyLabels = { daily: '每天', weekly: '每周', monthly: '每月', yearly: '每年' }
const stateLabels = { active: '运行中', paused: '已暂停', archived: '已归档' }
const { busy, run } = useFormSubmission(() => `${auth.sessionId}:${id.value}`)
const status = ref('')
const error = ref('')
const feedback = useFormFieldFeedback<'boundary' | 'title' | 'anchor' | 'cutoff'>()
const { id: fieldId, errors } = feedback
const generationFeedback = useFormFieldFeedback<'start' | 'end'>()
const { id: generationId, errors: generationErrors } = generationFeedback
const errorId = fieldId('title') + '-error'
const shownError = computed(() => [...new Set([...Object.values(errors.value), ...Object.values(generationErrors.value)])].join(' ') || error.value)
const review = ref(false)
const expiredGeneration = ref(false)
const editing = ref<TemplateResource>()
const latest = ref<TemplateResource>()
const boundaryBase = ref<Occurrence>()
const latestBoundary = ref<Occurrence>()
const occurrence = ref('')
const draft = reactive({
  scope: 'future' as TemplateEdit['scope'], title: '', frequency: 'daily' as TemplateResource['frequency'],
  anchor: '', end: '', boundary: '',
})
const start = ref(businessDate())
const end = ref(businessDate())
const selected = computed(() => rows.value?.find(row => row.task_id === draft.boundary))
function editFields(row: TemplateResource, item?: Occurrence): typeof draft {
  // Scope and boundary select the operation and stay fixed during a review.
  if (draft.scope === 'current') return { ...draft, title: item?.title ?? row.title }
  return { ...draft, title: row.title, frequency: row.frequency, anchor: row.anchor_date, end: row.end_date ?? '' }
}
const conflict = useEditConflict(() => editing.value && editFields(editing.value, boundaryBase.value), draft,
  () => latest.value && editFields(latest.value, latestBoundary.value))
function formatConflict(field: string, value: string | number | null) {
  if (field === 'frequency' && typeof value === 'string' && Object.hasOwn(frequencyLabels, value)) {
    return frequencyLabels[value as keyof typeof frequencyLabels]
  }
  return value === '' || value === null ? '未设置' : String(value)
}
watch([id, () => auth.sessionId], () => {
  editing.value = undefined
  latest.value = undefined
  boundaryBase.value = undefined
  latestBoundary.value = undefined
  status.value = ''
  error.value = ''
  feedback.reset()
  generationFeedback.reset()
  review.value = false
  expiredGeneration.value = false
})

function beginEdit() {
  const row = template.data.value
  if (!canWriteF3 || !row) return
  editing.value = row
  boundaryBase.value = undefined
  feedback.reset()
  review.value = false
  draft.scope = 'future'
  draft.boundary = ''
  draft.title = row.title
  draft.frequency = row.frequency
  draft.anchor = row.anchor_date
  draft.end = row.end_date ?? ''
}

function selectBoundary() {
  feedback.clear('boundary')
  const item = selected.value
  boundaryBase.value = draft.scope === 'current' ? item : undefined
  if (draft.scope === 'current' && item) draft.title = item.title
}

async function readLatest(isCurrent: () => boolean, observed?: TemplateResource) {
  const currentBoundary = editing.value && draft.scope === 'current' ? boundaryBase.value?.task_id : undefined
  const [row, instances] = await Promise.all([
    observed ?? workspace.template(id.value), currentBoundary ? workspace.occurrences(id.value) : undefined,
  ])
  if (!isCurrent()) return
  const item = instances?.find(item => item.task_id === currentBoundary && item.deleted_at == null)
  if (currentBoundary && !item) {
    error.value = '所选执行已不存在。草稿已保留，可以取消编辑后重新选择。'
    return
  }
  latestBoundary.value = item
  latest.value = row
}

function reread() {
  void run(async isCurrent => {
    try { await readLatest(isCurrent) }
    catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

function acceptLatest(choice?: 'mine' | 'server') {
  if (!latest.value || (editing.value && !conflict.apply(choice))) return
  if (editing.value) editing.value = latest.value
  boundaryBase.value = latestBoundary.value
  latest.value = undefined
  latestBoundary.value = undefined
  review.value = false
  status.value = ''
  error.value = ''
}

async function save(body: TemplateEdit) {
  if (!canWriteF3 || !id.value || busy.value || review.value) return
  await run(async (isCurrent) => {
    status.value = ''
    error.value = ''
    try {
      const result = await workspace.editTemplate(id.value, body)
      if (!isCurrent()) return
      if (result.kind === 'confirmed') {
        editing.value = undefined
        status.value = 'template' in result.value
          ? `已更新 ${result.value.modified_count} 条执行，保留 ${result.value.preserved_count} 条。`
          : `模板${stateLabels[result.value.state]}。`
      } else {
        error.value = workspaceError(result.error)
        if (result.kind === 'unconfirmed') {
          review.value = true
          latest.value = undefined
          latestBoundary.value = undefined
          status.value = '已保留输入，请核对当前模板与执行记录。'
          if (result.observed) await readLatest(isCurrent, result.observed)
        }
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

function saveDraft() {
  const current = editing.value
  if (!current) return
  const invalidTitle = validateFormName(draft.title, '周期标题')
  const item = draft.scope === 'current' ? boundaryBase.value : selected.value
  const invalidBoundary = draft.scope !== 'future' && !item
  const usesDates = draft.scope !== 'current'
  const invalidAnchor = usesDates && (feedback.isInputInvalid('anchor') || !isValidDateString(draft.anchor))
  const invalidCutoff = usesDates && (feedback.isInputInvalid('cutoff') || (draft.end && !isValidDateString(draft.end)))
  const reversed = usesDates && !invalidAnchor && !invalidCutoff && draft.end && draft.end < draft.anchor
  if (invalidBoundary || invalidTitle || invalidAnchor || invalidCutoff || reversed) {
    error.value = ''
    feedback.show({
      ...(invalidBoundary && { boundary: '请选择执行。' }),
      ...(invalidTitle && { title: invalidTitle }),
      ...(invalidAnchor && { anchor: '请选择锚点日期。' }),
      ...(invalidCutoff ? { cutoff: '请选择有效的截止生成日。' } : reversed ? { cutoff: '结束日不能早于锚点' } : {}),
    })
    return
  }
  feedback.reset()
  const fields = editFieldChanges(editFields(current, boundaryBase.value), draft)
  if (!Object.keys(fields).length) { editing.value = undefined; return }
  if (draft.scope === 'current' && item) {
    void save({
      scope: draft.scope, expected_revision: current.revision, boundary_task_id: item.task_id,
      expected_task_revision: item.revision, title: fields.title,
    })
  } else {
    void save({
      scope: draft.scope, expected_revision: current.revision,
      ...(draft.scope === 'current_and_generated_unfinished' ? { boundary_task_id: item?.task_id } : {}),
      title: fields.title, frequency: fields.frequency, anchor_date: fields.anchor, end_date: fields.end === '' ? null : fields.end,
    })
  }
}

async function generate() {
  if (!canWriteF3 || busy.value || review.value || expiredGeneration.value || template.data.value?.state !== 'active') return
  const invalidStart = generationFeedback.isInputInvalid('start') || !isValidDateString(start.value)
  const invalidEnd = generationFeedback.isInputInvalid('end') || !isValidDateString(end.value)
    || (!invalidStart && !isOrderedFormDateRange(start.value, end.value))
  if (invalidStart || invalidEnd) {
    const message = '请选择有效日期，且生成止日不能早于起日。'
    error.value = ''
    generationFeedback.show({ ...(invalidStart && { start: message }), ...(invalidEnd && { end: message }) })
    return
  }
  generationFeedback.reset()
  await run(async (isCurrent) => {
    status.value = ''
    error.value = ''
    try {
      const result = await workspace.generateOccurrences(id.value, { start_date: start.value, end_date: end.value })
      if (!isCurrent()) return
      if (result.kind === 'confirmed') status.value = `本次生成 ${result.value.created_task_ids.length} 条执行。`
      else {
        error.value = workspaceError(result.error)
        if (result.kind === 'unconfirmed') {
          expiredGeneration.value = Boolean(result.expired)
          status.value = '原提交尚未确认，已保留生成日期，请核对执行列表。'
        }
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

async function acknowledgeExpiry() {
  if (!expiredGeneration.value) return
  await run(async (isCurrent) => {
    try {
      if (!await workspace.acknowledgeOccurrenceExpiry(id.value) || !isCurrent()) return
      expiredGeneration.value = false
      status.value = ''
      error.value = ''
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}
</script>

<template>
  <SectionCard title="周期任务">
    <button v-if="!expanded" type="button" @click="expanded = true">查看周期模板</button>
    <DataLoadNotice v-else-if="!catalog.data.value" :error="catalog.error.value" loading-text="正在读取周期模板"
      @retry="catalog.retry()" />
    <p v-else-if="!catalog.data.value.length">暂无周期模板。</p>
    <BaseSelect v-else show-label v-model="id" label="周期模板" :disabled="busy" :options="[
        { value: '', label: '请选择模板' }, ...catalog.data.value.map(row => ({ value: row.id, label: row.title })),
      ]" />
    <template v-if="id">
      <DataLoadNotice v-if="!template.data.value" :error="template.error.value" loading-text="正在读取模板详情"
        @retry="template.retry()" />
      <template v-else>
        <p>{{ stateLabels[template.data.value.state] }} · {{ frequencyLabels[template.data.value.frequency] }} · 锚点 {{ template.data.value.anchor_date }}</p>
        <div v-if="canWriteF3 && template.data.value.state !== 'archived'" class="template-controls">
          <button type="button" :disabled="busy || review" @click="beginEdit">编辑周期规则</button>
          <button type="button" :disabled="busy || review" @click="save({
            scope: 'future', expected_revision: template.data.value.revision,
            state: template.data.value.state === 'active' ? 'paused' : 'active',
          })">{{ template.data.value.state === 'active' ? '暂停模板' : '恢复模板' }}</button>
        </div>
        <form v-if="canWriteF3 && editing" class="template-form" novalidate @submit.prevent="saveDraft">
          <BaseSelect show-label v-model="draft.scope" label="修改范围" :disabled="busy || review" :options="[
              { value: 'future', label: '仅影响未来' },
              { value: 'current_and_generated_unfinished', label: '从指定执行起同步可编辑的未来执行' },
              { value: 'current', label: '只修改这一次' },
            ]" @update:model-value="feedback.reset(); draft.title = editing.title; selectBoundary()" />
          <BaseSelect v-if="draft.scope !== 'future'" :id="fieldId('boundary')" show-label v-model="draft.boundary" label="指定执行" required
            :disabled="busy || review" :invalid="Boolean(errors.boundary)" :described-by="errors.boundary ? errorId : undefined" :options="[
              { value: '', label: '请选择执行' },
              ...(rows ?? []).map(item => ({ value: item.task_id, label: `${item.scheduled_date ?? '未排日期'} · ${item.title}` })),
            ]" @update:model-value="selectBoundary" />
          <label>周期标题
            <input :id="fieldId('title')" v-model="draft.title" required maxlength="40" :disabled="busy || review" :aria-invalid="Boolean(errors.title)"
              :aria-describedby="errors.title ? errorId : undefined"
              @input="!validateFormName(($event.target as HTMLInputElement).value, '周期标题') && feedback.clear('title')" />
          </label>
          <template v-if="draft.scope !== 'current'">
            <BaseSelect show-label v-model="draft.frequency" label="频率" :disabled="busy || review" :options="Object.entries(frequencyLabels).map(([value, label]) => ({ value, label }))" />
            <BaseDatePicker :id="fieldId('anchor')" v-model="draft.anchor" label="锚点日期" required :disabled="busy || review"
              :invalid="Boolean(errors.anchor)" :described-by="errors.anchor ? errorId : undefined"
              @input-validity="feedback.inputValidity('anchor', $event)" />
            <BaseDatePicker :id="fieldId('cutoff')" v-model="draft.end" label="截止生成日" :disabled="busy || review"
              :invalid="Boolean(errors.cutoff)" :described-by="errors.cutoff ? errorId : undefined"
              @input-validity="feedback.inputValidity('cutoff', $event)" />
          </template>
          <button type="submit" :disabled="busy || review">保存周期规则</button>
          <button type="button" :disabled="busy" @click="editing = undefined; feedback.reset()">取消编辑</button>
        </form>
        <div v-if="review">
          <template v-if="latest">
            <p>最新周期规则「{{ latest.title }}」 · {{ frequencyLabels[latest.frequency] }} · {{ latest.anchor_date }}{{ latest.end_date ? ' 至 ' + latest.end_date : '' }}</p>
            <EditConflictReview :conflicts="conflict.conflicts.value" :labels="{
              title: '周期标题', frequency: '频率', anchor: '锚点日期', end: '截止生成日',
            }" :format="formatConflict" continue-text="核对后使用最新版本" @accept="acceptLatest" />
          </template>
          <button v-else type="button" :disabled="busy" @click="reread">读取最新版本</button>
        </div>
        <form v-if="canWriteF3 && template.data.value.state === 'active'" class="template-controls" @submit.prevent="generate">
          <BaseDatePicker :id="generationId('start')" v-model="start" label="生成起日" required
            :invalid="Boolean(generationErrors.start)" :described-by="generationErrors.start ? errorId : undefined"
            @input-validity="generationFeedback.inputValidity('start', $event)" />
          <BaseDatePicker :id="generationId('end')" v-model="end" label="生成止日" required :min="start"
            :invalid="Boolean(generationErrors.end)" :described-by="generationErrors.end ? errorId : undefined"
            @input-validity="generationFeedback.inputValidity('end', $event)" />
          <button type="submit" :disabled="busy || review || expiredGeneration">生成该模板的执行</button>
          <button v-if="expiredGeneration" type="button" :disabled="busy" @click="acknowledgeExpiry">已核对，结束原提交</button>
        </form>
      </template>
      <DataLoadNotice v-if="!rows" :error="occurrences.error.value" loading-text="正在读取周期执行"
        @retry="occurrences.retry()" />
      <p v-else-if="!rows.length">暂无周期执行。</p>
      <ul v-else aria-label="周期执行">
        <li v-for="item in rows" :key="item.task_id" :data-slot="item.slot_key">
          <RouterLink :to="{ name: 'task-detail', params: { id: item.task_id } }">{{ item.title }}</RouterLink>
          · {{ item.scheduled_date ?? '未排日期' }}
          <span v-if="item.outcome === 'completed'"> · 已完成</span>
          <span v-if="item.instance_overridden"> · 已单独修改</span>
        </li>
      </ul>
    </template>
    <p v-if="status" role="status">{{ status }}</p>
    <p v-if="shownError" :id="errorId" role="alert">{{ shownError }}</p>
  </SectionCard>
</template>

<style scoped>
.template-controls { display: flex; flex-wrap: wrap; gap: 10px; margin-block: 14px; align-items: end; }
.template-form { display: grid; gap: 14px; padding: 18px; border: 1px solid var(--color-line-soft); border-radius: 16px; background: var(--color-surface-2); }
.template-form label { display: grid; gap: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 600; }
.template-form input {
  width: 100%; min-width: 0; max-width: 100%; min-height: 40px; padding: 8px 12px;
  color: var(--color-text); background: var(--color-surface);
  border: 1px solid var(--color-line); border-radius: var(--radius-md); font: inherit;
}
.template-form input:focus { border-color: var(--color-primary); box-shadow: 0 0 0 3px rgba(var(--color-primary-rgb), .12); outline: none; }
.template-form input[aria-invalid="true"] { border-color: var(--color-danger); }
button {
  min-height: 38px; padding: 7px 18px; border: 1px solid var(--color-line); border-radius: var(--radius-pill);
  background: var(--color-surface); color: var(--color-text); font-weight: 600; cursor: pointer;
  transition: background-color var(--motion-fast) var(--motion-ease), border-color var(--motion-fast) var(--motion-ease);
}
button:hover:not(:disabled) { border-color: var(--color-primary-border); background: var(--color-primary-soft); color: var(--color-primary-deep); }
button[type="submit"] { border-color: var(--color-primary); background: var(--color-primary); color: var(--color-on-primary); }
button:disabled { opacity: .6; cursor: default; }
ul { display: grid; gap: 8px; margin: 12px 0 0; padding: 0; list-style: none; }
li {
  padding: 10px 14px; border: 1px solid var(--color-line-soft); border-radius: var(--radius-md);
  background: var(--color-surface-2); color: var(--color-text-secondary); overflow-wrap: anywhere;
}
li a { color: var(--color-primary-deep); font-weight: 650; }
p { color: var(--color-text-secondary); }
[role="alert"] { color: var(--color-danger-deep); }
[role="status"] { color: var(--color-primary-deep); }
</style>
