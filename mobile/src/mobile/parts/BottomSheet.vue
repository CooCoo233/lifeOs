<script setup lang="ts">
import { onMounted, onScopeDispose } from 'vue'
import { lockSheetBody } from '@/mobile/feedback'

defineProps<{ title: string; stacked?: boolean }>()
const emit = defineEmits<{ close: [] }>()
let release = () => {}

function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') emit('close')
}

onMounted(() => {
  release = lockSheetBody()
  window.addEventListener('keydown', onKey)
})
onScopeDispose(() => {
  release()
  window.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div class="m-mask" :class="{ 'is-stacked': stacked }" @click.self="emit('close')">
    <div class="m-sheet" role="dialog" aria-modal="true" :aria-label="title">
      <div class="m-sheet__handle" />
      <header>
        <strong>{{ title }}</strong>
        <button class="m-icon-btn" type="button" aria-label="关闭" @click="emit('close')">✕</button>
      </header>
      <div class="m-sheet__body"><slot /></div>
      <footer v-if="$slots.footer"><slot name="footer" /></footer>
    </div>
  </div>
</template>
