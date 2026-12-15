<script setup lang="ts">
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'

defineProps<{ title: string; body: string; action?: string }>()
defineEmits<{ act: [] }>()
</script>

<template>
  <div class="m-empty">
    <HabitGlyph id="star" />
    <strong>{{ title }}</strong>
    <p>{{ body }}</p>
    <button v-if="action" class="m-primary" type="button" @click="$emit('act')">{{ action }}</button>
  </div>
</template>
