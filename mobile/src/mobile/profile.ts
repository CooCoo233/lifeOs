import { ref } from 'vue'

const nameKey = (userId: number) => `lifeos.mobile.display-name.v1.${userId}`
const habitKey = (userId: number) => `lifeos.mobile.habit-prefs.v1.${userId}`
const prefKey = (userId: number) => `lifeos.mobile.local-prefs.v1.${userId}`

export const localDisplayName = ref('')
export const notifyEnabled = ref(false)
export const briefTime = ref('07:30')

interface HabitPref { icon?: string; remind?: string }
let habits: Record<string, HabitPref> = {}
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
  const prefs = readJson<{ notify?: boolean; briefTime?: string }>(prefKey(id)) ?? {}
  notifyEnabled.value = prefs.notify === true
  briefTime.value = typeof prefs.briefTime === 'string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(prefs.briefTime)
    ? prefs.briefTime : '07:30'
  const stored = readJson<Record<string, HabitPref>>(habitKey(id)) ?? {}
  habits = stored && typeof stored === 'object' ? stored : {}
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
  writeJson(prefKey(userId), { notify: notifyEnabled.value, briefTime: briefTime.value })
}

export function habitIcon(id: string): string {
  return habits[id]?.icon || 'star'
}

export function habitRemind(id: string): string {
  return habits[id]?.remind || ''
}

export function saveHabitPref(id: string, pref: HabitPref) {
  habits = { ...habits, [id]: { ...habits[id], ...pref } }
  if (userId) writeJson(habitKey(userId), habits)
}
