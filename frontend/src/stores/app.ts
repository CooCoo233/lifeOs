import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import type { DateString } from '@/types'
import { addDays, isValidDateString } from '@/utils/date'
import { useBusinessClock } from '@/composables/useBusinessClock'

/** 应用级状态：UI 状态、当前工作日期、基础设置 */
export const useAppStore = defineStore('app', () => {
  const auth = useAuthStore()
  /** 窄屏下侧边栏是否展开 */
  const sidebarOpen = ref(false)

  /** 桌面端侧边栏是否收起 */
  const sidebarCollapsed = ref(typeof window !== 'undefined'
    && window.matchMedia?.('(min-width: 769px) and (max-width: 1199px)').matches === true)

  /** 当前工作日期，所有主要页面围绕它展示数据 */
  const { now, today } = useBusinessClock()
  const selectedDate = ref<DateString>()
  const currentDate = computed(() => selectedDate.value ?? today.value)

  /** 用户显示名称（基础 UI 设置） */
  const displayName = ref('朋友')

  /** 周起始：1=周一，0=周日 */
  const weekStartsOn = ref<0 | 1>(1)
  watch(() => auth.sessionId, () => {
    weekStartsOn.value = 1
  }, { flush: 'sync' })

  const isToday = computed(() => currentDate.value === today.value)

  function toggleSidebar(): void {
    sidebarOpen.value = !sidebarOpen.value
  }

  function closeSidebar(): void {
    sidebarOpen.value = false
  }

  /** 桌面端收起/展开侧边栏 */
  function toggleSidebarCollapsed(): void {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  function setCurrentDate(date: DateString): void {
    if (isValidDateString(date)) {
      selectedDate.value = date
    }
  }

  function goToToday(): void {
    selectedDate.value = undefined
  }

  function goToPreviousDay(): void {
    setCurrentDate(addDays(currentDate.value, -1))
  }

  function goToNextDay(): void {
    const next = addDays(currentDate.value, 1)
    if (next === today.value) goToToday()
    else setCurrentDate(next)
  }

  function setDisplayName(name: string): void {
    const trimmed = name.trim()
    displayName.value = trimmed || '朋友'
  }

  function setWeekStartsOn(value: 0 | 1): void {
    weekStartsOn.value = value
    if (import.meta.env.DEV) console.info('[LifeOS mock] 保存周起始日', { weekStartsOn: value })
  }

  return {
    sidebarOpen,
    sidebarCollapsed,
    currentDate,
    now,
    today,
    displayName,
    weekStartsOn,
    isToday,
    toggleSidebar,
    closeSidebar,
    toggleSidebarCollapsed,
    setCurrentDate,
    goToToday,
    goToPreviousDay,
    goToNextDay,
    setDisplayName,
    setWeekStartsOn,
  }
})
