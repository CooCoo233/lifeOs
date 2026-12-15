<script setup lang="ts">
import BottomSheet from '@/mobile/parts/BottomSheet.vue'

defineProps<{ title: string; options: Array<{ id: string; label: string }>; selected?: string }>()
const emit = defineEmits<{ close: []; pick: [id: string] }>()
</script>

<template>
  <BottomSheet :title="title" stacked @close="emit('close')">
    <button
      v-for="option in options"
      :key="option.id"
      class="m-option"
      :class="{ 'is-on': option.id === selected }"
      type="button"
      @click="emit('pick', option.id)"
    >
      <span v-if="option.id === selected" aria-hidden="true">✓</span>{{ option.label }}
    </button>
    <button class="m-cancel" type="button" @click="emit('close')">取消</button>
  </BottomSheet>
</template>
