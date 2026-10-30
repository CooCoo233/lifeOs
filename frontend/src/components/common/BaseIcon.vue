<script setup lang="ts">
import { computed } from 'vue'
import { symbolIds, type SymbolId } from '@/assets/icons'

const props = withDefaults(defineProps<{
  symbolId: SymbolId
  size?: number | string
  title?: string
  decorative?: boolean
}>(), { size: 16, decorative: true })

const valid = computed(() => symbolIds.includes(props.symbolId))
const named = computed(() => !props.decorative && Boolean(props.title?.trim()))
</script>

<template>
  <svg v-if="valid" class="base-icon" :width="size" :height="size" viewBox="0 0 1024 1024"
    :aria-hidden="named ? undefined : true" :role="named ? 'img' : undefined"
    :aria-label="named ? title : undefined" focusable="false">
    <title v-if="named">{{ title }}</title>
    <use :href="`#${symbolId}`" />
  </svg>
</template>

<style scoped>
.base-icon {
  display: inline-block;
  flex-shrink: 0;
  fill: currentColor;
  vertical-align: -0.125em;
  pointer-events: none;
}
</style>

<style>
/* SVG use 的实例继承调用方颜色；仅规范渲染，不改写下载包的路径与颜色数据。 */
.lifeos-icon-path {
  fill: inherit;
}
</style>
