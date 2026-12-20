<script setup lang="ts">
import { Button, Input, InputNumber } from 'ant-design-vue'
import { computed, ref, useId, watch } from 'vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import EditConflictReview from '@/components/common/EditConflictReview.vue'
import type { EditFieldConflict } from '@/composables/useEditConflict'
import { validateFormName } from '@/composables/useFormSubmission'
import { usePlanningFieldFeedback } from '@/composables/usePlanningFieldFeedback'
import DraftNotice from '@/components/common/DraftNotice.vue'
import { clearDraft, loadDraft, saveDraft } from '@/utils/localDraft'

type Draft = { name: string; description: string; start: string; end: string; kind: string; category: string; position: number | null }
const props = defineProps<{
  kind: 'goal' | 'milestone' | 'plan' | 'phase'
  draft: Draft
  parentName?: string
  categories?: { id: string; name: string }[]
  saving: boolean
  verifyPending: boolean
  latest?: { name: string; revision: number }
  conflicts: EditFieldConflict[]
  error?: string
  draftKey?: string
}>()
const emit = defineEmits<{
  edit: [patch: Partial<Draft>]; save: []; 'after-close': []
  reread: []; accept: [choice?: 'mine' | 'server']
}>()
const open = defineModel<boolean>('open', { required: true })
const uid = useId()
const feedback = usePlanningFieldFeedback()
const { id, errors } = feedback
const milestone = computed(() => props.kind === 'milestone')
const phase = computed(() => props.kind === 'phase')
const plan = computed(() => props.kind === 'plan')
const parent = computed(() => milestone.value ? '所属目标' : phase.value ? '所属计划' : '')
const title = computed(() => ({ goal: '编辑目标', milestone: '编辑里程碑', plan: '编辑长期计划', phase: '编辑阶段' }[props.kind]))
const endLabel = computed(() => milestone.value ? '预计完成日期' : props.kind === 'goal' ? '目标日期' : '结束日期')
const kindOptions = computed(() => plan.value
  ? [{ value: 'staged', label: '分阶段' }, { value: 'ongoing', label: '持续' }, { value: 'temporary', label: '临时' }]
  : [{ value: 'long', label: '长期' }, { value: 'short', label: '短期' }, { value: 'custom', label: '自定义' }])
const categoryOptions = computed(() => [
  { value: '', label: '无分类' },
  ...(props.draft.category && !props.categories?.some(item => item.id === props.draft.category)
    ? [{ value: props.draft.category, label: '原分类' }] : []),
  ...(props.categories ?? []).map(item => ({ value: item.id, label: item.name })),
])
const fieldsDisabled = computed(() => props.saving || props.verifyPending)
function formatConflict(field: string, value: string | number | null) {
  if (field === 'kind') return kindOptions.value.find(item => item.value === value)?.label ?? '未知类型'
  if (field === 'category') return value === '' ? '无分类' : props.categories?.find(item => item.id === value)?.name ?? '原有分类'
  return value === '' || value === null ? '未设置' : String(value)
}
const fieldMessage = computed(() => Object.values(errors.value).filter(Boolean).join(' '))
const error = computed(() => props.error || fieldMessage.value)
const errorId = (field: keyof typeof errors.value) => errors.value[field] ? uid + '-error' : undefined

function validateDates() {
  return feedback.dateErrors(props.draft.start, props.draft.end, {
    startRequired: !milestone.value,
    orderedFrom: milestone.value ? undefined : props.draft.start,
    endLabel: endLabel.value,
  })
}
watch(() => [props.draft.start, props.draft.end], () => feedback.refreshDates(validateDates))
const draftRestored = ref(false)
let baseline: Draft | undefined
watch(open, value => {
  if (!value) return
  feedback.reset()
  baseline = { ...props.draft }
  const savedDraft = props.draftKey ? loadDraft<Draft>(props.draftKey) : undefined
  draftRestored.value = Boolean(savedDraft && JSON.stringify(savedDraft) !== JSON.stringify(baseline))
  if (draftRestored.value && savedDraft) emit('edit', savedDraft)
})
watch(() => props.draft, (v) => { if (open.value && props.draftKey) saveDraft(props.draftKey, { ...v }) }, { deep: true })
function discardDraft() {
  if (props.draftKey) clearDraft(props.draftKey)
  draftRestored.value = false
  if (baseline) emit('edit', { ...baseline })
}

function submit() {
  const name = validateFormName(props.draft.name, '名称')
  const position = props.draft.position
  const next = {
    ...(name && { name }), ...validateDates(),
    ...(phase.value && (position === null || !Number.isInteger(position) || position < 0)
      && { position: '请输入大于或等于 0 的整数。' }),
  }
  if (Object.keys(next).length) feedback.show(next)
  else { if (props.draftKey) clearDraft(props.draftKey); draftRestored.value = false; emit('save') }
}
</script>

