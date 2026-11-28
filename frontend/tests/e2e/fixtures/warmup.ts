import { chromium, expect, type FullConfig } from '@playwright/test'

/** Wait for a cold Vite app to render before individual test time limits start. */
export default async function warmup(config: FullConfig) {
  const origin = config.projects[0]?.use.baseURL
  if (!origin) throw new Error('The isolated Playwright configuration requires a base URL.')
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage()
    await page.goto(new URL('/login', origin).href, { timeout: 150_000 })
    await expect(page.getByRole('button', { name: /^登\s*录$/ }).first()).toBeVisible({ timeout: 10_000 })
  } finally {
    await browser.close()
  }
}
