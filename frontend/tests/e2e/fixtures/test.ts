import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { test as base, expect, type Page } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import { account, appOrigin, backend, databaseScript, password, python, workDate } from './environment'
import { seedTasks } from './tasks'

const exec = promisify(execFile)

export const test = base.extend<{ database: void; testToken: string; signedIn: Page; seededTasks: void }>({
  database: [async ({}, use) => {
    await exec(python, [databaseScript, 'reset'], { cwd: backend, timeout: 15_000 })
    await use()
  }, { auto: true }],

  seededTasks: async ({ request, testToken }, use) => {
    await seedTasks(request, testToken)
    await use()
  },

  testToken: [async ({ request, database: _database }, use) => {
    // Verify the proxy points to this run's backend before allowing any browser write.
    const response = await request.post(apiRoutes.auth.login, { data: { username: account, password } })
    expect(response.ok(), '隔离测试账号无法通过 Vite 代理登录').toBe(true)
    const { access_token: token } = await response.json()
    if (typeof token !== 'string' || !token) throw new Error('测试登录未返回访问令牌')
    await use(token)
  }, { auto: true }],

  page: async ({ page }, use) => {
    // Fixed business date. The backend still signs and validates JWTs with its real clock.
    await page.clock.setFixedTime(new Date(`${workDate}T10:00:00+08:00`))
    await use(page)
  },

  signedIn: async ({ page, context, database: _database }, use) => {
    // The browser and its request context share the real HttpOnly cookie jar.
    const response = await context.request.post(apiRoutes.auth.login, {
      headers: { Origin: appOrigin },
      data: { username: account, password, cookie_session: true },
    })
    expect(response.status(), '隔离浏览器会话无法通过 Vite 代理登录').toBe(200)
    await use(page)
  },
})

export { expect }
