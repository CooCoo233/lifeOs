<script setup lang="ts">
import { Button } from 'ant-design-vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import { computed } from 'vue'
import type { Task } from '@/types'
import SectionCard from '@/components/common/SectionCard.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { taskPriorityLabels, taskStatusLabels } from '@/data/taskLabels'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useTasksStore } from '@/stores'

const props = defineProps<{
  tasks: Task[]
  isToday: boolean
}>()

const doneCount = computed(() => props.tasks.filter((task) => task.status === 'done').length)
const store = useTasksStore()
const locked = computed(() => store.writing || Boolean(store.writeRecovery))
const { actionError, runAction } = useWriteFeedback(locked)
</script>

<template>
  <SectionCard title="任务概览">
    <template #action>
      <span class="count">{{ doneCount }} / {{ tasks.length }} 已完成</span>
    </template>
    <p v-if="actionError" class="task-list__error" role="alert">{{ actionError }}</p>
    <div v-if="store.writeRecovery" class="task-list__error" role="alert">
      写入结果未确认。<RouterLink to="/tasks">前往任务核对</RouterLink>
    </div>
    <EmptyState
      v-if="tasks.length === 0"
      :title="isToday ? '今天没有到期任务' : '当日没有到期任务'"
      hint="给自己留一点从容的时间"
    />
    <ul v-else class="task-list">
      <li v-for="task in tasks" :key="task.id" class="task-list__item">
        <span class="task-list__title" :class="{ 'task-list__title--done': task.status === 'done' }">
          {{ task.title }}
        </span>
        <BaseBadge :tone="`priority-${task.priority}`">
          {{ taskPriorityLabels[task.priority] }}
        </BaseBadge>
        <BaseBadge :tone="task.status">{{ taskStatusLabels[task.status] }}</BaseBadge>
        <Button
          size="small"
          :aria-label="`切换任务完成 ${task.title}`"
          :aria-pressed="task.status === 'done'"
          :disabled="locked"
          @click="runAction(() => store.toggleTask(task.id))"
        >{{ task.status === 'done' ? '撤销' : '完成' }}</Button>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.count {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.task-list__error {
  color: var(--color-danger-deep);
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
  overflow-wrap: anywhere;
}

.task-list__title--done {
  color: var(--color-text-muted);
  text-decoration: line-through;
}

</style>
