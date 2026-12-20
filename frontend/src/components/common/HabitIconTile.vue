<script setup lang="ts">
import { computed } from 'vue'
import { habitIconDef } from '@/utils/habitIcons'

const props = withDefaults(defineProps<{ icon?: string; size?: number }>(), { icon: 'default', size: 40 })
const def = computed(() => habitIconDef(props.icon))
</script>

<template>
  <span class="habit-tile" :class="`habit-tile--${def.tone}`" :data-icon="def.id"
    :style="{ width: `${size}px`, height: `${size}px`, flexBasis: `${size}px` }" aria-hidden="true">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" v-html="def.path" />
  </span>
</template>

<style scoped>
.habit-tile {
  display: grid; place-items: center; flex: none;
  border-radius: 12px; background: var(--color-primary-soft); color: var(--color-primary-deep);
}
.habit-tile svg { width: 55%; height: 55%; flex: none; }
.habit-tile--a { background: var(--color-amber-soft); color: var(--color-amber-deep); }
.habit-tile--b { background: var(--color-blue-soft, var(--color-surface-3)); color: var(--color-blue-deep); }
</style>
