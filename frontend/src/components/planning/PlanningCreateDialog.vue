<script setup lang="ts">
import { Button, Input } from 'ant-design-vue'
import { computed, nextTick, reactive, ref, useId, watch } from 'vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import { useFormSubmission, validateFormName } from '@/composables/useFormSubmission'
import { usePlanningFieldFeedback } from '@/composables/usePlanningFieldFeedback'
import { useAuthStore } from '@/stores/auth'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useWorkspaceQuery, workspaceError } from '@/stores/versionedWorkspace'
import type { GoalCreate, MilestoneCreate, PhaseCreate, ProjectPlanCreate } from '@/types/planning'
import { ApiError } from '@/utils/apiClient'
import { businessDate } from '@/utils/date'
import DraftNotice from '@/components/common/DraftNotice.vue'
import { clearDraft, loadDraft, saveDraft } from '@/utils/localDraft'

const props = withDefaults(defineProps<{
  kind?: 'goal' | 'milestone' | 'plan' | 'phase'
  parent?: { id: string; name: string; life: string }
}>(), { kind: 'goal' })
const emit = defineEmits<{ created: [id: string, defaultPhaseId?: string] }>()
const auth = useAuthStore()
const goals = useGoalsStore()
const plans = useLongTermPlansStore()
const milestone = computed(() => props.kind === 'milestone')
const plan = computed(() => props.kind === 'plan')
const phase = computed(() => props.kind === 'phase')
const child = computed(() => milestone.value || phase.value)
const needsStart = computed(() => plan.value || phase.value)
const creation = computed(() => {
  if (plan.value) return plans.creation
  if (phase.value && props.parent) return plans.phaseCreation(props.parent.id)
  return milestone.value && props.parent ? goals.milestoneCreation(props.parent.id) : goals.creation
})
const captions = {
  goal: { title: '新建目标', submit: '创建目标', name: '目标名称', sample: '例如：完成作品集迭代' },
  milestone: { title: '新建里程碑', submit: '创建里程碑', name: '里程碑名称', sample: '例如：完成页面初稿' },
  plan: { title: '新建长期计划', submit: '创建计划', name: '长期计划名称', sample: '例如：十一月学习计划' },
  phase: { title: '新建计划阶段', submit: '创建阶段', name: '阶段名称', sample: '例如：发布检查' },
} as const
const caption = computed(() => captions[props.kind])
const intro = computed(() => {
  if (milestone.value) return '所属目标　' + props.parent?.name
  if (phase.value) return '所属计划　' + props.parent?.name
  if (plan.value) return advanced.value ? '可补充结束日期、描述和分类，也可启用阶段管理。' : '类型和开始日期已填写，可按需修改。'
  return advanced.value ? '日期、类型和分类可按需设置。' : '默认长期目标。开始日期使用北京时间当天。'
})
const archived = computed(() => props.parent?.life === 'archived')
const open = ref(false)
const advanced = ref(false)
const error = ref('')
const feedback = usePlanningFieldFeedback()
const { errors, id: fieldId } = feedback
const nameError = computed(() => errors.value.name ?? '')
const visibleError = computed(() => error.value || [errors.value.start, errors.value.end, errors.value.description].filter(Boolean).join(' '))
const pending = ref<ReturnType<typeof goals.creation.pending>>()
const confirmed = ref<{ id: string; defaultPhaseId?: string }>()
const canReplay = ref(false)
const archivedNotice = ref<HTMLElement>()
let trigger: HTMLElement | undefined
const freshDraft = () => ({ name: '', start: needsStart.value ? businessDate() : '', end: '',
  timeType: 'long' as NonNullable<GoalCreate['time_type']>, planKind: 'ongoing' as ProjectPlanCreate['kind'],
  category: '', description: '', enablePhases: false })
