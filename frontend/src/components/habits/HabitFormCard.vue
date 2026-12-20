<script setup lang="ts">
import { Input } from 'ant-design-vue'
import EditorFormCard from '@/components/common/EditorFormCard.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import HabitIconTile from '@/components/common/HabitIconTile.vue'
import { computed, ref, watch } from 'vue'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import type { HabitDefinition, HabitRule, HabitRuleInput, HabitStatus } from '@/types'
import { addDays, isValidDateString, businessDate } from '@/utils/date'
import { HABIT_ICONS } from '@/utils/habitIcons'
import {
  AMOUNT_UNITS, FREQ_LIMIT, FREQ_OPTS, clampFrequency, freqLabel, itemSettings,
  type ExpectMode, type HabitFreqType, type HabitType, type ItemSettings,
} from '@/stores/itemSettings'

/**
 * 新建/编辑习惯共用表单（同步模拟器）：类型二选一在台面上，持续量才露出
 * 目标量与今日完成量；频率、预期、打卡标记收进高级设置。
 * 今日完成量默认就是目标量：没真记过按目标量预填，改了只改今天，
 * 没改动保存不会替人打卡；单位跟习惯走，改单位今日量那行立刻同步。
 */
export interface HabitFormExtras {
  settings: Partial<ItemSettings>
  todayVal?: number
  todayTouched: boolean
  mark?: 'expected' | 'confirmed' | 'skipped' | 'missed' | 'todo'
  markTouched: boolean
}

const props = defineProps<{
  mode: 'create' | 'edit'
  habit?: HabitDefinition | null
  scheduled?: HabitRule
  disabled?: boolean
  recovering?: boolean
  embedded?: boolean
  /** 今天服务端是否已实际打卡（决定今日量预填与标记初值）。 */
  completedToday?: boolean
}>()

const emit = defineEmits<{
  submit: [input: HabitRuleInput, extras: HabitFormExtras]
  cancel: []
}>()

const name = ref('')
const note = ref('')
const icon = ref('default')
const iconsOpen = ref(false)
const kind = ref<HabitType>('once')
const target = ref(1)
const unit = ref('次')
const todayVal = ref(1)
const todayTouched = ref(false)
const todayCanDefault = ref(true)
let todayPrefill = 1
const freqType = ref<HabitFreqType>('daily')
const freqN = ref<Record<HabitFreqType, number>>({ daily: 1, weekly: 3, monthly: 4, interval: 2 })
const freqNote = ref('')
const tier = ref<ExpectMode>('manual')
const mark = ref<HabitFormExtras['mark']>('todo')
const markTouched = ref(false)
const status = ref<HabitStatus>('active')
const effective = ref('')
const feedback = useFormFieldFeedback<'name' | 'target' | 'effective'>()
const { id, errors } = feedback
const error = computed(() => Object.values(errors.value).join(' '))
const errorId = id('name') + '-error'
const tomorrow = () => addDays(businessDate(), 1)

const tiers: Array<[ExpectMode, string]> = [
  ['manual', '手动打卡'], ['long', '长期预期'], ['stage', '阶段预期'],
]
const marks: Array<[NonNullable<HabitFormExtras['mark']>, string]> = [
  ['expected', '预期'], ['confirmed', '已确认'], ['skipped', '跳过'], ['missed', '未完成'], ['todo', '待打卡'],
]
const ICONS_SHOWN = 8
const shownIcons = computed(() => iconsOpen.value ? HABIT_ICONS : HABIT_ICONS.slice(0, ICONS_SHOWN))

