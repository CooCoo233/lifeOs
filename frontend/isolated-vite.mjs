import { isAbsolute, resolve } from 'node:path'
import { createServer } from 'vite'

const directory = process.env.LIFEOS_VITE_RUN_DIR
const testing = process.env.LIFEOS_VITE_TEST === '1'
const port = Number(process.argv[2])
if (!directory || !isAbsolute(directory) || !Number.isInteger(port) || port < 1024 || port > 65535) {
  throw new Error('Run Vite through the LifeOS isolated development or E2E launcher.')
}

const server = await createServer({
  envDir: directory,
  cacheDir: resolve(directory, 'vite-cache'),
  optimizeDeps: {
    entries: ['index.html'],
    include: ['dayjs', 'dayjs/plugin/utc', 'ant-design-vue/es/date-picker/generatePicker', 'ant-design-vue/es/vc-picker/generate/dayjs'],
  },
  server: {
    host: '127.0.0.1',
    port,
    strictPort: true,
    hmr: testing ? false : undefined,
    watch: testing ? null : { ignored: ['**/.e2e/**', '**/playwright-report/**', '**/test-results/**'] },
  },
})
await server.listen()
server.printUrls()
