<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { icons } from '@/assets/icons'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { taskPriorityLabels, taskStatusLabels } from '@/data/taskLabels'
import type { DateString, Task } from '@/types'
import { isTaskOverdue } from '@/utils/tasks'

defineProps<{ tasks: Task[]; today: DateString; disabled?: boolean }>()
defineEmits<{
  edit: [task: Task, event: MouseEvent]
  toggle: [task: Task, event: MouseEvent]
  remove: [task: Task]
}>()
</script>

<template>
  <ul class="task-list">
    <li v-for="task in tasks" :key="task.id" class="task-row">
      <div class="task-row__body">
        <p class="task-row__title" :class="{ 'task-row__title--done': task.status === 'done' }">{{ task.title }}</p>
        <p v-if="task.note" class="task-row__note">{{ task.note }}</p>
        <div class="task-row__meta">
          <BaseBadge :tone="task.status">{{ taskStatusLabels[task.status] }}</BaseBadge>
          <BaseBadge :tone="`priority-${task.priority}`">{{ taskPriorityLabels[task.priority] }}优先级</BaseBadge>
          <span v-if="task.due" class="task-row__date">
            <BaseIcon :symbol-id="icons.calendar" :size="14" />
            <time :datetime="task.due">{{ task.due === today ? '今天' : task.due }}</time>
          </span>
          <span v-else>无截止日期</span>
          <BaseBadge v-if="isTaskOverdue(task, today)" tone="overdue">已逾期</BaseBadge>
        </div>
      </div>
      <div class="task-row__actions">
        <Button size="small" :aria-pressed="task.status === 'done'" :disabled="disabled" @click="$emit('toggle', task, $event)">
          {{ task.status === 'done' ? '取消完成' : '标为完成' }}
        </Button>
        <Button size="small" type="text" aria-label="编辑任务" :disabled="disabled" @click="$emit('edit', task, $event)">
          <template #icon><BaseIcon symbol-id="icon-edit" /></template>
        </Button>
        <Button size="small" type="text" danger aria-label="删除任务" :disabled="disabled" @click="$emit('remove', task)">
          <template #icon><BaseIcon symbol-id="icon-delete" /></template>
        </Button>
      </div>
    </li>
  </ul>
</template>

<style scoped>
.task-list {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.task-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2) var(--space-4);
  padding: var(--space-3) var(--space-4);
  background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-sm);
  overflow-wrap: anywhere;
}

.task-row__body {
  flex: 1 1 12rem;
  min-width: 0;
}

.task-row__title {
  font-weight: var(--font-weight-semibold);
}

.task-row__title--done {
  color: var(--color-text-secondary);
  text-decoration: line-through;
}

.task-row__note,
.task-row__meta {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.task-row__meta {
  margin-top: var(--space-1);
}

.task-row__meta,
.task-row__actions,
.task-row__date {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.task-row__actions {
  margin-inline-start: auto;
}
</style>
