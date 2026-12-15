<script setup lang="ts">
import { App as AntApp, ConfigProvider } from 'ant-design-vue'
import zhCN from 'ant-design-vue/es/locale/zh_CN'
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { workspaceRedirect } from '@/router'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { createAntdTheme } from '@/theme/antd-theme'
import { applyStoredTheme, themeId } from '@/mobile/theme'

applyStoredTheme()
const theme = ref(createAntdTheme())
watch(themeId, () => { theme.value = createAntdTheme() })
const appStore = useAppStore()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

watch(() => auth.sessionId, (sessionId) => {
  if (sessionId !== null && route.meta.access === 'guest') {
    void router.replace(workspaceRedirect(route.query.redirect) ?? { name: 'dashboard' })
  } else if (sessionId === null && route.meta.access === 'private') {
    appStore.closeSidebar()
    const redirect = auth.restoreStatus === 'expired' ? workspaceRedirect(route.fullPath) : undefined
    void router.replace({ name: 'login', query: redirect ? { redirect } : undefined })
  }
})
</script>

<template>
  <ConfigProvider :theme="theme" :locale="zhCN">
    <AntApp><RouterView /></AntApp>
  </ConfigProvider>
</template>
