<script setup lang="ts">
import BottomSheet from '@/mobile/parts/BottomSheet.vue'

defineProps<{ title: string; options: Array<{ id: string; label: string }>; selected?: string }>()
const emit = defineEmits<{ close: []; pick: [id: string] }>()
</script>

<template>
  <BottomSheet :title="title" stacked @close="emit('close')">
    <div class="picker-options">
      <button
        v-for="option in options"
        :key="option.id"
        class="picker-option"
        :class="{ sel: option.id === selected }"
        type="button"
        :aria-pressed="option.id === selected"
        @click="emit('pick', option.id)"
      >
        {{ option.label }}
        <span v-if="option.id === selected" class="picker-check" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg>
        </span>
      </button>
    </div>
    <button class="cancel" type="button" @click="emit('close')">取消</button>
  </BottomSheet>
</template>

<style scoped>
/* 原型 .picker-options/.picker-option：选项居中，选中主题绿描边浅底 + 右侧对勾圆；
   取消为灰色分隔块（.sheet .cancel + .picker-cancel 间距）。 */
.picker-options {
  display: grid;
  gap: 8px;
  margin-top: 14px;
}
.picker-option {
  position: relative;
  min-height: 52px;
  padding: 12px 48px;
  border: 1.5px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
  color: var(--ink);
  font-size: 15.5px;
  font-weight: 600;
  line-height: 1.35;
  text-align: center;
  overflow-wrap: anywhere;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}
.picker-option:active { background: var(--done); }
.picker-option.sel {
  border-color: var(--primary);
  background: var(--primary-soft);
  color: var(--primary-ink);
  font-weight: 700;
}
.picker-check {
  position: absolute;
  top: 50%;
  right: 12px;
  display: grid;
  width: 26px;
  height: 26px;
  place-items: center;
  border-radius: 50%;
  background: var(--primary);
  color: var(--on-primary);
  transform: translateY(-50%);
}
.picker-check svg { width: 14px; height: 14px; }
.picker-option:focus-visible {
  outline: none;
  border-color: var(--primary);
  box-shadow: 0 0 0 3px var(--primary-soft);
}

.cancel {
  width: 100%;
  min-height: 50px;
  margin-top: 14px;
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
  .picker-option { transition: none; }
}
</style>
