import { resolve } from 'node:path'
import { createServer } from 'vite'

// Programmatic envFile=false disables Vite's own dotenv loading. The project
// config only looks for absent frontend dotenv candidates, checked by launch.
const server = await createServer({
  configFile: resolve('vite.config.js'),
  envFile: false,
  cacheDir: resolve(process.env.LIFEOS_E2E_RUN_DIR, 'vite-cache'),
  server: { host: '127.0.0.1', port: 4179, strictPort: true },
})
await server.listen()
server.printUrls()