const draftFreq = computed(() => clampFrequency({
  type: freqType.value,
  n: freqType.value === 'daily' && kind.value === 'amount' ? 1 : freqN.value[freqType.value],
}))
const advSummary = computed(() => {
  const label = draftFreq.value.type === 'daily' && kind.value === 'amount'
    ? '每日' : freqLabel(draftFreq.value)
  return `${label} · ${tiers.find(([value]) => value === tier.value)?.[1] ?? '手动打卡'}`
})
const freqHint = computed(() => {
  if (freqNote.value) return freqNote.value
  if (freqType.value === 'daily') {
    return kind.value === 'amount'
      ? '持续量按目标量记、点勾记满，不走每日几次。'
      : '每日 1–3 次（早中晚各一次），逐次点勾记次数，补满算完成。'
  }
  if (freqType.value === 'weekly') return '每周 1–20 次，不固定哪天，周期内打满即可；配额只认实际记录，没满前今天没打也计入分母，打满后本周休息。'
  if (freqType.value === 'monthly') return '每月 1–31 次，按自然月算；配额只认实际记录，没满前今天没打也计入分母，打满后本月休息。'
  return '每 N 天一次（1–30 天），调到 1 自动切每日；休息日不算未完成、不进分母，真做了记今日额外完成。'
})
const dailyAmount = computed(() => freqType.value === 'daily' && kind.value === 'amount')
const freqUnit = computed(() => FREQ_LIMIT[freqType.value][2])

watch(
  () => [props.mode, props.habit, props.scheduled] as const,
  () => {
    /* 明天已有预约规则（今天刚编辑过）时回填那条，保存走 PATCH 改它，
     * 不回填当前规则把刚改的名字/频率又冲掉；远期预约不提前套用。 */
    const pendingTomorrow = props.habit?.scheduled_rule?.effective_from === tomorrow()
      ? props.habit.scheduled_rule : undefined
    const rule = props.scheduled ?? pendingTomorrow ?? props.habit?.current_rule ?? props.habit?.scheduled_rule
    const saved = props.habit ? itemSettings('habit', props.habit.id) : undefined
    name.value = rule?.name ?? ''
    note.value = rule?.note ?? saved?.note ?? ''
    icon.value = saved?.icon ?? 'default'
    iconsOpen.value = HABIT_ICONS.findIndex((entry) => entry.id === icon.value) >= ICONS_SHOWN
    kind.value = saved?.habit_type ?? 'once'
    target.value = saved?.dailyTarget ?? 1
    unit.value = saved?.unit ?? '次'
    const freq = saved?.frequency
      ?? (rule?.frequency_kind === 'weekly'
        ? { type: 'weekly' as const, n: rule.weekly_target ?? 3 }
        : { type: 'daily' as const, n: 1 })
    freqType.value = freq.type
    freqN.value = {
      daily: freq.type === 'daily' ? freq.n : 1,
      weekly: freq.type === 'weekly' ? freq.n : 3,
      monthly: freq.type === 'monthly' ? freq.n : 4,
      interval: freq.type === 'interval' ? freq.n : 2,
    }
    freqNote.value = ''
    tier.value = saved?.expectMode ?? 'manual'
    const recordedToday = saved?.progress[businessDate()]
    todayCanDefault.value = !(typeof recordedToday === 'number' && recordedToday > 0) && !props.completedToday
    todayVal.value = todayCanDefault.value ? target.value : (recordedToday ?? target.value)
    todayPrefill = todayVal.value
    todayTouched.value = false
    const todayMark = saved?.marks[businessDate()]
    mark.value = props.completedToday ? 'confirmed'
      : todayMark === 'skipped' ? 'skipped'
        : todayMark === 'missed' ? 'missed'
          : tier.value !== 'manual' ? 'expected' : 'todo'
    markTouched.value = false
    status.value = rule?.status ?? 'active'
    effective.value = props.scheduled?.effective_from ?? tomorrow()
    feedback.reset()
  },
  { immediate: true },
)

function setFreqType(type: HabitFreqType) {
  freqType.value = type
  freqNote.value = ''
  if (type === 'interval' && freqN.value.interval < 2) freqN.value.interval = 2
}
function setFreqN(value: number) {
  const [min, max] = FREQ_LIMIT[freqType.value]
  const next = Math.max(min, Math.min(max, Math.round(value) || min))
  if (freqType.value === 'interval' && next <= 1) {
    freqType.value = 'daily'
    freqN.value.daily = 1
    freqN.value.interval = 2
    freqNote.value = '每 1 天就是每日，已自动切到「每日」档。'
    return
  }
  freqN.value[freqType.value] = next
  freqNote.value = ''
}
function onTargetInput(value: string) {
  const parsed = Number(value)
  target.value = parsed
  /* 今日量没被改过时，预填值跟着目标量走（默认值依赖目标量） */
  if (props.mode === 'edit' && todayCanDefault.value && !todayTouched.value && Number.isFinite(parsed)) {
    todayVal.value = Math.round(parsed * 100) / 100
    todayPrefill = todayVal.value
  }
}

