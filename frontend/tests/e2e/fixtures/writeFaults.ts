import { expect, type APIResponse, type Page } from '@playwright/test'

/** Let the real service commit, then withhold only that response from the browser. */
export async function dropCommittedResponse(page: Page, url: string, method: string, status: number,
  onCommit?: (response: APIResponse, key: string | null) => Promise<void>) {
  await page.route(url, async route => {
    if (route.request().method() !== method) return route.fallback()
    const response = await route.fetch()
    expect(response.status(), await response.text()).toBe(status)
    await onCommit?.(response, await route.request().headerValue('Idempotency-Key'))
    await route.abort()
  })
}
