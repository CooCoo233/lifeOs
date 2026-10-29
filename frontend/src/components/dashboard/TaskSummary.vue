<script setup lang="ts">
import { computed } from 'vue'
import type { Task } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'
import EmptyState from '@/components/common/EmptyState.vue'

const props = defineProps<{
  tasks: Task[]
}>()

const priorityLabel: Record<Task['priority'], string> = {
  high: '高',
  medium: '中',
  low: '低',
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
      <span class="count">{{ doneCount }} / {{ tasks.length }} 已完成</span>
    </template>
    <EmptyState
      v-if="tasks.length === 0"
      title="今天没有到期任务"
      hint="给自己留一点从容的时间"
    />
    <ul v-else class="task-list">
      <li v-for="task in tasks" :key="task.id" class="task-list__item">
        <span class="task-list__title" :class="{ 'task-list__title--done': task.status === 'done' }">
          {{ task.title }}
        </span>
        <span class="task-list__tag" :class="`task-list__tag--${task.priority}`">
          {{ priorityLabel[task.priority] }}
        </span>
        <span class="task-list__status">{{ statusLabel[task.status] }}</span>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.count {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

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
  min-width: 0;
}

.task-list__title--done {
  color: var(--color-text-muted);
  text-decoration: line-through;
}

.task-list__tag {
  flex-shrink: 0;
  padding: 1px var(--space-2);
  border-radius: var(--radius-pill);
  font-size: var(--font-size-xs);
}

.task-list__tag--high {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.task-list__tag--medium {
  color: var(--color-amber);
  background: var(--color-amber-soft);
}

.task-list__tag--low {
  color: var(--color-text-secondary);
  background: var(--color-surface-3);
}

.task-list__status {
  flex-shrink: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}
</style>