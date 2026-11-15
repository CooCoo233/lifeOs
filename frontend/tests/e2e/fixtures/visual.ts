import { existsSync } from 'node:fs'
import { expect, type Page, type TestInfo } from '@playwright/test'

const screenshotOptions = { animations: 'disabled', caret: 'hide', fullPage: true } as const

export async function captureVisual(page: Page, info: TestInfo, name: string): Promise<void> {
  // Call after the screen-specific data and content assertions have passed.
  await page.mouse.move((page.viewportSize()?.width ?? 1440) - 1, 0)
  await page.evaluate(async () => {
    await document.fonts.ready
    await Promise.all([...document.images].map(async (image) => {
      if (!image.currentSrc && !image.getAttribute('src') && !image.getAttribute('srcset')) return
      if (image.loading === 'lazy') image.loading = 'eager'
      await image.decode()
    }))
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
  })

  const baseline = info.snapshotPath(name, { kind: 'screenshot' })
  if (process.env.LIFEOS_E2E_CANDIDATES === '1' || !existsSync(baseline)) {
    const path = info.outputPath('candidate', name)
    await page.screenshot({ ...screenshotOptions, path })
    info.annotations.push({ type: '视觉候选', description: `待人工确认后复制到 ${baseline}` })
    await info.attach(`视觉候选 ${name}`, { path, contentType: 'image/png' })
    return
  }

  await expect(page).toHaveScreenshot(name, screenshotOptions)
}
