<script setup lang="ts">
import SectionCard from '@/components/common/SectionCard.vue'
import DateSwitcher from '@/components/common/DateSwitcher.vue'

defineProps<{ compatibility?: boolean }>()
</script>

<template>
  <div class="task-workspace">
    <Teleport defer to="#workspace-actions"><slot name="action" /></Teleport>
    <header class="task-workspace__intro">
      <p class="task-workspace__intro-title">记下来，做完划掉</p>
      <p class="task-workspace__intro-note">可查看独立任务及已关联的任务，点击任务名称进入详情。</p>
    </header>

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
.task-workspace__intro { display: grid; gap: 2px; padding: 2px 2px 0; }
.task-workspace__intro-title {
  font-family: 'Songti SC', 'STSong', 'SimSun', serif; font-size: 24px; font-weight: 700;
  letter-spacing: .04em; color: var(--color-text);
}
.task-workspace__intro-note { color: var(--color-text-secondary); font-size: 13px; }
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
