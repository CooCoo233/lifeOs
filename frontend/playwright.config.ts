import { defineConfig } from '@playwright/test'
import { basename } from 'node:path'
import { apiOrigin, appOrigin, backend, databaseScript, frontend, python, viewports } from './tests/e2e/fixtures/environment'

const runDirectory = process.env.LIFEOS_E2E_RUN_DIR
if (!runDirectory) throw new Error('Use npm run test:e2e to create an isolated test database.')
const runName = basename(runDirectory)

export default defineConfig({
  testDir: './tests/e2e',
  globalSetup: './tests/e2e/fixtures/warmup.ts',
  outputDir: `test-results/${runName}`,
  snapshotPathTemplate: '{testDir}/visual/baselines/{platform}/{projectName}/{arg}{ext}',
  updateSnapshots: 'none',
  workers: 1,
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  timeout: 45_000,
  expect: { timeout: 8_000 },
  reporter: [
    ['list'],
    ['html', { outputFolder: `playwright-report/${runName}`, open: 'never' }],
    ['json', { outputFile: `test-results/${runName}/report.json` }],
  ],
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
  use: {
    baseURL: appOrigin,
    viewport: viewports.Desktop,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    colorScheme: 'light',
    reducedMotion: 'reduce',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  webServer: [
    {
      command: `"${python}" -B "${databaseScript}" serve`,
      cwd: backend,
      url: `${apiOrigin}/api/health`,
      timeout: 60_000,
      reuseExistingServer: false,
      stdout: 'pipe',
    },
    {
      command: 'node isolated-vite.mjs 4179',
      cwd: frontend,
      url: `${appOrigin}/api/health`,
      timeout: 60_000,
      reuseExistingServer: false,
      env: { LIFEOS_API_TARGET: apiOrigin, LIFEOS_VITE_RUN_DIR: runDirectory, LIFEOS_VITE_TEST: '1' },
    },
  ],
})
