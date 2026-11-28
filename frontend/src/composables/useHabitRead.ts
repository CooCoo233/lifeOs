import { onScopeDispose, shallowRef, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useHabitsStore } from '@/stores/habits'

/** Scoped, read-only Habit data. Date, session, and cache changes discard late results. */
export function useHabitRead<K extends string, T>(key: () => K | undefined, read: (value: K) => Promise<T>) {
  const auth = useAuthStore()
  const habits = useHabitsStore()
  const data = shallowRef<T>()
  const error = shallowRef<string>()
  let generation = 0
  async function reload() {
    const current = ++generation
    const value = key()
    data.value = undefined
    error.value = undefined
    if (!value || !auth.sessionId) return
    try {
      const result = await read(value)
      if (current === generation) data.value = result
    } catch (failure) {
      if (current === generation) error.value = failure instanceof Error ? failure.message : '无法读取习惯，请重试'
    }
  }
  watch([key, () => auth.sessionId, () => habits.cacheVersion], () => { void reload() }, { immediate: true, flush: 'sync' })
  onScopeDispose(() => { generation++ })
  return { data, error, reload }
}
