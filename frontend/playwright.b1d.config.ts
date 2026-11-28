import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'
import base from './playwright.config'
import { apiOrigin, appOrigin, backend, frontend, python } from './tests/e2e/fixtures/environment'

export default defineConfig({
  ...base,
  timeout: 90_000,
  webServer: [
    {
      command: `"${python}" -B "${resolve(frontend, 'tests/e2e/fixtures/b1d_server.py')}" serve`,
      cwd: backend,
      url: `${apiOrigin}/api/health`,
      timeout: 60_000,
      reuseExistingServer: false,
    },
    {
      command: 'node tests/e2e/fixtures/b1d_vite.mjs',
      cwd: frontend,
      url: `${appOrigin}/api/health`,
      timeout: 60_000,
      reuseExistingServer: false,
      env: { LIFEOS_API_TARGET: apiOrigin },
    },
  ],
})
