import { ref } from 'vue'

export const themeChoices = [
  { id: 'fresh', name: '清新绿', hint: '默认 · 雾气萦绕' },
  { id: 'night', name: '夜幕深色', hint: '萤火虫荧光' },
  { id: 'warm', name: '暖阳米杏', hint: '霞光流动' },
  { id: 'sea', name: '清海蓝', hint: '海浪扫光' },
] as const
export type ThemeId = typeof themeChoices[number]['id']
const storageKey = 'lifeos.web.theme'
export const themeId = ref<ThemeId>('fresh')
const isTheme = (v: string | null): v is ThemeId => themeChoices.some((t) => t.id === v)
export function applyTheme(id: ThemeId) {
  themeId.value = id
  document.documentElement.dataset.lifeosTheme = id
  try { localStorage.setItem(storageKey, id) } catch { /* 本机偏好 */ }
}
export function loadStoredTheme() {
  let saved: string | null = null
  try { saved = localStorage.getItem(storageKey) } catch { /* 默认 */ }
  applyTheme(isTheme(saved) ? saved : 'fresh')
}
