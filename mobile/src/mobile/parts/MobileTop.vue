<script setup lang="ts">
import { letterAvatar } from '@/mobile/logic'
import { shownName } from '@/mobile/profile'
import { useAuthStore } from '@/stores/auth'
import { computed } from 'vue'

defineProps<{ title: string }>()
const auth = useAuthStore()
const name = computed(() => shownName(auth.nickname))
</script>

<template>
  <header class="m-top">
    <h1>{{ title }}</h1>
    <div class="m-top__actions">
      <RouterLink class="m-search-btn" to="/search" aria-label="全局搜索">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg>
      </RouterLink>
      <RouterLink class="m-avatar" to="/me" :aria-label="name">{{ letterAvatar(name) }}</RouterLink>
    </div>
  </header>
</template>
