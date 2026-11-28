import { expect, type Locator, type Page } from '@playwright/test'

export async function openOptions(control: Locator): Promise<Locator> {
  const page = control.page()
  const field = control.locator('xpath=ancestor::*[contains(concat(" ", normalize-space(@class), " "), " base-select ")][1]')
  await field.locator('.ant-select-selector').click()
  return page.locator('.lifeos-select-popup:visible:not(.ant-slide-up-leave-active)')
}

export async function chooseOption(control: Locator, label: string | RegExp): Promise<void> {
  const popup = await openOptions(control)
  const text = typeof label === 'string' ? new RegExp(`^${label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`) : label
  await popup.locator('.ant-select-item-option-content').filter({ hasText: text }).click()
}

export async function enterDate(input: Locator, date: string): Promise<void> {
  await input.click()
  await input.fill(date)
  await input.press('Enter')
  await expect(input).toHaveValue(date)
}

export async function selectWorkDate(page: Page, date: string): Promise<void> {
  const input = page.getByLabel('当前工作日期', { exact: true })
  const target = Date.parse(date)
  let current = Date.parse(await input.inputValue())
  const day = 86_400_000
  expect(Math.abs(target - current) / day).toBeLessThan(8)
  while (current !== target) {
    const direction = Math.sign(target - current)
    await page.getByRole('button', { name: direction > 0 ? '后一天' : '前一天', exact: true }).click()
    current += direction * day
    await expect(input).toHaveValue(new Date(current).toISOString().slice(0, 10))
  }
}

export async function expectVisibleFocus(target: Locator): Promise<void> {
  await expect(target).toBeFocused()
  await expect.poll(() => target.evaluate((node) => {
    const style = getComputedStyle(node)
    return node.matches(':focus-visible') && (
      (style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0) || style.boxShadow !== 'none'
    )
  })).toBe(true)
}

export async function expectFocusIn(dialog: Locator): Promise<void> {
  await expect(dialog).toBeVisible()
  await expect.poll(() => dialog.evaluate((node) => node.contains(document.activeElement))).toBe(true)
}

export async function dismissWithEscape(page: Page, dialog: Locator, trigger: Locator): Promise<void> {
  await expectFocusIn(dialog)
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(trigger).toBeFocused()
}

export async function expectNoHorizontalOverflow(page: Page, allowScroll: string[] = []): Promise<void> {
  await expect.poll(() => page.evaluate((allowed) => {
    const containers = [document.documentElement, ...document.querySelectorAll('main, .app-layout__main, .login-page__shell')]
    return containers.flatMap((element) => {
      const intentionallyScrollable = element !== document.documentElement
        && allowed.some((selector) => element.matches(selector))
        && /^(auto|scroll)$/.test(getComputedStyle(element).overflowX)
      if (intentionallyScrollable || element.scrollWidth <= element.clientWidth) return []
      return [{ element: element.tagName, className: element.className, scroll: element.scrollWidth, client: element.clientWidth }]
    })
  }, allowScroll)).toEqual([])
}