function onSubmit(): void {
  const trimmed = name.value.trim()
  const invalidTarget = kind.value === 'amount' && !(Number(target.value) > 0)
  const invalidUnit = kind.value === 'amount' && !unit.value.trim()
  const invalidToday = props.mode === 'edit' && kind.value === 'amount'
    && !(Number(todayVal.value) >= 0)
  const invalidDate = props.mode === 'edit' && (feedback.isInputInvalid('effective')
    || !isValidDateString(effective.value) || effective.value < tomorrow())
  if (!trimmed || invalidTarget || invalidUnit || invalidToday || invalidDate) {
    feedback.show({
      ...(!trimmed && { name: '请输入习惯名称' }),
      ...(invalidTarget && { target: '目标量要大于 0' }),
      ...(invalidUnit && { target: '单位不能为空，想写什么单位都可以' }),
      ...(invalidToday && { target: '今日完成量不能是负数' }),
      ...(invalidDate && { effective: '请选择北京时间次日或更晚的生效日期' }),
    })
    return
  }
  const freq = draftFreq.value
  const roundedTarget = Math.round(Number(target.value) * 100) / 100
  const roundedToday = Math.round(Number(todayVal.value) * 100) / 100
  emit('submit', {
    name: trimmed, note: note.value.trim() || null, status: status.value,
    frequency_kind: freq.type === 'weekly' ? 'weekly' : 'daily',
    weekly_target: freq.type === 'weekly' ? Math.min(freq.n, 7) : null,
    effective_from: props.mode === 'edit' ? effective.value : undefined,
  }, {
    settings: {
      icon: icon.value, habit_type: kind.value, multi: kind.value === 'amount',
      dailyTarget: kind.value === 'amount' ? roundedTarget : 1,
      unit: kind.value === 'amount' ? unit.value.trim() : '次',
      frequency: freq, expectMode: tier.value, note: note.value.trim(),
      ...(tier.value === 'stage'
        ? { stageStart: itemSettings('habit', props.habit?.id ?? '').stageStart ?? businessDate(),
            stageDays: itemSettings('habit', props.habit?.id ?? '').stageDays ?? 30 }
        : {}),
    },
    todayVal: kind.value === 'amount' ? roundedToday : undefined,
    todayTouched: todayTouched.value || roundedToday !== todayPrefill,
    mark: mark.value,
    markTouched: markTouched.value,
  })
}
</script>

