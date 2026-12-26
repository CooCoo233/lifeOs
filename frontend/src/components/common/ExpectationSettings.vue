<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BaseIcon from './BaseIcon.vue'
import { icons } from '@/assets/icons'
import type { DateString } from '@/types'
import { businessDate, getMonthDays, getMonthWeekLayout, parseDateString } from '@/utils/date'
import { daysBetween, stageEnd, type ExpectMode } from '@/stores/itemSettings'

export interface ExpectationDraft {
  expectMode: ExpectMode
  stageStart: DateString
  stageDays: number
  skipDates: DateString[]
}

const props = defineProps<{ modelValue: ExpectationDraft; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: ExpectationDraft] }>()
const today = businessDate()
const custom = ref(![7, 21, 30].includes(props.modelValue.stageDays))
const cursor = ref(today.slice(0, 7) + '-01')
const renewedNote = ref('')

watch(() => props.modelValue.stageDays, (days) => {
  if (![7, 21, 30].includes(days)) custom.value = true
})

const end = computed(() => stageEnd(props.modelValue.stageStart, props.modelValue.stageDays))
const remaining = computed(() => Math.max(0, daysBetween(today, end.value) + 1))
const monthDays = computed(() => {
  const parsed = parseDateString(cursor.value)
  return getMonthDays(parsed.getUTCFullYear(), parsed.getUTCMonth())
})
const blanks = computed(() => getMonthWeekLayout(cursor.value, 1).leadingBlanks)
const monthLabel = computed(() => {
  const parsed = parseDateString(cursor.value)
  return `${parsed.getUTCFullYear()} 年 ${parsed.getUTCMonth() + 1} 月`
})

function update(patch: Partial<ExpectationDraft>) {
  emit('update:modelValue', { ...props.modelValue, ...patch })
}
function setMode(mode: ExpectMode) {
  renewedNote.value = ''
  update(mode === 'stage' && !props.modelValue.stageStart
    ? { expectMode: mode, stageStart: today }
    : { expectMode: mode })
}
function pickDays(days: number) {
  custom.value = false
  renewedNote.value = ''
  update({ stageDays: days, stageStart: props.modelValue.stageStart || today })
}
function setDays(value: number) {
  const days = Math.max(1, Math.min(365, Math.round(value) || 1))
  renewedNote.value = ''
  update({ stageDays: days })
}
function renew() {
  const add = props.modelValue.stageDays
  const next = today <= end.value
    ? { stageStart: props.modelValue.stageStart, stageDays: props.modelValue.stageDays + add }
    : { stageStart: today, stageDays: add }
  update(next)
  const nextEnd = stageEnd(next.stageStart, next.stageDays)
  renewedNote.value = `已续期至 ${nextEnd}，还剩 ${Math.max(0, daysBetween(today, nextEnd) + 1)} 天，保存后生效`
}
function shiftMonth(delta: number) {
  const parsed = parseDateString(cursor.value)
  const next = new Date(Date.UTC(parsed.getUTCFullYear(), parsed.getUTCMonth() + delta, 1))
  cursor.value = next.toISOString().slice(0, 10)
}
function toggleSkip(day: DateString) {
  if (day < today) return
  const skipDates = props.modelValue.skipDates.includes(day)
    ? props.modelValue.skipDates.filter((item) => item !== day)
    : [...props.modelValue.skipDates, day].sort()
  update({ skipDates })
}
</script>

