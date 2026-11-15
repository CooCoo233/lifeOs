<script setup lang="ts">
import type { CalendarDayInfo, DateString } from '@/types'

defineProps<{
  weekdayLabels: string[]
  leadingBlanks: number
  days: CalendarDayInfo[]
}>()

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
</script>

<template>
  <div class="calendar">
    <div class="calendar__weekdays" aria-hidden="true">
      <span v-for="label in weekdayLabels" :key="label" class="calendar__weekday">{{ label }}</span>
    </div>
    <div class="calendar__grid">
      <span
        v-for="blank in leadingBlanks"
        :key="`blank-${blank}`"
        class="calendar__day calendar__day--blank"
        aria-hidden="true"
      />
      <button
        v-for="day in days"
        :key="day.date"
        class="calendar__day"
        :class="[
          rateClass(day),
          { 'calendar__day--today': day.isToday, 'calendar__day--selected': day.isSelected },
        ]"
        type="button"
        :aria-label="`${day.date}，${day.rate === null ? '完成率暂不可用' : `完成率 ${day.rate}%`}${day.isToday ? '，今天' : ''}`"
        :aria-pressed="day.isSelected"
        @click="emit('select', day.date)"
      >
        <span class="calendar__day-number">
          {{ day.dayNumber }}
          <i v-if="day.isToday" class="calendar__today-dot" aria-hidden="true" />
        </span>
        <span v-if="day.rate !== null" class="calendar__day-rate">{{ day.rate }}%</span>
      </button>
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
  min-height: 68px;
  padding: var(--space-2);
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
  min-height: 68px;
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
  color: var(--color-text-muted);
  font-size: 10px;
  line-height: 1;
}

/* 完成率视觉等级 */
.day--zero {
  background: var(--color-surface-2);
}

.day--zero .calendar__day-rate {
  color: var(--color-text-muted);
}

.day--low {
  background: var(--color-amber-soft);
}

.day--low .calendar__day-rate {
  color: var(--color-amber);
}

.day--mid {
  background: var(--color-primary-soft);
}

.day--mid .calendar__day-rate {
  color: var(--color-primary-deep);
}

.day--full {
  background: var(--color-primary);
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
</style>
