import { expect, test, type Locator } from '@playwright/test'
import { enterDate, openOptions } from '../e2e/fixtures/interaction'

if (process.env.LIFEOS_VISIBLE_CHROME === '1') test.use({ channel: 'chrome', headless: false })

async function measure(form: Locator, targets: Locator[], submit: Locator, key?: string) {
  const ids = await Promise.all(targets.map(target => target.getAttribute('id')))
  expect(ids.every(Boolean)).toBe(true)
  await form.evaluate((root, targetIds) => {
    const modal = root.closest('.ant-modal')!
    const regions = {
      wrap: modal.closest('.ant-modal-wrap')!, modal, content: modal.querySelector('.ant-modal-content')!,
      body: modal.querySelector('.ant-modal-body')!, header: modal.querySelector('.ant-modal-header')!, form: root,
    }
    const inputs = targetIds.map(id => document.getElementById(id!)!)
    const others = [...root.querySelectorAll('input, button, textarea')].filter(node => !inputs.includes(node as HTMLElement) && node.getBoundingClientRect().width > 0)
    const point = (node: Element) => {
      const { x, y, width, height } = node.getBoundingClientRect()
      return { x, y, width, height }
    }
    const snapshot = () => ({
      fields: inputs.map(point), others: others.map(point),
      regions: Object.fromEntries(Object.entries(regions).map(([name, el]) => {
        const style = getComputedStyle(el)
        return [name, { ...point(el), scrollWidth: el.scrollWidth, clientWidth: el.clientWidth, scrollLeft: el.scrollLeft,
          overflowX: style.overflowX, transform: style.transform,
          scrollbarHeight: (el as HTMLElement).offsetHeight - el.clientHeight - parseFloat(style.borderTopWidth) - parseFloat(style.borderBottomWidth),
        }]
      })),
    })
    delete root.dataset.motionGeometry
    root.addEventListener('submit', () => {
      const start = performance.now()
      const baseline = snapshot()
      const calls: Array<{ tag: string; id: string; classes: string; parent: string; animatedInput: number; duration?: number }> = []
      const animate = Element.prototype.animate
      const frames: Array<ReturnType<typeof snapshot> & { time: number }> = []
      Element.prototype.animate = function (...args: Parameters<Element['animate']>) {
        if (modal.contains(this)) calls.push({ tag: this.tagName, id: this.id, classes: this.className,
          parent: this.parentElement?.className ?? '', animatedInput: inputs.findIndex(input => this === input || this.contains(input)),
          duration: typeof args[1] === 'number' ? args[1] : args[1]?.duration,
        })
        return animate.apply(this, args)
      }
      function sample() {
        frames.push({ time: +(performance.now() - start).toFixed(2), ...snapshot() })
        if (performance.now() - start < 330) requestAnimationFrame(sample)
        else {
          Element.prototype.animate = animate
          root.dataset.motionGeometry = JSON.stringify({ baseline, frames, calls })
        }
      }
      requestAnimationFrame(sample)
    }, { once: true, capture: true })
  }, ids)
  if (key) await submit.press(key)
  else await submit.click()
  await expect(form).toHaveAttribute('data-motion-geometry', /frames/)
  return JSON.parse((await form.getAttribute('data-motion-geometry'))!) as {
    baseline: Snapshot; frames: Array<Snapshot & { time: number }>;
    calls: Array<{ tag: string; id: string; classes: string; parent: string; animatedInput: number; duration?: number }>
  }
}

type Position = { x: number; y: number; width: number; height: number }
type Region = Position & { scrollWidth: number; clientWidth: number; scrollLeft: number; scrollbarHeight: number }
type Snapshot = { fields: Position[]; others: Position[]; regions: Record<string, Region> }

function assertGeometry(sample: Awaited<ReturnType<typeof measure>>, reduced = false) {
  const { baseline, frames, calls } = sample
  const final = frames.at(-1)!
  expect(calls.map(call => call.animatedInput)).toEqual(reduced ? [] : baseline.fields.map((_, index) => index))
  for (const call of calls) {
    expect(call.tag === 'INPUT' || /\bant-picker\b/.test(call.classes)).toBe(true)
    expect(call.duration).toBe(200)
  }
  for (const [i, field] of baseline.fields.entries()) {
    const offsets = frames.map(frame => frame.fields[i]!.x - field.x)
    if (reduced) expect(Math.max(...offsets.map(Math.abs))).toBeLessThan(0.5)
    else {
      expect(Math.min(...offsets)).toBeLessThanOrEqual(-3)
      expect(Math.max(...offsets)).toBeGreaterThanOrEqual(3)
    }
    expect(Math.abs(final.fields[i]!.x - field.x)).toBeLessThan(0.5)
  }
  for (const [name, region] of Object.entries(baseline.regions)) {
    const tracked = [region, ...frames.map(frame => frame.regions[name]!)]
    // The form itself uses visible overflow. Its scrollport is the padded modal body.
    if (name !== 'form') expect(Math.max(...tracked.map(frame => frame.scrollWidth - frame.clientWidth)), name).toBeLessThanOrEqual(0)
    expect(Math.max(...tracked.map(frame => Math.abs(frame.scrollLeft))), name).toBe(0)
    if (name === 'body') expect(Math.max(...tracked.map(frame => frame.scrollbarHeight)), name).toBe(0)
    for (const axis of ['x', 'y', 'width', 'height'] as const) {
      expect(Math.max(...tracked.map(frame => Math.abs(frame[axis] - region[axis]))), name + '.' + axis).toBeLessThan(0.5)
    }
  }
  for (const [index, other] of baseline.others.entries()) {
    expect(Math.max(...frames.map(frame => Math.abs(frame.others[index]!.x - other.x)))).toBeLessThan(0.5)
    expect(Math.max(...frames.map(frame => Math.abs(frame.others[index]!.y - other.y)))).toBeLessThan(0.5)
  }
}

