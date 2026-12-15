import { ref } from 'vue'

export const themeChoices = [
  { id: 'fresh', name: '清新绿', hint: '默认，与桌面一致' },
  { id: 'night', name: '夜幕深色', hint: '深灰蓝底，提亮的绿' },
  { id: 'warm', name: '暖阳米杏', hint: '米白纸感，陶土橙' },
  { id: 'sea', name: '清海蓝', hint: '浅蓝灰，海蓝主色' },
] as const

export type ThemeId = typeof themeChoices[number]['id']
const storageKey = 'lifeos.mobile.theme'
export const themeId = ref<ThemeId>('fresh')

function isTheme(value: string | null): value is ThemeId {
  return themeChoices.some((theme) => theme.id === value)
}

export const themeSwitching = ref(false)
let switchTimer = 0

/** 主题只记在内存和本机，由手机壳上的 data 属性生效，不改文档根节点。 */
export function applyTheme(id: ThemeId, animate = true) {
  themeId.value = id
  try { localStorage.setItem(storageKey, id) } catch { /* 主题只是本机偏好。 */ }
  document.documentElement.removeAttribute('data-lifeos-theme')
  document.documentElement.classList.remove('lifeos-theme-switching')
  window.clearTimeout(switchTimer)
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (!animate || motion) {
    themeSwitching.value = false
    return
  }
  themeSwitching.value = true
  switchTimer = window.setTimeout(() => { themeSwitching.value = false }, 280)
}

export function loadStoredTheme() {
  document.documentElement.removeAttribute('data-lifeos-theme')
  document.documentElement.classList.remove('lifeos-theme-switching')
  let saved: string | null = null
  try { saved = localStorage.getItem(storageKey) } catch { /* 存储不可用时用默认主题。 */ }
  themeId.value = isTheme(saved) ? saved : 'fresh'
}