<template>
  <EditorFormCard
    class="habit-form"
    :title="scheduled ? '修改预约规则' : mode === 'edit' ? '编辑习惯' : recovering ? '重新输入原习惯内容' : '新建习惯'"
    :submit-text="mode === 'create' ? '创建习惯' : '保存'"
    :error="error"
    :error-id="errorId"
    novalidate
    stacked
    :disabled="disabled"
    :embedded="embedded"
    @submit="onSubmit"
    @cancel="emit('cancel')"
  >
    <label>
      <span>习惯名称</span>
      <Input
        :id="id('name')"
        :value="name"
        :status="errors.name ? 'error' : undefined"
        :aria-invalid="Boolean(errors.name)"
        :aria-describedby="errors.name ? errorId : undefined"
        type="text"
        placeholder="比如：睡前不看手机"
        :maxlength="30"
        :disabled="disabled"
        required
        @update:value="name = $event; $event.trim() && feedback.clear('name')"
      />
    </label>
    <label>
      <span>备注（可选）</span>
      <Input v-model:value="note" type="text" placeholder="补充说明，帮助自己坚持"
        :maxlength="60" :disabled="disabled" />
    </label>

    <div class="field">
      <span class="field__label">选择图标<small>不选就用默认的星形</small></span>
      <div class="icon-grid" role="group" aria-label="习惯图标">
        <button v-for="entry in shownIcons" :key="entry.id" type="button" class="icon-opt"
          :class="{ 'icon-opt--on': entry.id === icon }" :aria-pressed="entry.id === icon"
          :aria-label="`${entry.label}图标`" :disabled="disabled" @click="icon = entry.id">
          <HabitIconTile :icon="entry.id" :size="42" />
          <span class="icon-opt__label">{{ entry.label }}</span>
        </button>
      </div>
      <button type="button" class="icon-toggle" :aria-expanded="iconsOpen" :disabled="disabled"
        @click="iconsOpen = !iconsOpen">
        {{ iconsOpen ? '收起图标' : '展开所有图标' }}
        <span aria-hidden="true">{{ iconsOpen ? '⌃' : '›' }}</span>
      </button>
    </div>

    <div class="field">
      <span class="field__label">习惯类型</span>
      <div class="kind-grid" role="radiogroup" aria-label="习惯类型">
        <button type="button" class="kind-opt" :class="{ 'kind-opt--on': kind === 'once' }"
          role="radio" :aria-checked="kind === 'once'" :disabled="disabled" @click="kind = 'once'">
          <b>一步到位</b><small>早睡早起这类，点勾即完成</small>
        </button>
        <button type="button" class="kind-opt" :class="{ 'kind-opt--on': kind === 'amount' }"
          role="radio" :aria-checked="kind === 'amount'" :disabled="disabled" @click="kind = 'amount'">
          <b>持续量</b><small>跑步公里、读书时长，记目标量</small>
        </button>
      </div>
      <p class="freq-hint">{{ kind === 'amount'
        ? '点勾直接打卡成功记满目标，不弹窗；实际量不对，编辑里改今日完成量（默认按目标量预填，改了只改今天），可超过目标。预期只先记一个步长，统计以实际为准。'
        : '点勾即完成，不用填数；每日多次在高级设置的频率里调。切换类型，已填的目标量和今日量都保留。' }}</p>
    </div>

    <div v-if="kind === 'amount'" class="amount-panel">
      <div class="two-col">
        <label>
          <span>目标量（可小数）</span>
          <input :id="id('target')" :value="target" type="text" inputmode="decimal" required
            :disabled="disabled" :aria-invalid="Boolean(errors.target)"
            :aria-describedby="errors.target ? errorId : undefined"
            @input="onTargetInput(($event.target as HTMLInputElement).value); feedback.clear('target')" />
        </label>
        <label>
          <span>单位（可自由填）</span>
          <input v-model="unit" type="text" placeholder="次/个/杯/页/分钟/千米/千卡" :disabled="disabled" />
          <span class="unit-chips">
            <button v-for="entry in AMOUNT_UNITS" :key="entry" type="button"
              :class="{ 'unit-chip--on': entry === unit }" :disabled="disabled"
              @click="unit = entry">{{ entry }}</button>
          </span>
        </label>
      </div>
      <div v-if="mode === 'edit'" class="field">
        <span class="field__label">今日完成量</span>
        <div class="today-amount">
          <input :value="todayVal" type="text" inputmode="decimal" aria-label="今日完成量"
            :disabled="disabled"
            @input="todayVal = Number(($event.target as HTMLInputElement).value); todayTouched = true" />
          <span class="today-amount__unit">{{ unit.trim() || '单位' }}</span>
        </div>
        <p class="freq-hint">默认按目标量预填，改了只改今天，明天仍按目标量；没改动保存不会替你打卡。可以超过目标，1.6、3.2 这类小数直接键入。</p>
      </div>
      <p v-else class="freq-hint">点勾直接打卡成功记满目标，不弹窗；实际量不对，之后在编辑里改今日完成量。</p>
    </div>

    <details class="adv">
      <summary>高级设置<span class="adv__sum">{{ advSummary }}</span></summary>
      <div class="adv__body">
        <div class="field">
          <span class="field__label">打卡频率</span>
          <div class="radio-row" role="group" aria-label="打卡频率">
            <button v-for="[value, label] in FREQ_OPTS" :key="value" type="button"
              :class="{ 'radio-on': freqType === value }" :aria-pressed="freqType === value"
              :disabled="disabled" @click="setFreqType(value)">{{ label }}</button>
          </div>
          <div class="stepper">
            <button type="button" aria-label="减少" :disabled="disabled || dailyAmount || freqN[freqType] <= FREQ_LIMIT[freqType][0]"
              @click="setFreqN(freqN[freqType] - 1)">−</button>
            <input :value="freqN[freqType]" type="text" inputmode="numeric" aria-label="频率数值"
              :disabled="disabled || dailyAmount"
              @change="setFreqN(Number(($event.target as HTMLInputElement).value))" />
            <span class="stepper__unit">{{ freqUnit }}</span>
            <button type="button" aria-label="增加" :disabled="disabled || dailyAmount || freqN[freqType] >= FREQ_LIMIT[freqType][1]"
              @click="setFreqN(freqN[freqType] + 1)">＋</button>
          </div>
          <p class="freq-hint">{{ freqHint }}</p>
        </div>
        <div class="field">
          <span class="field__label">预期档位</span>
          <div class="radio-row" role="group" aria-label="预期档位">
            <button v-for="[value, label] in tiers" :key="value" type="button"
              :class="{ 'radio-on': tier === value }" :aria-pressed="tier === value"
              :disabled="disabled" @click="tier = value">{{ label }}</button>
          </div>
          <p class="freq-hint">手动：每天自己打卡 · 长期：持续自动完成，例外再标注 · 阶段：只在一段时间内自动完成。预期是默认完成、只记例外，空心勾标明，确认后变实心；统计以实际为准。</p>
        </div>
        <div v-if="mode === 'edit'" class="field">
          <span class="field__label">打卡标记 · 今天</span>
          <div class="radio-row" role="group" aria-label="打卡标记">
            <button v-for="[value, label] in marks" :key="value" type="button"
              :class="{ 'radio-on': mark === value }" :aria-pressed="mark === value"
              :disabled="disabled" @click="mark = value; markTouched = true">{{ label }}</button>
          </div>
          <p class="freq-hint">跳过 / 未完成等标注只在这里改，保存后生效；卡片上点勾只打卡或确认，不打开标记编辑。例外跳过 ≠ 未完成：不计入完成率，也不中断连续。</p>
        </div>
        <template v-if="mode === 'edit'">
          <BaseSelect show-label v-model="status" label="状态" :disabled="disabled" :options="[
              { value: 'active', label: '启用' }, { value: 'paused', label: '暂停' },
              ...(scheduled?.status === 'archived' ? [{ value: 'archived', label: '已归档' }] : []),
            ]" />
          <BaseDatePicker :id="id('effective')" v-model="effective" label="生效日期（北京时间）" :min="tomorrow()" required
            :disabled="disabled || Boolean(scheduled)" :invalid="Boolean(errors.effective)" :described-by="errors.effective ? errorId : undefined"
            @input-validity="feedback.inputValidity('effective', $event)" />
          <p v-if="effective" class="freq-hint">本次修改将于 {{ effective }} 生效，之前的习惯记录和历史统计不会改变。</p>
        </template>
      </div>
    </details>
  </EditorFormCard>
