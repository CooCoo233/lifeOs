import { onScopeDispose, ref, watch, type WatchSource } from 'vue'

/** 只有加载超过 delay 仍未结束时才显示骨架，避免缓存切换闪一下。 */
export function useDelayedFlag(source: WatchSource<boolean>, delay = 300) {
  const visible = ref(false)
  let timer = 0
  watch(source, (active) => {
    window.clearTimeout(timer)
    if (!active) {
      visible.value = false
      return
    }
    timer = window.setTimeout(() => { visible.value = true }, delay)
  }, { immediate: true })
  onScopeDispose(() => window.clearTimeout(timer))
  return visible
}
