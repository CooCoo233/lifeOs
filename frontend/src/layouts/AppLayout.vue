<script setup lang="ts">
import { useAppStore } from '@/stores'
import AppSidebar from '@/components/layout/AppSidebar.vue'
import AppHeader from '@/components/layout/AppHeader.vue'

const appStore = useAppStore()
</script>

<template>
  <div class="app-layout">
    <AppSidebar />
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
  display: flex;
  min-height: 100vh;
}

.app-layout__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.app-layout__content {
  flex: 1;
  padding: var(--space-5);
}

.sidebar-overlay {
  position: fixed;
  inset: 0;
  z-index: 10;
  background: rgba(31, 35, 41, 0.4);
}

@media (max-width: 768px) {
  .app-layout__content {
    padding: var(--space-4);
  }
}
</style>