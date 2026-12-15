<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref } from 'vue'

const props = defineProps<{ page: 'habits' | 'plans' | 'tasks' }>()
const emit = defineEmits<{ create: [kind: string] }>()
const open = ref(false)
const hidden = ref(false)
const dragging = ref(false)
const side = ref<'left' | 'right'>('right')
const top = ref(0)
let moved = false
let startY = 0
let startX = 0
let originTop = 0
let lastScroll = 0
let lastTime = 0
let timer = 0
const key = 'lifeos.mobile.fab.v1'

const menu = computed(() => props.page === 'tasks'
  ? [['habit', '新建习惯'], ['plan', '新建计划'], ['task', '新建任务'], ['goal', '新建目标'], ['long', '新建长期计划']].slice(2)
  : props.page === 'plans'
    ? [['plan', '新建计划'], ['habit', '新建习惯']]
    : [['habit', '新建习惯'], ['plan', '新建计划']])

function place(nextSide: 'left' | 'right', nextTop: number) {
  side.value = nextSide
  top.value = Math.min(window.innerHeight - 150, Math.max(80, nextTop))
  try { localStorage.setItem(key, JSON.stringify({ side: side.value, top: top.value })) } catch { /* 位置只记在本机。 */ }
}

function down(event: PointerEvent) {
  moved = false
  dragging.value = false
  startX = event.clientX
  startY = event.clientY
  originTop = top.value
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function move(event: PointerEvent) {
  const dx = event.clientX - startX
  const dy = event.clientY - startY
  if (!moved && Math.hypot(dx, dy) > 8) {
    moved = true
    dragging.value = true
  }
  if (!dragging.value) return
  place(event.clientX < window.innerWidth / 2 ? 'left' : 'right', originTop + dy)
}

function up() {
  dragging.value = false
  if (moved) {
    place(side.value, top.value)
    return
  }
  if (hidden.value) {
    hidden.value = false
    return
  }
  open.value = true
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

onMounted(() => {
  try {
    const saved = JSON.parse(localStorage.getItem(key) || '') as { side?: string; top?: number }
    if ((saved.side === 'left' || saved.side === 'right') && typeof saved.top === 'number') place(saved.side, saved.top)
    else place('right', window.innerHeight - 168)
  } catch {
    place('right', window.innerHeight - 168)
  }
  document.querySelector('.m-scroll')?.addEventListener('scroll', onScroll, { passive: true })
})
onScopeDispose(() => {
  document.querySelector('.m-scroll')?.removeEventListener('scroll', onScroll)
  window.clearTimeout(timer)
})

const style = computed(() => ({
  top: `${top.value + (hidden.value ? 38 : 0)}px`,
  [side.value]: '12px',
}))
</script>

<template>
  <button class="m-fab" :class="{ 'is-hidden': hidden }" type="button" aria-label="新建" :style="style" @pointerdown="down" @pointermove="move" @pointerup="up">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 5v14M5 12h14" /></svg>
  </button>
  <div v-if="open" class="m-mask" @click.self="open = false">
    <div class="m-sheet" role="dialog" aria-modal="true" aria-label="新建">
      <div class="m-sheet__handle" />
      <div class="m-choice-grid">
        <button v-for="[id, label] in menu" :key="id" class="m-choice" type="button" @click="open = false; emit('create', id)">
          <span>+</span>{{ label }}
        </button>
      </div>
      <button class="m-cancel" type="button" @click="open = false">取消</button>
    </div>
  </div>
</template>