</template>

<style scoped>
input {
  min-width: 0; width: 100%; min-height: var(--control-height, 40px);
  padding-inline: var(--space-2);
  border: var(--border-width, 1px) solid var(--color-line-strong);
  border-radius: var(--radius-md);
  background: var(--color-surface); color: inherit; font: inherit;
}
input[aria-invalid="true"] { border-color: var(--color-danger); }
.field { display: grid; gap: 8px; min-width: 0; }
.field__label { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.field__label small { margin-inline-start: 8px; color: var(--color-text-muted); }
.freq-hint { font-size: 12.5px; color: var(--color-text-secondary); line-height: 1.6; }
.icon-grid { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 6px; }
.icon-opt {
  display: flex; flex-direction: column; align-items: center; gap: 4px;
  padding: 8px 2px 6px; border-radius: 14px; border: 1.5px solid transparent;
  background: transparent; font: inherit; cursor: pointer; min-height: 74px;
}
.icon-opt__label { font-size: 11.5px; color: var(--color-text-secondary); line-height: 1.3; }
.icon-opt--on { border-color: var(--color-primary); background: var(--color-primary-soft); }
.icon-opt--on .icon-opt__label { color: var(--color-primary-deep); font-weight: 700; }
.icon-toggle {
  display: flex; align-items: center; justify-content: center; gap: 2px; width: 100%;
  padding: 6px; min-height: 36px; border: 0; background: transparent;
  font: inherit; font-size: 12.5px; font-weight: 600; color: var(--color-primary-deep); cursor: pointer;
}
.kind-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.kind-opt {
  border: 1.5px solid var(--color-line); border-radius: 13px; padding: 12px;
  text-align: start; background: var(--color-surface-2); color: var(--color-text-secondary);
  font: inherit; cursor: pointer;
}
.kind-opt b { display: block; color: var(--color-text); font-size: 14px; margin-bottom: 2px; }
.kind-opt small { font-size: 12px; line-height: 1.5; display: block; }
.kind-opt--on { border-color: var(--color-primary); background: var(--color-primary-soft); }
.kind-opt--on b { color: var(--color-primary-deep); }
.amount-panel { display: grid; gap: 12px; }
.two-col { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; }
.two-col label { display: grid; align-content: start; gap: var(--space-1); color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.unit-chips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
.unit-chips button {
  border: 1px solid var(--color-line); background: var(--color-surface); border-radius: 999px;
  padding: 4px 11px; font: inherit; font-size: 12.5px; color: var(--color-text-secondary);
  min-height: 30px; cursor: pointer;
}
.unit-chips .unit-chip--on {
  border-color: var(--color-primary); color: var(--color-primary-deep);
  background: var(--color-primary-soft); font-weight: 700;
}
.today-amount { display: flex; align-items: center; gap: 10px; }
.today-amount input { flex: 1; min-width: 0; }
.today-amount__unit { font-weight: 700; color: var(--color-primary-deep); min-width: 34px; }
.adv { border: 1px solid var(--color-line); border-radius: 13px; background: var(--color-surface-2); }
.adv summary {
  cursor: pointer; padding: 12px 14px; font-weight: 700;
  display: flex; align-items: center; gap: 10px; list-style: none; flex-wrap: wrap;
}
.adv summary::-webkit-details-marker { display: none; }
.adv__sum { margin-inline-start: auto; font-size: 12.5px; color: var(--color-text-muted); font-weight: 500; text-align: end; min-width: 0; }
.adv__body { display: grid; gap: 16px; padding: 2px 14px 14px; }
.radio-row { display: flex; flex-wrap: wrap; gap: 8px; }
.radio-row button {
  border: 1.5px solid var(--color-line); background: var(--color-surface); border-radius: 999px;
  padding: 6px 16px; font: inherit; font-size: 13.5px; color: var(--color-text-secondary);
  min-height: 36px; cursor: pointer;
}
.radio-row .radio-on {
  border-color: var(--color-primary); background: var(--color-primary-soft);
  color: var(--color-primary-deep); font-weight: 700;
}
.stepper { display: flex; align-items: center; gap: 10px; margin-top: 2px; }
.stepper button {
  width: 38px; height: 38px; border-radius: 11px; border: 1px solid var(--color-line);
  background: var(--color-surface); font: inherit; font-size: 18px; font-weight: 700;
  color: var(--color-primary-deep); cursor: pointer;
}
.stepper button:disabled { opacity: .35; cursor: default; }
.stepper input { width: 74px; text-align: center; flex: none; }
.stepper__unit { color: var(--color-text-secondary); font-weight: 600; }
@media (max-width: 560px) {
  .icon-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .kind-grid, .two-col { grid-template-columns: minmax(0, 1fr); }
}
</style>
