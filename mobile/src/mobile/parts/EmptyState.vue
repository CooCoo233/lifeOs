<script setup lang="ts">
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'

defineProps<{ title: string; body: string; action?: string }>()
defineEmits<{ act: [] }>()
</script>

<template>
  <div class="state-empty">
    <div class="state-empty-icon"><HabitGlyph id="star" /></div>
    <strong>{{ title }}</strong>
    <p>{{ body }}</p>
    <button v-if="action" class="state-empty-cta" type="button" @click="$emit('act')">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
      {{ action }}
    </button>
  </div>
</template>

<style scoped>
/* 原型 .state-empty：柔和图标 + 一句鼓励 + 一个明确的新建 CTA，本身是一张卡。 */
.state-empty {
  padding: 36px 26px 34px;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: var(--card);
  box-shadow: var(--shadow);
  text-align: center;
}
.state-empty-icon {
  display: grid;
  width: 72px;
  height: 72px;
  margin: 0 auto 16px;
  place-items: center;
  border: 1px solid var(--primary-soft-border);
  border-radius: 50%;
  background: var(--primary-soft);
  color: var(--primary);
}
.state-empty-icon :deep(.m-glyph) {
  width: auto;
  height: auto;
  background: transparent;
  color: inherit;
}
.state-empty-icon :deep(.m-glyph svg) {
  width: 31px;
  height: 31px;
  stroke-width: 1.65;
}
.state-empty strong {
  display: block;
  color: var(--ink);
  font-size: 17px;
  font-weight: 700;
  line-height: 1.35;
}
.state-empty p {
  max-width: 272px;
  margin: 7px auto 0;
  color: var(--ink-2);
  font-size: 13.5px;
  line-height: 1.75;
}
.state-empty-cta {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 46px;
  margin-top: 19px;
  padding: 0 20px;
  border-radius: 999px;
  background: var(--primary);
  color: var(--on-primary);
  box-shadow: var(--seg-shadow);
  font-size: 14.5px;
  font-weight: 700;
}
.state-empty-cta svg { width: 17px; height: 17px; }
.state-empty-cta:active { transform: scale(0.98); }
.state-empty-cta:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft), var(--seg-shadow);
}

@media (prefers-reduced-motion: reduce) {
  .state-empty-cta:active { transform: none; }
}
</style>