const draft = reactive(freshDraft())
function validateDates() {
  return feedback.dateErrors(draft.start, draft.end, {
    startRequired: needsStart.value,
    orderedFrom: milestone.value ? undefined : draft.start || (pending.value ? undefined : businessDate()),
    endLabel: milestone.value ? '预计完成日期' : needsStart.value ? '结束日期' : '目标日期',
  })
}
watch(() => [draft.start, draft.end], () => feedback.refreshDates(validateDates))
const draftKey = computed(() => `planning:create:${props.kind}:${props.parent?.id ?? ''}`)
const draftRestored = ref(false)
let submitted = false
watch(() => ({ ...draft, advanced: advanced.value }), (v) => { if (open.value && !submitted) saveDraft(draftKey.value, v) }, { deep: true })
function discardDraft() { clearDraft(draftKey.value); draftRestored.value = false; Object.assign(draft, freshDraft()); advanced.value = false }
const scope = () => [auth.sessionId, props.kind, props.parent?.id].join(':')
const { busy, run } = useFormSubmission(scope)
const uid = useId()
const categories = useWorkspaceQuery(() => open.value && advanced.value && !child.value ? 'categories' : '', plans.categories)
const categoryOptions = computed(() => [{ value: '', label: '未设置' },
  ...(categories.data.value ?? []).map(row => ({ value: row.id, label: row.name }))])
const recoveryMessage = computed(() => {
  if (pending.value?.block === 'conflict') return '上次提交的结果对不上，请查看列表确认。'
  if (pending.value?.block === 'expired') return '原提交已超过查回期限。请先核对列表。'
  if (pending.value?.block === 'unsupported') return '服务未确认支持安全重试，可以查询原结果。'
  return canReplay.value ? '暂未查到结果。可以使用原内容重试。' : '请先查询本次创建结果。'
})

function syncPending() {
  if (child.value && !props.parent) return
  try { pending.value = creation.value.pending() }
  catch (failure) { error.value = workspaceError(failure) }
}
function show(event?: MouseEvent) {
  if (busy.value || confirmed.value || (child.value && !props.parent)) return
  syncPending()
  if (archived.value && !pending.value) return
  trigger = event?.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  if (needsStart.value && !draft.name && !draft.description && !draft.end && !advanced.value) {
    draft.start = pending.value?.date ?? businessDate()
  }
  const savedDraft = loadDraft<ReturnType<typeof freshDraft> & { advanced?: boolean }>(draftKey.value)
  draftRestored.value = Boolean(savedDraft && (savedDraft.name || savedDraft.description))
  if (draftRestored.value && savedDraft) { const { advanced: adv, ...rest } = savedDraft; Object.assign(draft, rest); advanced.value = Boolean(adv) }
  open.value = true
  void nextTick(() => document.getElementById(fieldId('name'))?.focus())
}
function close() { if (!busy.value) open.value = false }
defineExpose({ show })
function closed() {
  if (open.value) return
  const focus = trigger?.isConnected ? trigger : archivedNotice.value
  trigger = undefined
  if (!confirmed.value && focus) void nextTick(() => focus.focus({ preventScroll: true }))
  if (pending.value) return
  Object.assign(draft, freshDraft())
  advanced.value = false
  submitted = false
  error.value = ''
  feedback.reset()
  if (confirmed.value) {
    const { id, defaultPhaseId } = confirmed.value
    confirmed.value = undefined
    emit('created', id, defaultPhaseId)
  }
}
watch(scope, () => {
  open.value = false
  trigger = undefined
  pending.value = undefined
  confirmed.value = undefined
  canReplay.value = false
  closed()
  if (auth.sessionId) syncPending()
}, { flush: 'sync' })
syncPending()

