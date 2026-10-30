<script setup lang="ts">
import { App as AntApp, ConfigProvider } from 'ant-design-vue'
import zhCN from 'ant-design-vue/es/locale/zh_CN'
import AppLayout from '@/layouts/AppLayout.vue'
import { createAntdTheme } from '@/theme/antd-theme'
const theme = createAntdTheme()
</script>

<template>
  <ConfigProvider :theme="theme" :locale="zhCN">
    <AntApp><AppLayout /></AntApp>
  </ConfigProvider>
</template>
