<script setup lang="ts">
import { useRoute } from 'vue-router'
import { Heart } from '@lucide/vue'
import { matchesWorkspacePath, navItems } from '@/router'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import BaseIcon from '@/components/common/BaseIcon.vue'

const route = useRoute()
const appStore = useAppStore()
const auth = useAuthStore()
</script>

<template>
  <aside id="workspace-sidebar" class="sidebar" :class="{
    'sidebar--open': appStore.sidebarOpen, 'sidebar--collapsed': appStore.sidebarCollapsed,
  }">
    <div class="sidebar__inner">
      <RouterLink class="workspace-brand" to="/dashboard" aria-label="LifeOS 总览" @click="appStore.closeSidebar">
        <span class="workspace-mark" aria-hidden="true">L</span>
        <span class="workspace-brand__name">LifeOS<small>把日子过成想要的样子</small></span>
      </RouterLink>
      <nav class="nav" aria-label="主导航">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-button"
          :aria-label="item.label" :title="item.label"
          :class="{ 'nav-button--active': matchesWorkspacePath(route.path, item.path) }"
          :aria-current="matchesWorkspacePath(route.path, item.path) ? 'page' : undefined"
          @click="appStore.closeSidebar">
          <BaseIcon :icon="item.path === '/health' ? Heart : item.icon" :size="17" />
          <span class="nav-label">{{ item.label }}</span>
        </RouterLink>
      </nav>
      <RouterLink to="/profile" class="workspace-account" aria-label="个人主页 · 账户设置" title="个人主页 · 账户设置"
        :class="{ 'workspace-account--active': route.path === '/profile' }"
        aria-describedby="workspace-account-storage" @click="appStore.closeSidebar">
        <span class="workspace-mark workspace-mark--avatar" aria-hidden="true">{{ (auth.nickname || auth.username)?.slice(0, 1).toUpperCase() }}</span>
        <span class="workspace-account__name">
          <strong>{{ auth.nickname || auth.username }}</strong>
          <small>个人主页</small>
        </span>
      </RouterLink>
      <span id="workspace-account-storage" class="sr-only">习惯、计划和任务均保存在当前账号，重新登录后仍可查看。</span>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  position: sticky;
  top: 0;
  z-index: 20;
  flex: none;
  width: var(--sidebar-width);
  height: 100dvh;
  background: var(--color-sidebar);
  border-right: 1px solid var(--color-line);
  overflow: hidden;
  transition: width var(--motion-standard) var(--motion-ease), transform var(--motion-standard) var(--motion-ease);
}
.sidebar__inner {
  display: flex;
  flex-direction: column;
  min-height: 100%;
  height: 100%;
  overflow-y: auto;
  overflow-x: hidden;
  scrollbar-gutter: stable;
  padding: 24px 14px 18px;
}
.workspace-brand, .workspace-account { display: flex; align-items: center; gap: 11px; }
.workspace-brand { margin-inline: 6px; min-height: 42px; }
.workspace-mark {
  display: grid;
  flex: 0 0 38px;
  height: 38px;
  place-items: center;
  border-radius: 12px;
  color: var(--color-on-primary);
  background: var(--color-primary);
  font-size: 20px;
  font-weight: 700;
  box-shadow: 0 6px 14px rgba(var(--color-primary-rgb), 0.28);
}
.workspace-brand__name { font-size: 20px; font-weight: 700; line-height: 1.15; white-space: nowrap; }
.workspace-brand small, .workspace-account small { display: block; color: var(--color-text-secondary); font-weight: 500; }
.workspace-brand small { margin-top: 2px; font-size: 11.5px; letter-spacing: 0.02em; }
.nav { display: grid; gap: 4px; margin-top: 30px; margin-bottom: 24px; }
.nav-button {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 42px;
  padding-inline: 14px;
  border-radius: 12px;
  color: var(--color-text-secondary);
  font-size: 15px;
  white-space: nowrap;
  transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease;
}
.nav-button:hover { background: color-mix(in srgb, var(--color-surface) 72%, transparent); color: var(--color-text); }
.nav-button.nav-button--active {
  background: var(--color-surface);
  color: var(--color-primary-deep);
  font-weight: var(--font-weight-semibold);
  box-shadow: 0 1px 4px rgba(16, 24, 40, 0.06);
}
.nav-button--active::before {
  content: '';
  position: absolute;
  inset: 9px auto 9px 0;
  width: 3px;
  border-radius: 3px;
  background: var(--color-success);
}
.workspace-account {
  min-height: 64px;
  margin: auto 0 0;
  padding: 12px;
  border: 1px solid var(--color-line-soft);
  border-radius: 16px;
  background: color-mix(in srgb, var(--color-surface) 78%, transparent);
  font-size: var(--font-size-sm);
  transition: background-color var(--motion-fast) ease, border-color var(--motion-fast) ease;
}
.workspace-account:hover, .workspace-account--active { background: var(--color-surface); border-color: var(--color-primary-border); }
.workspace-account--active strong { color: var(--color-primary-deep); }
.workspace-mark--avatar {
  flex-basis: 36px; height: 36px; border-radius: 50%; font-size: 15px;
  color: var(--color-primary-deep); background: var(--color-primary-soft);
  box-shadow: inset 0 0 0 1px var(--color-primary-border);
}
.workspace-account__name { flex: 1; min-width: 0; }
.workspace-account strong { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.workspace-account small { margin-top: 1px; font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }

@media (min-width: 769px) {
  .sidebar--collapsed { width: var(--sidebar-collapsed-width); }
  .sidebar--collapsed :is(.workspace-brand__name, .workspace-account__name, .nav-label) { display: none; }
  .sidebar--collapsed .nav-button { justify-content: center; padding: 0; }
  .sidebar--collapsed :is(.workspace-brand, .workspace-account) { justify-content: center; margin-inline: 0; padding-inline: 0; }
}
@media (max-width: 768px) {
  .sidebar {
    position: fixed; inset: 0 auto 0 0; transform: translateX(-100%); visibility: hidden;
    transition: transform var(--motion-standard) var(--motion-ease), visibility 0s var(--motion-standard);
  }
  .sidebar--open { transform: translateX(0); visibility: visible; transition-delay: 0s; }
}
@media (prefers-reduced-motion: reduce) { .sidebar { transition: none; } }
</style>
