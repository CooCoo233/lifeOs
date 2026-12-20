<script setup lang="ts">
defineProps<{ show?: boolean }>()
defineEmits<{ discard: [] }>()
</script>

<template>
  <p v-if="show" class="draft-notice" role="status">
    已恢复上次未保存的草稿，改动会自动存在本机。
    <button type="button" @click="$emit('discard')">放弃草稿</button>
  </p>
</template>

<style scoped>
.draft-notice {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 9px 13px; border: 1px dashed var(--color-primary-border); border-radius: 12px;
  background: var(--color-primary-soft); color: var(--color-primary-deep);
  font-size: 12.5px; line-height: 1.5;
}
.draft-notice button {
  border: 0; background: transparent; color: inherit; font: inherit;
  font-weight: 700; text-decoration: underline; cursor: pointer; padding: 2px;
}
</style>
