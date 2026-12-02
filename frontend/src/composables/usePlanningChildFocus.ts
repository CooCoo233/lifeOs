import { computed, nextTick, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { ObsoleteReadError } from '@/stores/versionedCache'
import { workspaceError } from '@/stores/versionedWorkspace'

export const planningChildPageSize = 50

export function usePlanningChildFocus(
  query: 'focusMilestone' | 'focusPhase', parent: () => string, offset: Ref<number>,
  readPage: (parentId: string, offset: number) => Promise<{ id: string }[]>,
  rows: () => readonly { id: string }[] | undefined, showActive: () => void = () => {},
) {
  const route = useRoute()
  const router = useRouter()
  const auth = useAuthStore()
  const target = computed(() => {
    const value = route.query[query]
    return typeof value === 'string' && /^[\w-]{1,36}$/u.test(value) ? value : ''
  })
  const list = ref<HTMLElement>()
  const attempt = ref(0)
  const matched = ref('')
  const error = ref('')
  let focused = ''
  watch([parent, target, () => auth.sessionId, attempt], async ([id, child], _, onCleanup) => {
    matched.value = ''
    focused = ''
    error.value = ''
    if (!id || !child || !auth.sessionId) return
    let active = true
    onCleanup(() => { active = false })
    showActive()
    try {
      // Lists use the server's ordering. Locate the receipt ID even when the new child lands on another page.
      for (let start = 0; active && start <= 1_000_000; start += planningChildPageSize) {
        const page = await readPage(id, start)
        if (!active) return
        if (page.some(item => item.id === child)) {
          offset.value = start
          matched.value = child
          return
        }
        if (page.length < planningChildPageSize) break
      }
      if (active) error.value = '当前列表中找不到该条目，请刷新列表核对。'
    } catch (failure) {
      if (active) error.value = failure instanceof ObsoleteReadError
        ? '列表已更新，请重新定位。' : workspaceError(failure)
    }
  }, { immediate: true })

  watch([rows, matched, list], async ([items, child]) => {
    if (!child || focused === child || !items?.some(row => row.id === child)) return
    await nextTick()
    if (child !== matched.value) return
    const item = Array.from(list.value?.children ?? []).find(el => el.getAttribute('data-child-id') === child)
    if (!(item instanceof HTMLElement)) return
    item.scrollIntoView({ block: 'nearest' })
    item.focus({ preventScroll: true })
    focused = child
  }, { flush: 'post' })

  async function locate(child: string) {
    if (child === target.value) { attempt.value += 1; return }
    await router.replace({ query: { ...route.query, [query]: child } })
  }
  return { list, matched, error, locate, retry: () => { attempt.value += 1 } }
}
