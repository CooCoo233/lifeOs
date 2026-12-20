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
  let lastScope = ''
  async function reload() {
    const current = ++generation
    const value = key()
    // 打卡等写操作只 bump cacheVersion：保留旧数据后台刷新，不清空成骨架屏闪烁；
    // 只有日期/账号变化才清空。
    const scope = `${value ?? ''}|${auth.sessionId ?? ''}`
    if (scope !== lastScope) { data.value = undefined; lastScope = scope }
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
