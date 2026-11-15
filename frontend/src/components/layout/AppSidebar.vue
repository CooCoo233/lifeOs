<script setup lang="ts">
import { useRoute } from 'vue-router'
import { navItems } from '@/router'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import BaseIcon from '@/components/common/BaseIcon.vue'

const route = useRoute()
const appStore = useAppStore()
const auth = useAuthStore()

function isActive(path: string): boolean {
  return route.path === path
}
</script>

<template>
  <aside
    id="workspace-sidebar"
    class="sidebar"
    :class="{
      'sidebar--open': appStore.sidebarOpen,
      'sidebar--collapsed': appStore.sidebarCollapsed,
    }"
  >
    <div class="sidebar__inner">
      <div class="sidebar-account">
        <p class="sidebar-account__name">{{ auth.nickname }}</p>
      </div>
      <div class="brand">
        <span class="brand-kicker">Today</span>
        <p class="brand-title">个人生活打卡系统</p>
        <p class="brand-desc">一点点开始做</p>
      </div>
      <nav class="nav" aria-label="主导航">
        <RouterLink
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-button"
          :class="{ 'nav-button--active': isActive(item.path) }"
          :aria-current="isActive(item.path) ? 'page' : undefined"
          @click="appStore.closeSidebar"
        >
          <BaseIcon :symbol-id="item.icon" :size="20" />
          <span class="nav-label">{{ item.label }}</span>
        </RouterLink>
      </nav>
      <p class="sidebar-foot">习惯和计划会保存到账号，任务暂存于当前会话。</p>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  position: sticky;
  top: 0;
  z-index: 20;
  width: var(--sidebar-width);
  height: 100vh;
  flex-shrink: 0;
  overflow: hidden;
  background: color-mix(in srgb, var(--color-primary-soft) 60%, var(--color-surface));
  border-right: 2px solid color-mix(in srgb, var(--color-primary) 26%, var(--color-line));
  border-radius: 0 var(--radius-lg) var(--radius-lg) 0;
  box-shadow: var(--shadow-md);
  transition: width 0.2s cubic-bezier(0.4, 0, 0.2, 1),
    border-color 0.2s cubic-bezier(0.4, 0, 0.2, 1), box-shadow 0.35s ease;
}

/* 内层保持固定宽度：收起时整体裁切，避免文字挤压变形 */
.sidebar__inner {
  display: flex;
  flex-direction: column;
  width: var(--sidebar-width);
  height: 100%;
  padding: var(--space-5) var(--space-3) var(--space-4);
  overflow-y: auto;
}


/* 桌面端：收起后隐藏侧边栏，内容区自动占满 */
@media (min-width: 769px) {
  .sidebar--collapsed {
    width: 0;
    border-right-width: 0;
    border-right-color: transparent;
    box-shadow: none;
  }

  .sidebar--collapsed .sidebar__inner {
    visibility: hidden;
    transition: visibility 0s 0.2s;
  }
}

.sidebar-account {
  flex-shrink: 0;
  margin-bottom: var(--space-4);
  padding: 0 var(--space-3);
}

.sidebar-account__name {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--color-primary-soft);
  color: var(--color-primary-deep);
  font-weight: var(--font-weight-medium);
  overflow-wrap: anywhere;
}

.brand {
  padding: 0 var(--space-3) var(--space-5);
}

.brand-kicker {
  display: block;
  margin-bottom: var(--space-2);
  color: var(--color-primary);
  font-size: var(--font-size-xs);
  font-weight: 700;
  letter-spacing: 1.2px;
  text-transform: uppercase;
}

.brand-title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  line-height: 1.3;
}

.brand-desc {
  margin-top: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  line-height: 1.6;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.nav-button {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 42px;
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: transparent;
  cursor: pointer;
  text-align: left;
  white-space: nowrap;
  transition: background-color 0.15s ease, color 0.15s ease, box-shadow 0.35s ease;
}

.nav-button:hover {
  color: var(--color-text);
  background: var(--color-surface-2);
}

.nav-button--active {
  /* 背景直接绘制在链接上，图标和文字自然位于背景上层。 */
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
  font-weight: var(--font-weight-medium);
  /* 当前路由背景色切换为瞬间生效，微光保持 0.35s 缓动 */
  transition: background-color 0s, color 0.15s ease, box-shadow 0.35s ease;
}

/* ===== 悬浮发光（置于所有基础规则之后，保证命中与恢复都确定生效） ===== */

/* 悬浮侧边栏时，右边缘微微发浅绿色光（进入渐亮，移出渐暗） */
.sidebar:hover {
  border-right-color: var(--color-primary-border);
  box-shadow: var(--shadow-md), var(--glow-edge);
}

/* 当前路由项：悬浮瞬间回到普通背景，再在 0.35s 内恢复绿底并同步亮起微光 */
.sidebar:hover .nav-button--active,
.nav-button--active:hover,
.nav-button--active:focus-visible {
  background-color: var(--color-primary-soft);
  box-shadow: var(--glow-soft);
  animation: active-item-relight 0.35s ease;
}

@media (prefers-reduced-motion: reduce) {
  .sidebar,
  .sidebar .sidebar__inner,
  .nav-button,
  .sidebar:hover .nav-button--active,
  .nav-button--active:hover,
  .nav-button--active:focus-visible {
    transition: none;
    animation: none;
  }
}

@keyframes active-item-relight {
  0% {
    background-color: transparent;
    box-shadow: none;
  }

  100% {
    background-color: var(--color-primary-soft);
    box-shadow: var(--glow-soft);
  }
}

.sidebar-foot {
  margin-top: auto;
  padding: var(--space-4) var(--space-3) 0;
  border-top: 1px solid var(--color-line-soft);
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
  line-height: 1.6;
}

@media (max-width: 768px) {
  .sidebar {
    position: fixed;
    left: 0;
    transform: translateX(-100%);
    transition: transform 0.2s cubic-bezier(0.4, 0, 0.2, 1), box-shadow 0.35s ease;
  }

  .sidebar--open {
    transform: translateX(0);
  }

  .sidebar:not(.sidebar--open) .sidebar__inner {
    visibility: hidden;
    transition: visibility 0s 0.2s;
  }

  .brand,
  .sidebar-foot {
    display: none;
  }
}
</style>
