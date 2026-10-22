<script setup lang="ts">
defineProps<{
  title: string
}>()
</script>

<template>
  <section class="panel">
    <header class="panel-head">
      <h3 class="panel-title">{{ title }}</h3>
      <slot name="action" />
    </header>
    <slot />
  </section>
</template>

<style scoped>
.panel {
  min-width: 0;
  padding: var(--space-4);
  background: var(--color-surface);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: var(--space-4);
}

.panel-title {
  font-size: var(--font-size-lg);
  line-height: 1.35;
}
</style>