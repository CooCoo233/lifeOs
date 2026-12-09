<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { isPlanningPath, matchesWorkspacePath, navItems } from '@/router'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import BaseIcon from '@/components/common/BaseIcon.vue'
import TaskWorkspaceNav from '@/components/tasks/TaskWorkspaceNav.vue'

const route = useRoute()
const appStore = useAppStore()
const auth = useAuthStore()

const expanded = ref(isPlanningPath(route.path))
const planningVisible = computed(() => expanded.value && !appStore.sidebarCollapsed)
watch(() => route.path, (path) => { if (isPlanningPath(path)) expanded.value = true })

function leavePlanning() {
  expanded.value = false
  appStore.closeSidebar()
}

function togglePlanning() {
  if (appStore.sidebarCollapsed) {
    appStore.toggleSidebarCollapsed()
    expanded.value = false
  }
  expanded.value = !expanded.value
}
</script>

<template>
  <aside id="workspace-sidebar" class="sidebar" :class="{
    'sidebar--open': appStore.sidebarOpen, 'sidebar--collapsed': appStore.sidebarCollapsed,
  }">
    <div class="sidebar__inner">
      <RouterLink class="workspace-brand" to="/dashboard" aria-label="LifeOS 总览" @click="leavePlanning">
        <span class="workspace-mark" aria-hidden="true">L</span>
        <span class="workspace-brand__name">LifeOS <small>PERSONAL WORKSPACE</small></span>
      </RouterLink>
      <p class="workspace-nav-label">工作空间</p>
      <nav class="nav" aria-label="主导航">
        <template v-for="item in navItems" :key="item.path">
          <div v-if="item.group">
            <button type="button" class="nav-button nav-button--group"
              :class="{ 'nav-button--in-group': isPlanningPath(route.path) }"
              :aria-label="item.label" :title="item.label" :aria-expanded="planningVisible"
              aria-controls="goal-workspace-navigation" @click="togglePlanning">
              <BaseIcon :symbol-id="item.icon" :size="17" />
              <span class="nav-label">{{ item.label }}</span>
              <span class="nav-arrow" aria-hidden="true"><svg width="12" height="8" viewBox="0 0 12 8"><path d="M1 1.2 6 6.8 11 1.2Z" fill="currentColor" /></svg></span>
            </button>
            <Transition name="disclosure">
              <div v-show="planningVisible" id="goal-workspace-navigation" class="motion-disclosure" :inert="!planningVisible">
                <div class="motion-disclosure__content"><TaskWorkspaceNav @navigate="appStore.closeSidebar" /></div>
              </div>
            </Transition>
          </div>
          <RouterLink v-else :to="item.path" class="nav-button" :aria-label="item.label" :title="item.label"
            :class="{ 'nav-button--active': matchesWorkspacePath(route.path, item.path) }"
            :aria-current="matchesWorkspacePath(route.path, item.path) ? 'page' : undefined"
            @click="leavePlanning">
            <BaseIcon :symbol-id="item.icon" :size="17" />
            <span class="nav-label">{{ item.label }}</span>
          </RouterLink>
        </template>
      </nav>
      <RouterLink to="/settings" class="workspace-account" aria-label="账户设置"
        aria-describedby="workspace-account-storage" @click="leavePlanning">
        <span class="workspace-mark" aria-hidden="true">{{ auth.nickname?.slice(0, 1).toUpperCase() }}</span>
        <span class="workspace-account__name"><strong>{{ auth.nickname }}</strong><small>个人账户</small></span>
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
  background: var(--color-surface);
  border-right: 1px solid var(--color-line);
  overflow: hidden;
  transition: width var(--motion-standard) var(--motion-ease), transform var(--motion-standard) var(--motion-ease);
}
.sidebar__inner {
  display: flex;
  flex-direction: column;
  min-height: 100%;
  height: 100%;
  overflow: auto;
  padding: 26px 11px 20px;
}
.workspace-brand, .workspace-account { display: flex; align-items: center; gap: 10px; }
.workspace-brand { margin-inline: 10px; min-height: 34px; }
.workspace-mark {
  display: grid;
  flex: 0 0 34px;
  height: 34px;
  place-items: center;
  border-radius: 11px;
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
  font-size: 20px;
  font-weight: 700;
}
.workspace-brand__name { font-size: 20px; font-weight: 700; line-height: 1.12; white-space: nowrap; }
.workspace-brand small, .workspace-account small { display: block; color: var(--color-text-secondary); font-weight: 500; }
.workspace-brand small { font-size: 9px; }
.workspace-nav-label { margin: 42px 12px 24px; color: var(--color-text-secondary); font-size: 11px; }
.nav { display: grid; gap: 7px; }
.nav-button {
  position: relative;
  display: flex;
  align-items: center;
  gap: 14px;
  min-height: 39px;
  padding-inline: 17px;
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  white-space: nowrap;
  transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease;
}
.nav-button:hover { background: var(--color-surface-3); }
.nav-button--group { width: 100%; border: 0; background: transparent; text-align: start; cursor: pointer; }
.nav-button--in-group { color: var(--color-primary-deep); }
.nav-arrow {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  margin-inline-start: auto;
  color: var(--color-primary-deep);
  transition: transform var(--motion-standard) var(--motion-ease);
}
.nav-arrow svg { display: block; }
.nav-button[aria-expanded='true'] .nav-arrow { transform: rotate(180deg); }
.nav-button.nav-button--active {
  background: var(--color-primary-soft);
  color: var(--color-primary-deep);
  font-weight: var(--font-weight-semibold);
}
.nav-button--active::before {
  content: '';
  position: absolute;
  inset: 8px auto 8px 0;
  width: 3px;
  border-radius: 3px;
  background: var(--color-success);
}
.workspace-account {
  min-height: 68px;
  margin: auto 6px 0;
  padding: 14px 4px 0;
  border-top: 1px solid var(--color-line);
  font-size: var(--font-size-sm);
}
.workspace-account .workspace-mark { flex-basis: 32px; height: 32px; border-radius: 50%; font-size: 15px; }
.workspace-account__name { flex: 1; min-width: 0; }
.workspace-account strong { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.workspace-account small { font-size: 11px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }

@media (min-width: 769px) {
  .sidebar--collapsed { width: var(--sidebar-collapsed-width); }
  .sidebar--collapsed :is(.workspace-brand__name, .workspace-account__name, .nav-label, .nav-arrow) { display: none; }
  .sidebar--collapsed .workspace-nav-label { visibility: hidden; margin-inline: 0; }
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
