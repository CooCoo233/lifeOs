<script setup lang="ts">
import { useRoute } from 'vue-router'
import { matchesWorkspacePath, planningTabs } from '@/router'

const route = useRoute()
defineEmits<{ navigate: [] }>()
</script>

<template>
  <nav class="workspace-tabs" aria-label="目标二级导航">
    <template v-for="tab in planningTabs" :key="tab.path">
      <span v-if="tab.disabled" role="link" aria-disabled="true" aria-description="当前模式下只能用任务功能。"
        title="当前模式下只能用任务功能。">{{ tab.label }}</span>
      <RouterLink v-else :to="tab.path" :aria-current="matchesWorkspacePath(route.path, tab.path) ? 'page' : undefined"
        @click="$emit('navigate')">{{ tab.label }}</RouterLink>
    </template>
  </nav>
</template>

<style scoped>
.workspace-tabs { display: grid; gap: 2px; margin: 4px 0 4px 44px; }

.workspace-tabs > * {
  position: relative;
  display: flex;
  min-height: 36px;
  align-items: center;
  padding-inline: 23px 10px;
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease;
}

.workspace-tabs a:hover,
.workspace-tabs [aria-current='page'] {
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
}
.workspace-tabs [aria-current='page']::before {
  position: absolute;
  inset: 8px auto 8px 0;
  width: 3px;
  border-radius: 3px;
  background: var(--color-success);
  content: '';
}
.workspace-tabs [aria-disabled='true'] { opacity: .6; }
</style>
