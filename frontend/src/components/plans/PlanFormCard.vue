<script setup lang="ts">
import { Input } from 'ant-design-vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import { computed, ref, watch } from 'vue'
import BaseTimePicker from '@/components/common/BaseTimePicker.vue'
import ExpectationSettings, { type ExpectationDraft } from '@/components/common/ExpectationSettings.vue'
import { businessDate } from '@/utils/date'
import { itemSettings, stageEnd, daysBetween } from '@/stores/itemSettings'
import DraftNotice from '@/components/common/DraftNotice.vue'
import { clearDraft, loadScopedDraft, syncScopedDraft } from '@/utils/localDraft'
import { useAuthStore } from '@/stores/auth'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import type { DateString, PlanInput, PlanItem } from '@/types'

const props = defineProps<{
  mode: 'create' | 'edit'
  plan?: PlanItem | null
  targetDate: DateString
  disabled?: boolean
  saveError?: string
  recovering?: boolean
  independent?: boolean
  summary?: string
}>()

const emit = defineEmits<{
  submit: [input: PlanInput, expectation: ExpectationDraft]
  cancel: []
  delete: []
}>()

const title = ref('')
const time = ref('')
const expectation = ref<ExpectationDraft>({ expectMode: 'manual', stageStart: businessDate(), stageDays: 7, skipDates: [] })
const advSummary = computed(() => {
  const label = expectation.value.expectMode === 'stage' ? '阶段预期' : expectation.value.expectMode === 'long' ? '长期预期' : '手动打卡'
  const remain = expectation.value.expectMode === 'stage'
    ? ` · 还剩 ${Math.max(0, daysBetween(businessDate(), stageEnd(expectation.value.stageStart, expectation.value.stageDays)) + 1)} 天` : ''
  return `打卡方式：${label}${remain}`
})
const feedback = useFormFieldFeedback<'title' | 'time'>()
const { id, errors } = feedback
const error = computed(() => [errors.value.title, errors.value.time].filter(Boolean).join(' '))
const errorId = id('title') + '-error'
const dateId = id('title') + '-date'

/* 本地草稿同习惯表单：键带账号，与基线相同不存，跨天或基线变化丢弃。 */
const auth = useAuthStore()
const legacyDraftKey = computed(() => props.mode === 'edit' && props.plan ? `plan:edit:${props.plan.id}` : `plan:create:${props.targetDate}`)
const draftKey = computed(() => `u${auth.user?.id ?? 0}:${legacyDraftKey.value}`)
const draftRestored = ref(false)
let baseline: { title: string; time: string; expectation: ExpectationDraft } | undefined
let submitted = false
const snapshot = () => ({ title: title.value, time: time.value, expectation: { ...expectation.value, skipDates: [...expectation.value.skipDates] } })
function applySnapshot(v: ReturnType<typeof snapshot>) { title.value = v.title; time.value = v.time; expectation.value = { ...v.expectation, skipDates: [...v.expectation.skipDates] } }
function discardDraft() { clearDraft(draftKey.value); draftRestored.value = false; if (baseline) applySnapshot(baseline) }
watch(snapshot, (v) => { if (!submitted && baseline) syncScopedDraft(draftKey.value, v, baseline, businessDate()) }, { deep: true })
watch(() => props.disabled, (d) => {
  if (!d && submitted) { submitted = false; if (baseline) syncScopedDraft(draftKey.value, snapshot(), baseline, businessDate()) }
})

watch(
  () => [props.mode, props.plan, auth.user?.id] as const,
  () => {
    title.value = props.plan?.title ?? ''
    time.value = props.plan?.time ?? ''
    const saved = props.plan ? itemSettings('plan', props.plan.id) : undefined
    expectation.value = {
      expectMode: saved?.expectMode ?? 'manual',
      stageStart: saved?.stageStart ?? businessDate(),
      stageDays: saved?.stageDays ?? 7,
      skipDates: [...(saved?.skipDates ?? [])],
    }
    clearDraft(legacyDraftKey.value)
    baseline = snapshot()
    const savedDraft = loadScopedDraft(draftKey.value, baseline, businessDate())
    draftRestored.value = Boolean(savedDraft)
    if (savedDraft) applySnapshot(savedDraft)
    feedback.reset()
  },
  { immediate: true },
)

