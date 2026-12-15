<script setup lang="ts">
import { iconPaths } from '@/mobile/icons'

defineProps<{ id: string; tint?: string }>()
</script>

<template>
  <span class="m-glyph" :class="tint ? `is-${tint}` : undefined" aria-hidden="true">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">
      <path v-for="(d, index) in iconPaths(id)" :key="index" :d="d" />
    </svg>
  </span>
</template>
