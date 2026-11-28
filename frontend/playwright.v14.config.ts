import { defineConfig } from '@playwright/test'
import { basename, resolve } from 'node:path'
import { backend, frontend, python } from './tests/e2e/fixtures/environment'

const directory = process.env.LIFEOS_V14_DIRECTORY
if (!directory) throw new Error('Use npm run test:e2e:current.')
const run = basename(directory)
const api = 'http://127.0.0.1:8088'
const app = 'http://127.0.0.1:4188'

export default defineConfig({
  testDir: './tests/e2e-v14',
  globalSetup: './tests/e2e/fixtures/warmup.ts',
  outputDir: `test-results/${run}`,
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 45_000,
  updateSnapshots: 'none',
  reporter: [
    ['list'],
    ['html', { outputFolder: `playwright-report/${run}`, open: 'never' }],
    ['json', { outputFile: `test-results/${run}/report.json` }],
  ],
  use: {
    baseURL: app, browserName: 'chromium', timezoneId: 'Asia/Shanghai', locale: 'zh-CN',
    viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: `"${python}" -B "${resolve(frontend, 'tests/e2e/fixtures/v14_database.py')}"`,
      cwd: backend, url: `${api}/api/health`, timeout: 60_000, reuseExistingServer: false,
      stdout: 'pipe', stderr: 'pipe',
    },
    {
      command: 'node isolated-vite.mjs 4188',
      cwd: frontend, url: `${app}/api/health`, timeout: 60_000, reuseExistingServer: false,
      stdout: 'pipe', stderr: 'pipe',
      env: { LIFEOS_API_TARGET: api, LIFEOS_VITE_RUN_DIR: directory, LIFEOS_VITE_TEST: '1' },
    },
  ],
})
