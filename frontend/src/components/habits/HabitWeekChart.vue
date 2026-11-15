<script setup lang="ts">
import { Tooltip } from 'ant-design-vue'
import { computed } from 'vue'
import EmptyState from '@/components/common/EmptyState.vue'
import type { CompletionSummary, DateString } from '@/types'
import { formatFullDate, formatWeekday } from '@/utils/date'

const props = defineProps<{
  days: Readonly<Record<DateString, CompletionSummary>>
  selectedDate: DateString
}>()

const points = computed(() => Object.entries(props.days).map(([date, day]) => {
  const rate = day.total > 0 ? Math.min(100, Math.max(0, day.rate)) : null
  const result = rate === null ? '暂无习惯可统计' : `${day.done} / ${day.total} 项已完成 · ${rate}%`
  return { date, rate, weekday: formatWeekday(date).slice(-1), label: `${formatFullDate(date)} · ${result}` }
}))
</script>

<template>
  <p class="week-chart__caption">近一周的完成节奏</p>
  <ol v-if="points.some((point) => point.rate !== null)" class="week-chart" aria-label="近七日习惯完成率">
    <li
      v-for="point in points"
      :key="point.date"
      class="week-chart__day"
      :aria-current="point.date === selectedDate ? 'date' : undefined"
    >
      <Tooltip :title="point.label" :trigger="['hover', 'focus']">
        <div class="week-chart__track" tabindex="0" role="img" :aria-label="point.label">
          <span v-if="point.rate !== null" class="week-chart__bar" :style="{ height: `${point.rate}%` }" aria-hidden="true" />
          <span v-else class="week-chart__missing" aria-hidden="true">—</span>
        </div>
      </Tooltip>
      <time class="week-chart__weekday" :datetime="point.date" aria-hidden="true">{{ point.weekday }}</time>
    </li>
  </ol>
  <EmptyState v-else title="暂无习惯可统计" hint="添加习惯后，这里会显示每天的完成率。" />
</template>

<style scoped>
.week-chart__caption {
  margin-bottom: var(--space-3);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.week-chart {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

.week-chart__day {
  display: grid;
  justify-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.week-chart__track {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  width: min(100%, var(--space-6));
  height: calc(var(--space-6) * 3);
  background: var(--color-surface-3);
  border-radius: var(--radius-sm);
}

.week-chart__bar {
  width: 100%;
  background: var(--color-primary-border);
  border-radius: var(--radius-sm);
}

.week-chart__missing {
  align-self: center;
  color: var(--color-text-secondary);
}

.week-chart__weekday {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.week-chart__day[aria-current='date'] .week-chart__bar {
  background: var(--color-primary);
}

.week-chart__day[aria-current='date'] .week-chart__weekday {
  color: var(--color-primary-deep);
  font-weight: var(--font-weight-semibold);
}
</style>
