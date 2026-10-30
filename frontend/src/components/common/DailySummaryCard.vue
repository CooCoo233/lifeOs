<script setup lang="ts">
import BaseProgress from './BaseProgress.vue'
defineProps<{ date: string; rate: number; done: number; total: number; label: string }>()
</script>

<template>
  <section class="daily-summary">
    <div>
      <p class="daily-summary__date">{{ date }}</p>
      <h3 class="daily-summary__rate">{{ rate }}% <span>{{ done }} / {{ total }} 已完成</span></h3>
    </div>
    <div class="daily-summary__side">
      <BaseProgress :percent="rate" :label="label" />
      <slot name="action" />
    </div>
  </section>
</template>

<style scoped>
.daily-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-5);
  padding: var(--space-5);
  background: var(--color-surface);
  border: var(--border-width) solid var(--color-line-soft);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
}
.daily-summary__date {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}
.daily-summary__rate {
  margin-top: var(--space-1);
  font-size: var(--font-size-stat);
  line-height: var(--line-height-stat);
}
.daily-summary__rate span {
  margin-left: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-normal);
}
.daily-summary__side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--space-3);
  min-width: 240px;
}
@media (max-width: 768px) {
.daily-summary {
  flex-direction: column;
  align-items: stretch;
}
.daily-summary__side {
  min-width: 0;
  align-items: stretch;
}
}
</style>
