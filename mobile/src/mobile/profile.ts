import { ref } from 'vue'
import { defaultItemSettings, type ItemKind, type ItemSettings } from '@/types'

const nameKey = (userId: number) => `lifeos.mobile.display-name.v1.${userId}`
const habitKey = (userId: number) => `lifeos.mobile.habit-prefs.v1.${userId}`
const prefKey = (userId: number) => `lifeos.mobile.local-prefs.v1.${userId}`
const settingsKey = (userId: number) => `lifeos.mobile.item-settings.v1.${userId}`

export const localDisplayName = ref('')
export const notifyEnabled = ref(false)
export const briefTime = ref('07:30')
/** 未来日期打钩提示「今天不再提醒」：记录被静默的那一天。 */
export const futurePromptMutedOn = ref('')
/** 条目扩展设置版本号：本地设置变化时递增，页面据此重算行状态。 */
export const settingsVersion = ref(0)

interface HabitPref { icon?: string; remind?: string }
let habits: Record<string, HabitPref> = {}
let settings: Record<string, Partial<ItemSettings>> = {}
let userId = 0

function readJson<T>(key: string): T | undefined {
  try {
    const raw = localStorage.getItem(key)
    return raw ? JSON.parse(raw) as T : undefined
  } catch {
    return undefined
  }
}

function writeJson(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* 本机偏好写不进去时只留在内存。 */ }
}

export function bindLocalProfile(id: number, serverName: string) {
  userId = id
  const saved = readJson<string>(nameKey(id))
  localDisplayName.value = typeof saved === 'string' ? saved : ''
  const prefs = readJson<{ notify?: boolean; briefTime?: string; futurePromptMutedOn?: string }>(prefKey(id)) ?? {}
  notifyEnabled.value = prefs.notify === true
  briefTime.value = typeof prefs.briefTime === 'string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(prefs.briefTime)
    ? prefs.briefTime : '07:30'
  futurePromptMutedOn.value = typeof prefs.futurePromptMutedOn === 'string' ? prefs.futurePromptMutedOn : ''
  const stored = readJson<Record<string, HabitPref>>(habitKey(id)) ?? {}
  habits = stored && typeof stored === 'object' ? stored : {}
  const storedSettings = readJson<Record<string, Partial<ItemSettings>>>(settingsKey(id)) ?? {}
  settings = storedSettings && typeof storedSettings === 'object' ? storedSettings : {}
  settingsVersion.value++
  if (!localDisplayName.value) localDisplayName.value = ''
  void serverName
}

export function shownName(serverName: string): string {
  const local = localDisplayName.value.trim()
  return local || serverName.trim() || '朋友'
}

export function saveDisplayName(name: string) {
  localDisplayName.value = name.trim()
  if (userId) writeJson(nameKey(userId), localDisplayName.value)
}

export function saveLocalPrefs() {
  if (!userId) return
  writeJson(prefKey(userId), {
    notify: notifyEnabled.value, briefTime: briefTime.value, futurePromptMutedOn: futurePromptMutedOn.value,
  })
}

export function muteFuturePrompt(today: string) {
  futurePromptMutedOn.value = today
  saveLocalPrefs()
}

/* ---------- 条目扩展设置（预期 / 例外 / 每日多次 / 提醒等），本机为准 ---------- */

const itemKey = (kind: ItemKind, id: string) => `${kind}:${id}`

export function itemSettings(kind: ItemKind, id: string): ItemSettings {
  const base = defaultItemSettings()
  const saved = id ? settings[itemKey(kind, id)] : undefined
  const merged: ItemSettings = {
    ...base,
    ...saved,
    skipDates: Array.isArray(saved?.skipDates) ? [...saved.skipDates] : [],
    marks: saved?.marks && typeof saved.marks === 'object' ? { ...saved.marks } : {},
    progress: saved?.progress && typeof saved.progress === 'object' ? { ...saved.progress } : {},
  }
  // 旧版习惯图标/提醒偏好作为回填来源，扩展设置保存后以扩展设置为准。
  if (kind === 'habit' && id && !saved) {
    if (habits[id]?.icon) merged.icon = habits[id].icon as string
    if (habits[id]?.remind) merged.remind = habits[id].remind as string
  }
  return merged
}

export function hasItemSettings(kind: ItemKind, id: string): boolean {
  return Boolean(id && settings[itemKey(kind, id)])
}

export function saveItemSettings(kind: ItemKind, id: string, patch: Partial<ItemSettings>): ItemSettings {
  if (!id) return { ...defaultItemSettings(), ...patch }
  const next = { ...itemSettings(kind, id), ...patch }
  settings = { ...settings, [itemKey(kind, id)]: next }
  if (userId) writeJson(settingsKey(userId), settings)
  settingsVersion.value++
  return next
}

/** 类型转换时整份复制设置到新条目；旧条目的设置保留，往返转换可恢复。 */
export function copyItemSettings(fromKind: ItemKind, fromId: string, toKind: ItemKind, toId: string, patch: Partial<ItemSettings> = {}): ItemSettings {
  const carried = { ...itemSettings(fromKind, fromId), ...patch, convertedFrom: fromKind }
  return saveItemSettings(toKind, toId, carried)
}

export function habitIcon(id: string): string {
  return itemSettings('habit', id).icon || 'star'
}

export function habitRemind(id: string): string {
  return itemSettings('habit', id).remind || ''
}

export function saveHabitPref(id: string, pref: HabitPref) {
  habits = { ...habits, [id]: { ...habits[id], ...pref } }
  if (userId) writeJson(habitKey(userId), habits)
  if (id) {
    const patch: Partial<ItemSettings> = {}
    if (pref.icon !== undefined) patch.icon = pref.icon
    if (pref.remind !== undefined) patch.remind = pref.remind
    if (Object.keys(patch).length) saveItemSettings('habit', id, patch)
  }
}
