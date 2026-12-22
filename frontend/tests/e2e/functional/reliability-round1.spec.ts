import { apiRoutes } from '../../../src/config/api'
import { workDate } from '../fixtures/environment'
import { navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

test('同账号两标签页的任务、计划、习惯与聚合在原页更新', async ({ signedIn: a }) => {
  test.setTimeout(80_000)
  await openScreen(a, 'tasks')
  const b = await a.context().newPage()
  await b.clock.setFixedTime(new Date(workDate + 'T10:00:00+08:00'))
  await openScreen(b, 'tasks')
  const title = '跨标签页任务核对'
  const task = (page: typeof a) => page.getByRole('listitem').filter({ hasText: title })
  const getCounts = { a: 0 }
  a.on('request', (request) => {
    if (request.method() === 'GET' && /^\/api\/(?:tasks|plans|habits)(?:\/|$)/.test(new URL(request.url()).pathname)) getCounts.a++
  })

  await b.getByRole('button', { name: '新建任务' }).click()
  await b.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  await b.getByRole('textbox', { name: '任务名称' }).fill(title)
  await b.getByRole('button', { name: '高级设置', exact: true }).click()
  await b.getByRole('textbox', { name: '截止日期（可选）' }).click()
  await b.locator('.task-due-popup:visible').getByTitle(workDate, { exact: true }).click()
  await b.getByRole('dialog').getByRole('button', { name: '新建任务' }).click()
  await expect(task(b)).toBeVisible()
  await a.bringToFront()
  await expect(task(a)).toBeVisible()

  await b.bringToFront()
  await task(b).getByRole('button', { name: '标为完成' }).click()
  await expect(task(b).getByRole('button', { name: '取消完成' })).toBeVisible()
  await a.bringToFront()
  await expect(task(a).getByRole('button', { name: '取消完成' })).toBeVisible()
  await navigateWorkspace(a, 'dashboard')
  const overall = a.getByRole('progressbar', { name: '今日整体完成率' })
  await expect(overall).toHaveAttribute('aria-valuenow', '50')
  await navigateWorkspace(a, 'history')
  const workDay = a.getByRole('button', { name: new RegExp('^' + workDate + '，') })
  await expect(workDay).toHaveAccessibleName(/完成率 50%/)

  await b.bringToFront()
  await navigateWorkspace(b, 'plans')
  const plan = b.getByRole('button', { name: '切换完成 整理笔记' })
  await plan.click()
  await expect(plan).toHaveAttribute('aria-pressed', 'true')
  await a.bringToFront()
  await expect(workDay).toHaveAccessibleName(/完成率 63%/)
  await navigateWorkspace(a, 'plans')
  await expect(a.getByRole('button', { name: '切换完成 整理笔记' })).toHaveAttribute('aria-pressed', 'true')

  await b.bringToFront()
  await navigateWorkspace(b, 'habits')
  const habit = b.getByRole('button', { name: '打卡 睡前整理' })
  await habit.click()
  await expect(habit).toHaveAttribute('aria-pressed', 'true')
  await a.bringToFront()
  await navigateWorkspace(a, 'habits')
  const cachedHabit = a.getByRole('button', { name: '打卡 睡前整理' })
  await expect(cachedHabit).toHaveAttribute('aria-pressed', 'true')
  await b.bringToFront()
  await habit.click()
  await expect(habit).toHaveAttribute('aria-pressed', 'false')
  await a.bringToFront()
  await expect(cachedHabit).toHaveAttribute('aria-pressed', 'false')

  await b.bringToFront()
  await navigateWorkspace(b, 'tasks')
  await task(b).getByRole('button', { name: '删除任务' }).click()
  await b.getByRole('dialog', { name: '删除任务' }).getByRole('button', { name: '确认删除' }).click()
  await expect(task(b)).toHaveCount(0)
  await a.bringToFront()
  await navigateWorkspace(a, 'tasks')
  await expect(task(a)).toHaveCount(0)
  await navigateWorkspace(a, 'dashboard')
  await expect(overall).toHaveAttribute('aria-valuenow', '57')

  const before = getCounts.a
  await a.evaluate(() => {
    for (let i = 0; i < 40; i++) {
      window.dispatchEvent(new Event('focus'))
      document.dispatchEvent(new Event('visibilitychange'))
    }
  })
  // Allow a scheduled refresh to fire before counting the bounded burst.
  await new Promise((resolve) => setTimeout(resolve, 650))
  expect(getCounts.a - before).toBeLessThanOrEqual(4)
})

test('焦点校验可读到没有通知的写入，密集事件只触发一次任务 GET', async ({ signedIn: page, request, testToken }) => {
  await openScreen(page, 'tasks')
  const title = '无广播通知的任务'
  const result = await request.post(apiRoutes.tasks.list, {
    headers: { Authorization: 'Bearer ' + testToken }, data: { title },
  })
  expect(result.status()).toBe(201)
  await expect(page.getByText(title, { exact: true })).toHaveCount(0)
  let requests = 0
  page.on('request', (entry) => {
    if (entry.method() === 'GET' && new URL(entry.url()).pathname === apiRoutes.tasks.list) requests++
  })
  await page.evaluate(() => {
    const now = performance.now.bind(performance)
    Object.defineProperty(performance, 'now', { value: () => now() + 16_000 })
    for (let i = 0; i < 40; i++) {
      window.dispatchEvent(new Event('focus'))
      document.dispatchEvent(new Event('visibilitychange'))
    }
  })
  await expect(page.getByText(title, { exact: true })).toBeVisible()
  await new Promise((resolve) => setTimeout(resolve, 650))
  expect(requests).toBe(1)
})

test('任务缓存刷新后，较早的 GET 不覆盖同账号最新数据', async ({ signedIn: a }) => {
  const b = await a.context().newPage()
  await b.clock.setFixedTime(new Date(workDate + 'T10:00:00+08:00'))
  await openScreen(b, 'tasks')
  let release!: () => void
  let captured!: () => void
  let returned!: () => void
  const held = new Promise<void>(resolve => { release = resolve })
  const oldRead = new Promise<void>(resolve => { captured = resolve })
  const oldReturned = new Promise<void>(resolve => { returned = resolve })
  await a.route('**/api/tasks', async route => {
    const response = await route.fetch()
    expect(await response.json()).toEqual([])
    captured()
    try {
      await held
      await route.fulfill({ response })
    } finally {
      returned()
    }
  }, { times: 1 })
  try {
    await a.goto('/tasks')
    await oldRead
    const title = '只保留更新后的列表'
    await b.getByRole('button', { name: '新建任务' }).click()
    await b.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    await b.getByRole('textbox', { name: '任务名称' }).fill(title)
    await b.getByRole('dialog').getByRole('button', { name: '新建任务' }).click()
    await expect(b.getByText(title, { exact: true })).toBeVisible()
    await a.bringToFront()
    await expect(a.getByText(title, { exact: true })).toBeVisible()
    release()
    await oldReturned
    await a.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
    await expect(a.getByText(title, { exact: true })).toBeVisible()
  } finally {
    release()
  }
})

test('续期 503 时保留 History，点击重试后由真实后端完成续期', async ({ signedIn: page }) => {
  await openScreen(page, 'history')
  await page.route('**/api/plans?*', route => route.fulfill({
    status: 401, headers: { 'WWW-Authenticate': 'Bearer' }, json: { detail: '验收模拟过期' },
  }), { times: 1 })
  await page.route('**/api/auth/refresh', route => route.fulfill({ status: 503, json: { detail: '临时故障' } }), { times: 1 })
  await page.getByRole('button', { name: '上个月' }).click()
  await expect(page.getByRole('alert')).toContainText('暂时无法续期')
  await expect(page).toHaveURL(/\/history$/)
  await expect(page.getByRole('heading', { name: '2024 年 10 月' })).toBeVisible()
  // Respect the per-session cooldown before intentionally retrying.
  await new Promise((resolve) => setTimeout(resolve, 1050))
  const renewed = page.waitForResponse('**/api/auth/refresh')
  await page.getByRole('button', { name: /^重\s*试$/ }).click()
  expect((await renewed).status()).toBe(200)
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^2024-10-28，完成率 100%/ })).toBeVisible()
})

test('畸形快照不能打开冻结详情，重试后显示真实 v1 快照', async ({ signedIn: page, request, testToken }) => {
  const base = await request.post(apiRoutes.history.snapshots, {
    headers: { Authorization: 'Bearer ' + testToken }, data: { date: workDate },
  })
  expect(base.status()).toBe(201)
  const snapshot = await base.json()
  snapshot.record.plans[0].done = 'false'
  await page.route('**' + apiRoutes.history.snapshot(workDate),
    route => route.fulfill({ status: 200, json: snapshot }), { times: 1 })
  await openScreen(page, 'history')
  await expect(page.getByRole('alert')).toContainText('历史快照响应无效')
  await expect(page.getByRole('button', { name: '查看快照', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '重试查询快照' }).click()
  await page.getByRole('button', { name: '查看快照', exact: true }).click()
  await expect(page.getByRole('dialog', { name: /历史快照/ })).toContainText('已保存快照 · 冻结记录')
})
