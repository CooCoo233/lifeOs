<script setup lang="ts">
import { computed } from 'vue'
import type { Task } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'

const props = defineProps<{
  tasks: Task[]
}>()

const priorityLabel: Record<Task['priority'], string> = {
  high: '高',
  medium: '中',
  low: '低',
}

const priorityClass: Record<Task['priority'], string> = {
  high: 'tag red',
  medium: 'tag amber',
  low: 'tag',
}

const statusLabel: Record<Task['status'], string> = {
  todo: '待开始',
  doing: '进行中',
  done: '已完成',
}

const doneCount = computed(() => props.tasks.filter((task) => task.status === 'done').length)
</script>

<template>
  <SectionCard title="任务概览">
    <template #action>
      <span class="tag blue">{{ doneCount }} / {{ tasks.length }} 已完成</span>
    </template>
    <ul class="task-list">
      <li v-for="task in tasks" :key="task.id" class="task-list__item">
        <span class="task-list__title" :class="{ 'task-list__title--done': task.status === 'done' }">
          {{ task.title }}
        </span>
        <span :class="priorityClass[task.priority]">{{ priorityLabel[task.priority] }}</span>
        <span class="task-list__status">{{ statusLabel[task.status] }}</span>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.task-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: 0;
  margin: 0;
  list-style: none;
}

.task-list__item {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.task-list__title {
  flex: 1;
}

.task-list__title--done {
  color: var(--color-text-muted);
  text-decoration: line-through;
}

.tag {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  padding: 3px 8px;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-pill);
  color: var(--color-text-secondary);
  background: var(--color-surface-2);
  font-size: var(--font-size-xs);
  white-space: nowrap;
}

.tag.blue {
  color: var(--color-blue);
  border-color: var(--color-blue-deep);
  background: var(--color-blue-deep);
}

.tag.amber {
  color: var(--color-amber);
  border-color: var(--color-amber-deep);
  background: var(--color-amber-deep);
}

.tag.red {
  color: var(--color-danger);
  border-color: var(--color-danger-deep);
  background: var(--color-danger-deep);
}

.task-list__status {
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}
</style>