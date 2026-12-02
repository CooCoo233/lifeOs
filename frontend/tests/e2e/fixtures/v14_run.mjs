import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdirSync, mkdtempSync, realpathSync, readdirSync } from 'node:fs'
import { basename, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const frontend = realpathSync(fileURLToPath(new URL('../../../', import.meta.url)))
if (readdirSync(frontend).some((name) => /^\.env(?:$|\.)/.test(name) && name !== '.env.example')) {
  throw new Error('The current-schema runner requires an isolated Vite environment.')
}
const args = process.argv.slice(2)
if (args.some((arg) => arg !== '--list' && !/^[a-z0-9-]+\.spec\.ts$/.test(arg))) {
  throw new Error('Pass spec filenames and optionally --list.')
}
const mode = process.env.VITE_LIFEOS_F3_MODE || 'legacy'
if (!['legacy', 'read', 'core'].includes(mode)) throw new Error('Invalid F3 test mode.')
const baselineSpecs = new Set([
  'beijing-workspace.spec.ts', 'core-pages.spec.ts', 'form-feedback.spec.ts', 'planning-review.spec.ts',
])
const replacesBaseline = mode !== 'legacy' && (process.env.LIFEOS_F3_WORKFLOW_FIXTURES === '1'
  || process.env.LIFEOS_F3_HISTORY_FIXTURES === '1')
const selected = args.filter(arg => arg !== '--list')
const specs = selected.length ? selected : readdirSync(join(frontend, 'tests', 'e2e-v14'))
  .filter(name => /^[a-z0-9-]+\.spec\.ts$/.test(name))
const root = join(frontend, '.e2e')
mkdirSync(root, { recursive: true })
if (realpathSync(root) !== root) throw new Error('Linked test directory.')

async function run(argumentsForGroup, baseline) {
  const directory = mkdtempSync(join(root, 'run-v14-'))
  const env = {
    ...process.env,
    DATABASE_URL: 'sqlite:///:memory:',
    PYTHON_DOTENV_DISABLED: '1',
    PYTHONUTF8: '1',
    PLAYWRIGHT_TRANSFORM_CACHE_DIR: join(directory, 'playwright-cache'),
    LIFEOS_V14_DIRECTORY: directory,
    LIFEOS_V14_SECRET: randomBytes(32).toString('hex'),
    LIFEOS_V14_PASSWORD: randomBytes(24).toString('hex'),
    LIFEOS_V14_NOW: new Date().toISOString(),
    VITE_LIFEOS_F3_MODE: mode,
    VITE_LIFEOS_SNAPSHOT_API: 'v3',
  }
  delete env.DASHSCOPE_API_KEY
  if (baseline) {
    delete env.LIFEOS_F3_HISTORY_FIXTURES
    delete env.LIFEOS_F3_WORKFLOW_FIXTURES
    delete env.LIFEOS_F3_D1_DEFAULT
  }
  if (env.LIFEOS_F3_D1_DEFAULT === '1') delete env.VITE_LIFEOS_SNAPSHOT_API
  console.log('LifeOS current-schema E2E run:', basename(directory), baseline ? '(baseline fixtures)' : '')
  const child = spawn(process.execPath, [
    'node_modules/@playwright/test/cli.js', 'test', '--config=playwright.v14.config.ts', ...argumentsForGroup,
  ], { cwd: frontend, stdio: 'inherit', env })
  let interrupted = false
  const forward = (signal) => { interrupted = true; child.kill(signal) }
  process.once('SIGINT', forward)
  process.once('SIGTERM', forward)
  try {
    const code = await new Promise(resolve => {
      child.on('error', (error) => { console.error(error.message); resolve(1) })
      child.on('exit', (status) => resolve(status ?? 1))
    })
    return { code, interrupted }
  } finally {
    process.off('SIGINT', forward)
    process.off('SIGTERM', forward)
  }
}

const listFlag = args.includes('--list') ? ['--list'] : []
const baseline = replacesBaseline ? specs.filter(name => baselineSpecs.has(name)) : []
// FIX-A changes the shared habit and arrangement that daily execution expects untouched.
const isolateDailyExecution = mode === 'core' && process.env.LIFEOS_F3_EXECUTION_FIXTURES === '1'
  && specs.includes('audit-fix-a.spec.ts') && specs.includes('daily-execution.spec.ts')
const grouped = new Set(baseline)
if (isolateDailyExecution) grouped.add('daily-execution.spec.ts')
const groups = [
  { baseline: true, specs: baseline },
  { baseline: false, specs: specs.filter(name => !grouped.has(name)) },
  { baseline: false, specs: isolateDailyExecution ? ['daily-execution.spec.ts'] : [] },
].filter(group => group.specs.length)

if (!grouped.size) {
  process.exitCode = (await run(args, false)).code
} else {
  for (const group of groups) {
    const result = await run([...listFlag, ...group.specs], group.baseline)
    if (result.code) process.exitCode = result.code
    if (result.interrupted) break
  }
}
