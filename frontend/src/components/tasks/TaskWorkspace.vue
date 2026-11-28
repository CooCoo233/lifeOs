<script setup lang="ts">
import SectionCard from '@/components/common/SectionCard.vue'
import DateSwitcher from '@/components/common/DateSwitcher.vue'
import AppHeader from '@/components/layout/AppHeader.vue'

defineProps<{ compatibility?: boolean }>()
</script>

<template>
  <div class="task-workspace">
    <AppHeader task-page>
      <template #action><slot name="action" /></template>
    </AppHeader>

    <slot name="notices" />

    <SectionCard title="任务清单" class="task-workspace__list">
      <template #action>
        <div class="task-workspace__tools">
          <slot name="filters" />
          <slot name="advanced" />
        </div>
      </template>
      <slot />
    </SectionCard>

    <details v-if="compatibility" class="task-workspace__date">
      <summary>工作日期</summary>
      <DateSwitcher />
    </details>

    <slot name="dialogs" />
  </div>
</template>

<style scoped>
.task-workspace { display: grid; gap: 18px; min-width: 0; }
.task-workspace__list { padding: 15px 19px 25px; border-color: var(--color-line); border-radius: var(--radius-lg); box-shadow: none; }
.task-workspace__list :deep(.panel-head) {
  flex-wrap: wrap;
  padding-bottom: 14px;
  margin: 0 2px 11px;
  border-bottom: 1px solid var(--color-line);
}
.task-workspace__list :deep(.panel-title) { font-size: 18px; }
.task-workspace__tools { display: flex; align-items: center; gap: clamp(8px, 2vw, 25px); flex-wrap: wrap; }
.task-workspace__date { justify-self: start; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.task-workspace__date summary { cursor: pointer; }
@media (max-width: 920px) {
  .task-workspace__tools { gap: 8px; }
}
@media (max-width: 600px) {
  .task-workspace__list { padding-inline: 12px; }
  .task-workspace__tools { align-items: start; }
}
</style>