function onSubmit(): void {
  const trimmed = title.value.trim()
  const invalidTime = Boolean(time.value && !/^([01]\d|2[0-3]):[0-5]\d$/.test(time.value))
  if (!trimmed || invalidTime) {
    feedback.show({
      ...(!trimmed && { title: '请输入计划标题' }),
      ...(invalidTime && { time: '请输入有效的时间' }),
    })
    return
  }
  submitted = true; clearDraft(draftKey.value); draftRestored.value = false
  emit('submit', { title: trimmed, time: time.value.trim() || undefined }, { ...expectation.value, skipDates: [...expectation.value.skipDates] })
}
</script>

<template>
  <EditorFormCard
    class="plan-form"
    :title="mode === 'edit' ? '编辑计划' : recovering ? '重新输入原计划内容' : '新建计划'"
    :submit-text="mode === 'create' ? '新建计划' : '保存'"
    :error="error || saveError"
    :error-id="errorId"
    :disabled="disabled"
    stacked novalidate embedded
    :delete-text="mode === 'edit' && plan ? '删除计划' : undefined"
    @submit="onSubmit"
    @cancel="emit('cancel')"
    @delete="emit('delete')"
  >
    <DraftNotice :show="draftRestored" @discard="discardDraft" />
    <p :id="dateId" class="plan-form__date" aria-live="polite">
      {{ mode === 'edit' ? '计划日期' : recovering ? '原计划日期' : '将保存到' }}
      <time :datetime="targetDate">{{ targetDate }}</time>
    </p>
    <label>
      <span>标题</span>
      <Input
        :id="id('title')"
        :value="title"
        name="plan-title"
        :status="errors.title ? 'error' : undefined"
        :aria-invalid="Boolean(errors.title)"
        :aria-describedby="errors.title ? dateId + ' ' + errorId : dateId"
        type="text"
        placeholder="例如：复习 Python 基础"
        :maxlength="40"
        :disabled="disabled"
        required
        @update:value="title = $event; $event.trim() && feedback.clear('title')"
      />
    </label>
    <BaseTimePicker :id="id('time')" v-model="time" label="时间（可选）" :disabled="disabled"
      :invalid="Boolean(errors.time)" :described-by="errors.time ? errorId : undefined" @update:model-value="feedback.clear('time')" />
    <details class="plan-adv">
      <summary>高级设置 · 打卡方式<span>{{ advSummary }}</span></summary>
      <div class="plan-adv__body"><ExpectationSettings v-model="expectation" :disabled="disabled" /></div>
    </details>
    <p v-if="independent && summary" class="plan-form__date">独立日程已完成 {{ summary }}</p>
  </EditorFormCard>
</template>

<style scoped>
.plan-form__date {
  justify-self: start; padding: 5px 12px; border: 1px solid var(--color-primary-border); border-radius: var(--radius-pill);
  background: var(--color-completed-surface); color: var(--color-text-secondary); font-size: var(--font-size-sm);
}
.plan-form__date time { color: var(--color-primary-deep); font-weight: 650; font-variant-numeric: tabular-nums; }
.plan-adv { border: 1px solid var(--color-line); border-radius: 13px; background: var(--color-surface-2); }
.plan-adv summary { cursor: pointer; padding: 12px 14px; font-weight: 700; display: flex; align-items: center; gap: 10px; list-style: none; flex-wrap: wrap; }
.plan-adv summary::-webkit-details-marker { display: none; }
.plan-adv summary span { margin-inline-start: auto; font-size: 12.5px; color: var(--color-text-muted); font-weight: 500; text-align: end; }
.plan-adv__body { padding: 2px 14px 14px; }
</style>
