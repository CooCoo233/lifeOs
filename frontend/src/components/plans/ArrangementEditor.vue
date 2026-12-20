<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import EditConflictReview from '@/components/common/EditConflictReview.vue'
import { editFieldChanges, useEditConflict } from '@/composables/useEditConflict'
import { canWriteF3 } from '@/config/api'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { useVersionedWorkspace, workspaceError } from '@/stores/versionedWorkspace'
import type { ArrangementResource } from '@/types/historyV14'
import { isValidDateString } from '@/utils/date'
import DraftNotice from '@/components/common/DraftNotice.vue'
import { clearDraft, loadDraft, saveDraft } from '@/utils/localDraft'

const props = defineProps<{ arrangement: ArrangementResource; taskTitle: string }>()
const emit = defineEmits<{ close: [] }>()
const workspace = useVersionedWorkspace()
const open = ref(true)
const saving = ref(false)
const needsReview = ref(false)
const observed = ref<ArrangementResource>()
const error = ref('')
const editFields = (row: ArrangementResource) => ({ date: row.arrangement_date, time: row.time ?? '' })
const draft = reactive(editFields(props.arrangement))
const timeField = ref<HTMLInputElement>()
const feedback = useFormFieldFeedback<'date' | 'time'>()
const { id, errors } = feedback
const errorId = id('date') + '-error'
const original = ref(props.arrangement)
const review = useEditConflict(() => editFields(original.value), draft, () => observed.value && editFields(observed.value))
const draftKey = `arrangement:edit:${props.arrangement.id}`
const baseline = { ...draft }
const savedDraft = loadDraft<typeof baseline>(draftKey)
const draftRestored = ref(Boolean(savedDraft && JSON.stringify(savedDraft) !== JSON.stringify(baseline)))
if (draftRestored.value && savedDraft) Object.assign(draft, savedDraft)
watch(draft, (v) => saveDraft(draftKey, { ...v }), { deep: true })
function discardDraft() { clearDraft(draftKey); draftRestored.value = false; Object.assign(draft, baseline) }

async function save() {
  const prev = original.value
  if (!canWriteF3 || !prev || saving.value || needsReview.value) return
  const invalidDate = feedback.isInputInvalid('date') || !isValidDateString(draft.date)
  const invalidTime = timeField.value?.validity.badInput
  if (invalidDate || invalidTime) {
    feedback.show({
      ...(invalidDate && { date: '请选择有效的安排日期。' }),
      ...(invalidTime && { time: timeField.value?.validationMessage || '请输入有效的安排时刻。' }),
    })
    return
  }
  feedback.reset()
  const fields = editFieldChanges(editFields(prev), draft)
  if (!Object.keys(fields).length) { clearDraft(draftKey); open.value = false; return }
  saving.value = true
  error.value = ''
  try {
    const result = await workspace.editArrangement(prev.id, prev.arrangement_date, {
      arrangement_date: fields.date, time: fields.time === '' ? null : fields.time, expected_revision: prev.revision,
    })
    if (result.kind === 'confirmed') { clearDraft(draftKey); open.value = false }
    else {
      error.value = workspaceError(result.error)
      if (result.kind === 'unconfirmed') {
        needsReview.value = true
        observed.value = result.observed
      }
    }
  } catch (failure) { error.value = workspaceError(failure) }
  finally { saving.value = false }
}

async function reread() {
  if (saving.value) return
  saving.value = true
  try { observed.value = await workspace.arrangement(original.value.id) }
  catch (failure) { error.value = workspaceError(failure) }
  finally { saving.value = false }
}
function adoptRevision(choice?: 'mine' | 'server') {
  if (!observed.value || !review.apply(choice)) return
  original.value = observed.value
  observed.value = undefined
  needsReview.value = false
  error.value = ''
}
</script>

<template>
  <template v-if="canWriteF3">
    <BaseModal v-model:open="open" :title="`编辑安排 · ${taskTitle}`" :keyboard="!saving" :closable="!saving"
      :mask-closable="!saving" :after-close="() => emit('close')">
      <form class="arrangement-form" novalidate @submit.prevent="save">
        <DraftNotice :show="draftRestored" @discard="discardDraft" />
        <BaseDatePicker :id="id('date')" v-model="draft.date" label="安排日期（北京时间）" required :disabled="saving"
          :invalid="Boolean(errors.date)" :described-by="errors.date ? errorId : undefined"
          @input-validity="feedback.inputValidity('date', $event)" />
        <label>安排时刻
          <input :id="id('time')" ref="timeField" v-model="draft.time" type="time" :disabled="saving" :aria-invalid="Boolean(errors.time)"
            :aria-describedby="errors.time ? errorId : undefined" @input="!timeField?.validity.badInput && feedback.clear('time')" />
        </label>
        <p v-if="errors.date || errors.time || error" :id="errorId" role="alert">{{ [errors.date, errors.time].filter(Boolean).join(' ') || error }}</p>
        <div v-if="needsReview" role="status">
          提交结果待核对，已保留输入。
          <template v-if="observed">
            当前安排为 {{ observed.arrangement_date }} {{ observed.time ?? '未指定时刻' }}。
            <EditConflictReview :conflicts="review.conflicts.value" :labels="{ date: '安排日期', time: '安排时刻' }"
              continue-text="使用最新版本继续编辑" @accept="adoptRevision" />
          </template>
          <button v-else type="button" :disabled="saving" @click="reread">读取最新安排</button>
        </div>
        <button type="submit" :disabled="saving || needsReview">保存安排</button>
      </form>
    </BaseModal>
  </template>
</template>

<style scoped>
.arrangement-form { display: grid; gap: 16px; }
.arrangement-form label { display: grid; gap: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 600; }
.arrangement-form input[type="time"] {
  width: 100%; max-width: 100%; min-height: 40px; padding: 8px 12px;
  color: var(--color-text); background: var(--color-surface);
  border: 1px solid var(--color-line); border-radius: var(--radius-md); font: inherit;
}
.arrangement-form input[type="time"]:focus { border-color: var(--color-primary); box-shadow: 0 0 0 3px rgba(var(--color-primary-rgb), .12); outline: none; }
.arrangement-form input[aria-invalid="true"] { border-color: var(--color-danger); }
.arrangement-form [role="alert"] { color: var(--color-danger-deep); }
.arrangement-form [role="status"] {
  padding: 12px 16px; border: 1px solid var(--color-amber); border-radius: 16px;
  background: var(--color-amber-soft); color: var(--color-amber-deep);
}
.arrangement-form button {
  min-height: 38px; padding: 7px 18px; border: 1px solid var(--color-line); border-radius: var(--radius-pill);
  background: var(--color-surface); color: var(--color-text); font-weight: 600; cursor: pointer;
}
.arrangement-form button[type="submit"] { justify-self: end; border-color: var(--color-primary); background: var(--color-primary); color: var(--color-on-primary); }
.arrangement-form button:disabled { opacity: .6; cursor: default; }
</style>
