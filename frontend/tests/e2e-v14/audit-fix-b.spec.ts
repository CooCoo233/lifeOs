import { randomUUID } from 'node:crypto'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { chooseOption, openOptions } from '../e2e/fixtures/interaction'

const origin = 'http://127.0.0.1:4188'
const fixtureNow = new Date(process.env.LIFEOS_V14_NOW!)
const dateAt = (offset: number) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' })
  .format(new Date(fixtureNow.valueOf() + offset * 86_400_000))

async function login(request: APIRequestContext, username = 'f3-a') {
  const response = await request.post('/api/auth/login', {
    headers: { Origin: origin }, data: { username, password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true },
  })
  expect(response.status()).toBe(200)
  return { Authorization: 'Bearer ' + (await response.json()).access_token }
}

const dateCell = (page: Page, date: string) => page.getByRole('button', { name: new RegExp('^' + date) })

if (process.env.VITE_LIFEOS_F3_MODE === 'core' && process.env.LIFEOS_F3_EXECUTION_FIXTURES === '1') {
  test('history selection replaces its deep link and survives refresh and back navigation', async ({ page, context }) => {
    await login(context.request)
    await page.goto('/history?date=2025-07-09&kind=goals')
    await expect(dateCell(page, '2025-07-09')).toHaveAttribute('aria-pressed', 'true')
    await dateCell(page, '2025-07-10').click()
    await expect(page).toHaveURL(/date=2025-07-10&kind=goals$/)
    await page.getByRole('button', { name: '下个月' }).click()
    await expect(dateCell(page, '2025-08-10')).toBeVisible()
    await expect(page).toHaveURL(/date=2025-07-10&kind=goals$/)
    await page.reload()
    await expect(dateCell(page, '2025-07-10')).toHaveAttribute('aria-pressed', 'true')
    await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '习惯' }).click()
    await expect(page).toHaveURL(/\/habits$/)
    await page.goBack()
    await expect(dateCell(page, '2025-07-10')).toHaveAttribute('aria-pressed', 'true')
    await page.getByRole('button', { name: '回到今天' }).click()
    await expect(page).toHaveURL(/\/history\?kind=goals$/)
    await expect(dateCell(page, dateAt(0))).toHaveAttribute('aria-pressed', 'true')
  })

  test('history calendar marks a real completion without a due or scheduled date', async ({ page, context, request }) => {
    const auth = await login(context.request, 'f3-b')
    const day = dateAt(0)
    const otherDay = day.endsWith('-01') ? dateAt(1) : dateAt(-1)
    const title = '仅有实际完成记录的任务'
    const created = await request.post('/api/v2/tasks', {
      headers: { ...auth, 'Idempotency-Key': randomUUID() },
      data: { title, completion: { business_date: day, selected_habit_ids: [] } },
    })
    expect(created.status(), await created.text()).toBe(201)
    const task = await created.json()
    expect(task).toMatchObject({ due: null, scheduled_date: null })
    const summary = await request.get('/api/v2/daily-summary?date=' + day, { headers: auth })
    expect(summary.status(), await summary.text()).toBe(200)
    expect(await summary.json()).toMatchObject({ recorded_task_completions: 1 })
    await page.goto('/history?date=' + otherDay)
    const cell = dateCell(page, day)
    await expect(cell.locator('.calendar__record')).toBeVisible()
    await expect(cell).toHaveAccessibleName(new RegExp('^' + day + '，已有记录'))
    await cell.click()
    await page.getByRole('button', { name: '查看当日详情' }).click()
    await expect(page.getByRole('dialog').getByRole('listitem').filter({ hasText: title + ' ·' })).toBeVisible()
  })

  for (const size of [{ width: 1440, height: 900 }, { width: 390, height: 790 }]) {
    test(`login errors keep the dialog position stable at ${size.width}px`, async ({ page }) => {
      await page.setViewportSize(size)
      await page.goto('/login')
      await page.locator('.login-intro__button').click()
      const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
      const modal = dialog.locator('.ant-modal-content')
      await expect(modal).toBeVisible()
      const geometry = () => modal.evaluate((element: HTMLElement) => {
        const { x, y, width, height } = element.getBoundingClientRect()
        return { x, y, width, height, clientWidth: element.clientWidth, scrollWidth: element.scrollWidth }
      })
      await expect.poll(async () => {
        const box = await geometry()
        return Math.abs(box.width - box.clientWidth)
      }).toBeLessThan(0.1)
      const before = await geometry()
      expect(before.scrollWidth).toBe(before.clientWidth)
      const submit = dialog.getByRole('button', { name: '登录', exact: true })
      await submit.click()
      await expect(dialog.getByRole('alert')).toHaveText('请输入账号和密码')
      expect(await geometry()).toEqual(before)
      await dialog.getByLabel('账号').fill('missing-audit-' + randomUUID().slice(0, 8))
      await dialog.getByLabel('密码', { exact: true }).fill(randomUUID())
      const failure = page.waitForResponse(response => response.url().endsWith('/api/auth/login') && response.status() === 401)
      await submit.click()
      await failure
      await expect(dialog.getByRole('alert')).toBeVisible()
      await expect(dialog.getByRole('alert')).not.toHaveText('请输入账号和密码')
      expect(await geometry()).toEqual(before)
    })
  }

  test('one habit check-in refreshes each read once and updates another tab', async ({ page, context, request }) => {
    const auth = await login(context.request, 'f3-b')
    const day = dateAt(0)
    const name = '打卡读取次数核对习惯'
    const created = await request.post('/api/habits', {
      headers: auth, data: { name, frequency_kind: 'daily', effective_from: day },
    })
    expect(created.status(), await created.text()).toBe(201)
    const peer = await context.newPage()
    const toggle = (tab: Page) => tab.getByRole('button', { name: '打卡 ' + name, exact: true })
    await peer.goto('/habits')
    await expect(toggle(peer)).toHaveAttribute('aria-pressed', 'false')
    await page.goto('/habits')
    await page.bringToFront()
    await expect(toggle(page)).toHaveAttribute('aria-pressed', 'false')
    await expect(toggle(page)).toBeEnabled()
    const reads: Record<string, number> = { checkins: 0, 'weekly-progress': 0, stats: 0 }
    page.on('request', req => {
      const url = new URL(req.url())
      const kind = url.pathname.split('/').at(-1)!
      if (req.method() !== 'GET' || !url.pathname.startsWith('/api/habits/') || !(kind in reads)) return
      if (kind === 'stats' && !(url.searchParams.get('start_date') === dateAt(-6) && url.searchParams.get('end_date') === day)) return
      reads[kind]++
    })
    const written = page.waitForResponse(response => response.request().method() === 'PUT' && response.url().endsWith('/checkins/' + day))
    await toggle(page).click()
    expect((await written).status()).toBe(200)
    await expect(toggle(page)).toHaveAttribute('aria-pressed', 'true')
    await expect.poll(() => ({ ...reads })).toEqual({ checkins: 1, 'weekly-progress': 1, stats: 1 })
    // Observe past the 500 ms cross-tab cache notification interval to catch duplicate reads.
    await page.waitForTimeout(750)
    expect(reads).toEqual({ checkins: 1, 'weekly-progress': 1, stats: 1 })
    await peer.bringToFront()
    await expect(toggle(peer)).toHaveAttribute('aria-pressed', 'true')
  })

  test('task detail can inspect an existing relation beyond the first 50 plans', async ({ page, context, request }) => {
    const auth = await login(context.request, 'f3-b')
    const create = async (path: string, data: object) => {
      const response = await request.post(path, { headers: { ...auth, 'Idempotency-Key': randomUUID() }, data })
      expect(response.status(), await response.text()).toBe(201)
      return response.json()
    }
    for (let i = 1; i <= 55; i++) {
      await create('/api/v2/plans', { name: '批次核对计划 ' + String(i).padStart(2, '0'), kind: 'staged', start_date: dateAt(0) })
    }
    const batches = await Promise.all([0, 50].map(async offset => {
      const response = await request.get(`/api/v2/plans?limit=50&offset=${offset}`, { headers: auth })
      expect(response.status(), await response.text()).toBe(200)
      return response.json() as Promise<{ id: string; name: string }[]>
    }))
    expect(batches.map(batch => batch.length)).toEqual([50, 5])
    const target = batches[1][4]!
    const task = await create('/api/v2/tasks', { title: '跨批次关联核对任务' })
    const relation = await request.put(`/api/v2/plans/${target.id}/tasks/${task.id}`, {
      headers: auth, data: { phase_id: null },
    })
    expect([200, 204], await relation.text()).toContain(relation.status())

    await page.goto('/tasks/' + task.id)
    const panel = page.locator('section').filter({ has: page.getByRole('heading', { name: '长期计划关联', exact: true }) })
    await panel.getByRole('button', { name: '核对一个计划' }).click()
    const select = panel.getByRole('combobox', { name: '所选计划' })
    const popup = await openOptions(select)
    await expect(popup.locator('.ant-select-item-option-content')).toHaveCount(51)
    await expect(popup.getByText(target.name, { exact: true })).toHaveCount(0)
    await select.press('Escape')
    await panel.getByRole('button', { name: /^下\s*一\s*批$/u }).click({ timeout: 5000 })
    await chooseOption(select, target.name)
    await expect(panel.getByText('已确认与所选计划关联')).toBeVisible()
    await expect(panel.getByRole('link', { name: '查看已关联的计划' })).toHaveAttribute('href', '/long-term-plans/' + target.id)
    await panel.getByRole('button', { name: /^上\s*一\s*批$/u }).click()
    await expect(panel.getByText('已确认与所选计划关联')).toBeVisible()
    await expect(panel.locator('.ant-select-selection-item')).toContainText(target.name)
  })
}
