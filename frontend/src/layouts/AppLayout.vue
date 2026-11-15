<script setup lang="ts">
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import AppSidebar from '@/components/layout/AppSidebar.vue'
import AppHeader from '@/components/layout/AppHeader.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'

const appStore = useAppStore()
const auth = useAuthStore()
</script>

<template>
  <div v-if="auth.accessToken" class="app-layout">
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
      <BaseIcon :symbol-id="appStore.sidebarCollapsed ? icons.next : icons.previous" />
    </button>
    <!-- 窄屏下点击遮罩关闭侧边栏 -->
    <div
      v-if="appStore.sidebarOpen"
      class="sidebar-overlay"
      aria-hidden="true"
      @click="appStore.closeSidebar"
    />
    <div class="app-layout__main">
      <AppHeader />
      <main class="app-layout__content">
        <RouterView />
      </main>
    </div>
  </div>
</template>

<style scoped>
.app-layout {
  --page-gutter: var(--space-5);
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
  padding-block: var(--page-gutter);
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
  position: fixed;
  top: 50%;
  left: var(--sidebar-width);
  z-index: 30;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 31px;
  height: 31px;
  padding: 0;
  transform: translate(-50%, -50%);
  color: var(--color-text-secondary);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-pill);
  box-shadow: var(--shadow-sm);
  cursor: pointer;
  font-size: var(--font-size-sm);
  line-height: 1;
  transition: left 0.2s cubic-bezier(0.4, 0, 0.2, 1), width 0.2s ease,
    height 0.2s ease, color 0.15s ease, background-color 0.2s ease,
    border-color 0.15s ease, box-shadow 0.35s ease;
}

.sidebar-handle:hover,
.sidebar:hover + .sidebar-handle {
  color: var(--color-primary);
  border-color: var(--color-primary-border);
  box-shadow: var(--glow-soft);
}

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

/* 收起态：深绿色背景 + 白色图标，醒目易找 */
.sidebar-handle--collapsed,
.sidebar:hover + .sidebar-handle--collapsed {
  left: var(--space-3);
  color: var(--color-on-primary);
  background: var(--color-primary);
  border-color: var(--color-primary);
}

.sidebar-handle--collapsed:hover {
  color: var(--color-on-primary);
  background: var(--color-primary-deep);
  border-color: var(--color-primary-deep);
  box-shadow: var(--glow-soft);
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
}
</style>
