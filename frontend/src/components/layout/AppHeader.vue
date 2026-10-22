<script setup lang="ts">
import { useRoute } from 'vue-router'
import { computed } from 'vue'
import { useAppStore } from '@/stores'
import { formatToday } from '@/utils/date'

const route = useRoute()
const appStore = useAppStore()

const pageTitle = computed(() => {
  const title = route.meta.title
  return typeof title === 'string' ? title : '总览'
})

const pageDescription = computed(() => {
  const desc = route.meta.description
  return typeof desc === 'string' ? desc : ''
})

const today = formatToday()
</script>

<template>
  <header class="topbar">
    <div class="topbar__text">
      <div class="topbar__row">
        <button
          class="topbar__menu"
          type="button"
          aria-label="打开导航菜单"
          @click="appStore.toggleSidebar"
        >
          ☰
        </button>
        <h2 class="topbar__title">{{ pageTitle }}</h2>
      </div>
      <p v-if="pageDescription" class="topbar__desc">{{ pageDescription }}</p>
    </div>
    <time class="topbar__date">{{ today }}</time>
  </header>
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-5);
  min-height: var(--header-height);
  margin-bottom: var(--space-5);
}

.topbar__row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.topbar__title {
  font-size: var(--font-size-title);
  line-height: 1.1;
}

.topbar__desc {
  max-width: 700px;
  margin-top: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  line-height: 1.6;
}

.topbar__date {
  flex-shrink: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.topbar__menu {
  display: none;
  padding: var(--space-1) var(--space-2);
  color: var(--color-text);
  background: var(--color-surface-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

@media (max-width: 768px) {
  .topbar {
    align-items: flex-start;
    min-height: 68px;
    margin-bottom: var(--space-4);
  }

  .topbar__title {
    font-size: var(--font-size-xl);
  }

  .topbar__desc,
  .topbar__date {
    display: none;
  }

  .topbar__menu {
    display: inline-flex;
  }
}
</style>