import type { Page } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import { account, otherAccount, password, previousDate, viewports, workDate } from '../fixtures/environment'
import { dismissWithEscape } from '../fixtures/interaction'
import { navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

const snapshotList = apiRoutes.history.snapshots
const snapshotPath = apiRoutes.history.snapshot(workDate)
const snapshotRead = '**' + snapshotPath
const snapshotWrite = '**' + snapshotList
const save = (page: Page) => page.getByRole('button', { name: '保存快照', exact: true })
const view = (page: Page) => page.getByRole('button', { name: '查看快照', exact: true })
const current = (page: Page) => page.getByRole('button', { name: '查看当日详情', exact: true })
const frozenDialog = (page: Page) => page.getByRole('dialog', { name: /^历史快照/ })
const liveDialog = (page: Page) => page.getByRole('dialog', { name: /^当日详情/ })
const dateCell = (page: Page, date: string) => page.getByRole('button', { name: new RegExp('^' + date + '，') })
const bearer = (token: string) => ({ Authorization: 'Bearer ' + token })

async function switchAccount(page: Page, username: string): Promise<void> {
  await navigateWorkspace(page, 'settings')
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  const logout = page.waitForResponse('**/api/auth/logout')
  await page.getByRole('dialog', { name: '退出登录' }).getByRole('button', { name: '确认退出' }).click()
  expect((await logout).status()).toBe(204)
  await expect(page).toHaveURL(/\/login$/)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dialog.getByLabel('账号', { exact: true }).fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: /^登\s*录$/ }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
}

test('History 无快照看实时记录，保存、刷新和退出重登后可打开冻结详情', async ({ signedIn: page }) => {
  const firstRead = page.waitForResponse(snapshotRead)
  await openScreen(page, 'history')
  expect((await firstRead).status()).toBe(404)
  await expect(dateCell(page, workDate)).toHaveAccessibleName(/完成率 43%/)
  await current(page).press('Enter')
  await expect(liveDialog(page).getByText('实时记录 · 随源数据更新')).toBeVisible()
  await expect(liveDialog(page).getByText('晨间阅读', { exact: true })).toBeVisible()
  await dismissWithEscape(page, liveDialog(page), current(page))
  await expect(page.getByText(/不能还原当天的真实状态/)).toBeVisible()

  const created = page.waitForResponse(snapshotWrite)
  await save(page).press('Enter')
  const result = await created
  expect(result.status()).toBe(201)
  expect(result.request().postDataJSON()).toEqual({ date: workDate })
  const saved = await result.json()
  expect(saved.summary.overall.rate).toBe(43)
  await expect(page.getByText('快照已保存。', { exact: true })).toBeVisible()
  await view(page).click()
  const beijingTime = new Date(Date.parse(saved.created_at) + 8 * 60 * 60 * 1000)
    .toISOString().slice(0, 19).replace('T', ' ')
  await expect(frozenDialog(page).getByText(
    '工作日期：' + workDate + ' · 保存时间：' + beijingTime + '（北京时间）',
    { exact: true },
  )).toBeVisible()
  await expect(frozenDialog(page).getByText('整体完成率 43%', { exact: true })).toBeVisible()
  await expect(frozenDialog(page).getByRole('button', { name: /编辑|删除|覆盖/ })).toHaveCount(0)

  const restored = page.waitForResponse(snapshotRead)
  await page.reload()
  expect(await (await restored).json()).toEqual(saved)
  await expect(view(page)).toBeVisible()
  await switchAccount(page, account)
  await navigateWorkspace(page, 'history')
  await view(page).click()
  await expect(frozenDialog(page).getByText('晨间阅读', { exact: true })).toBeVisible()
})

test('History 重复保存使用真实 409 后重新 GET 原快照', async ({ signedIn: page, request, testToken }) => {
  await openScreen(page, 'history')
  await expect(save(page)).toBeEnabled()
  const existing = await request.post(snapshotList, { data: { date: workDate }, headers: bearer(testToken) })
  expect(existing.status()).toBe(201)
  const duplicate = page.waitForResponse(snapshotWrite)
  const reread = page.waitForResponse(snapshotRead)
  await save(page).click()
  expect((await duplicate).status()).toBe(409)
  const result = await reread
  expect(result.status()).toBe(200)
  expect(await result.json()).toEqual(await existing.json())
  await expect(page.getByText('该日期已有快照，已读取原快照。')).toBeVisible()
  await view(page).click()
  await expect(frozenDialog(page).getByText('整体完成率 43%')).toBeVisible()
})

