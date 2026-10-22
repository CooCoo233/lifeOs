<script setup lang="ts">
import { useRoute } from 'vue-router'
import { navItems } from '@/router'
import { useAppStore } from '@/stores'

const route = useRoute()
const appStore = useAppStore()

function isActive(path: string): boolean {
  return route.path === path
}
</script>

<template>
  <aside class="sidebar" :class="{ 'sidebar--open': appStore.sidebarOpen }">
    <div class="brand">
      <span class="brand-kicker">LifeOS</span>
      <h1 class="brand-title">个人生活操作系统</h1>
      <p class="brand-desc">少而精，长期坚持，循序渐进。</p>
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
        <span class="nav-mark" aria-hidden="true">{{ item.mark }}</span>
        <span class="nav-label">{{ item.label }}</span>
      </RouterLink>
    </nav>
    <p class="sidebar-foot">数据仅本地模拟展示，后续接入接口后自动同步。</p>
  </aside>
</template>

<style scoped>
.sidebar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  flex-direction: column;
  width: var(--sidebar-width);
  height: 100vh;
  flex-shrink: 0;
  padding: var(--space-5) 14px var(--space-4);
  background: var(--color-surface);
  border-right: 1px solid var(--color-line-soft);
}

.brand {
  padding: 0 10px 22px;
}

.brand-kicker {
  display: block;
  margin-bottom: var(--space-2);
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1.4px;
  text-transform: uppercase;
}

.brand-title {
  font-size: 20px;
  line-height: 1.25;
}

.brand-desc {
  margin-top: 9px;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.65;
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
  min-height: 44px;
  padding: 10px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: transparent;
  cursor: pointer;
  text-align: left;
  transition: color 0.16s ease, background-color 0.16s ease;
}

.nav-button:hover {
  color: var(--color-text);
  background: var(--color-surface-2);
}

.nav-button--active {
  color: var(--color-text);
  background: var(--color-surface-3);
}

.nav-mark {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-sm);
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 800;
}

.nav-button--active .nav-mark {
  border-color: var(--color-primary-deep);
  background: var(--color-primary-deep);
}

.sidebar-foot {
  margin-top: auto;
  padding: 14px 10px 0;
  border-top: 1px solid var(--color-line-soft);
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.6;
}

@media (max-width: 768px) {
  .sidebar {
    position: fixed;
    left: 0;
    transform: translateX(-100%);
    transition: transform 0.2s ease;
    box-shadow: var(--shadow-md);
  }

  .sidebar--open {
    transform: translateX(0);
  }

  .brand,
  .sidebar-foot {
    display: none;
  }
}
</style>