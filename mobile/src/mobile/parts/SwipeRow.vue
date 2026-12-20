<script lang="ts">
/* 全局单开：同一时间最多一行左滑打开，打开新行先收起旧行 */
let activeClose: (() => void) | null = null
</script>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps<{ title?: string; actions: Array<{ id: string; label: string; tone: 'done' | 'delete' | 'restore' | 'purge' }> }>()
const emit = defineEmits<{ open: []; action: [id: string] }>()
const root = ref<HTMLElement | null>(null)
const shift = ref(0)
const open = ref(false)
const swiping = ref(false)
let startX = 0
let startY = 0
let locked: 'x' | 'y' | '' = ''
let moved = false

const completeAction = computed(() => props.actions.find((action) => action.id === 'complete'))
const showActions = computed(() => shift.value < 0 || open.value)
/* 右滑底色随进度淡入，对勾从 0.8 放大到 1（原型由 JS 按进度写） */
const quickProgress = computed(() => Math.min(1, Math.max(0, shift.value) / 120))
/* 左滑进度：标题标签随之浮起固定在左侧，滑开后仍能看清在操作哪一项 */
const leftProgress = computed(() => Math.min(1, Math.max(0, -shift.value) / (props.actions.length * 76)))
const titleStyle = computed(() => {
  const p = Math.min(1, Math.max(0, (leftProgress.value - 0.2) / 0.55))
  return {
    opacity: p,
    transform: `translateY(calc(-50% + ${(1 - p) * 5}px)) scale(${0.96 + p * 0.04})`,
  }
})
/* 左滑遮罩：盖住左移后露出的副标题等次要文字，只留标题胶囊与按钮。
   比标题稍早淡入，打开时完全不透明，收起时随过渡退场 */
const maskStyle = computed(() => ({
  opacity: Math.min(1, Math.max(0, (leftProgress.value - 0.12) / 0.43)),
}))

function close() {
  if (!open.value && shift.value === 0) return
  open.value = false
  shift.value = 0
}

/* 打开状态下：点行外任意处、列表滚动（含嵌套滚动容器）都收起；
   切 Tab/页面时组件卸载，onBeforeUnmount 清理即收起 */
function onDocPointerDown(event: Event) {
  if (root.value && !root.value.contains(event.target as Node)) close()
}
function onScroll() {
  close()
}
function bindGlobal(on: boolean) {
  const method = on ? 'addEventListener' : 'removeEventListener'
  document[method]('pointerdown', onDocPointerDown, true)
  window[method]('scroll', onScroll, { capture: true, passive: true } as AddEventListenerOptions)
  /* 内容不满屏时没有 scroll 事件，滚轮/手指竖滑的意图本身也收起 */
  window[method]('wheel', onScroll, { passive: true } as AddEventListenerOptions)
  document[method]('touchmove', onScroll, { passive: true } as AddEventListenerOptions)
}
watch(open, (isOpen) => {
  if (isOpen) {
    if (activeClose && activeClose !== close) activeClose()
    activeClose = close
    bindGlobal(true)
  } else {
    if (activeClose === close) activeClose = null
    bindGlobal(false)
  }
})
onBeforeUnmount(() => {
  if (activeClose === close) activeClose = null
  bindGlobal(false)
})

function down(event: PointerEvent) {
  /* 从勾或铅笔等按钮上按下不启动左滑，手指带横移也不被滑动抢走（说明 40）。 */
  if ((event.target as HTMLElement).closest('button, a, input, textarea, select')) {
    locked = 'y'
    moved = true
    return
  }
  startX = event.clientX
  startY = event.clientY
  locked = ''
  moved = false
}

function move(event: PointerEvent) {
  const dx = event.clientX - startX
  const dy = event.clientY - startY
  if (!locked && Math.hypot(dx, dy) > 10) locked = Math.abs(dx) > Math.abs(dy) ? 'x' : 'y'
  if (locked !== 'x') return
  moved = true
  swiping.value = true
  const width = (event.currentTarget as HTMLElement).clientWidth
  const reveal = props.actions.length * 76
  if (dx < 0) shift.value = Math.max(dx, -reveal)
  else shift.value = completeAction.value ? Math.min(dx, width) : 0
}

function up(event: PointerEvent) {
  const width = (event.currentTarget as HTMLElement).clientWidth
  const reveal = props.actions.length * 76
  if (locked === 'x' && shift.value > width / 2 && props.actions.some((action) => action.id === 'complete')) emit('action', 'complete')
  else if (locked === 'x' && shift.value < -reveal / 2) open.value = true
  else open.value = false
  shift.value = open.value ? -reveal : 0
  locked = ''
  swiping.value = false
}

function click() {
  if (moved) return
  if (open.value) {
    close()
    return
  }
  emit('open')
}

function act(id: string) {
  close()
  emit('action', id)
}
</script>

