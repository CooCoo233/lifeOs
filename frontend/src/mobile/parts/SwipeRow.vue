<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{ hint?: boolean; actions: Array<{ id: string; label: string; tone: 'done' | 'delete' | 'restore' | 'purge' }> }>()
const emit = defineEmits<{ open: []; action: [id: string] }>()
const shift = ref(0)
const open = ref(false)
let startX = 0
let startY = 0
let locked: 'x' | 'y' | '' = ''
let moved = false

function down(event: PointerEvent) {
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
  const width = (event.currentTarget as HTMLElement).clientWidth
  const reveal = props.actions.length * 76
  if (dx < 0) shift.value = Math.max(dx, -reveal)
  else shift.value = Math.min(dx, width)
}

function up(event: PointerEvent) {
  const width = (event.currentTarget as HTMLElement).clientWidth
  const reveal = props.actions.length * 76
  if (locked === 'x' && shift.value > width / 2 && props.actions.some((action) => action.id === 'complete')) emit('action', 'complete')
  else if (locked === 'x' && shift.value < -reveal / 2) open.value = true
  else open.value = false
  shift.value = open.value ? -reveal : 0
  locked = ''
}

function click() {
  if (moved) return
  if (open.value) {
    open.value = false
    shift.value = 0
    return
  }
  emit('open')
}
</script>

<template>
  <div class="m-swipe" :class="{ 'is-hint': hint }">
    <div class="m-swipe__back">
      <button v-for="action in actions" :key="action.id" :class="`is-${action.tone}`" type="button" @click="emit('action', action.id)">{{ action.label }}</button>
    </div>
    <div
      class="m-swipe__front"
      :style="{ transform: `translateX(${shift}px)` }"
      @pointerdown="down"
      @pointermove="move"
      @pointerup="up"
      @pointercancel="up"
      @click="click"
    >
      <slot />
    </div>
  </div>
</template>
