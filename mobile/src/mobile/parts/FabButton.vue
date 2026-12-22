<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref } from 'vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import { recoEnabled, settingsVersion } from '@/mobile/profile'
import { reportError, showToast } from '@/mobile/feedback'
import {
  addRecommendation, existingIds, loadRecommendations, recoAlreadyAdded,
  type RecoScope, type RecoTemplate,
} from '@/mobile/recommendations'

const props = defineProps<{ page: 'habits' | 'plans' | 'tasks'; recoScope?: RecoScope }>()
const emit = defineEmits<{ create: [kind: string] }>()
const open = ref(false)
const hidden = ref(false)
const dragging = ref(false)
const side = ref<'left' | 'right'>('right')
const top = ref(0)
const vw = ref(window.innerWidth)
const dragPos = ref<{ x: number; y: number } | null>(null)
let moved = false
let startY = 0
let startX = 0
let grabDX = 0
let grabDY = 0
let lastScroll = 0
let lastTime = 0
let timer = 0
const key = 'lifeos.mobile.fab.v1'

const menu = computed(() => props.page === 'tasks'
  ? [['habit', '新建习惯'], ['plan', '新建计划'], ['task', '新建任务'], ['goal', '新建目标'], ['long', '新建长期计划']].slice(2)
  : props.page === 'plans'
    ? [['plan', '新建计划'], ['habit', '新建习惯']]
    : [['habit', '新建习惯'], ['plan', '新建计划']])

/* 系统推荐：入口只在新建菜单最后一项，点开在同一面板展开本页推荐；
   添加后留在面板里可连着加，已添加当场标注。设置里可关掉入口。 */
const recoOpen = ref(false)
const recoLoading = ref(false)
const recoItems = ref<RecoTemplate[]>([])
const recoIds = ref<string[]>([])
const recoBusy = ref('')
const recoScope = computed<RecoScope>(() => props.recoScope ?? (props.page === 'tasks' ? 'task' : props.page === 'plans' ? 'plan' : 'habit'))
const recoModules = computed(() => {
  void settingsVersion.value
  const groups = new Map<string, RecoTemplate[]>()
  for (const item of recoItems.value) {
    const rows = groups.get(item.module) ?? []
    rows.push(item)
    groups.set(item.module, rows)
  }
  return [...groups.entries()].map(([module, items]) => ({ module, items }))
})
async function openReco() {
  recoOpen.value = true
  recoLoading.value = true
  try {
    const [items, ids] = await Promise.all([loadRecommendations(recoScope.value), existingIds(recoScope.value)])
    recoItems.value = items
    recoIds.value = ids
  } finally {
    recoLoading.value = false
  }
}
async function addReco(template: RecoTemplate) {
  if (recoBusy.value || recoAlreadyAdded(template, recoIds.value)) return
  recoBusy.value = template.id
  try {
    const result = await addRecommendation(template)
    if (result.queued) {
      showToast(`「${template.title}」已排队，联网后同步，还不算添加成功`)
    } else if (result.failures.length) {
      showToast(`已添加「${template.title}」，但有没完成的部分：${result.failures.join('；')}`)
    } else {
      showToast(`已添加「${template.title}」，可以改也可以删`)
    }
  } catch (error) {
    reportError(error)
  } finally {
    recoBusy.value = ''
    recoIds.value = await existingIds(recoScope.value)
  }
}