<template>
  <div ref="root" class="swipe" :class="{ 'is-swiping': swiping, 'show-actions': showActions, 'is-open': open }" :style="{ '--reveal': `${actions.length * 76}px` }">
    <div class="swipe-actions">
      <button
        v-for="action in actions"
        :key="action.id"
        class="swipe-action"
        :class="`act-${action.tone}`"
        type="button"
        @click="act(action.id)"
      >
        <svg v-if="action.tone === 'done'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg>
        <svg v-else-if="action.tone === 'restore'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8.5 6.5 5 10l3.5 3.5" /><path d="M5 10h9a5 5 0 0 1 0 10h-3" /></svg>
        <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2m3 0-1 13a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1L6 7" /></svg>
        {{ action.label }}
      </button>
    </div>
    <div v-if="completeAction" class="swipe-quick" :style="{ opacity: quickProgress }" aria-hidden="true">
      <span class="swipe-quick-inner" :style="{ transform: `scale(${0.8 + quickProgress * 0.2})` }">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg>
        {{ completeAction.label }}
      </span>
    </div>
    <div
      class="swipe-fore"
      :style="{ transform: `translateX(${shift}px)` }"
      @pointerdown="down"
      @pointermove="move"
      @pointerup="up"
      @pointercancel="up"
      @click="click"
    >
      <slot />
    </div>
    <!-- 左滑遮罩：不透明卡片色盖住行内容区（按钮区除外），
         副标题/备注等次要文字在打开状态下完全不可见 -->
    <div class="swipe-mask" :style="maskStyle" aria-hidden="true" />
    <!-- 左滑时浮起的标题标签：固定在左侧可视区，半透明毛玻璃底 + 轻阴影，
         随滑动进度淡入上浮，收起时随行一起退场 -->
    <span v-if="title" class="swipe-title" :style="titleStyle" aria-hidden="true">{{ title }}</span>
  </div>
</template>

<style scoped>
/* 原型滑动手势：左滑出完成（绿）+ 删除（红），右滑过半直接完成。
   静止时底层 visibility:hidden + 前景不透明底，完全不可见、不漏边，
   键盘也 Tab 不到藏起来的操作；touch-action:pan-y 把竖滚还给浏览器。 */
.swipe {
  position: relative;
  overflow: hidden;
  touch-action: pan-y;
  user-select: none;
  -webkit-user-select: none;
}
.swipe + .swipe { border-top: 1px solid var(--surface-2); }

.swipe-actions {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  z-index: 0;
  display: flex;
  visibility: hidden;
}
.swipe.show-actions .swipe-actions { visibility: visible; }
.swipe-action {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  width: 76px;
  padding: 6px 2px;
  font-size: 12.5px;
  font-weight: 700;
  line-height: 1.2;
}
.swipe-action svg { width: 21px; height: 21px; }
.swipe-action.act-done,
.swipe-action.act-restore {
  background: var(--primary);
  color: var(--on-primary);
}
.swipe-action.act-delete,
.swipe-action.act-purge {
  background: var(--red);
  color: var(--card);
}
.swipe-action:active { filter: brightness(0.92); }
.swipe-action:focus-visible {
  outline: none;
  box-shadow: inset 0 0 0 2.5px var(--card);
}

/* 右滑底色：整行主题色，压在左滑按钮之上，滑得再右也不露出按钮一角 */
.swipe-quick {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: flex;
  align-items: center;
  padding: 0 22px;
  background: var(--primary);
  color: var(--on-primary);
  opacity: 0;
  pointer-events: none;
}
.swipe-quick-inner {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
  font-weight: 750;
  transform-origin: left center;
}
.swipe-quick-inner svg { width: 24px; height: 24px; }

.swipe-fore {
  position: relative;
  z-index: 2;
  background: var(--card);
  will-change: transform;
  transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1), background 0.2s ease;
}
.swipe.is-swiping .swipe-fore { transition: none; animation: none; }
.swipe.is-swiping .swipe-actions { animation: none; }

/* 左滑遮罩：压在前景之上、标题胶囊之下，只盖按钮区左侧的内容区。
   背景与卡片同色（主题令牌），右缘一小段渐变柔和衔接按钮区；
   pointer-events:none 不挡点按收起与按钮操作 */
.swipe-mask {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  right: var(--reveal, 152px);
  z-index: 3;
  background: linear-gradient(to right, var(--card) calc(100% - 14px), color-mix(in srgb, var(--card) 88%, transparent));
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.25s ease;
}
.swipe.is-swiping .swipe-mask { transition: none; }

/* 浮起标题标签：压在前景之上、按钮左侧的可视区内，宽度避开按钮区 */
.swipe-title {
  position: absolute;
  left: 14px;
  top: 50%;
  z-index: 4;
  max-width: calc(100% - var(--reveal, 152px) - 28px);
  padding: 6px 12px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: color-mix(in srgb, var(--card) 84%, transparent);
  -webkit-backdrop-filter: blur(6px);
  backdrop-filter: blur(6px);
  box-shadow: var(--shadow);
  color: var(--ink);
  font-size: 14px;
  font-weight: 650;
  line-height: 1.3;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.25s ease, transform 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}
.swipe.is-swiping .swipe-title { transition: none; }

@media (prefers-reduced-motion: reduce) {
  .swipe-fore, .swipe-mask, .swipe-title { transition: none; }
}
</style>
