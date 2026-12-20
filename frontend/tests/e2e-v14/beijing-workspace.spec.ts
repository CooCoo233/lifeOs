import { expect, test, type BrowserContext } from '@playwright/test'

async function login(context: BrowserContext) {
  const response = await context.request.post('/api/auth/login', {
    headers: { Origin: 'http://127.0.0.1:4188' }, data: {
      username: 'f3-a', password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true,
    },
  })
  expect(response.status()).toBe(200)
  return (await response.json()).user.nickname as string
}

if (process.env.VITE_LIFEOS_F3_MODE === 'core') {
  test.use({ timezoneId: 'America/Los_Angeles' })

  test('Beijing clock follows midnight and greeting boundaries without replacing a historical selection', async ({ page, context }) => {
    const name = await login(context)
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.clock.install({ time: new Date('2024-12-31T15:59:40Z') })
    await page.clock.pauseAt(new Date('2024-12-31T15:59:50Z'))
    await page.goto('/dashboard')
    const date = page.getByLabel('当前工作日期', { exact: true })
    const banner = page.getByTestId('welcome-banner')
    const greeting = (text: string) => banner.getByRole('heading', { name: text + '，' + name })
    await expect(greeting('夜深了')).toBeVisible()
    await expect(date).toHaveValue('2024-12-31')
    await page.clock.fastForward(20_000)
    await expect(date).toHaveValue('2025-01-01')
    await page.getByRole('button', { name: '前一天', exact: true }).click()
    await expect(date).toHaveValue('2024-12-31')

    const states = [
      ['2024-12-31T22:00:00Z', '上午好', 'day'], ['2025-01-01T03:00:00Z', '中午好', 'day'],
      ['2025-01-01T06:00:00Z', '下午好', 'day'], ['2025-01-01T10:00:00Z', '晚上好', 'night'],
      ['2025-01-01T15:00:00Z', '夜深了', 'night'],
    ]
    for (const [instant, title, period] of states) {
      await page.clock.setSystemTime(new Date(instant))
      await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
      await expect(greeting(title)).toBeVisible()
      await expect(banner).toHaveAttribute('data-period', period)
      await expect(date).toHaveValue('2024-12-31')
      await expect(banner.locator('.welcome__icon')).toHaveCSS('animation-name', 'none')
    }

    // An empty shared date field must highlight Beijing's current day, even at month boundaries.
    await page.clock.setSystemTime(new Date('2025-02-28T16:01:00Z'))
    await page.clock.resume()
    await page.goto('/tasks')
    await page.getByRole('button', { name: '新建任务', exact: true }).click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    await page.getByRole('button', { name: '高级设置', exact: true }).click()
    await page.getByLabel('截止日期（可选）', { exact: true }).click()
    await expect(page.locator('.lifeos-date-popup:visible .ant-picker-cell-today')).toHaveAttribute('title', '2025-03-01')
  })

  test('planning expansion does not navigate and links survive browser back with correct selection', async ({ page, context }) => {
    await login(context)
    await page.goto('/dashboard')
    const hub = page.getByRole('navigation', { name: '主导航' }).getByRole('button', { name: '目标', exact: true })
    const nav = page.getByRole('navigation', { name: '目标二级导航' })
    await hub.click()
    await expect(nav.getByRole('link')).toHaveText(['任务', '目标', '计划'])
    await expect(page).toHaveURL(/\/dashboard$/)
    await nav.getByRole('link', { name: '目标', exact: true }).click()
    await expect(page).toHaveURL(/\/goals$/)
    await expect(page.getByRole('link', { name: '共享目标', exact: true })).toBeVisible()
    await page.goBack()
    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(hub).toHaveAttribute('aria-expanded', 'true')
    await nav.getByRole('link', { name: '计划', exact: true }).click()
    await expect(page).toHaveURL(/\/long-term-plans$/)
    await expect(nav.getByRole('link', { name: '计划' })).toHaveAttribute('aria-current', 'page')
    await page.getByRole('link', { name: '设置', exact: true }).click()
    await expect(hub).toHaveAttribute('aria-expanded', 'false')
    await expect(page.getByRole('link', { name: '账户设置' })).toHaveAttribute('href', '/settings')
    await expect(page.locator('.workspace-account__arrow')).toHaveCount(0)
  })
}
