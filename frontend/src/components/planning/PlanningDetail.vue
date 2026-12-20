<script setup lang="ts">
import AppHeader from '@/components/layout/AppHeader.vue'

defineProps<{ title?: string; subtitle?: string }>()
</script>

<template>
  <div class="planning-detail">
    <AppHeader :detail-title="title" :detail-description="subtitle">
      <template #back><slot name="back" /></template>
    </AppHeader>
    <div v-if="$slots.aside" class="planning-detail__columns">
      <div class="planning-detail__primary"><slot /></div>
      <aside><slot name="aside" /></aside>
    </div>
    <div v-else class="planning-detail__primary"><slot /></div>
  </div>
</template>

<style scoped>
.planning-detail :deep(.topbar__back .planning-detail__back) {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  min-height: 42px;
  padding-inline: var(--space-3);
  border: 1px solid var(--color-primary-border);
  border-radius: var(--radius-md);
  background: var(--color-completed-surface);
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
  font-weight: 600;
  transition: background-color var(--motion-fast) var(--motion-ease);
}
.planning-detail :deep(.topbar__back .planning-detail__back:hover) {
  background: var(--color-primary-soft);
  text-decoration: none;
}
.planning-detail :deep(.planning-detail__back .base-icon) { font-size: 15px; }
@media (prefers-reduced-motion: reduce) {
  .planning-detail :deep(.topbar__back .planning-detail__back) { transition: none; }
}
.planning-detail__columns { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); align-items: start; gap: 16px; }
.planning-detail__primary, aside { display: grid; align-content: start; gap: 16px; min-width: 0; padding-top: 18px; }
.planning-detail :deep(.panel) { padding: 20px; border-radius: 20px; border-color: var(--color-line-soft); box-shadow: 0 10px 30px rgba(var(--color-overlay-rgb), 0.06); }
.planning-detail :deep(.panel-head) { padding-bottom: 12px; margin-bottom: 14px; border-bottom: 1px solid var(--color-line-soft); }
.planning-detail :deep(.panel-title) { font-size: 18px; }
.planning-detail :deep(.panel ul) { list-style: none; margin: 0; padding: 0; }
.planning-detail :deep(.panel li) { overflow-wrap: anywhere; }
.planning-detail :deep([data-newly-created='true']) {
  padding-inline: var(--space-2);
  background: var(--color-primary-soft);
  border-radius: var(--radius-md);
}
.planning-detail :deep(.panel a) { color: var(--color-primary-deep); }
.planning-detail :deep(.controls > button) {
  min-height: 36px; padding: 6px 14px; border: 1px solid var(--color-line); border-radius: var(--radius-pill);
  background: var(--color-surface); color: var(--color-text); font-size: var(--font-size-sm); font-weight: 550; cursor: pointer;
  transition: background-color var(--motion-fast) var(--motion-ease), border-color var(--motion-fast) var(--motion-ease), color var(--motion-fast) var(--motion-ease); }
.planning-detail :deep(.controls > button:hover:not(:disabled)) {
  border-color: var(--color-primary-border); background: var(--color-primary-soft); color: var(--color-primary-deep);
}
.planning-detail :deep(.controls > button:disabled) { color: var(--color-text-secondary); background: var(--color-surface-3); cursor: default; }
@media (max-width: 920px) { .planning-detail__columns { grid-template-columns: minmax(0, 1fr); gap: 0; } }
</style>