const menuIcons: Record<string, string[]> = {
  habit: ['M12 3.5 14.2 8.8 20 9.4 15.7 13.2 16.9 19 12 16 7.1 19 8.3 13.2 4 9.4 9.8 8.8Z'],
  plan: ['M3.5 5.5A1.5 1.5 0 0 1 5 4h14a1.5 1.5 0 0 1 1.5 1.5V19a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19Z', 'M3.5 10h17M8 3v4M16 3v4'],
  task: ['M4 12.5 9 17.5 20 6.5'],
  goal: ['M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17Z', 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z', 'M12 12h.01'],
  long: ['m12 3.5 9 4.5-9 4.5-9-4.5Z', 'm3.5 12.5 8.5 4.2 8.5-4.2', 'm3.5 16.5 8.5 4.2 8.5-4.2'],
}

function dockTop() {
  return Math.max(88, window.innerHeight - 64 - 56 - 18)
}
function clampTop(y: number) {
  return Math.min(Math.max(y, 72), dockTop())
}
function place(nextSide: 'left' | 'right', nextTop = top.value) {
  side.value = nextSide
  top.value = clampTop(nextTop)
  try { localStorage.setItem(key, JSON.stringify({ side: side.value, top: top.value })) } catch { /* 记住吸附边与高度。 */ }
}

/* 先按上次记住的位置摆好，避免挂载时从默认位置跳一下 */
top.value = dockTop()
try {
  const saved = JSON.parse(localStorage.getItem(key) || '') as { side?: string; top?: number }
  if (saved.side === 'left' || saved.side === 'right') side.value = saved.side
  if (typeof saved.top === 'number') top.value = clampTop(saved.top)
} catch { /* 没有存过就用默认右下。 */ }

function down(event: PointerEvent) {
  moved = false
  dragging.value = false
  startX = event.clientX
  startY = event.clientY
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  grabDX = event.clientX - rect.left
  grabDY = event.clientY - rect.top
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function move(event: PointerEvent) {
  const dx = event.clientX - startX
  const dy = event.clientY - startY
  if (!moved && Math.hypot(dx, dy) > 8) {
    moved = true
    dragging.value = true
    hidden.value = false
  }
  if (!dragging.value) return
  dragPos.value = {
    x: Math.min(Math.max(event.clientX - grabDX, 4), window.innerWidth - 60),
    y: Math.min(Math.max(event.clientY - grabDY, 64), window.innerHeight - 126),
  }
}

function up() {
  dragging.value = false
  if (moved) {
    const pos = dragPos.value
    dragPos.value = null
    if (pos) place(pos.x + 28 < window.innerWidth / 2 ? 'left' : 'right', pos.y)
    return
  }
  if (hidden.value) {
    hidden.value = false
    return
  }
  open.value = true
}

function cancel() {
  dragging.value = false
  if (moved && dragPos.value) {
    const pos = dragPos.value
    dragPos.value = null
    place(pos.x + 28 < window.innerWidth / 2 ? 'left' : 'right', pos.y)
  }
}

/* 键盘触发的 click 没有 pointer 流程，detail 为 0，单独走点按逻辑 */
function onClick(event: MouseEvent) {
  if (event.detail !== 0) return
  if (hidden.value) hidden.value = false
  else open.value = true
}

function onScroll() {
  const scroller = document.querySelector('.m-scroll')
  if (!(scroller instanceof HTMLElement)) return
  const now = performance.now()
  const dy = scroller.scrollTop - lastScroll
  const speed = dy / Math.max(16, now - lastTime)
  const atTop = scroller.scrollTop <= 2
  const atBottom = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight <= 2
  lastScroll = scroller.scrollTop
  lastTime = now
  if (atTop || atBottom) hidden.value = false
  else if (dy > 2) hidden.value = true
  else if (dy < -2 && speed < -0.7) hidden.value = false
  window.clearTimeout(timer)
  timer = window.setTimeout(() => { hidden.value = false }, 2500)
}

function onResize() {
  vw.value = window.innerWidth
  top.value = clampTop(top.value)
}

onMounted(() => {
  document.querySelector('.m-scroll')?.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('resize', onResize)
})
onScopeDispose(() => {
  document.querySelector('.m-scroll')?.removeEventListener('scroll', onScroll)
  window.removeEventListener('resize', onResize)
  window.clearTimeout(timer)
})

/* 半隐藏：向吸附边缘外滑 49px（边距 12 + 藏起 37），只露约 1/3（19px） */
const style = computed(() => ({
  left: `${dragPos.value ? dragPos.value.x : side.value === 'left' ? 12 : vw.value - 68}px`,
  top: `${dragPos.value ? dragPos.value.y : top.value}px`,
  transform: dragging.value
    ? 'scale(1.06)'
    : hidden.value
      ? `translateX(${side.value === 'right' ? 49 : -49}px)`
      : undefined,
}))
</script>

<template>
  <button
    class="fab"
    :class="{ 'is-tucked': hidden, 'is-dragging': dragging, 'tucked-right': hidden && side === 'right', 'tucked-left': hidden && side === 'left' }"
    type="button"
    aria-label="新建"
    :aria-expanded="open"
    :style="style"
    @pointerdown="down"
    @pointermove="move"
    @pointerup="up"
    @pointercancel="cancel"
    @click="onClick"
  >
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
  </button>
  <BottomSheet v-if="open" :title="recoOpen ? '系统推荐' : '新建'" @close="open = false; recoOpen = false">
    <template v-if="!recoOpen">
      <div class="opts" :class="{ two: menu.length === 2 }">
        <button v-for="[id, label] in menu" :key="id" class="opt" type="button" @click="open = false; emit('create', id)">
          <span class="tile">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">
              <path v-for="(d, index) in menuIcons[id]" :key="index" :d="d" />
            </svg>
          </span>
          <span class="name">{{ label }}</span>
        </button>
      </div>
      <button v-if="recoEnabled" class="reco-entry" type="button" @click="openReco">
        <span class="tile">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M12 3.5 14.2 8.8 20 9.4 15.7 13.2 16.9 19 12 16 7.1 19 8.3 13.2 4 9.4 9.8 8.8Z" /></svg>
        </span>
        <span class="reco-entry-body">
          <span class="name">系统推荐</span>
          <small>不知道从哪开始？挑一条现成的</small>
        </span>
        <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
      <button class="cancel" type="button" @click="open = false">取消</button>
    </template>
    <template v-else>
      <p v-if="recoLoading" class="reco-note">正在看看有什么适合的…</p>
      <template v-for="group in recoModules" :key="group.module">
        <h3 class="reco-module">{{ group.module }}</h3>
        <div class="reco-list">
          <div v-for="item in group.items" :key="item.id" class="reco-row">
            <HabitGlyph :id="item.icon" />
            <span class="reco-body">
              <span class="reco-title">{{ item.title }}</span>
              <small class="reco-desc">{{ item.description }}</small>
            </span>
            <button
              class="reco-add"
              :class="{ 'is-added': recoAlreadyAdded(item, recoIds) }"
              type="button"
              :disabled="recoAlreadyAdded(item, recoIds) || recoBusy === item.id"
              @click="addReco(item)"
            >{{ recoAlreadyAdded(item, recoIds) ? '已添加' : recoBusy === item.id ? '添加中' : '添加' }}</button>
          </div>
        </div>
      </template>
      <p v-if="!recoLoading && !recoItems.length" class="reco-note">暂时没有推荐。</p>
      <button class="cancel" type="button" @click="recoOpen = false">返回</button>
    </template>
  </BottomSheet>
</template>

<style scoped>
/* 原型 .fab：浅绿底 + 深绿加号，56px，细描边柔影；
   位置/半隐藏/拖动只动 transform 与 opacity。 */
.fab {
  position: fixed;
  z-index: 15;
  display: grid;
  width: 56px;
  height: 56px;
  place-items: center;
  border: 1.5px solid var(--fab-border);
  border-radius: 50%;
  background: var(--fab-bg);
  color: var(--primary-ink);
  box-shadow: var(--fab-shadow);
  cursor: grab;
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
  will-change: transform;
  transition: left 0.28s cubic-bezier(0.22, 1, 0.36, 1), top 0.28s cubic-bezier(0.22, 1, 0.36, 1),
    transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.28s ease, box-shadow 0.28s ease;
}
.fab svg {
  width: 26px;
  height: 26px;
  pointer-events: none;
}
.fab:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft), var(--fab-shadow);
}

