import { randomUUID } from 'node:crypto'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { enterDate, expectNoHorizontalOverflow, openOptions, chooseOption } from '../e2e/fixtures/interaction'

async function login(request: APIRequestContext) {
  const response = await request.post('/api/auth/login', {
    headers: { Origin: 'http://127.0.0.1:4188' },
    data: { username: 'f3-a', password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true },
  })
  expect(response.status()).toBe(200)
  return { Authorization: 'Bearer ' + (await response.json()).access_token }
}

async function detail(page: Page, request: APIRequestContext, collection: 'goals' | 'plans', name: string) {
  const headers = await login(request)
  const response = await request.get('/api/v2/' + collection, { headers })
  expect(response.ok()).toBe(true)
  const rows = await response.json() as Array<{ name: string; id: string }>
  const record = rows.find(row => row.name === name)
  expect(record).toBeDefined()
  await page.goto(`${collection === 'goals' ? '/goals' : '/long-term-plans'}/${record!.id}`)
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
}

if (process.env.VITE_LIFEOS_F3_MODE === 'core') {
  test('planning validation marks all failed fields and clears corrected errors', async ({ page, context }, info) => {
    await login(context.request)
    const writes: string[] = []
    page.on('request', request => { if (request.method() === 'POST' && request.url().endsWith('/api/v2/plans')) writes.push(request.url()) })
    await page.goto('/long-term-plans')
    await page.getByRole('button', { name: '新建计划', exact: true }).click()
    const form = page.getByRole('dialog', { name: '新建长期计划' })
    await form.getByRole('button', { name: '更多设置' }).click()
    const name = form.getByRole('textbox', { name: '长期计划名称' })
    const start = form.getByLabel('开始日期', { exact: true })
    const end = form.getByLabel('结束日期（选填）', { exact: true })
    await enterDate(start, '2026-12-10')
    await enterDate(end, '2026-12-01')
    const submit = form.getByRole('button', { name: '创建计划', exact: true })
    await submit.click()
    await expect(form.locator('[aria-invalid=true]')).toHaveCount(2)
    await expect(form.locator('.editor-form__error')).toHaveText('结束日期不得早于开始日期。')
    const path = info.outputPath('planning-errors.png')
    await page.screenshot({ path, animations: 'disabled' })
    await info.attach('多字段错误反馈', { path, contentType: 'image/png' })
    await name.fill('验收规划表单')
    await expect(name).toHaveAttribute('aria-invalid', 'false')
    await expect(end).toHaveAttribute('aria-invalid', 'true')
    await enterDate(start, '2026-12-01')
    await expect(end).not.toHaveAttribute('aria-invalid', 'true')
    await end.fill('2026-02-30')
    await submit.click()
    await expect(end).toHaveAttribute('aria-invalid', 'true')
    await expect(form.getByRole('alert')).toHaveText('请输入有效的结束日期。')
    await enterDate(end, '2026-12-15')
    await expect(end).not.toHaveAttribute('aria-invalid', 'true')
    expect(writes).toEqual([])
    await form.getByRole('button', { name: '取消' }).click()
    await expect(form).toBeHidden()
  })

  test('goal and plan return links preserve filters, pages and desktop scroll', async ({ page, context }) => {
    const headers = await login(context.request)
    for (let i = 0; i < 41; i++) {
      const response = await context.request.post('/api/v2/goals', {
        headers: { ...headers, 'Idempotency-Key': randomUUID() }, data: { name: '返回定位测试 ' + i },
      })
      expect(response.status(), await response.text()).toBe(201)
    }
    await page.setViewportSize({ width: 1440, height: 800 })
    await page.goto('/goals')
    await chooseOption(page.getByRole('combobox', { name: '状态筛选' }), '未开始')
    await page.getByRole('button', { name: '下一页', exact: true }).click()
    await expect(page).toHaveURL(/status=not_started&page=2/)
    const row = page.locator('.planning-list__rows li a').nth(9)
    await row.scrollIntoViewIfNeeded()
    const before = await page.evaluate(() => window.scrollY)
    expect(before).toBeGreaterThan(100)
    await row.click()
    const back = page.getByRole('link', { name: '返回目标列表' })
    await expect(back).toBeVisible()
    expect((await back.boundingBox())!.height).toBeGreaterThanOrEqual(42)
    await back.click()
    await expect(page).toHaveURL(/status=not_started&page=2/)
    await expect(row).toBeFocused()
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(before)
    await row.click()
    await page.goBack()
    await expect(row).toBeFocused()
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(before)

    await page.goto('/long-term-plans')
    await chooseOption(page.getByRole('combobox', { name: '状态筛选' }), '未开始')
    await page.getByRole('link', { name: '长期计划甲', exact: true }).click()
    await expect(page).toHaveURL(/\/long-term-plans\/[\w-]+\?/)
    await page.reload()
    await page.getByRole('link', { name: '返回长期计划列表', exact: true }).click()
    await expect(page).toHaveURL(/\/long-term-plans\?status=not_started/)
    await expect(page.getByRole('link', { name: '长期计划甲', exact: true })).toBeFocused()
  })

  test('planning editors share themed compact controls and keep parent context and real saves', async ({ page, context }, info) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await detail(page, context.request, 'goals', '共享目标')
    const motion = page.locator('html')
    const watchMotion = () => page.evaluate(() => {
      const marker = document.documentElement
      document.addEventListener('animationstart', (event) => {
        if (!(event.target instanceof HTMLElement) || !event.target.classList.contains('ant-modal')) return
        if (event.animationName.includes('antZoomIn')) marker.dataset.testModalEntered = 'true'
        if (event.animationName.includes('antZoomOut')) marker.dataset.testModalLeft = 'true'
      })
    })
    await watchMotion()
    for (const [collection, parent, title, parentLabel] of [
      ['goals', '共享目标', '编辑里程碑', '所属目标'],
      ['plans', '长期计划甲', '编辑长期计划', ''],
      ['plans', '长期计划甲', '编辑阶段', '所属计划'],
    ] as const) {
      if (title === '编辑长期计划') {
        await detail(page, context.request, collection, parent)
        await watchMotion()
      }
      await motion.evaluate(node => {
        delete node.dataset.testModalEntered
        delete node.dataset.testModalLeft
      })
      const trigger = page.getByRole('button', { name: title, exact: true }).first()
      await trigger.click()
      const dialog = page.getByRole('dialog', { name: title, exact: true })
      await expect(dialog).toBeVisible()
      await expect(motion).toHaveAttribute('data-test-modal-entered', 'true')
      const content = dialog.locator('.ant-modal-content')
      await expect(content).toHaveCSS('width', '480px')
      expect(await content.evaluate(node => node.clientHeight)).toBeLessThan(480)
      if (parentLabel) await expect(dialog.getByText(new RegExp(parentLabel + '\\s*' + parent))).toBeVisible()
      const name = dialog.getByRole('textbox', { name: '名称', exact: true })
      await expect(name).toHaveClass(/ant-input/)
      const save = dialog.getByRole('button', { name: '保存', exact: true })
      const cancel = dialog.getByRole('button', { name: '取消', exact: true })
      await expect(save).toBeEnabled()
      await expect(cancel).toBeEnabled()
      const actionTops = await dialog.locator('.editor-form__actions button').evaluateAll(
        buttons => buttons.map(button => button.getBoundingClientRect().top),
      )
      expect(actionTops).toHaveLength(2)
      expect(actionTops[0]).toBe(actionTops[1])
      await expect(dialog.locator('.ant-picker').first()).toBeVisible()
      if (title === '编辑阶段') await expect(dialog.getByRole('spinbutton', { name: '排序' })).toHaveClass(/ant-input-number-input/)
      const path = info.outputPath(`${title}.png`)
      await page.screenshot({ path, animations: 'disabled' })
      await info.attach(title, { path, contentType: 'image/png' })
      const oldName = await name.inputValue()
      await name.fill('')
      await save.click()
      await expect(name).toHaveAttribute('aria-invalid', 'true')
      await name.fill(oldName + '已验证')
      await expect(name).toHaveAttribute('aria-invalid', 'false')
      const response = page.waitForResponse(res => res.request().method() === 'PATCH' && res.url().includes('/api/v2/'))
      await save.click()
      expect((await response).status()).toBe(200)
      await expect(motion).toHaveAttribute('data-test-modal-left', 'true')
      await expect(dialog).toBeHidden()
      await expect(trigger).toBeFocused()
    }
  })

  test('association controls align at desktop and 375px and unlink retains the task', async ({ page, context }, info) => {
    await detail(page, context.request, 'plans', '长期计划乙')
    const panel = page.locator('section').filter({ has: page.getByRole('heading', { name: '关联任务', exact: true }) })
    const unlink = panel.getByRole('button', { name: '解除关联', exact: true }).first()
    const task = panel.locator('.relation__name').first()
    const url = await task.getAttribute('href')
    await expect(unlink).toHaveCSS('border-top-style', 'solid')
    expect((await unlink.boundingBox())!.height).toBeGreaterThanOrEqual(38)
    await panel.getByRole('button', { name: '选择已有记录' }).click()
    const search = panel.getByRole('textbox', { name: '按名称筛选' })
    const select = panel.getByRole('combobox', { name: '选择关联任务' })
    for (const width of [1440, 375]) {
      await page.setViewportSize({ width, height: 900 })
      await expectNoHorizontalOverflow(page)
      const searchBox = (await search.boundingBox())!
      const selectBox = (await select.locator('xpath=ancestor::*[contains(@class,"base-select")][1]')
        .locator('.ant-select-selector').boundingBox())!
      expect(Math.abs(searchBox.x - selectBox.x)).toBeLessThanOrEqual(1)
      expect(Math.abs(searchBox.width - selectBox.width)).toBeLessThanOrEqual(1)
      expect(Math.abs(searchBox.height - selectBox.height)).toBeLessThanOrEqual(1)
      const path = info.outputPath(`relations-${width}.png`)
      await panel.screenshot({ path })
      await info.attach(`关联面板 ${width}px`, { path, contentType: 'image/png' })
    }
    await expect(await openOptions(select)).toBeVisible()
    await page.keyboard.press('Escape')
    await unlink.click()
    await expect(task).toHaveCount(0)
    await page.goto(url!)
    await expect(page.locator('[data-task-id]')).toBeVisible()
  })
}
