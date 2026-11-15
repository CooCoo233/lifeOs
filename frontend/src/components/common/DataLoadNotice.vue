<script setup lang="ts">
import { Button } from 'ant-design-vue'

defineProps<{ error?: string; loadingText: string }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="data-notice">
    <template v-if="error">
      <p role="alert">{{ error }}</p>
      <Button size="small" @click="$emit('retry')">重试</Button>
    </template>
    <p v-else role="status">{{ loadingText }}</p>
  </div>
</template>

<style scoped>
.data-notice {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  padding: var(--space-3);
  color: var(--color-text-secondary);
}
</style>
