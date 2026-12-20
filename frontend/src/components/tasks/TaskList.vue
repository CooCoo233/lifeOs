<script setup lang="ts">
import { Button } from 'ant-design-vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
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
    <li v-for="task in tasks" :key="task.id" class="task-row" :data-search-target="`tasks:${task.id}`" :class="{ 'task-row--done': task.status === 'done' }">
      <Button class="task-row__check" size="small" :aria-pressed="task.status === 'done'"
        :aria-label="task.status === 'done' ? '取消完成' : '标为完成'" :disabled="disabled" @click="$emit('toggle', task, $event)">
        <span v-if="task.status === 'done'" aria-hidden="true">✓</span>
      </Button>
      <div class="task-row__body">
        <p class="task-row__title" :class="{ 'task-row__title--done': task.status === 'done' }" :title="task.title">{{ task.title }}</p>
        <p v-if="task.note" class="task-row__note">{{ task.note }}</p>
        <div v-if="task.status === 'done' && !task.due" class="task-row__meta">已完成 · 无截止日期</div>
        <div v-else class="task-row__meta">
          <span>{{ taskPriorityLabels[task.priority] }}优先级</span>
          <span aria-hidden="true">·</span>
          <span v-if="task.due" class="task-row__date">
            <time :datetime="task.due">{{ task.due === today ? '今天' : task.due }}</time><span>截止</span>
          </span>
          <span v-else>无截止日期</span>
          <span v-if="isTaskOverdue(task, today)" class="task-row__overdue">已逾期</span>
        </div>
      </div>
      <div class="task-row__actions">
        <Button class="task-row__edit" size="small" type="text" aria-label="编辑任务" :disabled="disabled" @click="$emit('edit', task, $event)">编辑</Button>
        <Button size="small" type="text" danger aria-label="删除任务" :disabled="disabled" @click="$emit('remove', task)">
          <template #icon><BaseIcon :icon="icons.delete" /></template>
        </Button>
      </div>
      <span class="task-row__status">{{ taskStatusLabels[task.status] }}</span>
    </li>
  </ul>
</template>

<style scoped>
.task-list { display: grid; gap: 10px; margin: 0; padding: 0; list-style: none; }
.task-row {
  display: flex; align-items: center; gap: 14px; min-height: 66px; padding: 12px 16px;
  background: var(--color-surface); border: 1px solid var(--color-line-soft); border-radius: 18px;
  box-shadow: 0 4px 16px rgba(var(--color-overlay-rgb), 0.05);
  overflow-wrap: anywhere;
  transition: border-color var(--motion-fast) var(--motion-ease), box-shadow var(--motion-fast) var(--motion-ease);
}
.task-row__body { flex: 1; min-width: 0; }
.task-row__title {
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  font-weight: var(--font-weight-medium);
}
.task-row__title--done { color: var(--color-text-secondary); }
.task-row--done { background: var(--color-completed-surface); }
.task-row:hover, .task-row:focus-within { border-color: var(--color-primary-border); box-shadow: var(--shadow-sm); }
.task-row .task-row__check {
  flex: 0 0 27px; height: 27px; padding: 0; border-radius: 8px; border-color: var(--color-line-strong);
}
.task-row .task-row__check[aria-pressed='true']:not(:disabled) {
  color: var(--color-on-primary); background: var(--color-primary); border-color: var(--color-primary);
}
.task-row__note, .task-row__meta { color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.task-row__note { margin-top: 2px; }
.task-row__meta { margin-top: 4px; }
.task-row__meta, .task-row__actions, .task-row__date { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.task-row__overdue {
  padding: 0 8px; border-radius: var(--radius-pill); background: var(--color-danger-soft);
  color: var(--color-danger-deep); font-weight: 650;
}
.task-row__actions { margin-inline-start: auto; justify-content: flex-end; gap: 3px; opacity: 0; transition: opacity var(--motion-fast) var(--motion-ease); }
.task-row:is(:hover, :focus-within) .task-row__actions { opacity: 1; }
.task-row__actions .task-row__edit {
  min-width: 80px; height: 36px; border-radius: var(--radius-pill);
  background: var(--color-primary-soft); color: var(--color-primary-deep); font-weight: 600;
}
.task-row__status {
  min-width: clamp(36px, 10vw, 130px); color: var(--color-text-secondary);
  font-size: 12px; text-align: end; white-space: nowrap;
}
.task-row--done .task-row__status { color: var(--color-primary-deep); }
@media (hover: none) { .task-row__actions { opacity: 1; } }
@media (max-width: 550px) {
  .task-row { gap: 8px; padding: 10px 12px; }
  .task-row__actions { flex-wrap: nowrap; }
  .task-row__actions .task-row__edit { min-width: 0; }
  .task-row__status { min-width: 0; }
}
</style>
