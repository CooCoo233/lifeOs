import { defineStore } from 'pinia'
import { ref } from 'vue'

/** 应用级 UI 状态 */
export const useAppStore = defineStore('app', () => {
  /** 窄屏下侧边栏是否展开 */
  const sidebarOpen = ref(false)

  function toggleSidebar(): void {
    sidebarOpen.value = !sidebarOpen.value
  }

  function closeSidebar(): void {
    sidebarOpen.value = false
  }

  return { sidebarOpen, toggleSidebar, closeSidebar }
})