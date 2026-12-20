<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { useRoute, useRouter } from 'vue-router'
import { computed, useSlots } from 'vue'
import { useAppStore } from '@/stores'
import DateSwitcher from '@/components/common/DateSwitcher.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import GlobalSearch from '@/components/layout/GlobalSearch.vue'
import CreateMenu from '@/components/common/CreateMenu.vue'
import type { RecoPage } from '@/utils/recommendations'

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const slots = useSlots()
const props = defineProps<{ taskPage?: boolean; detailTitle?: string; detailDescription?: string }>()

/** 详情页与任务工作区保留紧凑标题行；其余页面顶栏只有搜索与新建 */
const titled = computed(() => Boolean(props.taskPage || props.detailTitle || slots.back))
const pageTitle = computed(() => {
  if (props.detailTitle) return props.detailTitle
  const heading = route.meta.heading
  if (typeof heading === 'string' && heading) return heading
  const title = route.meta.title
  return typeof title === 'string' ? title : '总览'
})
const pageDescription = computed(() => {
  if (props.detailDescription !== undefined) return props.detailDescription
  const desc = route.meta.description
  return typeof desc === 'string' ? desc : ''
})
/** 习惯页自带传送的新建按钮、计划页自带新建入口，顶栏不再重复。
 * 总览是总新建菜单（任务/目标/长期计划三个分开入口 + 四模块推荐）；
 * 目标/长期计划页菜单看本页推荐。 */
const goCreate = (path: string) => () => { void router.push({ path, query: { create: '1' } }) }
const createEntry = computed(() => ({
  dashboard: {
    label: '新建', title: '新建', recoPages: ['habits', 'plans', 'tasks', 'goals', 'longterm'] as RecoPage[],
    items: [
      { label: '习惯 — 每天重复的小事', action: goCreate('/habits') },
      { label: '计划 — 某个时间要做的事', action: goCreate('/plans') },
      { label: '任务 — 记下来，做完划掉', action: goCreate('/tasks') },
      { label: '目标 — 远处的事，拆成里程碑', action: goCreate('/goals') },
      { label: '长期计划 — 跨越几个月的路，分阶段走', action: goCreate('/long-term-plans') },
    ],
  },
  goals: {
    label: '新建目标', title: '新建目标', recoPages: ['goals'] as RecoPage[],
    items: [{ label: '新建目标 — 远处的事，拆成里程碑', action: goCreate('/goals') }],
  },
  'long-term-plans': {
    label: '新建长期计划', title: '新建长期计划', recoPages: ['longterm'] as RecoPage[],
    items: [{ label: '新建长期计划 — 跨越几个月的路，分阶段走', action: goCreate('/long-term-plans') }],
  },
} as Record<string, { label: string; title: string; recoPages: RecoPage[]; items: Array<{ label: string; action: () => void }> }>)[String(route.name)])
</script>

<template>
  <header class="topbar" :class="{ 'topbar--titled': titled }">
    <Button
      class="topbar__menu"
      html-type="button"
      :aria-label="appStore.sidebarOpen ? '关闭导航菜单' : '打开导航菜单'"
      :aria-expanded="appStore.sidebarOpen"
      aria-controls="workspace-sidebar"
      @click="appStore.toggleSidebar"
    >
      <BaseIcon :icon="icons.menu" />
    </Button>

    <template v-if="titled">
      <div class="topbar__text">
        <nav v-if="$slots.back" class="topbar__back" aria-label="返回来源"><slot name="back" /></nav>
        <h1 class="topbar__title">{{ pageTitle }}</h1>
        <p v-if="pageDescription" class="topbar__desc">{{ pageDescription }}</p>
      </div>
      <div class="topbar__action">
        <slot v-if="taskPage" name="action" />
        <div v-else id="workspace-actions" class="topbar__page-actions" />
      </div>
    </template>

    <template v-else>
      <GlobalSearch v-if="['dashboard','habits','plans','tasks','goals','long-term-plans'].includes(String(route.name))" class="topbar__search" />
      <div class="topbar__action">
        <DateSwitcher v-if="route.meta.date" compact :past-only="route.name === 'habits'" />
        <div id="workspace-actions" class="topbar__page-actions" />
        <CreateMenu v-if="createEntry" :label="createEntry.label" :title="createEntry.title"
          :items="createEntry.items" :reco-pages="createEntry.recoPages"
          button-class="btn btn--primary topbar__create" />
      </div>
    </template>
  </header>
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: 68px;
  padding: 14px 0 10px;
}
.topbar__search { flex: 0 1 420px; min-width: 0; }
.topbar__action {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  margin-inline-start: auto;
}
.topbar__page-actions { display: flex; align-items: center; gap: 12px; }
.topbar__page-actions:empty { display: none; }
.topbar__create { min-height: 40px; padding-inline: 18px; border-radius: 12px; font-size: 14px; }

.topbar--titled { align-items: flex-start; padding: 22px 0 14px; }
.topbar__text { min-width: 0; }
.topbar__back { margin-bottom: 10px; font-size: 12px; }
.topbar__back a { color: var(--color-primary-deep); }
.topbar__title { font-size: 26px; line-height: 1.2; overflow-wrap: anywhere; }
.topbar__desc {
  max-width: 640px;
  margin-top: 4px;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  line-height: 1.6;
}
.topbar--titled .topbar__action { margin-top: 6px; }

.topbar__menu {
  display: none;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  padding: 0;
  color: var(--color-text);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: 12px;
  cursor: pointer;
}

@media (max-width: 768px) {
  .topbar { flex-wrap: wrap; min-height: 0; padding-top: 14px; }
  .topbar__menu { display: inline-flex; }
  .topbar__search { flex: 1 1 180px; }
  .topbar__action { margin-inline-start: 0; justify-content: flex-start; }
  .topbar--titled .topbar__action { margin-top: 0; }
  .topbar__title { font-size: 22px; }
}
</style>
