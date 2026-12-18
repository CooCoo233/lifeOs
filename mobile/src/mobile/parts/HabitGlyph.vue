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

<style scoped>
/* 柔和色底圆圈走全局原语 .m-glyph（40px，绿/蓝/琥珀三色），
   使用处可用 :deep(.m-glyph) 放大（如图标选择器 44px、空状态 72px）。 */
.m-glyph svg { display: block; }
</style>
