<script setup lang="ts">
import { onMounted, onScopeDispose } from 'vue'
import { lockSheetBody } from '@/mobile/feedback'

defineProps<{ title: string; stacked?: boolean; form?: boolean }>()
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
  <div class="scrim" :class="{ 'is-stacked': stacked }" @click.self="emit('close')">
    <div
      class="sheet"
      :class="{ 'is-form': form, 'is-stacked': stacked }"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
    >
      <div class="sheet-head">
        <div class="grab" aria-hidden="true" />
        <div class="sheet-title-row">
          <h3>{{ title }}</h3>
          <button class="sheet-close" type="button" aria-label="关闭" @click="emit('close')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
          </button>
        </div>
      </div>
      <div class="sheet-body"><slot /></div>
      <footer v-if="$slots.footer" class="sheet-foot"><slot name="footer" /></footer>
    </div>
  </div>
</template>

<style scoped>
/* 原型 .scrim/.sheet：遮罩淡入、弹层自底部滑入，圆角 26。
   标题栏与底部操作区固定，只有中间 .sheet-body 滚动；
   表单类（form）最高约占屏 2/3，第二层选择器（stacked）最高 88%。 */
.scrim {
  position: fixed;
  inset: 0;
  z-index: 30;
  background: var(--scrim);
  animation: scrim-in 0.22s ease;
}
.scrim.is-stacked { z-index: 40; }
@keyframes scrim-in { from { opacity: 0; } }

.sheet {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  flex-direction: column;
  max-width: 560px;
  max-height: 94dvh;
  margin: 0 auto;
  overflow: hidden;
  border-radius: 26px 26px 0 0;
  background: var(--card);
  color: var(--ink);
  animation: sheet-in 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}
.sheet.is-stacked { max-height: 88dvh; }
.sheet.is-form { max-height: 67dvh; }
@keyframes sheet-in { from { transform: translateY(105%); } }

.sheet-head {
  flex: none;
  padding: 8px 18px 2px;
}
.grab {
  width: 38px;
  height: 5px;
  margin: 0 auto 10px;
  border-radius: 999px;
  background: var(--grab);
}
.sheet-title-row { position: relative; }
.sheet-title-row h3 {
  padding: 0 40px;
  font-size: 16.5px;
  font-weight: 700;
  line-height: 1.4;
  text-align: center;
  color: var(--ink);
}
.sheet-close {
  position: absolute;
  top: 50%;
  right: 0;
  display: grid;
  width: 32px;
  height: 32px;
  place-items: center;
  border-radius: 50%;
  background: var(--surface-2);
  color: var(--ink-3);
  transform: translateY(-50%);
}
.sheet-close svg { width: 15px; height: 15px; }
.sheet-close:active { background: var(--done); color: var(--ink-2); }
.sheet-close:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}

.sheet-body {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: none;
  padding: 2px 18px 18px;
  font-size: 15px;
  line-height: 1.6;
}
.sheet-body::-webkit-scrollbar { display: none; }

.sheet-foot {
  flex: none;
  background: var(--card);
  border-top: 1px solid var(--surface-2);
  padding: 10px 18px calc(12px + env(safe-area-inset-bottom));
}

@media (prefers-reduced-motion: reduce) {
  .scrim, .sheet { animation: none; }
}
</style>
