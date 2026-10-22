<script setup lang="ts">
defineProps<{
  userName: string
}>()
</script>

<template>
  <section class="welcome panel-strong">
    <h2 class="welcome__title">你好，{{ userName }}</h2>
    <p class="welcome__desc">保持节奏，今天也从一件小事开始。少而精，长期坚持。</p>
  </section>
</template>

<style scoped>
.welcome {
  padding: var(--space-5);
  background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-md);
}

.welcome__title {
  margin-bottom: var(--space-1);
  font-size: var(--font-size-title);
  line-height: 1.15;
}

.welcome__desc {
  color: var(--color-text-secondary);
}
</style>