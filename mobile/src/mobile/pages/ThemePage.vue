<script setup lang="ts">
import { themeChoices, themeId, applyTheme, type ThemeId } from '@/mobile/theme'

function choose(id: ThemeId) { applyTheme(id) }
</script>

<template>
  <div data-testid="mobile-theme">
    <header class="m-subhead"><RouterLink class="m-icon-btn" to="/settings" aria-label="返回">‹</RouterLink><h1>主题外观</h1></header>
    <button v-for="theme in themeChoices" :key="theme.id" class="m-card" type="button" :aria-pressed="themeId === theme.id" @click="choose(theme.id)">
      <strong>{{ theme.name }}</strong>
      <p class="m-kicker">{{ theme.hint }}{{ themeId === theme.id ? ' · 当前' : '' }}</p>
    </button>
  </div>
</template>