async function handleWrite(write: () => ReturnType<typeof creation.value.check>, checking = false) {
  await run(async (isCurrent) => {
    error.value = ''
    try {
      const result = await write()
      if (!isCurrent()) return
      if (result.kind === 'confirmed') {
        pending.value = undefined
        submitted = true; clearDraft(draftKey.value); draftRestored.value = false
        confirmed.value = { id: result.value.id,
          defaultPhaseId: 'default_phase_id' in result.value ? result.value.default_phase_id ?? undefined : undefined }
        open.value = false
        return
      }
      canReplay.value = checking && result.kind === 'unconfirmed' && result.error instanceof ApiError
        && result.error.status === 404 && result.error.detail === '创建收据不存在'
      syncPending()
      if (result.kind === 'rejected' && result.error instanceof ApiError && result.error.status === 422
        && result.error.detail === '结束日期不能早于开始日期') {
        if (!child.value) advanced.value = true
        feedback.show({ end: (needsStart.value ? '结束日期' : '目标日期') + '不得早于开始日期。' })
        return
      }
      if (!canReplay.value) error.value = workspaceError(result.error)
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

function submit() {
  // The server also trims Python's extra edge whitespace before applying its name constraint.
  if (archived.value || (child.value && !props.parent)) return
  const name = draft.name.replace(/^[\s\u001c-\u001f\u0085]+|[\s\u001c-\u001f\u0085]+$/gu, '')
  const invalidName = validateFormName(name, caption.value.name)
  const invalidDescription = [...draft.description].length > 60 || draft.description.includes('\0')
  const dates = validateDates()
  const next = {
    ...(invalidName && { name: invalidName }), ...dates,
    ...(invalidDescription && { description: '描述须为 60 个有效字符以内。' }),
  }
  if (Object.keys(next).length) {
    if (!child.value && (dates.end || (!plan.value && dates.start) || invalidDescription)) advanced.value = true
    error.value = ''
    feedback.show(next)
    return
  }
  if (milestone.value && props.parent) {
    const body: MilestoneCreate = { name, ...(draft.description && { description: draft.description }),
      ...(draft.end && { expected_on: draft.end }) }
    const child = goals.milestoneCreation(props.parent.id)
    void handleWrite(() => child.submit(body))
    return
  }
  if (plan.value) {
    const body: ProjectPlanCreate = { name, kind: draft.planKind, start_date: draft.start,
      ...(draft.end && { end_date: draft.end }), ...(draft.description && { description: draft.description }),
      ...(draft.category && { category_id: draft.category }), ...(draft.enablePhases && { enable_phases: true }) }
    void handleWrite(() => plans.creation.submit(body))
    return
  }
  if (phase.value && props.parent) {
    const body: PhaseCreate = { name, start_date: draft.start, ...(draft.end && { end_date: draft.end }) }
    const scoped = plans.phaseCreation(props.parent.id)
    void handleWrite(() => scoped.submit(body))
    return
  }
  const body: GoalCreate = { name, ...(draft.description && { description: draft.description }),
    ...(draft.timeType !== 'long' && { time_type: draft.timeType }), ...(draft.start && { start_date: draft.start }),
    ...(draft.end && { target_date: draft.end }), ...(draft.category && { category_id: draft.category }) }
  void handleWrite(() => goals.creation.submit(body))
}

async function finishExpired() {
  await run(async (isCurrent) => {
    try {
      if (await creation.value.acknowledgeExpiry() && isCurrent()) {
        syncPending()
        error.value = ''
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}
</script>

<template>
  <template v-if="archived">
    <span ref="archivedNotice" class="planning-create__archived" tabindex="-1">恢复后可新建</span>
    <Button v-if="pending" @click="show">查询本次创建</Button>
  </template>
  <Button v-else type="primary" @click="show">{{ plan ? '新建计划' : phase ? '新建阶段' : caption.title }}</Button>
  <BaseModal :open="open" :title="caption.title" :width="advanced && !child ? 584 : 480" :mask-closable="!busy"
    :closable="!busy" :keyboard="!busy" body-max-height="min(76dvh, 685px)"
    @update:open="!$event && close()" @after-close="closed">
    <EditorFormCard :title="caption.title" class="planning-create"
      :class="{ 'planning-create--expanded': advanced && !child }" embedded stacked novalidate
      :submit-text="busy ? '创建中…' : canReplay ? '用原内容重试' : caption.submit"
      :disabled="busy || archived || Boolean(pending?.block || (pending && !canReplay))" :cancel-disabled="busy"
      :error="visibleError" :error-id="uid + '-error'" @submit="submit" @cancel="close">
      <DraftNotice :show="draftRestored" @discard="discardDraft" />
      <p class="planning-create__intro">{{ intro }}</p>
      <div v-if="pending" class="planning-create__recovery" role="status">
        <strong>结果待核对</strong>
        <p>{{ recoveryMessage }}</p>
        <Button v-if="pending.block === 'expired'" :disabled="busy" @click="finishExpired">已核对，结束原提交</Button>
        <Button v-else-if="pending.block !== 'conflict'" :disabled="busy"
          @click="handleWrite(creation.check, true)">查询本次创建</Button>
      </div>
      <label class="planning-create__field">
        <span class="planning-create__name-label">
          <strong>{{ caption.name }} <span aria-hidden="true">*</span></strong>
          <small :class="{ 'planning-create__invalid': nameError && draft.name.trim() }">
            {{ (nameError && draft.name.trim()) ? nameError : '最多 40 个字符' }}
          </small>
        </span>
        <Input :id="fieldId('name')" v-model:value="draft.name" required :aria-label="caption.name" :disabled="busy"
          :placeholder="nameError || caption.sample" :status="nameError ? 'error' : undefined"
          :aria-invalid="Boolean(nameError)" :aria-describedby="nameError ? uid + '-name-error' : undefined"
          @update:value="!validateFormName($event, caption.name) && feedback.clear('name')" />
        <span v-if="nameError" :id="uid + '-name-error'" class="planning-create__sr" role="alert">{{ nameError }}</span>
      </label>
      <template v-if="milestone">
        <label class="planning-create__field">
          <strong>描述（选填，最多 60 个字符）</strong>
          <Input :id="fieldId('description')" v-model:value="draft.description" :disabled="busy" placeholder="补充里程碑说明"
            :status="errors.description ? 'error' : undefined" :aria-invalid="Boolean(errors.description)"
            :aria-describedby="errors.description ? uid + '-error' : undefined" @input="feedback.clear('description')" />
        </label>
        <BaseDatePicker :id="fieldId('end')" v-model="draft.end" label="预计完成日期（选填）" placeholder="未设置" :disabled="busy"
          :invalid="Boolean(errors.end)" :described-by="errors.end ? uid + '-error' : undefined"
          @input-validity="feedback.dateInput('end', $event, validateDates)" />
      </template>
      <div v-if="needsStart" class="planning-create__grid">
        <BaseSelect v-if="plan" v-model="draft.planKind" show-label label="计划类型" :disabled="busy"
          :options="[{value:'ongoing',label:'持续型'},{value:'staged',label:'分阶段'},{value:'temporary',label:'临时'}]" />
        <BaseDatePicker :id="fieldId('start')" v-model="draft.start" label="开始日期" today-label="今天（北京时间）" required
          :disabled="busy" :invalid="Boolean(errors.start)" :described-by="errors.start ? uid + '-error' : undefined"
          @input-validity="feedback.dateInput('start', $event, validateDates)" />
        <BaseDatePicker v-if="phase" :id="fieldId('end')" v-model="draft.end" label="结束日期（选填）"
          placeholder="未设置" :disabled="busy" :invalid="Boolean(errors.end)" :described-by="errors.end ? uid + '-error' : undefined"
          @input-validity="feedback.dateInput('end', $event, validateDates)" />
      </div>
      <p v-if="phase" class="planning-create__hint">新阶段默认添加到本计划的阶段列表末尾。</p>
      <button v-if="!child" class="planning-create__advanced" type="button" :aria-expanded="advanced"
        :aria-controls="uid + '-options'" @click="advanced = !advanced">
        {{ advanced ? '收起更多设置' : '更多设置' }} <span aria-hidden="true">{{ advanced ? '▴' : '▾' }}</span>
      </button>
      <Transition name="disclosure">
        <div v-if="!child" v-show="advanced" :id="uid + '-options'" class="motion-disclosure" :inert="!advanced">
          <div class="motion-disclosure__content planning-create__grid">
            <BaseDatePicker v-if="!plan" :id="fieldId('start')" v-model="draft.start" label="开始日期" placeholder="默认今天（北京时间）" :disabled="busy"
              :invalid="Boolean(errors.start)" :described-by="errors.start ? uid + '-error' : undefined"
              @input-validity="feedback.dateInput('start', $event, validateDates)" />
            <BaseDatePicker :id="fieldId('end')" v-model="draft.end" :label="plan ? '结束日期（选填）' : '目标日期'"
              placeholder="未设置" :disabled="busy"
              :invalid="Boolean(errors.end)" :described-by="errors.end ? uid + '-error' : undefined"
              @input-validity="feedback.dateInput('end', $event, validateDates)" />
            <BaseSelect v-if="!plan" v-model="draft.timeType" show-label label="目标类型" :disabled="busy"
              :options="[{value:'long',label:'长期目标'},{value:'short',label:'短期目标'},{value:'custom',label:'自定义'}]" />
            <BaseSelect v-model="draft.category" show-label label="分类（选填）" :disabled="busy || !categories.data.value" :options="categoryOptions" />
            <p v-if="categories.error.value" class="planning-create__wide">分类暂时无法读取。<Button type="link" @click="categories.retry()">重新读取</Button></p>
            <label class="planning-create__field planning-create__wide">
              <strong>描述（选填，最多 60 个字符）</strong>
              <Input :id="fieldId('description')" v-model:value="draft.description" :disabled="busy" :placeholder="plan ? '补充计划说明' : '补充目标说明'"
                :status="errors.description ? 'error' : undefined" :aria-invalid="Boolean(errors.description)"
                :aria-describedby="errors.description ? uid + '-error' : undefined" @input="feedback.clear('description')" />
            </label>
            <label v-if="plan" class="planning-create__phase-toggle planning-create__wide">
              <input v-model="draft.enablePhases" type="checkbox" :disabled="busy" aria-label="启用阶段管理" />
              <span><strong>启用阶段管理</strong><small>启用后自动创建「默认阶段」，沿用计划起止日期。</small></span>
            </label>
          </div>
        </div>
      </Transition>
    </EditorFormCard>
  </BaseModal>
</template>

<style scoped>
.planning-create { --date-field-height: 40px; --control-height: 40px; --planning-field-border: var(--color-line-strong); }
:global(.lifeos-modal:has(.planning-create) .ant-modal-title) { font-size: var(--font-size-xl); }
@media (prefers-reduced-motion: no-preference) {
  :global(.lifeos-modal .ant-modal:has(.planning-create)) { transition: width var(--motion-standard) var(--motion-ease); }
}
.planning-create :deep(.editor-form__fields) { gap: 16px; }
.planning-create--expanded :deep(.editor-form__fields) { gap: 12px; }
.planning-create--expanded .planning-create__intro { margin-bottom: 6px; }
.planning-create--expanded .planning-create__advanced { padding-block: 5px; }
.planning-create :deep(.editor-form__actions) { gap: 8px; }
.planning-create :deep(.editor-form__actions .ant-btn-primary) { min-width: min(148px, 52%); }
.planning-create :deep(.ant-input) { min-height: 40px; border-radius: 9px; }
.planning-create :deep(.ant-input:not(:disabled, :focus, :hover, .ant-input-status-error)),
.planning-create :deep(.ant-picker:not(:hover, .ant-picker-disabled, .ant-picker-focused, .ant-picker-status-error)),
.planning-create :deep(.ant-select:not(:hover, .ant-select-disabled, .ant-select-focused) .ant-select-selector) {
  border-color: var(--planning-field-border);
}
.planning-create :deep(.base-select__label), .planning-create :deep(.base-date-picker__label),
.planning-create__field strong { color: var(--color-text); font-weight: 600; font-size: var(--font-size-sm); }
.planning-create__intro { margin: -5px 0 10px; color: var(--color-text-secondary); }
.planning-create__hint { margin: 3px 0; color: var(--color-text-secondary); }
.planning-create__field { display: grid; gap: 5px; min-width: 0; }
.planning-create__name-label { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.planning-create__name-label small { color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.planning-create__name-label .planning-create__invalid { color: var(--color-danger); text-align: end; }
.planning-create__advanced { justify-self: start; padding: 8px 22px; border: 0; border-radius: var(--radius-md);
  color: var(--color-text); background: var(--color-surface-3); cursor: pointer; }
.planning-create__advanced:hover { background: var(--color-primary-soft); }
.planning-create__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.planning-create__wide { grid-column: 1 / -1; }
.planning-create__recovery { padding: 14px 16px; background: var(--color-amber-soft); border: 1px solid var(--color-amber); border-radius: 16px; }
.planning-create__recovery p { margin: 4px 0 8px; color: var(--color-text-secondary); }
.planning-create__archived { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.planning-create__phase-toggle { display: flex; align-items: center; gap: 12px; padding: 8px 12px;
  border: 1px solid var(--color-line-soft); background: var(--color-surface-2); border-radius: 16px; }
.planning-create__phase-toggle input { flex: none; accent-color: var(--color-primary-deep); }
.planning-create__phase-toggle small { display: block; color: var(--color-text-secondary); }
.planning-create__sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 430px) { .planning-create__grid { grid-template-columns: minmax(0, 1fr); } }
</style>
