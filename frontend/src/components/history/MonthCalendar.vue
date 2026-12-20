<script setup lang="ts">
import { computed } from 'vue'
import type { CalendarDayInfo, DateString } from '@/types'
import { getMonthDays, parseDateString } from '@/utils/date'

const props = defineProps<{
  weekdayLabels: string[]
  leadingBlanks: number
  days: CalendarDayInfo[]
  recordDots?: boolean
}>()
const previousMonthLastDay = computed(() => {
  if (!props.days[0]) return 0
  const first = parseDateString(props.days[0].date)
  return getMonthDays(first.getUTCFullYear(), first.getUTCMonth() - 1).length
})

const emit = defineEmits<{
  select: [date: DateString]
}>()

/** 完成率视觉等级：0% / 1-49% / 50-99% / 100% */
function rateClass(day: CalendarDayInfo): string {
  if (day.rate === null) return ''
  if (day.rate >= 100) return 'day--full'
  if (day.rate >= 50) return 'day--mid'
  if (day.rate > 0) return 'day--low'
  return 'day--zero'
}

function dateLabel(day: CalendarDayInfo): string {
  const summary = props.recordDots ? (day.recorded ? '，已有记录' : '')
    : day.rate === null ? '，完成率暂不可用' : `，完成率 ${day.rate}%`
  return day.date + summary + (day.isToday ? '，今天' : '')
}
</script>

<template>
  <div class="calendar" :class="{ 'calendar--dots': recordDots }">
    <div class="calendar__weekdays" aria-hidden="true">
      <span v-for="label in weekdayLabels" :key="label" class="calendar__weekday">{{ label }}</span>
    </div>
    <div class="calendar__grid">
      <span
        v-for="blank in leadingBlanks"
        :key="`blank-${blank}`"
        class="calendar__day calendar__day--blank"
        aria-hidden="true"
      >{{ recordDots ? previousMonthLastDay - leadingBlanks + blank : '' }}</span>
      <button
        v-for="day in days"
        :key="day.date"
        class="calendar__day"
        :class="[
          recordDots ? '' : rateClass(day),
          { 'calendar__day--today': day.isToday, 'calendar__day--selected': day.isSelected },
        ]"
        type="button"
        :aria-label="dateLabel(day)"
        :aria-pressed="day.isSelected"
        @click="emit('select', day.date)"
      >
        <span class="calendar__day-number">
          {{ day.dayNumber }}
          <i v-if="day.isToday && !recordDots" class="calendar__today-dot" aria-hidden="true" />
        </span>
        <i v-if="recordDots && day.recorded && !day.isSelected" class="calendar__record" aria-hidden="true" />
        <span v-else-if="!recordDots && day.rate !== null" class="calendar__day-rate">{{ day.rate }}%</span>
      </button>
      <span v-for="blank in recordDots ? (7 - (leadingBlanks + days.length) % 7) % 7 : 0" :key="`after-${blank}`"
        class="calendar__day calendar__day--blank" aria-hidden="true">{{ blank }}</span>
    </div>
  </div>
</template>

<style scoped>
.calendar {
  padding: var(--space-1) 0;
}

.calendar__weekdays,
.calendar__grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: var(--space-2);
}

.calendar__weekday {
  padding: var(--space-2) 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  text-align: center;
}

.calendar__day {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-1);
  min-height: 52px;
  padding: var(--space-1) var(--space-2);
  color: var(--color-text);
  background: var(--color-surface-2);
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.calendar__day:hover {
  border-color: var(--color-line);
  background: var(--color-surface);
}

.calendar__day--blank {
  min-height: 52px;
  background: transparent;
  cursor: default;
}

.calendar__day-number {
  position: relative;
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
  line-height: 1.2;
}

.calendar__today-dot {
  position: absolute;
  top: -3px;
  right: -7px;
  width: 5px;
  height: 5px;
  background: var(--color-amber);
  border-radius: 50%;
}

