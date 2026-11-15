import { expect, type Locator, type Page } from '@playwright/test'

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
