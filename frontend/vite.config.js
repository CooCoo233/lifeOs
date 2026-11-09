import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { apiEnvPrefix, createApiProxy } from './src/config/api'

export default defineConfig(({ mode }) => {
  const root = fileURLToPath(new URL('.', import.meta.url))
  const proxy = createApiProxy(loadEnv(mode, root, apiEnvPrefix), mode)

  return {
    plugins: [vue()],
    server: { proxy },
    preview: { proxy },
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },
  }
})
