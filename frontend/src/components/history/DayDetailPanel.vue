<script setup lang="ts">
import { computed } from 'vue'
import type { DailyRecord, Task } from '@/types'
import { formatDisplayDate, todayString } from '@/utils/date'
import EmptyState from '@/components/common/EmptyState.vue'

const props = defineProps<{
  record: DailyRecord
}>()


const statusLabel: Record<Task['status'], string> = {
  todo: '待开始',
  doing: '进行中',
  done: '已完成',
}

const priorityLabel: Record<Task['priority'], string> = {
  high: '高',
  medium: '中',
  low: '低',
}

/** 逾期：截止日期早于今天且未完成（基于当前真实数据推导） */
function isOverdue(task: Task): boolean {
  return Boolean(task.due && task.due < todayString() && task.status !== 'done')
}
</script>

<template>
  <div class="day-detail">

    <section class="day-detail__section">
      <h4 class="day-detail__title">
        习惯
        <span class="day-detail__count">{{ record.habits.length }} 项</span>
      </h4>
      <EmptyState v-if="record.habits.length === 0" title="当天没有习惯记录" />
      <ul v-else class="detail-list">
        <li v-for="habit in record.habits" :key="habit.id" class="detail-row">
          <span
            class="detail-row__status"
            :class="{ 'detail-row__status--done': habit.completed }"
            aria-hidden="true"
          >
            {{ habit.completed ? '✓' : '○' }}
          </span>
          <div class="detail-row__body">
            <p
              class="detail-row__name"
              :class="{ 'detail-row__name--done': habit.completed }"
            >
              {{ habit.name }}
            </p>
            <p v-if="habit.note" class="detail-row__note">{{ habit.note }}</p>
          </div>
          <span class="detail-row__meta">{{ habit.completed ? '已完成' : '未完成' }}</span>
        </li>
      </ul>
    </section>

    <section class="day-detail__section">
      <h4 class="day-detail__title">
        每日计划
        <span class="day-detail__count">{{ record.plans.length }} 项</span>
      </h4>
      <EmptyState v-if="record.plans.length === 0" title="当天没有计划记录" />
      <ul v-else class="detail-list">
        <li v-for="plan in record.plans" :key="plan.id" class="detail-row">
          <span v-if="plan.time" class="detail-row__time">{{ plan.time }}</span>
          <span v-else class="detail-row__time detail-row__time--empty">未设置时间</span>
          <div class="detail-row__body">
            <p class="detail-row__name" :class="{ 'detail-row__name--done': plan.done }">
              {{ plan.title }}
            </p>
          </div>
          <span
            class="detail-row__meta"
            :class="{ 'detail-row__meta--done': plan.done }"
          >
            {{ plan.done ? '已完成' : '未完成' }}
          </span>
        </li>
      </ul>
    </section>

    <section class="day-detail__section">
      <h4 class="day-detail__title">
        任务
        <span class="day-detail__count">{{ record.tasks.length }} 项</span>
      </h4>
      <EmptyState
        v-if="record.tasks.length === 0"
        title="当天没有截止任务"
        hint="无截止日期的任务属于「未安排」，不计入历史统计"
      />
      <ul v-else class="detail-list">
        <li v-for="task in record.tasks" :key="task.id" class="detail-row">
          <div class="detail-row__body">
            <p class="detail-row__name" :class="{ 'detail-row__name--done': task.status === 'done' }">
              {{ task.title }}
            </p>
            <p v-if="task.note" class="detail-row__note">{{ task.note }}</p>
          </div>
          <span class="detail-row__meta">截止 {{ task.due ? formatDisplayDate(task.due) : '未设置' }}</span>
          <span class="tag" :class="`tag--${task.priority}`">{{ priorityLabel[task.priority] }}</span>
          <span
            class="tag"
            :class="`tag--status-${task.status}`"
          >
            {{ statusLabel[task.status] }}
          </span>
          <span v-if="isOverdue(task)" class="tag tag--overdue">已逾期</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.day-detail {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.day-detail__section {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.day-detail__title {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--font-size-base);
}

.day-detail__count {
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
  font-weight: 400;
}

.detail-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: 0;
  margin: 0;
  list-style: none;
}

.detail-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-sm);
}

.detail-row__status {
  flex-shrink: 0;
  color: var(--color-text-muted);
}

.detail-row__status--done {
  color: var(--color-primary);
  font-weight: 700;
}

.detail-row__time {
  flex-shrink: 0;
  width: 70px;
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.detail-row__time--empty {
  color: var(--color-text-muted);
}

.detail-row__body {
  flex: 1;
  min-width: 0;
}

.detail-row__name {
  font-size: var(--font-size-sm);
  overflow-wrap: anywhere;
}

.detail-row__name--done {
  color: var(--color-text-muted);
  text-decoration: line-through;
}

.detail-row__note {
  margin-top: 1px;
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}

.detail-row__meta {
  flex-shrink: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}

.detail-row__meta--done {
  color: var(--color-primary);
}

.tag {
  flex-shrink: 0;
  padding: 1px var(--space-2);
  border-radius: var(--radius-pill);
  font-size: var(--font-size-xs);
  white-space: nowrap;
}

.tag--high {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.tag--medium {
  color: var(--color-amber);
  background: var(--color-amber-soft);
}

.tag--low {
  color: var(--color-text-secondary);
  background: var(--color-surface-3);
}

.tag--status-todo {
  color: var(--color-text-secondary);
  background: var(--color-surface-3);
}

.tag--status-doing {
  color: var(--color-blue);
  background: var(--color-blue-soft);
}

.tag--status-done {
  color: var(--color-primary);
  background: var(--color-primary-soft);
}

.tag--overdue {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

@media (max-width: 768px) {
  .detail-row {
    flex-wrap: wrap;
  }

  .detail-row__body {
    flex-basis: 100%;
  }
}
</style>