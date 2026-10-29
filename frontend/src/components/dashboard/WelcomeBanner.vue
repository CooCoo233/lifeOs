<script setup lang="ts">
defineProps<{
  userName: string
  date: string
  weekday: string
}>()
</script>

<template>
  <section class="welcome">
    <div class="welcome__text">
      <p class="welcome__date">{{ date }} · {{ weekday }}</p>
      <h2 class="welcome__title">你好，{{ userName }}</h2>
      <p class="welcome__desc">保持节奏，今天也从一件小事开始。</p>
    </div>
  </section>
</template>

<style scoped>
.welcome {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-5);
  background: linear-gradient(135deg, var(--color-primary-soft), var(--color-surface));
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
}

.welcome__date {
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
}

.welcome__title {
  margin-top: var(--space-1);
  font-size: var(--font-size-xl);
  line-height: 1.25;
}

.welcome__desc {
  margin-top: var(--space-1);
  color: var(--color-text-secondary);
}
</style>