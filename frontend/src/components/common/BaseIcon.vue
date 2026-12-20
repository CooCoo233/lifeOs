<script setup lang="ts">
import { computed, type Component } from 'vue'
import { legacySymbolIcons } from '@/assets/icons'

const props = withDefaults(defineProps<{
  /** Lucide 图标组件，来自 @/assets/icons 的 icons 语义名 */
  icon?: Component
  /** @deprecated 旧 iconfont symbolId，兼容过渡，新代码请用 icon */
  symbolId?: string
  size?: number | string
  title?: string
  decorative?: boolean
}>(), { size: 16, decorative: true })

const resolved = computed(() => props.icon ?? (props.symbolId ? legacySymbolIcons[props.symbolId] : undefined))
const named = computed(() => !props.decorative && Boolean(props.title?.trim()))
</script>

<template>
  <component
    :is="resolved"
    v-if="resolved"
    class="base-icon"
    :size="size"
    :stroke-width="2"
    :aria-hidden="named ? undefined : true"
    :role="named ? 'img' : undefined"
    :aria-label="named ? title : undefined"
    focusable="false"
  />
</template>

<style scoped>
.base-icon {
  display: inline-block;
  flex-shrink: 0;
  vertical-align: -0.125em;
  pointer-events: none;
}
</style>
