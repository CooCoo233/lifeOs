import { defineConfig } from '@playwright/test'

const origin = 'http://127.0.0.1:4181'

export default defineConfig({
  testDir: './tests/ui',
  testMatch: 'daily-brief.spec.ts',
  outputDir: 'test-results/daily-brief-ui',
  reporter: [['list'], ['html', { outputFolder: 'playwright-report/daily-brief-ui', open: 'never' }]],
  workers: 1,
  use: { baseURL: origin, browserName: 'chromium', locale: 'zh-CN', timezoneId: 'Asia/Shanghai',
    colorScheme: 'light', reducedMotion: 'reduce', serviceWorkers: 'block' },
  webServer: {
    command: 'node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 4181 --strictPort',
    url: origin,
    reuseExistingServer: false,
    env: { LIFEOS_API_TARGET: 'http://127.0.0.1:1' },
  },
})
