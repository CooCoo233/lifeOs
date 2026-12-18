<script setup lang="ts">
import { computed } from 'vue'
import { useGoalsStore } from '@/stores/goals'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'

const props = defineProps<{ id: string }>()
const goals = useGoalsStore()
const miles = useWorkspaceQuery(() => `card-miles:${props.id}`, () => goals.milestones(props.id))
const progress = useWorkspaceQuery(() => `card-progress:${props.id}`, () => goals.progress(props.id))
const done = computed(() => miles.data.value?.filter((item) => item.completed).length ?? 0)
const next = computed(() => miles.data.value?.find((item) => !item.completed))
// 纯展示：进度百分比取整、条宽钳制，避免接口给出越界值撑破卡片
const rate = computed(() => {
  const value = progress.data.value?.completion.rate
  return value == null ? null : Math.min(100, Math.max(0, Math.round(value)))
})
</script>

<template>
  <div v-if="rate != null" class="goal-progress">
    <div class="bar-track" aria-hidden="true"><div class="bar-fill" :style="{ width: `${rate}%` }" /></div>
    <span class="objective-pct">{{ rate }}%</span>
  </div>
  <div class="milestone-summary">
    <span class="m-chip milestone-chip">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M5 21V4" /><path d="M5 4.5c4-2 7 2 12 0v8c-5 2-8-2-12 0" /></svg>
      里程碑 {{ miles.data.value ? `${done}/${miles.data.value.length}` : '…' }}
    </span>
    <p v-if="next" class="milestone-next">
      下一个 <b>{{ next.name }}</b><span v-if="next.expected_on" class="milestone-date"> · {{ next.expected_on }}</span>
    </p>
    <p v-else-if="miles.data.value?.length" class="milestone-next">里程碑已全部达成</p>
  </div>
</template>

<style scoped>
/* 目标卡下半：进度条 + 里程碑计数/下一个节点（原型 .objective-* / .milestone-summary 照抄取值） */
.goal-progress { display: flex; align-items: center; gap: 13px; margin-top: 15px; }
.bar-track {
  flex: 1;
  height: 8px;
  background: var(--bar-track);
  border-radius: 999px;
  overflow: hidden;
}
.bar-fill {
  height: 100%;
  background: var(--primary);
  border-radius: inherit;
  transition: width 0.38s cubic-bezier(0.22, 1, 0.36, 1);
}
.objective-pct {
  font-size: 20px;
  font-weight: 800;
  color: var(--primary-ink);
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  flex: none;
}
.milestone-summary {
  margin-top: 13px;
  padding-top: 12px;
  border-top: 1px solid var(--surface-2);
  display: flex;
  align-items: flex-start;
  gap: 9px;
}
.milestone-chip { background: var(--primary-soft); color: var(--primary-ink); margin-top: 1px; }
.milestone-chip svg { width: 12px; height: 12px; margin-right: 4px; }
.milestone-next { flex: 1; min-width: 0; font-size: 12.5px; line-height: 1.6; color: var(--ink-2); overflow-wrap: anywhere; }
.milestone-next b { color: var(--ink); font-weight: 600; }
.milestone-next .milestone-date { white-space: nowrap; font-variant-numeric: tabular-nums; }

@media (prefers-reduced-motion: reduce) {
  .bar-fill { transition: none; }
}
</style>
