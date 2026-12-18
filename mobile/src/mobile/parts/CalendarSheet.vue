<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import { addMonths, getMonthDays, getWeekday, parseDateString } from '@/utils/date'
import type { DateString } from '@/types'

const props = defineProps<{ value?: string; today: DateString }>()
const emit = defineEmits<{ close: []; pick: [value: string] }>()
const cursor = ref<DateString>(props.value && /^\d{4}-\d{2}-\d{2}$/.test(props.value) ? props.value : props.today)
watch(() => props.value, (value) => { if (value) cursor.value = value })
const draft = ref(props.value && /^\d{4}-\d{2}-\d{2}$/.test(props.value) ? props.value : props.today)
watch(() => props.value, (value) => { if (value) draft.value = value })
const days = computed(() => getMonthDays(parseDateString(cursor.value).getUTCFullYear(), parseDateString(cursor.value).getUTCMonth()))
const blanks = computed(() => (getWeekday(days.value[0]) + 6) % 7)
const label = computed(() => `${cursor.value.slice(0, 4)} 年 ${Number(cursor.value.slice(5, 7))} 月`)
function confirm() { emit('pick', draft.value) }
</script>

<template>
  <BottomSheet title="选择日期" stacked @close="emit('close')">
    <div class="picker-cal">
      <div class="picker-month-head">
        <strong class="picker-month">{{ label }}</strong>
        <div class="month-nav">
          <button type="button" aria-label="上个月" @click="cursor = addMonths(cursor, -1)">
            <svg class="is-prev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
          </button>
          <button type="button" aria-label="下个月" @click="cursor = addMonths(cursor, 1)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
          </button>
        </div>
      </div>
      <div class="weekday-row" aria-hidden="true">
        <span v-for="name in ['一', '二', '三', '四', '五', '六', '日']" :key="name">{{ name }}</span>
      </div>
      <div class="picker-grid" aria-label="月历">
        <span v-for="index in blanks" :key="`b${index}`" />
        <button
          v-for="day in days"
          :key="day"
          class="picker-day"
          :class="{ sel: day === draft, 'is-today': day === today }"
          type="button"
          :aria-pressed="day === draft"
          :aria-label="day === today ? `${day}，今天` : day"
          @click="draft = day"
        >
          {{ Number(day.slice(-2)) }}<i class="hdot" aria-hidden="true" />
        </button>
      </div>
    </div>
    <template #footer>
      <div class="picker-foot">
        <button class="cancel" type="button" @click="emit('close')">取消</button>
        <button class="save" type="button" @click="confirm">确定</button>
      </div>
    </template>
  </BottomSheet>
</template>

<style scoped>
/* 原型 .picker-cal/.picker-day：浅面月历卡，选中日实色胶囊，今天描边 + 小圆点。 */
.picker-cal {
  margin-top: 14px;
  padding: 14px 14px 13px;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: var(--surface);
}
.picker-month-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0 2px 12px;
}
.picker-month {
  font-size: 16.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.month-nav { display: flex; gap: 8px; }
.month-nav button {
  display: grid;
  width: 36px;
  height: 36px;
  place-items: center;
  border: 1px solid var(--line);
  border-radius: 50%;
  background: var(--surface);
  color: var(--ink-2);
}
.month-nav button svg { width: 17px; height: 17px; }
.month-nav button svg.is-prev { transform: rotate(180deg); }
.month-nav button:active { background: var(--primary-soft); color: var(--primary-ink); }
.month-nav button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}

.weekday-row {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 5px;
  margin-bottom: 6px;
}
.weekday-row span {
  font-size: 11.5px;
  font-weight: 600;
  text-align: center;
  color: var(--ink-3);
}

.picker-grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 5px;
}
.picker-day {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  height: 45px;
  border: 1.5px solid transparent;
  border-radius: 12px;
  background: var(--card);
  color: var(--ink);
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1.15;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.picker-day .hdot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: transparent;
}
.picker-day.is-today { border-color: var(--primary); color: var(--primary-ink); }
.picker-day.is-today .hdot { background: currentColor; }
.picker-day.sel {
  border-color: var(--primary);
  background: var(--primary);
  color: var(--on-primary);
  font-weight: 700;
  box-shadow: var(--seg-shadow);
}
.picker-day:focus-visible {
  outline: none;
  border-color: var(--primary);
  box-shadow: 0 0 0 3px var(--primary-soft);
}

/* 原型 .picker-foot：取消固定 104，确定占满剩余。 */
.picker-foot { display: flex; gap: 10px; }
.picker-foot .cancel {
  flex: 0 0 104px;
  min-height: 52px;
  padding: 13px;
  border-radius: 16px;
  background: var(--surface-2);
  color: var(--ink-2);
  font-size: 15px;
  font-weight: 600;
}
.picker-foot .save {
  flex: 1;
  min-height: 52px;
  padding: 14px;
  border-radius: 16px;
  background: var(--primary);
  color: var(--on-primary);
  font-size: 15.5px;
  font-weight: 700;
}
.picker-foot .save:active { transform: scale(0.99); }
.picker-foot button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}

@media (prefers-reduced-motion: reduce) {
  .picker-day { transition: none; }
  .picker-foot .save:active { transform: none; }
}
</style>
