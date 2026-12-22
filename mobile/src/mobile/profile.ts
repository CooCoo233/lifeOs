import { ref } from 'vue'
import { defaultItemSettings, normalizeFrequency, type ItemKind, type ItemSettings } from '@/types'

const nameKey = (userId: number) => `lifeos.mobile.display-name.v1.${userId}`
const habitKey = (userId: number) => `lifeos.mobile.habit-prefs.v1.${userId}`
const prefKey = (userId: number) => `lifeos.mobile.local-prefs.v1.${userId}`
const settingsKey = (userId: number) => `lifeos.mobile.item-settings.v1.${userId}`

export const localDisplayName = ref('')
export const notifyEnabled = ref(false)
/** 系统推荐入口开关（设置「通用」可关，默认开）。 */
export const recoEnabled = ref(true)
/** 全完成庆祝彩带开关（设置「通用」可关，默认开）。 */
export const celebrateEnabled = ref(true)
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
  const prefs = readJson<{ notify?: boolean; briefTime?: string; futurePromptMutedOn?: string; reco?: boolean; celebrate?: boolean }>(prefKey(id)) ?? {}
  notifyEnabled.value = prefs.notify === true
  recoEnabled.value = prefs.reco !== false
  celebrateEnabled.value = prefs.celebrate !== false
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
    reco: recoEnabled.value, celebrate: celebrateEnabled.value,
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
    extraDates: Array.isArray(saved?.extraDates) ? [...saved.extraDates] : [],
    actualLog: saved?.actualLog && typeof saved.actualLog === 'object' ? { ...saved.actualLog } : {},
    preCheckProgress: saved?.preCheckProgress && typeof saved.preCheckProgress === 'object' ? { ...saved.preCheckProgress } : {},
    frequency: normalizeFrequency(saved?.frequency),
    /* 旧数据没有 habitType：multi 的按持续量，其余一步到位。 */
    habitType: saved?.habitType === 'continuous' || saved?.habitType === 'one_step'
      ? saved.habitType
      : (saved?.multi ? 'continuous' : 'one_step'),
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

/* ---------- 推荐来源标识 ----------
 * 习惯/计划/任务记在条目设置 recoTemplateId 里；目标/长期计划不是后端
 * item_settings 的 kind、后端也没有 reco_id 字段，先记在同一份按账号
 * 隔离的本机设置里（键 goal:/longterm:）。已添加判定只看现存条目身上的
 * 标识，条目删掉后自动放行；跨设备同步需后端迁移。 */
export type RecoMarkerKind = ItemKind | 'goal' | 'longterm'

export function recoMarkerOf(kind: RecoMarkerKind, id: string): string | undefined {
  const value = id ? settings[`${kind}:${id}`]?.recoTemplateId : undefined
  return typeof value === 'string' && value ? value : undefined
}

export function saveRecoMarker(kind: RecoMarkerKind, id: string, recoId: string) {
  if (!id || !recoId) return
  if (kind === 'goal' || kind === 'longterm') {
    settings = { ...settings, [`${kind}:${id}`]: { ...settings[`${kind}:${id}`], recoTemplateId: recoId } }
    if (userId) writeJson(settingsKey(userId), settings)
    settingsVersion.value++
  } else {
    saveItemSettings(kind, id, { recoTemplateId: recoId })
  }
  recoAddedVersion.value++
}

/** 推荐添加版本号：任务 / 目标 / 长期页据此刷新列表，添加完关面板就能看到新条目。 */
export const recoAddedVersion = ref(0)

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