.calendar__day-rate {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  line-height: 1.1;
}

/* 完成率视觉等级 */
.day--zero {
  background: var(--color-surface-2);
}

.day--low {
  background: var(--color-amber-soft);
}

.day--low .calendar__day-rate {
  color: var(--color-amber-deep);
}

.day--mid {
  background: var(--color-primary-soft);
}

.day--mid .calendar__day-rate {
  color: var(--color-primary-deep);
}

.day--full,
.day--full:hover {
  background: var(--color-primary-deep);
}

.day--full .calendar__day-number,
.day--full .calendar__day-rate {
  color: #ffffff;
}

/* 今天：琥珀色圆点 + 细边框；选中：绿色描边，不混淆 */
.calendar__day--today {
  border-color: var(--color-amber);
}

.calendar__day--selected {
  border-color: var(--color-primary-deep);
  border-width: 2px;
}

.day--full.calendar__day--selected {
  box-shadow: inset 0 0 0 1px var(--color-surface);
}
.calendar--dots .calendar__day { position: relative; min-height: 41px; border-radius: 9px; background: transparent; }
.calendar--dots .calendar__day--blank { color: var(--color-text-secondary); }
.calendar--dots .calendar__day--today { border-color: transparent; font-weight: 600; }
.calendar--dots .calendar__day--selected, .calendar--dots .calendar__day--selected:hover {
  color: var(--color-primary-deep); background: var(--color-primary-soft); border: 1px solid var(--color-line);
}
.calendar--dots .calendar__day:not(.calendar__day--blank):hover { border-color: var(--color-line); }
.calendar__record { position: absolute; bottom: 4px; width: 6px; height: 6px; border-radius: 50%; background: var(--color-success); }

@media (max-width: 768px) {
  .calendar__weekdays,
  .calendar__grid {
    gap: var(--space-1);
  }

  .calendar__day {
    min-height: 54px;
    padding: var(--space-1);
  }

  .calendar__day-rate {
    display: none;
  }
}

/* 精修：星期字距、日期格圆角与悬停、选中柔光、键盘焦点 */
.calendar__weekday { letter-spacing: .18em; font-size: var(--font-size-xs); }
.calendar__day { border-radius: 12px; transition: background-color var(--motion-fast) ease, border-color var(--motion-fast) ease, transform var(--motion-fast) ease; }
.calendar__day:not(.calendar__day--blank):hover { background: var(--color-primary-soft); border-color: var(--color-primary-border); }
.calendar__day:not(.calendar__day--blank):active { transform: scale(.97); }
.calendar__day:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.calendar__day--blank { opacity: .45; }
.calendar--dots .calendar__day--selected { box-shadow: 0 2px 10px rgba(var(--color-primary-rgb), .18); font-weight: 600; }
.calendar--dots .calendar__day--today .calendar__day-number { color: var(--color-primary-deep); }
.calendar__record { box-shadow: 0 0 0 3px var(--color-primary-soft); }
.day--full .calendar__day-number, .day--full .calendar__day-rate { color: var(--color-on-primary); }
@media (prefers-reduced-motion: reduce) { .calendar__day { transition: none; } .calendar__day:active { transform: none; } }


/* 模拟器规格：7 列色块月历——有记录为主题浅色块，选中为深色块，今天描边 */
.calendar--dots .calendar__day { background: var(--color-surface-2); border-radius: 10px; }
.calendar--dots .calendar__day:has(.calendar__record) { background: var(--color-primary-soft); }
.calendar--dots .calendar__day--blank { background: transparent; }
.calendar--dots .calendar__day--today { border-color: var(--color-amber); }
.calendar--dots .calendar__day--selected, .calendar--dots .calendar__day--selected:hover {
  background: var(--color-primary-deep); color: var(--color-on-primary); border-color: transparent; }
.calendar--dots .calendar__day--selected .calendar__day-number { color: var(--color-on-primary); }

</style>
