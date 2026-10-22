<script setup lang="ts">
defineProps<{
  title: string
}>()
</script>

<template>
  <div class="placeholder panel">
    <h3 class="placeholder__title">{{ title }}</h3>
    <p class="placeholder__desc">该功能正在规划中，后续版本将在此展示具体内容。</p>
  </div>
</template>

<style scoped>
.placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 320px;
  padding: var(--space-6);
  background: var(--color-surface);
  border: 1px dashed var(--color-line);
  border-radius: var(--radius-md);
  text-align: center;
}

.placeholder__title {
  margin-bottom: var(--space-2);
  font-size: var(--font-size-xl);
}

.placeholder__desc {
  color: var(--color-text-muted);
}
</style>