/* 半隐藏：透明度降到一半，阴影收起；朝屏幕内补一截透明热区，
   可点宽度不小于 44px，不用瞄准露出的那一小条，点它先恢复 */
.fab.is-tucked {
  opacity: 0.5;
  box-shadow: var(--fab-shadow-tucked);
}
.fab.is-tucked::before {
  content: '';
  position: absolute;
  top: -2px;
  bottom: -2px;
  width: 30px;
}
.fab.tucked-right::before { left: -30px; }
.fab.tucked-left::before { right: -30px; }

/* 拖动中：去掉位移过渡让它跟手，阴影加深表示抓住 */
.fab.is-dragging {
  cursor: grabbing;
  box-shadow: var(--fab-shadow-drag);
  transition: opacity 0.18s ease, box-shadow 0.18s ease;
}

/* 新建菜单（原型 .sheet .opts/.opt）：按页换内容，两项或三项居中排开，主题绿圆底 */
.opts {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
  padding: 14px 2px 18px;
}
.opts.two {
  grid-template-columns: repeat(2, minmax(0, 112px));
  justify-content: center;
}
.opt {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 112px;
  padding: 16px 4px 14px;
  border: 1.5px solid var(--line);
  border-radius: 18px;
  background: var(--surface);
  text-align: center;
}
.opt:active { background: var(--done); }
.opt:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}
.opt .tile {
  display: grid;
  flex: none;
  width: 58px;
  height: 58px;
  place-items: center;
  border-radius: 50%;
  background: var(--primary-soft);
  color: var(--primary);
}
.opt .tile svg { width: 27px; height: 27px; }
.opt .name {
  color: var(--ink);
  font-size: 14.5px;
  font-weight: 600;
}
.cancel {
  width: 100%;
  min-height: 50px;
  margin-top: 4px;
  padding: 13px;
  border-radius: 16px;
  background: var(--surface-2);
  color: var(--ink-2);
  font-size: 15px;
  font-weight: 600;
}
.cancel:active { background: var(--done); }
.cancel:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}

