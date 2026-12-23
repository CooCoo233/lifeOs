import { apiRoutes } from '../../../src/config/api'
import { workDate } from '../fixtures/environment'
import { expectNoHorizontalOverflow } from '../fixtures/interaction'
import { clickWorkspaceNav, navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

test('写入恢复 1440px：打卡、计划和任务通过真实 GET 核对，月历更新而快照不变', async ({ signedIn: page, request, testToken }) => {
  const headers = { Authorization: `Bearer ${testToken}` }
  const task = await request.post(apiRoutes.tasks.list, { headers, data: { title: '跨页核对任务', due: workDate } })
  expect(task.status()).toBe(201)
  const { id: taskId } = await task.json()
  const snapshotPath = apiRoutes.history.snapshot(workDate)
  await openScreen(page, 'history')
  const day = page.getByRole('button', { name: new RegExp(`^${workDate}，`) })
  await expect(day).toHaveAccessibleName(/完成率 38%/)
  const snapshotResponse = page.waitForResponse((response) => response.url().endsWith(apiRoutes.history.snapshots))
  await page.getByRole('button', { name: '保存快照', exact: true }).click()
  const saved = await snapshotResponse
  expect(saved.status()).toBe(201)
  const frozen = await saved.json()

  let checkinWrites = 0
  let planWrites = 0
  let taskWrites = 0
  await page.route(/\/api\/habits\/[^/]+\/checkins\//, async (route) => {
    checkinWrites += 1
    const result = await route.fetch()
    expect(result.status()).toBe(200)
    await route.fulfill({ response: result, body: '{ invalid JSON' })
  })
  await page.route(/\/api\/plans\/[^/?]+$/, async (route) => {
    planWrites += 1
    const result = await route.fetch()
    expect(result.status()).toBe(200)
    await route.fulfill({ response: result, json: { ...await result.json(), done: 'false' } })
  })
  await page.route(`**${apiRoutes.tasks.detail(taskId)}`, async (route) => {
    taskWrites += 1
    const result = await route.fetch()
    expect(result.status()).toBe(200)
    await route.fulfill({ status: 500, json: { detail: '代理未能转发已提交响应' } })
  })

  await navigateWorkspace(page, 'habits')
  const habit = page.getByRole('button', { name: '打卡 睡前整理' })
  await habit.click()
  await expect(habit).toHaveAttribute('aria-pressed', 'true')
  await habit.click()
  await expect(habit).toHaveAttribute('aria-pressed', 'false')
  await navigateWorkspace(page, 'plans')
  const plan = page.getByRole('button', { name: '切换完成 整理笔记' })
  await plan.click()
  await expect(plan).toHaveAttribute('aria-pressed', 'true')
  await navigateWorkspace(page, 'tasks')
  const row = page.getByRole('listitem').filter({ hasText: '跨页核对任务' })
  await row.getByRole('button', { name: '标为完成' }).click()
  await expect(row.getByRole('button', { name: '取消完成' })).toBeVisible()
  expect([checkinWrites, planWrites, taskWrites]).toEqual([2, 1, 1])

  await navigateWorkspace(page, 'dashboard')
  await expect(page.getByRole('progressbar', { name: '今日整体完成率' })).toHaveAttribute('aria-valuenow', '63')
  await navigateWorkspace(page, 'history')
  await expect(day).toHaveAccessibleName(/完成率 63%/)
  await expect(page.getByRole('progressbar', { name: '计划完成率' })).toHaveAttribute('aria-valuenow', '50')
  await page.getByRole('button', { name: '查看快照', exact: true }).click()
  await expect(page.getByRole('dialog', { name: /^历史快照/ }).getByText('整体完成率 38%', { exact: true })).toBeVisible()
  const reloaded = await request.get(snapshotPath, { headers })
  expect(reloaded.status()).toBe(200)
  expect(await reloaded.json()).toEqual(frozen)
  await expectNoHorizontalOverflow(page)
})

