<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import AppSidebar from '@/components/layout/AppSidebar.vue'
import AppHeader from '@/components/layout/AppHeader.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { isPlanningPath } from '@/router'
import CelebrateOverlay from '@/components/common/CelebrateOverlay.vue'
import { bindItemSettings } from '@/stores/itemSettings'

const appStore = useAppStore()
const auth = useAuthStore()
const route = useRoute()
const taskList = computed(() => route.name === 'tasks')
const dashboard = computed(() => route.name === 'dashboard')
const planningRoute = computed(() => isPlanningPath(route.path))
const planningDetail = computed(() => planningRoute.value && String(route.name).endsWith('-detail'))
/* 条目 settings 按用户绑定本机存储；全完成彩带覆盖层 */
watch(() => auth.user?.id, (id) => bindItemSettings(id), { immediate: true })
const celebrateOverlay = ref<InstanceType<typeof CelebrateOverlay>>()
watch(() => route.fullPath, () => {
  // 切页只归零连击计数；已确认尚未播放的彩蛋事件留给覆盖层继续排空。
  celebrateOverlay.value?.resetStreak()
})
</script>

<template>
  <div v-if="auth.accessToken" class="app-layout" :class="{
    'app-layout--task-list': taskList, 'app-layout--dashboard': dashboard, 'app-layout--planning': planningRoute, 'app-layout--detail': planningDetail,
  }">
    <AppSidebar />
    <!-- 桌面端：贴在侧边栏右缘中部的伸缩把手 -->
    <button
      class="sidebar-handle"
      :class="{ 'sidebar-handle--collapsed': appStore.sidebarCollapsed }"
      type="button"
      :aria-label="appStore.sidebarCollapsed ? '展开侧边栏' : '收起侧边栏'"
      :data-tooltip="appStore.sidebarCollapsed ? '展开侧边栏' : '收起侧边栏'"
      :aria-expanded="!appStore.sidebarCollapsed"
      aria-controls="workspace-sidebar"
      @click="appStore.toggleSidebarCollapsed"
    >
      <BaseIcon :icon="appStore.sidebarCollapsed ? icons.next : icons.previous" :size="14" />
    </button>
    <!-- 窄屏下点击遮罩关闭侧边栏 -->
    <div
      v-if="appStore.sidebarOpen"
      class="sidebar-overlay"
      aria-hidden="true"
      @click="appStore.closeSidebar"
    />
    <CelebrateOverlay ref="celebrateOverlay" />
    <div class="app-layout__main">
      <AppHeader v-if="!planningDetail" />
      <main class="app-layout__content">
        <RouterView v-slot="{ Component }">
          <Suspense>
            <component :is="Component" />
            <template #fallback>
              <div class="app-layout__loading" role="status" aria-live="polite">
                <span class="app-layout__spinner" aria-hidden="true"></span>
                <span>正在打开…</span>
              </div>
            </template>
          </Suspense>
        </RouterView>
      </main>
    </div>
  </div>
</template>

<style scoped>
.app-layout {
  --page-gutter: clamp(24px, 2vw, 32px);
  --sidebar-edge: var(--sidebar-width);
  display: flex;
  min-height: 100vh;
}

.app-layout__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  max-width: calc(var(--workspace-content-width) + 2 * var(--page-gutter));
  margin-inline: auto;
  padding-inline: var(--page-gutter);
}

.app-layout__content {
  flex: 1;
  padding-block: var(--space-4) var(--space-5);
}
@media (min-width: 769px) {
  .app-layout--dashboard { height: 100dvh; overflow: hidden; }
  .app-layout--dashboard .app-layout__main { min-height: 0; }
  .app-layout--dashboard .app-layout__content { min-height: 0; overflow: hidden; display: flex; padding-block: var(--space-4) 18px; }
  .app-layout--dashboard .app-layout__content > * { flex: 1; min-height: 0; }
}
.app-layout--detail .app-layout__content { padding-block-start: 0; }

/* Suspense 加载兜底：切页异步期间不空白（DeepSeek 编写，Muse 集成） */
.app-layout__content > .app-layout__loading {
  flex: 1; min-height: 240px; width: 100%;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 12px; color: var(--color-text-secondary); font-size: 14px;
}
.app-layout__spinner {
  width: 20px; height: 20px; border: 2px solid currentColor;
  border-top-color: transparent; border-radius: 50%;
  animation: app-layout-spin 0.8s linear infinite;
}
@keyframes app-layout-spin { to { transform: rotate(360deg); } }

/* 滚动条槽位在 base.css 全站预留（scrollbar-gutter: stable），各路由不跳宽；
   顶栏与内容同处 .app-layout__main 容器，搜索左缘/新建右缘与卡片对齐。 */
@media (min-width: 769px) {
  .app-layout--task-list .app-layout__content { padding-block-end: 36px; }
}

.sidebar-overlay {
  display: none;
  position: fixed;
  inset: 0;
  z-index: 10;
  background: rgba(var(--color-overlay-rgb), 0.35);
}

/* 伸缩把手：骑在侧边栏右边缘、垂直居中，随侧边栏同步移动 */
.sidebar-handle {
  position: fixed; top: 50%; left: var(--sidebar-edge); z-index: 30;
  display: inline-flex; align-items: center; justify-content: center;
  width: 16px; height: 56px; padding: 0; transform: translate(-50%, -50%);
  color: var(--color-primary-deep); background: var(--color-primary-soft);
  border: 1px solid var(--color-primary-border); border-radius: var(--radius-pill);
  cursor: pointer; line-height: 1;
  transition: left .2s cubic-bezier(.4,0,.2,1), background-color .25s ease, color .25s ease;
}
.sidebar:hover + .sidebar-handle { background: var(--color-primary-border); }
.sidebar-handle:hover { color: var(--color-on-primary); background: var(--color-primary); border-color: var(--color-primary); }
.sidebar-handle--collapsed { left: var(--sidebar-collapsed-width); }
/* 自定义悬浮提示：0.2s 后出现，移开立即消失 */
.sidebar-handle::after {
  position: absolute;
  left: calc(100% + 10px);
  top: 50%;
  transform: translateY(-50%);
  padding: 4px 10px;
  color: var(--color-on-primary);
  background: var(--color-text);
  border-radius: var(--radius-sm);
  content: attr(data-tooltip);
  font-size: var(--font-size-xs);
  line-height: 1.5;
  white-space: nowrap;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transition: opacity 0.15s ease, visibility 0.15s ease;
}

.sidebar-handle:hover::after,
.sidebar-handle:focus-visible::after {
  opacity: 1;
  visibility: visible;
  transition-delay: 0.2s;
}


@media (max-width: 768px) {
  .app-layout {
    --page-gutter: var(--space-4);
  }

  .sidebar-overlay {
    display: block;
  }

  /* 窄屏使用抽屉式导航，隐藏桌面把手 */
  .sidebar-handle {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .sidebar-handle {
    transition: none;
  }
  .app-layout__spinner { animation: none; }
}
</style>
