<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { useRoute } from 'vue-router'
import { computed } from 'vue'
import { useAppStore } from '@/stores'
import { formatWeekday } from '@/utils/date'
import BaseBadge from '@/components/common/BaseBadge.vue'
import DateSwitcher from '@/components/common/DateSwitcher.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'

const route = useRoute()
const appStore = useAppStore()

const pageHeading = computed(() => typeof route.meta.heading === 'string' ? route.meta.heading : '')
const pageTitle = computed(() => {
  const title = route.meta.title
  return pageHeading.value || (typeof title === 'string' ? title : '总览')
})

const pageDescription = computed(() => {
  const desc = route.meta.description
  return typeof desc === 'string' ? desc : ''
})

const currentWeekday = computed(() => formatWeekday(appStore.currentDate))
</script>

<template>
  <header class="topbar" :class="{ 'topbar--with-breadcrumb': pageHeading }">
    <div class="topbar__text">
      <nav v-if="pageHeading" class="topbar__breadcrumb" aria-label="面包屑">
        <RouterLink to="/dashboard">总览</RouterLink>
        <span aria-hidden="true">/</span>
        <span aria-current="page">{{ pageHeading }}</span>
      </nav>
      <div class="topbar__row">
        <Button
          class="topbar__menu"
          html-type="button"
          :aria-label="appStore.sidebarOpen ? '关闭导航菜单' : '打开导航菜单'"
          :aria-expanded="appStore.sidebarOpen"
          aria-controls="workspace-sidebar"
          @click="appStore.toggleSidebar"
        >
          <BaseIcon :symbol-id="icons.menu" />
        </Button>
        <h1 class="topbar__title">{{ pageTitle }}</h1>
      </div>
      <p class="topbar__desc" :class="{ 'topbar__invisible': !pageDescription }">{{ pageDescription }}</p>
    </div>
    <div class="topbar__date-area">
      <DateSwitcher>
        <template #date-label>
          <time class="topbar__date" :datetime="appStore.currentDate">
            {{ currentWeekday }}
            <BaseBadge class="topbar__date-status" :class="{ 'topbar__invisible': appStore.isToday }" tone="warning">非今天</BaseBadge>
          </time>
        </template>
      </DateSwitcher>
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
  padding-block-start: var(--page-gutter);
}

.topbar__row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.topbar--with-breadcrumb {
  padding-block-end: var(--space-4);
  border-bottom: var(--border-width) solid var(--color-line);
}

.topbar__breadcrumb {
  display: flex;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.topbar__breadcrumb a {
  color: var(--color-primary-deep);
}

.topbar__breadcrumb a:hover {
  text-decoration: underline;
}

.topbar__title {
  font-size: var(--font-size-title);
  line-height: 1.15;
}

.topbar__desc {
  min-height: 1.6em;
  max-width: 640px;
  margin-top: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  line-height: 1.6;
}

.topbar__invisible {
  visibility: hidden;
}

.topbar__date-area {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--space-2);
  flex-shrink: 0;
}

.topbar__date {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.topbar__date-status {
  position: absolute;
  left: calc(100% + var(--space-2));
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
    flex-wrap: wrap;
    align-items: flex-start;
  }

  .topbar__date-area {
    width: 100%;
    align-items: flex-start;
    flex-shrink: 1;
  }

  .topbar__title {
    font-size: var(--font-size-xl);
  }

  .topbar__desc {
    display: none;
  }

  .topbar--with-breadcrumb .topbar__desc {
    display: block;
  }

  .topbar__menu {
    display: inline-flex;
  }
}
</style>
