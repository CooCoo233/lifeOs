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

    <div class="task-workspace__columns" :class="{ 'task-workspace__columns--aside': $slots.aside }">
      <SectionCard title="任务清单" class="task-workspace__list">
        <template #action>
          <div class="task-workspace__tools">
            <slot name="filters" />
            <slot name="advanced" />
          </div>
        </template>
        <slot />
      </SectionCard>
      <aside v-if="$slots.aside" class="task-workspace__aside"><slot name="aside" /></aside>
    </div>

    <details v-if="compatibility" class="task-workspace__date">
      <summary>工作日期</summary>
      <DateSwitcher />
    </details>

    <slot name="dialogs" />
  </div>
</template>

<style scoped>
.task-workspace { display: grid; gap: 16px; min-width: 0; }
.task-workspace__columns { display: grid; align-items: start; gap: 16px; min-width: 0; }
.task-workspace__columns--aside { grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); }
.task-workspace__aside { display: grid; align-content: start; gap: 16px; min-width: 0; }
.task-workspace__aside :deep(.panel) { padding: 20px; border-radius: 20px; border-color: var(--color-line-soft); box-shadow: 0 10px 30px rgba(var(--color-overlay-rgb), 0.06); }
.task-workspace__aside :deep(.panel-head) { padding-bottom: 12px; margin-bottom: 14px; border-bottom: 1px solid var(--color-line-soft); }
.task-workspace__list { padding: 20px; border-color: var(--color-line-soft); border-radius: 20px; box-shadow: 0 10px 30px rgba(var(--color-overlay-rgb), 0.06); }
.task-workspace__list :deep(.panel-head) {
  flex-wrap: wrap;
  padding-bottom: 12px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--color-line-soft);
}
.task-workspace__list :deep(.panel-title) { font-size: 18px; }
.task-workspace__tools { display: flex; align-items: center; gap: clamp(8px, 2vw, 25px); flex-wrap: wrap; }
.task-workspace__date { justify-self: start; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.task-workspace__date summary { cursor: pointer; }
@media (max-width: 960px) {
  .task-workspace__columns--aside { grid-template-columns: minmax(0, 1fr); }
  .task-workspace__tools { gap: 8px; }
}
@media (max-width: 600px) {
  .task-workspace__list { padding: 16px 12px; }
  .task-workspace__tools { align-items: start; }
}
</style>