@media (prefers-reduced-motion: reduce) {
  .fab { transition: none; }
}
</style>

<style scoped>
.reco-entry {
  display: flex; align-items: center; gap: 12px; width: 100%;
  min-height: 64px; margin-top: 2px; padding: 10px 14px;
  border: 1.5px solid var(--line); border-radius: 18px; background: var(--surface); text-align: left;
}
.reco-entry:active { background: var(--done); }
.reco-entry .tile {
  display: grid; flex: none; width: 44px; height: 44px; place-items: center;
  border-radius: 50%; background: var(--primary-soft); color: var(--primary);
}
.reco-entry .tile svg { width: 22px; height: 22px; }
.reco-entry-body { flex: 1; min-width: 0; }
.reco-entry .name { display: block; color: var(--ink); font-size: 15px; font-weight: 700; }
.reco-entry small { display: block; margin-top: 1px; color: var(--ink-2); font-size: 12.5px; }
.reco-entry .chev { width: 17px; height: 17px; flex: none; color: var(--ink-3); }
.reco-module { margin: 16px 4px 8px; color: var(--ink-2); font-size: 12.5px; font-weight: 700; }
.reco-list { display: grid; gap: 8px; }
.reco-row {
  display: flex; align-items: center; gap: 12px;
  padding: 10px 12px 10px 14px;
  border: 1.5px solid var(--line); border-radius: 18px; background: var(--card);
}
.reco-body { flex: 1; min-width: 0; }
.reco-title { display: block; color: var(--ink); font-size: 15px; font-weight: 600; }
.reco-desc { display: block; margin-top: 1px; color: var(--ink-2); font-size: 12.5px; line-height: 1.45; }
.reco-add {
  flex: none; min-height: 40px; padding: 8px 18px;
  border-radius: 999px; background: var(--primary); color: var(--on-primary);
  font-size: 13.5px; font-weight: 700;
}
.reco-add:disabled { opacity: 0.55; }
.reco-add.is-added { background: var(--surface-2); color: var(--ink-3); }
.reco-note { padding: 18px 4px; color: var(--ink-2); font-size: 13.5px; text-align: center; }
</style>
