<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import MePage from '@/mobile/pages/MePage.vue'
import SearchPage from '@/mobile/pages/SearchPage.vue'
import ThemePage from '@/mobile/pages/ThemePage.vue'

const route = useRoute()
const page = computed(() => route.name === 'search' ? SearchPage : route.name === 'appearance' ? ThemePage : MePage)
</script>

<template>
  <div class="phone-surface">
    <p class="phone-surface__note">这是手机布局里的页面。宽屏时仍可使用左侧导航。</p>
    <component :is="page" />
  </div>
</template>