<template>
  <div class="expect">
    <span class="expect__label">打卡方式</span>
    <div class="expect__list" role="radiogroup" aria-label="打卡方式">
      <button type="button" role="radio" :aria-checked="modelValue.expectMode === 'manual'"
        :class="{ 'is-on': modelValue.expectMode === 'manual' }" :disabled="disabled" @click="setMode('manual')">
        <strong>手动打卡</strong><small>每日手动确认</small>
      </button>
      <button type="button" role="radio" :aria-checked="modelValue.expectMode === 'long'"
        :class="{ 'is-on': modelValue.expectMode === 'long' }" :disabled="disabled" @click="setMode('long')">
        <strong>长期预期</strong><small>持续自动完成打卡，例外再标注</small>
      </button>
      <button type="button" role="radio" :aria-checked="modelValue.expectMode === 'stage'"
        :class="{ 'is-on': modelValue.expectMode === 'stage' }" :disabled="disabled" @click="setMode('stage')">
        <strong>阶段预期</strong><small>限定期内自动完成，到期转手动</small>
      </button>
    </div>
    <p class="expect__note">“预期”适合天天做的习惯：系统先按完成记，没做到时你再改。灰色空心勾是预期，实心勾是实际打卡；统计只认实际。</p>

    <template v-if="modelValue.expectMode === 'stage'">
      <span class="expect__label">阶段天数</span>
      <div class="expect__row" role="group" aria-label="阶段天数">
        <button v-for="days in [7, 21, 30]" :key="days" type="button" class="expect__chip"
          :class="{ 'is-on': !custom && modelValue.stageDays === days }" :disabled="disabled"
          @click="pickDays(days)">{{ days }} 天</button>
        <button type="button" class="expect__chip" :class="{ 'is-on': custom }" :disabled="disabled"
          @click="custom = true">自定义</button>
        <span v-if="custom" class="expect__stepper">
        <button type="button" aria-label="阶段少一天" :disabled="disabled || modelValue.stageDays <= 1"
          @click="setDays(modelValue.stageDays - 1)">−</button>
        <input :value="modelValue.stageDays" type="text" inputmode="numeric" aria-label="自定义阶段天数"
          :disabled="disabled" @change="setDays(Number(($event.target as HTMLInputElement).value))" />
        <span>天</span>
        <button type="button" aria-label="阶段多一天" :disabled="disabled || modelValue.stageDays >= 365"
          @click="setDays(modelValue.stageDays + 1)">＋</button>
        </span>
      </div>
      <p class="expect__note" role="status">
        {{ modelValue.stageStart }} 至 {{ end }}<template v-if="remaining > 0">，还剩 {{ remaining }} 天</template><template v-else>，阶段预期已结束</template>
      </p>
      <button type="button" class="expect__renew" :disabled="disabled" @click="renew">
        续期 {{ modelValue.stageDays }} 天
      </button>
      <p v-if="renewedNote" class="expect__note" role="status">{{ renewedNote }}</p>
    </template>

    <span class="expect__label">例外日期</span>
    <p class="expect__note">提前标好要跳过的日子：不算未完成，也不打断连续。过去的日子不能再标。</p>
    <div class="expect__cal">
      <div class="expect__cal-head">
        <button type="button" aria-label="例外日期上个月" :disabled="disabled" @click="shiftMonth(-1)">
          <BaseIcon :icon="icons.previous" :size="20" />
        </button>
        <strong>{{ monthLabel }}</strong>
        <button type="button" aria-label="例外日期下个月" :disabled="disabled" @click="shiftMonth(1)">
          <BaseIcon :icon="icons.next" :size="20" />
        </button>
      </div>
      <div class="expect__grid" aria-label="例外日期小日历">
        <span v-for="label in ['一', '二', '三', '四', '五', '六', '日']" :key="label" class="expect__week">{{ label }}</span>
        <span v-for="blank in blanks" :key="`blank-${blank}`" />
        <button v-for="day in monthDays" :key="day" type="button" class="expect__day"
          :class="{ 'is-on': modelValue.skipDates.includes(day), 'is-today': day === today }"
          :disabled="disabled || day < today" :aria-pressed="modelValue.skipDates.includes(day)"
          :aria-label="`${day}${modelValue.skipDates.includes(day) ? '，已标跳过' : ''}`"
          @click="toggleSkip(day)">{{ Number(day.slice(-2)) }}</button>
      </div>
      <p v-if="modelValue.skipDates.length" class="expect__note">
        已标跳过 {{ modelValue.skipDates.length }} 天：{{ modelValue.skipDates.join('、') }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.expect { display: grid; gap: 10px; min-width: 0; }
.expect__label { color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 650; }
.expect__note { color: var(--color-text-secondary); font-size: 12.5px; line-height: 1.6; }
.expect__list { display: grid; gap: 8px; }
.expect__list button {
  display: grid; gap: 2px; min-height: 52px; padding: 10px 14px; text-align: start;
  border: 1.5px solid var(--color-line); border-radius: 13px; background: var(--color-surface);
  color: var(--color-text-secondary); font: inherit; cursor: pointer;
}
.expect__list strong { color: var(--color-text); }
.expect__list small { font-size: 12.5px; }
.expect__list button.is-on, .expect__chip.is-on, .expect__day.is-on {
  border-color: var(--color-primary); background: var(--color-primary-soft); color: var(--color-primary-deep);
}
.expect__list button.is-on strong { color: var(--color-primary-deep); }
.expect__row { display: flex; flex-wrap: wrap; gap: 8px; }
.expect__chip, .expect__renew {
  min-height: 40px; padding: 7px 12px; border: 1.5px solid var(--color-line); border-radius: 999px;
  background: var(--color-surface); color: var(--color-text-secondary); font: inherit; cursor: pointer;
}
.expect__chip.is-on, .expect__renew { font-weight: 700; }
.expect__renew { justify-self: start; border-color: var(--color-primary); color: var(--color-primary-deep); background: var(--color-primary-soft); }
.expect__stepper { display: flex; align-items: center; gap: 6px; flex: none; }
.expect__stepper button {
  width: 36px; height: 36px; border: 1px solid var(--color-line); border-radius: 11px;
  background: var(--color-surface); color: var(--color-primary-deep); font: inherit; font-size: 18px; font-weight: 700; cursor: pointer;
}
.expect__stepper input {
  width: 60px; min-height: 38px; padding-inline: 8px; text-align: center;
  border: 1px solid var(--color-line-strong); border-radius: var(--radius-md);
  background: var(--color-surface); color: inherit; font: inherit;
}
.expect__cal { display: grid; gap: 8px; width: min(360px, 100%); justify-self: start; box-sizing: border-box; padding: 12px; border: 1px solid var(--color-line); border-radius: 14px; background: var(--color-surface); }
.expect__cal-head { display: flex; align-items: center; justify-content: space-between; }
.expect__cal-head button {
  display: grid; place-items: center; width: 40px; height: 40px; padding: 0;
  border: 0; border-radius: 12px; background: var(--color-surface-3); color: var(--color-text-secondary); cursor: pointer;
}
.expect__grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.expect__week { text-align: center; color: var(--color-text-muted); font-size: 12px; line-height: 28px; }
.expect__day {
  min-height: 38px; padding: 0; border: 1.5px solid transparent; border-radius: 11px;
  background: transparent; color: inherit; font: inherit; cursor: pointer;
}
.expect__day.is-today { border-color: var(--color-primary-border); font-weight: 700; }
.expect__day:disabled { opacity: .32; cursor: default; }
button:disabled { cursor: default; }
</style>
