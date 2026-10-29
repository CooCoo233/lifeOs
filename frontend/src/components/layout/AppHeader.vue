<script setup lang="ts">
import { useRoute } from 'vue-router'
import { computed } from 'vue'
import { useAppStore } from '@/stores'
import { formatFullDate, formatWeekday } from '@/utils/date'
import DateSwitcher from '@/components/common/DateSwitcher.vue'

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

const currentDateText = computed(() => formatFullDate(appStore.currentDate))
const currentWeekday = computed(() => formatWeekday(appStore.currentDate))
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
    <div class="topbar__date-area">
      <time class="topbar__date" :datetime="appStore.currentDate">
        {{ currentDateText }}
        <span v-if="!appStore.isToday" class="topbar__weekday">{{ currentWeekday }} · 非今天</span>
      </time>
      <DateSwitcher />
    </div>
  </header>
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-5);
  min-height: var(--header-height);
  padding: var(--space-5) var(--space-5) 0;
}

.topbar__row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.topbar__title {
  font-size: var(--font-size-title);
  line-height: 1.15;
}

.topbar__desc {
  max-width: 640px;
  margin-top: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  line-height: 1.6;
}

.topbar__date-area {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--space-2);
  flex-shrink: 0;
}

.topbar__date {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.topbar__weekday {
  margin-left: var(--space-2);
  color: var(--color-amber);
  font-weight: var(--font-weight-medium);
}

.topbar__menu {
  display: none;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  padding: 0;
  color: var(--color-text);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

@media (max-width: 768px) {
  .topbar {
    align-items: flex-start;
    padding: var(--space-4) var(--space-4) 0;
  }

  .topbar__title {
    font-size: var(--font-size-xl);
  }

  .topbar__desc {
    display: none;
  }

  .topbar__menu {
    display: inline-flex;
  }
}
</style>