test('写入恢复 1280px：创建超时不自动重发，刷新后重输同内容并沿用原键', async ({ signedIn: page, request, testToken }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.addInitScript(() => {
    const timeout = AbortSignal.timeout.bind(AbortSignal)
    AbortSignal.timeout = (ms) => timeout(Math.min(ms, 2500))
  })
  await openScreen(page, 'tasks')
  await expect(page.getByRole('button', { name: '新建任务' })).toBeEnabled()
  let writes = 0
  const keys: string[] = []
  let failRead = true
  let release!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/tasks', async (route) => {
    if (route.request().method() !== 'POST') {
      if (failRead) await route.abort('internetdisconnected')
      else await route.continue()
      return
    }
    writes += 1
    const attempt = writes
    keys.push(route.request().headers()['idempotency-key'] ?? '')
    const committed = await route.fetch()
    expect(committed.status()).toBe(201)
    expect(committed.headers()['idempotency-status']).toBe(attempt === 1 ? 'created' : 'replayed')
    if (attempt === 1) await held
    await route.fulfill({ response: committed }).catch(() => {})
  })

  try {
    await page.getByRole('button', { name: '新建任务' }).click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    const title = '超时但已提交一次'
    await page.getByRole('textbox', { name: '任务名称' }).fill(title)
    const submit = page.getByRole('dialog').getByRole('button', { name: '新建任务' })
    const retryRead = page.getByRole('button', { name: '重新读取服务端数据' })
    await submit.click()
    await expect(page.getByRole('alert').filter({ hasText: /读取失败/ })).toContainText('写入结果未确认')
    await expect(submit).toBeDisabled()
    await expect(page.getByRole('button', { name: '已检查列表，继续编辑' })).toHaveCount(0)
    const createDialog = page.getByRole('dialog')
    await createDialog.getByRole('button', { name: 'Close', exact: true }).click()
    await expect(createDialog).toBeHidden()
    // 不走要求统计已就绪的导航助手，本场景验证统计明确不可用。
    const nav = page.getByRole('navigation', { name: '主导航' })
    await nav.getByRole('link', { name: '总览', exact: true }).click()
    await expect(page.getByRole('region', { name: '身体状态' })).toBeVisible()
    // 总览在统计不可用时仍通过页面级 WriteRecoveryNotice 暴露恢复入口；
    // 其它区块也可能带同文案的 DataLoadNotice，故限定 .write-recovery。
    await expect(page.locator('.write-recovery').getByRole('alert').filter({ hasText: /写入结果未确认/ })).toBeVisible()
    await expect(page.getByRole('progressbar', { name: '今日整体完成率' })).toHaveCount(0)
    await nav.getByRole('link', { name: '历史记录', exact: true }).click()
    await expect(page.getByRole('button', { name: new RegExp(`^${workDate}，`) })).toHaveAccessibleName(/完成率暂不可用/)
    await clickWorkspaceNav(page, 'tasks')
    await expect(retryRead).toBeEnabled()
    failRead = false
    await retryRead.press('Enter')
    await expect(page.getByRole('listitem').filter({ hasText: title })).toHaveCount(1)
    await expect(page.getByRole('alert').filter({ hasText: /写入结果未确认/ })).toContainText('列表不能证明原提交失败')
    const metadata = await page.evaluate(() => {
      const key = Object.keys(sessionStorage).find((name) => name.startsWith('lifeos:create-intent:') && name.endsWith(':tasks'))
      return key ? sessionStorage.getItem(key) : null
    })
    expect(Object.keys(JSON.parse(metadata ?? '{}')).sort()).toEqual(['fingerprint', 'key'])
    expect(metadata).not.toContain(title)
    await page.reload()
    await page.getByRole('button', { name: '恢复任务创建' }).click()
    await page.getByRole('textbox', { name: '任务名称' }).fill('改动内容不能提交')
    await submit.click()
    await expect(page.getByRole('alert').filter({ hasText: /内容与原提交不同/ })).toBeVisible()
    expect(writes).toBe(1)
    await page.getByRole('textbox', { name: '任务名称' }).fill(title)
    await submit.click()
    await expect(page.getByRole('button', { name: '新建任务' })).toBeEnabled()
    expect(writes).toBe(2)
    expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/)
    expect(keys[1] === keys[0]).toBe(true)
    const result = await request.get(apiRoutes.tasks.list, { headers: { Authorization: `Bearer ${testToken}` } })
    expect(result.status()).toBe(200)
    expect((await result.json()).filter((item: { title: string }) => item.title === title)).toHaveLength(1)
    await expectNoHorizontalOverflow(page)
  } finally {
    release()
  }
})

test('写入恢复 1920px：计划删除已提交，连接中断后按原月份核对', async ({ signedIn: page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 })
  await openScreen(page, 'plans')
  const plan = '整理笔记'
  let deletes = 0
  let reads = 0
  await page.route((url) => url.pathname.startsWith('/api/plans'), async (route) => {
    if (route.request().method() === 'DELETE') {
      deletes += 1
      const result = await route.fetch()
      expect(result.status()).toBe(204)
      expect(await result.body()).toHaveLength(0)
      await route.abort('connectionreset')
    } else {
      if (deletes && route.request().method() === 'GET') reads += 1
      await route.continue()
    }
  })

  await page.getByRole('button', { name: `删除 ${plan}` }).click()
  const dialog = page.getByRole('dialog', { name: '删除计划' })
  await dialog.getByRole('button', { name: '确认删除' }).press('Enter')
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('button', { name: `切换完成 ${plan}` })).toHaveCount(0)
  await expect(page.getByRole('alert').filter({ hasText: /写入结果未确认/ })).toHaveCount(0)
  expect(deletes).toBe(1)
  expect(reads).toBe(1)
  await expectNoHorizontalOverflow(page)
})

test('总览快捷完成无法确认时阻止重复操作，任务页可核对后继续', async ({ signedIn: page, request, testToken }) => {
  const headers = { Authorization: `Bearer ${testToken}` }
  const name = '总览快捷核对任务'
  const created = await request.post(apiRoutes.tasks.list, { headers, data: { title: name, due: workDate } })
  expect(created.status()).toBe(201)
  const { id } = await created.json()
  await openScreen(page, 'dashboard')
  await page.route(`**${apiRoutes.tasks.detail(id)}`, (route) => route.fulfill({ status: 500 }), { times: 1 })
  const toggle = page.getByRole('button', { name: `切换任务完成 ${name}` })
  await toggle.click()
  await expect(page.locator('.write-recovery').getByRole('alert').filter({ hasText: /写入结果未确认/ })).toBeVisible()
  await expect(toggle).toHaveAttribute('aria-pressed', 'false')
  await expect(toggle).toBeDisabled()
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '任务', exact: true }).click()
  const row = page.getByRole('listitem').filter({ hasText: name })
  await expect(row.getByRole('button', { name: '标为完成' })).toBeDisabled()
  await page.getByRole('button', { name: '已检查列表，继续编辑' }).click()
  await row.getByRole('button', { name: '标为完成' }).click()
  await expect(row.getByRole('button', { name: '取消完成' })).toBeVisible()
})
