<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import type { RouteLocationRaw } from 'vue-router'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useTaskV2Store } from '@/stores/taskV2'
import { useTasksStore } from '@/stores/tasks'
import { f3Mode } from '@/config/api'
import { pinyinMatches } from '@/utils/pinyin'
import { businessDate } from '@/utils/date'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { Search, X } from '@lucide/vue'

/**
 * 全局搜索（同步模拟器）：小 × 有内容才出现；回车跳第一个结果，
 * 没结果不跳转、保留输入并提醒；聚焦/再点重新展开下拉；点结果保留
 * 搜索内容；目标页所有匹配一起高亮——页面顺序第一个套主题悬浮闪烁
 * 并滚动到它，其余静态主题描边，数秒后一起淡出。
 */
type Page = 'habits' | 'plans' | 'tasks' | 'goals' | 'longterm'
type Doc = { id: string; page: Page; kind: string; title: string; to: RouteLocationRaw }

const router = useRouter()
const query = ref('')
/* 下拉顶部按分类筛：全部/习惯/计划/任务/目标/长期计划 */
const categories: Array<{ value: Page | 'all'; label: string }> = [
  { value: 'all', label: '全部' }, { value: 'habits', label: '习惯' },
  { value: 'plans', label: '计划' }, { value: 'tasks', label: '任务' },
  { value: 'goals', label: '目标' }, { value: 'longterm', label: '长期计划' },
]
const category = ref<Page | 'all'>('all')
const open = ref(false)
const docs = ref<Doc[]>([])
const error = ref('')
const root = ref<HTMLElement>()
const input = ref<HTMLInputElement>()
/* 搜索索引不做会话级缓存：刚新建/改名的条目不刷新也要能搜到。
 * 输入时 1.5 秒内复用，聚焦/点击/回车强制重读；并发只发一轮。 */
let lastLoadedAt = 0
let loading: Promise<void> | undefined
let flashTimer: number | undefined
let scrollCleanup: (() => void) | undefined

function load(force = false): Promise<void> {
  if (loading) return loading
  if (!force && Date.now() - lastLoadedAt < 1500) return Promise.resolve()
  loading = loadDocs().finally(() => { loading = undefined })
  return loading
}

async function loadDocs() {
  error.value = ''
  try {
    const habits = useHabitsStore()
    await habits.loadList()
    const next: Doc[] = habits.habits.map((h) => ({
      id: h.id, page: 'habits', kind: '习惯', title: h.scheduled_rule?.name ?? h.name,
      to: { name: 'habits', query: { focus: h.id } },
    }))
    const plans = usePlansStore()
    /* 没去过计划页时 store 是空的，先把本月计划读进来再索引 */
    await plans.loadMonth(businessDate()).catch(() => undefined)
    next.push(...plans.plans.map((p) => ({
      id: p.id, page: 'plans' as const, kind: '计划', title: p.title,
      to: { name: 'plans', query: { focus: p.id, date: p.date } },
    })))
    if (f3Mode !== 'legacy') {
      const [goals, longterm, tasks] = await Promise.allSettled([
        useGoalsStore().list(), useLongTermPlansStore().list(), useTaskV2Store().list(),
      ])
      if (goals.status === 'fulfilled') next.push(...goals.value.map((g) => ({
        id: g.id, page: 'goals' as const, kind: '目标', title: g.name,
        to: { name: 'goals', query: { focus: g.id } },
      })))
      if (longterm.status === 'fulfilled') next.push(...longterm.value.map((p) => ({
        id: p.id, page: 'longterm' as const, kind: '长期计划', title: p.name,
        to: { name: 'long-term-plans', query: { focus: p.id } },
      })))
      if (tasks.status === 'fulfilled') {
        const rows = tasks.value as Array<{ id: string; title: string }>
        next.push(...rows.map((t) => ({
          id: t.id, page: 'tasks' as const, kind: '任务', title: t.title,
          to: { name: 'tasks', query: { focus: t.id } },
        })))
      }
    } else {
      next.push(...useTasksStore().tasks.map((t) => ({
        id: t.id, page: 'tasks' as const, kind: '任务', title: t.title,
        to: { name: 'tasks', query: { focus: t.id } },
      })))
    }
    docs.value = next
    lastLoadedAt = Date.now()
  } catch (cause) {
    lastLoadedAt = 0
    error.value = cause instanceof Error ? cause.message : '搜索数据没有读全'
  }
}

