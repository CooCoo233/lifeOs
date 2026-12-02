import { defineConfig } from '@playwright/test'
import { randomBytes } from 'node:crypto'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { backend, devSessionPorts, python } from './tests/e2e/fixtures/environment'

const run = process.env.LIFEOS_DEV_SESSIONS_RUN ?? randomBytes(6).toString('hex')
if (!/^[a-f0-9]{12}$/u.test(run)) throw new Error('Invalid disposable development session run')
const instances = devSessionPorts.map(([frontend, api], index) => [index === 0 ? 'a' : 'b', frontend, api] as const)
if (!process.env.LIFEOS_DEV_SESSIONS_RUN && instances.some(([side]) =>
  existsSync(resolve(backend, '..', '.lifeos-dev', `auditb-session-${run}-${side}`)))) {
  throw new Error('Development session tests require two fresh disposable profiles')
}
process.env.LIFEOS_DEV_SESSIONS_RUN = run

export default defineConfig({
  testDir: './tests/e2e/isolated-dev',
  outputDir: `test-results/dev-sessions-${run}`,
  reporter: [['list'], ['json', { outputFile: `test-results/dev-sessions-${run}/report.json` }]],
  timeout: 180_000,
  workers: 1,
  use: { browserName: 'chromium', trace: 'retain-on-failure' },
  webServer: instances.map(([side, frontendPort, backendPort]) => ({
    command: `"${python}" -B scripts/dev_isolated.py --profile auditb-session-${run}-${side} --frontend-port ${frontendPort} --backend-port ${backendPort}`,
    cwd: backend, url: `http://127.0.0.1:${frontendPort}/api/health`, reuseExistingServer: false,
    timeout: 140_000, stdout: 'pipe', stderr: 'pipe',
    env: { VITE_LIFEOS_F3_MODE: 'core', VITE_LIFEOS_SNAPSHOT_API: 'v3', PYTHON_DOTENV_DISABLED: '1', PYTHONUTF8: '1' },
  })),
})