if (process.env.VITE_LIFEOS_F3_MODE === 'core') {
  test.beforeEach(async ({ page, context }) => {
    const result = await context.request.post('/api/auth/login', {
      headers: { Origin: 'http://127.0.0.1:4188' },
      data: { username: 'f3-a', password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true },
    })
    expect(result.status()).toBe(200)
    await page.emulateMedia({ reducedMotion: 'no-preference' })
  })

  for (const [path, button, dialogName, field, action] of [
    ['/tasks', '新建任务', '新建任务', '任务名称', '新建任务'],
    ['/goals', '新建目标', '新建目标', '目标名称', '创建目标'],
    ['/long-term-plans', '新建计划', '新建长期计划', '长期计划名称', '创建计划'],
  ]) {
    test(`${dialogName}空名称只移动输入框，弹窗保持静止且不产生横向溢出`, async ({ page }, info) => {
      await page.goto(path!)
      await page.bringToFront()
      await page.getByRole('button', { name: button, exact: true }).first().click()
      if (path === '/tasks') await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
      if (path === '/goals') await page.getByRole('button', { name: '新建目标 — 想达成的事，分成里程碑' }).click()
      const dialog = page.getByRole('dialog', { name: dialogName, exact: true })
      await expect(dialog.locator('.ant-modal')).toHaveCSS('transform', 'none')
      const name = dialog.getByRole('textbox', { name: field, exact: true })
      const form = dialog.locator('form')
      const submit = dialog.getByRole('button', { name: action, exact: true })
      const sample = await measure(form, [name], submit)
      await info.attach('modal-geometry', { body: JSON.stringify(sample), contentType: 'application/json' })
      await expect(name).toHaveAttribute('aria-invalid', 'true')
      await expect(name).toBeFocused()
      assertGeometry(sample)
    })
  }

  test('名称和日期同时震动，重复提交与减少动态效果保持弹窗稳定', async ({ page }, info) => {
    await page.goto('/long-term-plans')
    await page.bringToFront()
    await page.getByRole('button', { name: '新建计划', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '新建长期计划', exact: true })
    await dialog.getByRole('button', { name: '更多设置' }).click()
    const name = dialog.getByRole('textbox', { name: '长期计划名称', exact: true })
    const start = dialog.getByLabel('开始日期', { exact: true })
    const end = dialog.getByLabel('结束日期（选填）', { exact: true })
    await enterDate(start, '2026-12-10')
    await enterDate(end, '2026-12-01')
    const form = dialog.locator('form')
    const submit = dialog.getByRole('button', { name: '创建计划', exact: true })
    const first = await measure(form, [name, end], submit)
    const repeat = await measure(form, [name, end], submit)
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const reduced = await measure(form, [name, end], submit)
    await info.attach('modal-geometry', { body: JSON.stringify({ first, repeat, reduced }), contentType: 'application/json' })
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    await expect(end).toHaveAttribute('aria-invalid', 'true')
    assertGeometry(first)
    assertGeometry(repeat)
    assertGeometry(reduced, true)
    const popup = await openOptions(dialog.getByRole('combobox', { name: '计划类型' }))
    await expect(popup.getByText('持续型', { exact: true })).toBeVisible()
    await page.keyboard.press('Escape')
    await end.click()
    const calendar = page.locator('.lifeos-date-popup:visible:not(.ant-slide-up-leave-active)')
    await expect(calendar).toBeVisible()
    expect(await calendar.evaluate(el => el.closest('.ant-modal-body') === null)).toBe(true)
  })

  test('窄屏纵向可滚动的规划弹窗也保留水平活动空间', async ({ page }, info) => {
    await page.setViewportSize({ width: 375, height: 620 })
    await page.goto('/long-term-plans')
    await page.bringToFront()
    await page.getByRole('button', { name: '新建计划', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '新建长期计划', exact: true })
    await dialog.getByRole('button', { name: '更多设置' }).click()
    await expect(dialog.locator('.motion-disclosure')).toBeVisible()
    const name = dialog.getByRole('textbox', { name: '长期计划名称', exact: true })
    await name.scrollIntoViewIfNeeded()
    expect(await dialog.locator('.ant-modal-body').evaluate(el => el.scrollHeight > el.clientHeight)).toBe(true)
    // Submit from the visible field so the test does not scroll to the footer and back.
    const sample = await measure(dialog.locator('form'), [name], name, 'Enter')
    await info.attach('modal-geometry', { body: JSON.stringify(sample), contentType: 'application/json' })
    assertGeometry(sample, false)
  })
}