const results = computed(() => {
  const q = query.value.trim().toLocaleLowerCase()
  if (!q) return []
  return docs.value.filter((doc) => (category.value === 'all' || doc.page === category.value)
    && (doc.title.toLocaleLowerCase().includes(q) || pinyinMatches(doc.title, q)))
})

function renderResults(force = false) {
  if (!query.value.trim()) { open.value = false; return }
  open.value = true
  void load(force)
}
function clearSearch() {
  query.value = ''
  open.value = false
  input.value?.focus()
}
function onEnter(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  if (!query.value.trim()) return
  open.value = true
  void load(true).then(() => {
    if (results.value.length) choose(results.value[0])
  })
}
function onDocumentClick(event: MouseEvent) {
  if (!root.value?.contains(event.target as Node)) open.value = false
}
document.addEventListener('click', onDocumentClick)
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  window.clearTimeout(flashTimer)
  scrollCleanup?.()
})

function targetVisible(el: HTMLElement): boolean {
  const rect = el.getBoundingClientRect()
  if (rect.top < 0 || rect.bottom > window.innerHeight
    || rect.left < 0 || rect.right > window.innerWidth) return false
  for (let node = el.parentElement; node && node !== document.body; node = node.parentElement) {
    const style = getComputedStyle(node)
    if (/(auto|scroll)/.test(style.overflowY) && node.scrollHeight > node.clientHeight + 1) {
      const area = node.getBoundingClientRect()
      if (rect.top < area.top || rect.bottom > area.bottom) return false
    }
  }
  return true
}

async function flashTargets(page: Page, id: string) {
  const want = new Set(results.value.filter((doc) => doc.page === page)
    .map((doc) => `${page}:${doc.id}`))
  want.add(`${page}:${id}`)
  /* 目标页行可能异步加载，等它出现（最多约 2 秒） */
  let els: HTMLElement[] = []
  for (let attempt = 0; attempt < 20; attempt++) {
    await nextTick()
    els = [...document.querySelectorAll<HTMLElement>('[data-search-target]')]
      .filter((el) => want.has(el.dataset.searchTarget ?? ''))
    if (els.length) break
    await new Promise((resolve) => { window.setTimeout(resolve, 100) })
  }
  if (!els.length) return
  const [first, ...others] = els
  document.querySelectorAll('.search-flash, .search-hit').forEach((el) => {
    el.classList.remove('search-flash', 'search-hit')
  })
  document.querySelectorAll('.search-flash-layer').forEach((el) => el.remove())
  window.clearTimeout(flashTimer)
  scrollCleanup?.()
  scrollCleanup = undefined
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  const startFlash = () => {
    void first.offsetWidth
    const layer = document.createElement('span')
    layer.className = 'search-flash-layer'
    layer.setAttribute('aria-hidden', 'true')
    first.appendChild(layer)
    first.classList.add('search-flash')
    others.forEach((el) => el.classList.add('search-hit'))
    flashTimer = window.setTimeout(() => {
      first.classList.remove('search-flash')
      others.forEach((el) => el.classList.remove('search-hit'))
      layer.remove()
    }, 3450)
  }
  if (targetVisible(first)) { startFlash(); return }
  if (reduce) {
    first.scrollIntoView({ behavior: 'auto', block: 'center' })
    startFlash()
    return
  }
  first.scrollIntoView({ behavior: 'smooth', block: 'center' })
  let done = false
  const finish = () => {
    if (done) return
    done = true
    scrollCleanup?.()
    scrollCleanup = undefined
    startFlash()
  }
  const fallback = window.setTimeout(finish, 850)
  window.addEventListener('scrollend', finish)
  scrollCleanup = () => {
    window.clearTimeout(fallback)
    window.removeEventListener('scrollend', finish)
  }
}

function choose(doc: Doc) {
  /* 跳转后保留搜索内容（× 也留着），方便接着搜或自己清空 */
  open.value = false
  void router.push(doc.to).then(() => flashTargets(doc.page, doc.id))
}
</script>