<template>
  <BaseModal v-model:open="open" :title="title" :width="480" :mask-closable="!saving"
    :keyboard="!saving" :closable="!saving" body-max-height="min(74dvh, 580px)" @after-close="emit('after-close')">
    <EditorFormCard class="planning-edit" :class="{ 'planning-edit--child': milestone }" :title="title"
      embedded novalidate :submit-text="saving ? '保存中…' : '保存'" :disabled="saving || verifyPending"
      :cancel-disabled="saving" :error="error" :error-id="uid + '-error'" @cancel="open = false" @submit="submit">
      <DraftNotice class="planning-edit__wide" :show="draftRestored" @discard="discardDraft" />
      <p v-if="parent && parentName" class="planning-edit__parent planning-edit__wide">
        {{ parent }} <strong>{{ parentName }}</strong>
      </p>
      <label class="planning-edit__wide" :for="id('name')">
        <strong>名称 <span aria-hidden="true">*</span></strong>
        <Input :id="id('name')" aria-label="名称" :value="draft.name" required :disabled="fieldsDisabled"
          :status="errors.name ? 'error' : undefined" :aria-invalid="Boolean(errors.name)"
          :aria-describedby="errorId('name')" @update:value="emit('edit', { name: $event }); !validateFormName($event, '名称') && feedback.clear('name')" />
      </label>
      <label v-if="!phase" class="planning-edit__wide">
        <strong>描述</strong>
        <Input.TextArea :value="draft.description" aria-label="描述" :maxlength="60"
          :auto-size="{ minRows: 1, maxRows: 3 }" :disabled="fieldsDisabled" @update:value="emit('edit', { description: $event })" />
      </label>
      <BaseDatePicker v-if="!milestone" :id="id('start')" :model-value="draft.start" label="开始日期"
        required :disabled="fieldsDisabled" :invalid="Boolean(errors.start)" :described-by="errorId('start')"
        @update:model-value="emit('edit', { start: $event })" @input-validity="feedback.dateInput('start', $event, validateDates)" />
      <BaseDatePicker :id="id('end')" :model-value="draft.end" :label="endLabel" placeholder="未设置"
        :disabled="fieldsDisabled" :invalid="Boolean(errors.end)" :described-by="errorId('end')"
        @update:model-value="emit('edit', { end: $event })" @input-validity="feedback.dateInput('end', $event, validateDates)" />
      <template v-if="!milestone && !phase">
        <BaseSelect :model-value="draft.kind" :label="plan ? '计划类型' : '目标类型'" show-label
          :disabled="fieldsDisabled" :options="kindOptions" @update:model-value="emit('edit', { kind: $event })" />
        <BaseSelect :model-value="draft.category" label="分类" show-label :disabled="fieldsDisabled || !categories"
          :options="categoryOptions" @update:model-value="emit('edit', { category: $event })" />
      </template>
      <label v-if="phase" :for="id('position')">
        <strong>排序 <span aria-hidden="true">*</span></strong>
        <InputNumber :id="id('position')" aria-label="排序" :value="draft.position ?? undefined" :disabled="fieldsDisabled"
          :step="1" :status="errors.position ? 'error' : undefined" :aria-invalid="Boolean(errors.position)"
          :aria-describedby="errorId('position')" @update:value="emit('edit', { position: typeof $event === 'number' ? $event : null }); feedback.clear('position')" />
      </label>
      <div v-if="verifyPending" class="planning-edit__wide planning-edit__recovery" role="status">
        <template v-if="latest">
          <p>已读取最新记录「{{ latest.name }}」（版本 {{ latest.revision }}）。草稿已保留。</p>
          <EditConflictReview :conflicts="conflicts" :labels="{
            name: '名称', description: '描述', start: '开始日期', end: endLabel,
            kind: plan ? '计划类型' : '目标类型', category: '分类', position: '排序',
          }" :format="formatConflict" @accept="emit('accept', $event)" />
        </template>
        <Button v-else :disabled="saving" @click="emit('reread')">读取最新版本</Button>
      </div>
    </EditorFormCard>
  </BaseModal>
</template>

<style scoped>
.planning-edit { --control-height: 40px; --editor-form-action-gap: var(--space-4); background: transparent; }
.planning-edit :deep(.editor-form__fields) { gap: 10px 12px; }
.planning-edit :deep(.ant-input), .planning-edit :deep(.ant-input-number) {
  width: 100%;
  min-height: var(--control-height);
  border-radius: var(--radius-md);
}
.planning-edit :deep(.ant-input-number-input) { height: calc(var(--control-height) - 2px); }
.planning-edit :deep(.ant-select-single .ant-select-selector) { height: var(--control-height); }
.planning-edit :deep(.ant-select-single .ant-select-selection-item) { line-height: calc(var(--control-height) - 2px); }
.planning-edit :deep(textarea.ant-input) { padding-block: 8px; }
.planning-edit strong,
.planning-edit :deep(.base-select__label), .planning-edit :deep(.base-date-picker__label) {
  color: var(--color-text);
  font-weight: 600;
}
.planning-edit--child :deep(.editor-form__fields) { grid-template-columns: minmax(0, 1fr); }
.planning-edit__parent { margin: 0 0 2px; color: var(--color-text-secondary); overflow-wrap: anywhere; }
.planning-edit__parent strong { margin-inline-start: var(--space-1); }
.planning-edit__wide { grid-column: 1 / -1; min-width: 0; }
.planning-edit__recovery:not(:empty) { padding-block: var(--space-1); }
.planning-edit__recovery :deep(p) { color: var(--color-text-secondary); margin: 0 0 6px; overflow-wrap: anywhere; }
:global(.lifeos-modal:has(.planning-edit) .ant-modal-content) {
  background: color-mix(in srgb, var(--color-completed-surface) 55%, var(--color-surface));
}
:global(.lifeos-modal:has(.planning-edit) .ant-modal-header) { background: transparent; }
:global(.lifeos-modal:has(.planning-edit) .ant-modal-title) { font-size: var(--font-size-xl); }
</style>
