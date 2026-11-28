<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { useRoute } from 'vue-router'
import { computed } from 'vue'
import { useAppStore } from '@/stores'
import { formatWeekday, parseDateString } from '@/utils/date'
import DateSwitcher from '@/components/common/DateSwitcher.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { isPlanningPath } from '@/router'

const route = useRoute()
const appStore = useAppStore()
const props = defineProps<{ taskPage?: boolean; detailTitle?: string; detailDescription?: string }>()
const planning = computed(() => isPlanningPath(route.path))

const pageHeading = computed(() => typeof route.meta.heading === 'string' ? route.meta.heading : '')
const pageTitle = computed(() => {
  const title = route.meta.title
  return props.detailTitle || pageHeading.value || (typeof title === 'string' ? title : '总览')
})

const pageDescription = computed(() => {
  if (props.detailDescription !== undefined) return props.detailDescription
  if (route.name === 'habits') return `正在查看 · ${dateLabel.value}${appStore.currentDate < appStore.today ? '（历史日期）' : ''}`
  if (route.name === 'plans') return dateLabel.value
  const desc = route.meta.description
  return typeof desc === 'string' ? desc : ''
})

const dateLabel = computed(() => {
  const date = parseDateString(appStore.currentDate)
  return `${date.getUTCMonth() + 1} 月 ${date.getUTCDate()} 日 · ${formatWeekday(appStore.currentDate)}`
})
const groupEntry = computed(() => planning.value && (
  route.name === 'goals' ? '' : route.path.startsWith('/long-term-plans') ? '计划' : route.path.startsWith('/tasks') ? '任务' : '目标'
))
</script>

<template>
  <header class="topbar" :class="{ 'topbar--tasks': taskPage || planning }">
    <div class="topbar__text">
      <nav v-if="$slots.back" class="topbar__breadcrumb topbar__back" aria-label="返回来源"><slot name="back" /></nav>
      <nav v-else class="topbar__breadcrumb" aria-label="面包屑">
        <RouterLink to="/dashboard">工作空间</RouterLink>
        <template v-if="groupEntry">
          <span aria-hidden="true">/</span>
          <RouterLink v-if="$router.hasRoute('goals')" to="/goals">目标</RouterLink>
          <span v-else>目标</span>
        </template>
        <span aria-hidden="true">/</span>
        <span aria-current="page">{{ groupEntry && !String(route.name).endsWith('detail') ? groupEntry : route.meta.title }}</span>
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
    <div class="topbar__action">
      <DateSwitcher v-if="route.meta.date" compact :past-only="route.name === 'habits'" />
      <slot v-if="taskPage" name="action" />
      <div v-else id="workspace-actions" class="topbar__page-actions" />
    </div>
  </header>
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-5);
  min-height: 135px;
  padding: 26px 0 13px;
  border-bottom: var(--border-width) solid var(--color-line);
}

.topbar__row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.topbar__breadcrumb {
  display: flex;
  gap: var(--space-2);
  margin-bottom: 14px;
  color: var(--color-text-secondary);
  font-size: 12px;
}

.topbar__breadcrumb a {
  color: inherit;
}

.topbar__breadcrumb a:hover {
  text-decoration: underline;
}
.topbar__back a { color: var(--color-primary-deep); }

.topbar--tasks {
  position: relative;
  align-items: flex-start;
  min-height: 0;
  padding: 44px 0 14px;
}
.app-layout--task-list .topbar--tasks { padding-block-start: 0; }
.app-layout--detail .topbar--tasks { min-height: 126px; padding: 24px 0 18px; }
.topbar--tasks .topbar__breadcrumb { margin-bottom: 16px; font-size: 12px; }
.topbar--tasks .topbar__breadcrumb a { color: inherit; }
.topbar--tasks .topbar__title { font-size: 28px; line-height: 1.25; }
.topbar--tasks .topbar__desc { margin-top: 4px; font-size: var(--font-size-sm); }
.topbar__action { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: clamp(12px, 3.6vw, 52px); margin-top: 36px; }
.topbar--tasks .topbar__action { margin-top: 38px; }
.topbar__page-actions:empty, .topbar__action:empty { display: none; }

.topbar__title {
  font-size: 28px;
  line-height: 1.15;
}

.topbar__desc {
  min-height: 1.6em;
  max-width: 640px;
  margin-top: 4px;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  line-height: 1.6;
}

.topbar__invisible {
  visibility: hidden;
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
    min-height: 0;
  }

  .topbar__title {
    font-size: var(--font-size-xl);
  }

  .topbar__menu {
    display: inline-flex;
  }
  .topbar, .topbar--tasks { gap: 8px 12px; padding-top: 16px; }
  .topbar--tasks .topbar__breadcrumb { margin-bottom: 8px; }
  .topbar--tasks .topbar__title { font-size: 24px; }
  .topbar .topbar__action { margin-top: 0; justify-content: flex-start; }
}
</style>