<template>
  <div ref="root" class="global-search">
    <BaseIcon class="global-search__icon" :icon="Search" :size="16" />
    <input ref="input" v-model="query" class="global-search__input" type="text"
      placeholder="搜习惯、计划、任务… 支持拼音，如 bdc"
      aria-label="全局搜索，支持拼音" title="支持拼音搜索" autocomplete="off"
      @input="renderResults()" @focus="renderResults(true)" @click="renderResults(true)"
      @keydown.enter="onEnter" @keydown.escape="open = false" />
    <button v-if="query" type="button" class="global-search__clear" aria-label="清空搜索" title="清空"
      @click="clearSearch">
      <BaseIcon :icon="X" :size="11" />
    </button>
    <div v-if="open && query.trim()" class="global-search__panel lifeos-scroll" role="listbox" aria-label="搜索结果">
      <div class="global-search__cats" role="group" aria-label="按分类筛选">
        <button v-for="cat in categories" :key="cat.value" type="button"
          class="global-search__cat" :class="{ 'global-search__cat--active': category === cat.value }"
          :aria-pressed="category === cat.value"
          @mousedown.prevent="category = cat.value">{{ cat.label }}</button>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <button v-else-if="!results.length" type="button" disabled class="global-search__empty">
        没找到「{{ query.trim() }}」相关内容，换个词试试
      </button>
      <button v-for="doc in results" :key="doc.page + doc.id" type="button" role="option"
        @mousedown.prevent="choose(doc)">
        <span class="global-search__name">{{ doc.title }}</span><small>{{ doc.kind }}</small>
      </button>
    </div>
  </div>
</template>

<style scoped>
.global-search { position: relative; width: 100%; }
.global-search__icon {
  position: absolute; top: 50%; left: 14px; transform: translateY(-50%);
  color: var(--color-text-muted); pointer-events: none;
}
.global-search__input {
  width: 100%; min-height: 42px; padding: 8px 42px 8px 40px;
  color: var(--color-text); background: var(--color-surface);
  border: 1px solid var(--color-line); border-radius: var(--radius-pill);
  font: inherit; font-size: 14px;
  box-shadow: 0 1px 3px rgba(16, 24, 40, 0.04);
  transition: border-color var(--motion-fast) ease, box-shadow var(--motion-fast) ease;
}
.global-search__input::placeholder { color: var(--color-text-muted); }
.global-search__input:hover { border-color: var(--color-line-strong); }
.global-search__input:focus {
  border-color: var(--color-primary); outline: none;
  box-shadow: 0 0 0 3px rgba(var(--color-primary-rgb), 0.12);
}
.global-search__clear {
  position: absolute; top: 50%; right: 10px; transform: translateY(-50%);
  flex: 0 0 22px; width: 22px; height: 22px; border: 0; border-radius: 50%;
  display: grid; place-items: center; cursor: pointer;
  background: var(--color-primary-soft); color: var(--color-primary-deep);
  transition: background .15s ease, color .15s ease, transform .15s ease;
}
.global-search__clear:hover { background: var(--color-primary); color: var(--color-on-primary); }
.global-search__clear:active { transform: translateY(-50%) scale(.92); }
.global-search__clear:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.global-search__panel {
  position: absolute; top: calc(100% + 6px); left: 0; right: 0; z-index: 40; width: auto; box-sizing: border-box;
  max-height: 320px; padding: 6px; background: var(--color-surface);
  border: 1px solid var(--color-line); border-radius: 16px; box-shadow: var(--shadow-md);
}
.global-search__cats { display: flex; flex-wrap: wrap; gap: 6px; padding: 4px 4px 8px; }
.global-search__panel .global-search__cat {
  width: auto; padding: 4px 12px; border: 1px solid var(--color-line);
  border-radius: var(--radius-pill); font-size: 12.5px; color: var(--color-text-secondary);
}
.global-search__panel .global-search__cat--active {
  border-color: var(--color-primary-border); background: var(--color-primary-soft);
  color: var(--color-primary-deep); font-weight: 700;
}
.global-search__panel button {
  display: flex; justify-content: space-between; gap: 12px; width: 100%; padding: 8px 10px;
  border: 0; border-radius: var(--radius-sm); background: transparent; color: var(--color-text);
  cursor: pointer; text-align: start; font: inherit;
}
.global-search__panel button:hover:not(:disabled) { background: var(--color-primary-soft); }
.global-search__panel small { flex: 0 0 auto; color: var(--color-text-secondary); }
.global-search__name { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.global-search__panel p { padding: 8px 10px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.global-search__empty { color: var(--color-text-muted) !important; cursor: default !important; }
</style>
