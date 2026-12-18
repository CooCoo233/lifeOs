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

<style scoped>
/* 顶栏尺寸/字号走全局原语 .m-top（与原型 .topbar 一致，各页同高不跳），
   这里只补标题截断与按压/焦点态。 */
.m-top h1 {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.m-search-btn:active { background: var(--done); color: var(--primary-ink); }
.m-avatar:active { background: var(--done); }
.m-search-btn:focus-visible,
.m-avatar:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}
</style>