test('History 取消打卡和任务改期只改变实时详情与月历，冻结快照不变', async ({ signedIn: page, request, testToken }) => {
  const headers = bearer(testToken)
  const name = '冻结详情中的任务'
  const added = await request.post(apiRoutes.tasks.list, { headers, data: { title: name, due: workDate, status: 'done' } })
  expect(added.status()).toBe(201)
  const { id: taskId } = await added.json()
  await openScreen(page, 'history')
  await expect(dateCell(page, workDate)).toHaveAccessibleName(/完成率 50%/)
  await save(page).click()
  await expect(view(page)).toBeVisible()
  const habits = await (await request.get(apiRoutes.habits.list, { headers })).json()
  const habit = habits.find((row: { name: string }) => row.name === '晨间阅读')
  const removed = await request.delete(apiRoutes.habits.detail(habit.id), { headers })
  expect(removed.status()).toBe(204) // 当前契约：删除生效习惯进入回收站，成功返回 204
  // 删除成功后习惯在回收站，后续取消打卡要求习惯仍在。按回收站当前 revision 恢复，再带 expected_revision 取消。
  const recycled = await (await request.get('/api/v2/recycle-bin', { headers })).json()
  const trashed = recycled.find((row: { id?: string; key?: string; kind?: string }) => (row.id ?? row.key) === habit.id)
  expect(trashed).toBeTruthy()
  const restored = await request.post(`/api/v2/recycle-bin/habits/${habit.id}/restore`, {
    headers,
    data: { operation_id: crypto.randomUUID(), expected_revision: trashed.revision },
  })
  expect(restored.status()).toBe(204)
  const audits = await (await request.get(apiRoutes.habits.checkins, {
    headers,
    params: { start_date: workDate, end_date: workDate, include_incomplete: true },
  })).json()
  const currentAudit = audits.find((row: { habitId: string }) => row.habitId === habit.id)
  const cancelled = await request.put(apiRoutes.habits.checkin(habit.id, workDate), {
    headers,
    data: { completed: false, expected_revision: currentAudit?.revision ?? 0 },
  })
  expect(cancelled.status()).toBe(200)
  const moved = await request.patch(apiRoutes.tasks.detail(taskId), { headers, data: { due: previousDate } })
  expect(moved.status()).toBe(200)
  await page.reload()
  await expect(dateCell(page, workDate)).toHaveAccessibleName(/完成率 29%/)
  await current(page).click()
  await expect(liveDialog(page).getByText(name, { exact: true })).toHaveCount(0)
  const live = liveDialog(page).getByRole('listitem').filter({ hasText: '晨间阅读' })
  await expect(live).toContainText('固定验收数据')
  await expect(live).toContainText('每日 · 启用')
  await expect(live).toContainText('未完成') // 取消后服务器记为 missed，历史页按 missed 显示「未完成」
  await dismissWithEscape(page, liveDialog(page), current(page))
  await view(page).click()
  await expect(frozenDialog(page).getByText(name, { exact: true })).toBeVisible()
  await expect(frozenDialog(page).getByText('晨间阅读', { exact: true })).toBeVisible()
  await expect(frozenDialog(page).getByText('整体完成率 50%')).toBeVisible()
  await dismissWithEscape(page, frozenDialog(page), view(page))
  await dateCell(page, previousDate).click()
  await current(page).click()
  await expect(liveDialog(page).getByText(name, { exact: true })).toBeVisible()
})

test('History 保存响应超时后 GET 找回已提交快照，提交中不能重复保存', async ({ signedIn: page }) => {
  await openScreen(page, 'history')
  await expect(save(page)).toBeEnabled()
  let release!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  let postCount = 0
  await page.route(snapshotWrite, async (route) => {
    postCount += 1
    const response = await route.fetch()
    expect(response.status()).toBe(201)
    await held
    await route.abort('timedout')
  })
  const verified = page.waitForResponse(snapshotRead)
  try {
    await save(page).click()
    await expect(page.getByRole('button', { name: '正在保存快照' })).toBeDisabled()
  } finally {
    release()
  }
  expect((await verified).status()).toBe(200)
  await expect(page.getByText('已核对：快照已保存。')).toBeVisible()
  await expect(view(page)).toBeEnabled()
  expect(postCount).toBe(1)
})

test('History 提交未到服务端时须先核对；500 不冒充 404，确认无快照后才允许重试', async ({ signedIn: page }) => {
  await openScreen(page, 'history')
  await expect(save(page)).toBeEnabled()
  await page.route(snapshotWrite, (route) => route.abort('timedout'), { times: 1 })
  await page.route(snapshotRead, (route) => route.fulfill({
    status: 500, json: { detail: '无法处理历史快照' },
  }), { times: 1 })
  await save(page).click()
  await expect(page.getByRole('alert')).toContainText('无法核对保存结果')
  await expect(save(page)).toHaveCount(0)
  await expect(current(page)).toBeEnabled()
  const checked = page.waitForResponse(snapshotRead)
  await page.getByRole('button', { name: '重试查询快照' }).click()
  expect((await checked).status()).toBe(404)
  await expect(page.getByRole('alert')).toContainText('可以重新保存')
  await save(page).click()
  await expect(view(page)).toBeEnabled()
})

test('History 两账号同日隔离，375px 可保存和查看空快照', async ({ signedIn: page, request, testToken }) => {
  const seeded = await request.post(snapshotList, { headers: bearer(testToken), data: { date: workDate } })
  expect(seeded.status()).toBe(201)
  const first = await seeded.json()
  await openScreen(page, 'history')
  await expect(view(page)).toBeEnabled()
  await switchAccount(page, otherAccount)
  await page.setViewportSize(viewports.Mobile)
  await openScreen(page, 'history')
  await expect(save(page)).toBeEnabled()
  await expect(view(page)).toHaveCount(0)
  const created = page.waitForResponse(snapshotWrite)
  await save(page).press('Enter')
  const response = await created
  expect(response.status()).toBe(201)
  expect((await response.json()).id).not.toBe(first.id)
  await view(page).press('Enter')
  await expect(frozenDialog(page).getByText(/已保存空快照/)).toBeVisible()
  await expect(frozenDialog(page).getByText('整体完成率 0%')).toBeVisible()
  await expect(frozenDialog(page).getByText('晨间阅读', { exact: true })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await dismissWithEscape(page, frozenDialog(page), view(page))
})

test('History 后端拒绝未来日期，保留实时页面和明确提示', async ({ signedIn: page }) => {
  const future = '2099-11-15'
  await page.clock.setFixedTime(new Date(future + 'T10:00:00+08:00'))
  await page.goto('/history')
  await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(future)
  const rejected = page.waitForResponse(snapshotWrite)
  await save(page).click()
  expect((await rejected).status()).toBe(422)
  await expect(page.getByRole('alert')).toContainText('不能为未来日期保存历史快照')
  await expect(current(page)).toBeEnabled()
  await expect(view(page)).toHaveCount(0)
})
