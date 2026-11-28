<script setup lang="ts">
import { computed } from 'vue'
import { useAppStore } from '@/stores/app'
import { businessHour } from '@/utils/date'

defineProps<{
  userName: string
  date: string
  description?: string
}>()

const app = useAppStore()
const presentation = computed(() => {
  const hour = businessHour(app.now)
  if (hour < 6 || hour >= 23) return { period: 'night', icon: '🌙', greeting: '夜深了' }
  if (hour >= 18) return { period: 'night', icon: '🌙', greeting: '晚上好' }
  if (hour >= 14) return { period: 'day', icon: '☀️', greeting: '下午好' }
  if (hour >= 11) return { period: 'day', icon: '☀️', greeting: '中午好' }
  return { period: 'day', icon: '☀️', greeting: '上午好' }
})
</script>

<template>
  <section class="welcome" :class="`welcome--${presentation.period}`" :data-period="presentation.period" data-testid="welcome-banner">
    <div class="welcome__text">
      <p class="welcome__date">工作日 · {{ date }}</p>
      <h2 class="welcome__title">
        <span :key="presentation.period" class="welcome__icon" aria-hidden="true">{{ presentation.icon }}</span>
        {{ presentation.greeting }}，{{ userName }}
      </h2>
      <p v-if="description" class="welcome__desc">{{ description }}</p>
    </div>
    <slot />
  </section>
</template>

<style scoped>
.welcome {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-5);
  min-height: 164px;
  background-color: #e8eef6;
  border: 1px solid var(--color-line);
  border-inline-start: 4px solid var(--color-success);
  border-radius: var(--radius-lg);
  transition: border-color var(--motion-standard) var(--motion-ease);
}

.welcome::before {
  position: absolute;
  z-index: -1;
  inset: 0;
  border-radius: inherit;
  background: linear-gradient(112deg, #ebf7ef 0%, #f1f8ed 56%, #fff4dd 100%);
  content: '';
  pointer-events: none;
  transition: opacity var(--motion-standard) var(--motion-ease);
}
.welcome--night { border-inline-start-color: #62809c; }
.welcome--night::before { opacity: 0; }
.welcome--night .welcome__date { background-color: #dce7f2; color: #314e6b; }

.welcome__date {
  display: inline-block;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--color-primary-soft);
  color: var(--color-primary-deep);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-medium);
}

.welcome__title {
  margin-top: var(--space-4);
  font-size: 25px;
  line-height: 1.25;
  overflow-wrap: anywhere;
}

.welcome__icon {
  display: inline-block;
  margin-inline-end: 4px;
  animation: welcome-float 5s ease-in-out 2;
}
@keyframes welcome-float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-2px); }
}

.welcome__desc {
  margin-top: var(--space-2);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

@media (prefers-reduced-motion: reduce) {
  .welcome, .welcome::before { transition: none; }
  .welcome__icon { animation: none; }
}
</style>
