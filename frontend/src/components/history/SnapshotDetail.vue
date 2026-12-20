<script setup lang="ts">
import { computed } from 'vue'
import type { HistorySnapshotResourceV2, HistorySnapshotResourceV3 } from '@/types/historyV14'
import { formatBusinessTimestamp } from '@/utils/date'
import { isWireObject } from '@/utils/wire'

const props = defineProps<{ snapshot: HistorySnapshotResourceV2 | HistorySnapshotResourceV3 }>()
const v3 = computed(() => props.snapshot.schema_version === 3 ? props.snapshot.daily_history : undefined)
const plan = computed(() => v3.value?.task_plan ?? props.snapshot.summary.task_plan)
const actual = computed(() => {
  if (!v3.value) return props.snapshot.summary.recorded_task_completions
  const count = v3.value.actual_completion_count
  return isWireObject(count) && typeof count.value === 'number' ? count.value : null
})
const tasks = computed(() => props.snapshot.record.tasks)
const paths = computed(() => props.snapshot.schema_version === 3 ? props.snapshot.task_paths : null)
const status = {
  not_started: '未开始', in_progress: '进行中', on_hold: '暂停', archived: '已归档',
  completed: '已完成', skipped: '已跳过', pending: '待确认',
}
</script>

<template>
  <div class="frozen-detail">
    <p>快照版本 v{{ snapshot.schema_version }}</p>
    <p v-if="isWireObject(plan) && typeof plan.total === 'number' && typeof plan.done === 'number'">
      计划执行 {{ plan.done }} / {{ plan.total }}
      <template v-if="typeof plan.rate === 'number'"> · {{ plan.rate }}%</template>
      <template v-if="typeof plan.unknown_count === 'number' && plan.unknown_count > 0">
        · {{ plan.unknown_count }} 项完成时间未知
      </template>
    </p>
    <p v-else>计划执行记录未知</p>
    <p>实际完成 {{ actual ?? '未知' }} · 已记录 {{ snapshot.summary.recorded_task_completions }} 次</p>
    <p>习惯 {{ snapshot.summary.habits.done }} / {{ snapshot.summary.habits.total }}</p>
    <section v-if="snapshot.record.habits.length">
      <h4>习惯</h4>
      <ul><li v-for="habit in snapshot.record.habits" :key="habit.id">{{ habit.name }} · {{ habit.completed ? '已完成' : '未完成' }}</li></ul>
    </section>
    <section v-if="snapshot.record.plans.length">
      <h4>旧每日计划</h4>
      <ul><li v-for="item in snapshot.record.plans" :key="item.id">{{ item.title }} · {{ item.time ?? '未设置时间' }} · {{ item.done ? '已完成' : '未完成' }}</li></ul>
    </section>
    <section v-if="tasks.length">
      <h4>任务</h4>
      <ul>
        <li v-for="task in tasks" :key="task.id">
          {{ task.title }} · {{ status[task.life] }}
          <template v-if="task.outcome !== 'open'"> · {{ status[task.outcome] }}</template>
          <small v-if="task.scheduled_date"> · 执行 {{ task.scheduled_date }}</small>
          <small v-if="task.arrangement_date"> · 安排 {{ task.arrangement_date }} {{ task.arrangement_time }}</small>
          <small v-if="task.due"> · 截止 {{ task.due }}</small>
          <small v-if="task.completed_at"> · 实际完成 {{ formatBusinessTimestamp(task.completed_at) }}</small>
          <small v-else-if="task.outcome === 'completed'"> · 原始时间未知</small>
          <ul v-if="paths?.[task.id]?.length">
            <li v-for="(path, index) in paths[task.id]" :key="index">
              {{ path.plan_name ?? path.plan_id }}<template v-if="path.phase_name"> · {{ path.phase_name }}</template>
            </li>
          </ul>
        </li>
      </ul>
    </section>
    <section v-if="snapshot.record.completions.length">
      <h4>完成事件</h4>
      <ul>
        <li v-for="event in snapshot.record.completions" :key="event.event_id">
          {{ event.title ?? event.task_id }} · {{ formatBusinessTimestamp(event.completed_at) }}
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.frozen-detail {
  display: grid;
  gap: var(--space-2);
  overflow-wrap: anywhere;
}
.frozen-detail p, .frozen-detail ul {
  margin-block: 0;
}

/* 精修：冻结明细分区卡与行分隔 */
.frozen-detail { gap: 10px; font-size: var(--font-size-sm); }
.frozen-detail > p:first-child { color: var(--color-text-secondary); }
.frozen-detail section { padding: 12px 14px; background: var(--color-surface); border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md); }
.frozen-detail h4 { margin: 0 0 8px; font-size: var(--font-size-base); }
.frozen-detail li { padding-block: 6px; }
.frozen-detail li + li { border-top: 1px solid var(--color-line-soft); }
.frozen-detail ul ul { margin: 4px 0 0; padding-left: 14px; color: var(--color-text-secondary); }
.frozen-detail small { color: var(--color-text-secondary); }

</style>
