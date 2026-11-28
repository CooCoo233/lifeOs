import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import type { Page, Response } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import { account, backend, databaseScript, otherAccount, password, python, viewports, workDate } from '../fixtures/environment'
import { dismissWithEscape, expectNoHorizontalOverflow } from '../fixtures/interaction'
import { navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

const exec = promisify(execFile)
const preferences = apiRoutes.preferences
const defaults = { week_start: 1, updated_at: null }
const mondayHeaders = ['一', '二', '三', '四', '五', '六', '日']
const sundayHeaders = ['日', '一', '二', '三', '四', '五', '六']
const save = (page: Page) => page.getByRole('button', { name: '保存日历偏好' })
const radio = (page: Page, name: string) => page.getByRole('radio', { name, exact: true })
const confirm = (page: Page) => page.getByRole('button', { name: '重试读取日历偏好' })

function deferred() {
  let resolve!: () => void
  const promise = new Promise<void>(done => { resolve = done })
  return { promise, resolve }
}

function preferenceResponse(page: Page, method: string): Promise<Response> {
  return page.waitForResponse(response => new URL(response.url()).pathname === preferences
    && response.request().method() === method)
}

async function readRows(): Promise<[number, number, string][]> {
  const { stdout } = await exec(python, [databaseScript, 'inspect-preferences'], { cwd: backend, timeout: 15_000 })
  const { version, rows } = JSON.parse(stdout)
  expect(version).toBe(17)
  return rows
}

async function assertWeek(page: Page, monday: boolean, blanks: number, firstDay = '2024-11-01'): Promise<void> {
  await expect(page.locator('.calendar__weekday')).toHaveText(monday ? mondayHeaders : sundayHeaders)
  await expect(page.locator('.calendar__day--blank')).toHaveCount(blanks)
  await expect(page.locator('.calendar__grid button').first()).toHaveAccessibleName(new RegExp('^' + firstDay + '，'))
}

async function selectWeek(page: Page, name: '周一' | '周日'): Promise<void> {
  const target = radio(page, name)
  await expect(target).toBeEnabled()
  await page.getByText(name, { exact: true }).click()
  await expect(target).toBeChecked()
}

async function logout(page: Page): Promise<void> {
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  const response = page.waitForResponse('**/api/auth/logout')
  await page.getByRole('button', { name: '确认退出' }).click()
  expect((await response).status()).toBe(204)
  await expect(page).toHaveURL(/\/login$/)
}

async function login(page: Page, username: string): Promise<void> {
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dialog.getByLabel('账号', { exact: true }).fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: /^登\s*录$/ }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
}

test('Settings 真实 API 默认不建行、显式保存两种起始日及刷新后月历持久化', async ({ signedIn: page, request }, info) => {
  for (const method of ['GET', 'PATCH'] as const) {
    const denied = await request.fetch(preferences, { method, ...(method === 'PATCH' && { data: { week_start: 0 } }) })
    expect(denied.status()).toBe(401)
    expect(denied.headers()['www-authenticate']).toMatch(/^Bearer\b/i)
  }
  const firstRead = preferenceResponse(page, 'GET')
  await openScreen(page, 'settings')
  const initial = await firstRead
  expect(initial.status()).toBe(200)
  expect(await initial.json()).toEqual(defaults)
  expect(await initial.headerValue('cache-control')).toBe('no-store')
  expect(await readRows()).toEqual([])
  await navigateWorkspace(page, 'history')
  await assertWeek(page, true, 4)
  await page.getByRole('button', { name: '上个月' }).click()
  await assertWeek(page, true, 1, '2024-10-01')
  await navigateWorkspace(page, 'settings')

  await selectWeek(page, '周日')
  await expect(page.getByText('当前选择尚未保存。')).toBeVisible()
  expect(await readRows()).toEqual([])
  const sundayWrite = preferenceResponse(page, 'PATCH')
  await save(page).click()
  const sunday = await sundayWrite
  expect(sunday.status()).toBe(200)
  expect(sunday.request().postDataJSON()).toEqual({ week_start: 0 })
  expect(await sunday.headerValue('cache-control')).toBe('no-store')
  const sundayValue = await sunday.json()
  expect(sundayValue).toEqual({ week_start: 0, updated_at: expect.stringMatching(/Z$/) })
  const [[userId, weekStart, storedAt]] = await readRows()
  expect([userId, weekStart]).toEqual([101, 0])
  expect(new Date(storedAt.replace(' ', 'T') + 'Z').getTime()).toBe(Date.parse(sundayValue.updated_at))
  await expect(page.getByText('日历偏好已保存。')).toBeVisible()
  await navigateWorkspace(page, 'history')
  await assertWeek(page, false, 5)
  await expect(page.getByRole('button', { name: new RegExp('^' + workDate + '，完成率 43%') })).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('button', { name: '上个月' }).click()
  await assertWeek(page, false, 2, '2024-10-01')

  const reread = preferenceResponse(page, 'GET')
  await page.setViewportSize(viewports.Mobile)
  await page.reload()
  expect(await (await reread).json()).toEqual(sundayValue)
  await assertWeek(page, false, 5)
  await expectNoHorizontalOverflow(page)
  await page.setViewportSize(viewports.Desktop)
  await navigateWorkspace(page, 'settings')
  await selectWeek(page, '周一')
  const mondayWrite = preferenceResponse(page, 'PATCH')
  await save(page).click()
  const monday = await mondayWrite
  expect(monday.status()).toBe(200)
  expect(monday.request().postDataJSON()).toEqual({ week_start: 1 })
  expect(await monday.json()).toEqual({ week_start: 1, updated_at: expect.stringMatching(/Z$/) })
  expect((await readRows()).map(row => row.slice(0, 2))).toEqual([[101, 1]])
  await expect(page.getByText('日历偏好已保存。')).toBeVisible()
  await navigateWorkspace(page, 'history')
  await assertWeek(page, true, 4)
  await info.attach('偏好 API 状态与数据库验证', {
    body: '默认 GET 200、隔离 v9 无偏好行；周日 PATCH 200、账号 101 持久化 0；刷新 GET 200；周一 PATCH 200、账号 101 持久化 1。',
    contentType: 'text/plain; charset=utf-8',
  })
})

test('Settings 双账号重登隔离并丢弃已到服务器的旧账号 GET', async ({ signedIn: page, request, testToken }) => {
  const seeded = await request.patch(preferences, {
    headers: { Authorization: 'Bearer ' + testToken }, data: { week_start: 0 },
  })
  expect(seeded.status()).toBe(200)
  const saved = await seeded.json()
  let release!: () => void
  let captured!: () => void
  const hold = new Promise<void>(resolve => { release = resolve })
  const fetched = new Promise<void>(resolve => { captured = resolve })
  let oldAuth: string | null = null
  await page.route('**' + preferences, async route => {
    if (oldAuth !== null) return route.continue()
    oldAuth = await route.request().headerValue('authorization')
    const response = await route.fetch()
    expect(response.status()).toBe(200)
    expect(await response.json()).toEqual(saved)
    captured()
    await hold
    await route.fulfill({ response })
  })
  try {
    await openScreen(page, 'settings')
    await fetched
    await logout(page)
    await login(page, otherAccount)
    await navigateWorkspace(page, 'settings')
    await expect(page.getByText('默认设置为周一起始')).toBeVisible()
    const late = page.waitForResponse(response => new URL(response.url()).pathname === preferences
      && response.request().headers().authorization === oldAuth)
    release()
    expect(await (await late).json()).toEqual(saved)
    await navigateWorkspace(page, 'history')
    await assertWeek(page, true, 4)
    await navigateWorkspace(page, 'settings')
    await expect(radio(page, '周一')).toBeChecked()
    expect((await readRows()).map(row => row.slice(0, 2))).toEqual([[101, 0]])
    await logout(page)
    await login(page, account)
    await navigateWorkspace(page, 'history')
    await assertWeek(page, false, 5)
    await navigateWorkspace(page, 'settings')
    await expect(page.getByText('当前设置为周日起始')).toBeVisible()
  } finally {
    release()
  }
})

test('Settings 初次读取故障可重试，真实 422 保留草稿和原确认值', async ({ signedIn: page }) => {
  await page.route('**' + preferences, route => route.fulfill({ status: 503, json: { detail: '注入读取故障' } }), { times: 1 })
  await openScreen(page, 'history')
  await expect(page.getByRole('alert')).toContainText('暂按周一显示')
  await assertWeek(page, true, 4)
  const retry = preferenceResponse(page, 'GET')
  await page.getByRole('button', { name: /^重\s*试$/ }).click()
  expect(await (await retry).json()).toEqual(defaults)
  await expect(page.getByRole('alert')).toHaveCount(0)
  await navigateWorkspace(page, 'settings')
  await selectWeek(page, '周日')
  await page.route('**' + preferences, route => {
    expect(route.request().postDataJSON()).toEqual({ week_start: 0 })
    return route.continue({ postData: JSON.stringify({ week_start: 9 }) })
  }, { times: 1 })
  const denied = preferenceResponse(page, 'PATCH')
  await save(page).click()
  expect((await denied).status()).toBe(422)
  await expect(page.getByRole('alert')).toContainText('保存失败')
  await expect(radio(page, '周日')).toBeChecked()
  await expect(page.getByText('默认设置为周一起始')).toBeVisible()
  expect(await readRows()).toEqual([])
  await navigateWorkspace(page, 'history')
  await assertWeek(page, true, 4)
})

test('Settings PATCH 超时，核对 500 和 404 保持未知，真实默认 GET 后才可重提', async ({ signedIn: page }) => {
  await openScreen(page, 'settings')
  await selectWeek(page, '周日')
  const calls: string[] = []
  let checks = 0
  await page.route('**' + preferences, async route => {
    const method = route.request().method()
    calls.push(method)
    if (method === 'PATCH' && calls.length === 1) return route.abort('timedout')
    if (method === 'GET' && ++checks <= 2) {
      const status = checks === 1 ? 500 : 404
      return route.fulfill({ status, json: { detail: '注入核对失败 ' + status } })
    }
    return route.continue()
  })
  await save(page).click()
  await expect(page.getByRole('alert')).toContainText('注入核对失败 500')
  await expect(save(page)).toBeDisabled()
  await expect(page.getByText('日历偏好已保存。')).toHaveCount(0)
  await confirm(page).click()
  await expect(page.getByRole('alert')).toContainText('注入核对失败 404')
  await expect(save(page)).toBeDisabled()
  expect(calls).toEqual(['PATCH', 'GET', 'GET'])
  expect(await readRows()).toEqual([])
  const lookup = preferenceResponse(page, 'GET')
  await confirm(page).click()
  expect(await (await lookup).json()).toEqual(defaults)
  await expect(save(page)).toBeEnabled()
  await expect(radio(page, '周日')).toBeChecked()
  const retried = preferenceResponse(page, 'PATCH')
  await save(page).click()
  expect((await retried).status()).toBe(200)
  await expect(page.getByText('日历偏好已保存。')).toBeVisible()
  expect(calls).toEqual(['PATCH', 'GET', 'GET', 'GET', 'PATCH'])
})

test('Settings 已提交的 PATCH 响应丢失时用真实 GET 核对，不重复提交', async ({ signedIn: page }) => {
  await openScreen(page, 'settings')
  await selectWeek(page, '周日')
  let writes = 0
  let committed: unknown
  await page.route('**' + preferences, async route => {
    if (route.request().method() !== 'PATCH') return route.continue()
    writes += 1
    const response = await route.fetch()
    expect(response.status()).toBe(200)
    committed = await response.json()
    await route.abort('timedout')
  })
  const verification = preferenceResponse(page, 'GET')
  await save(page).click()
  const result = await verification
  expect(result.status()).toBe(200)
  expect(await result.json()).toEqual(committed)
  await expect(page.getByText('已核对，服务器当前设置与选择一致。')).toBeVisible()
  await expect(page.getByText('当前设置为周日起始')).toBeVisible()
  expect(writes).toBe(1)
  expect((await readRows()).map(row => row.slice(0, 2))).toEqual([[101, 0]])
})

test('Settings 真实续期保持已确认偏好且不重新 GET', async ({ signedIn: page }) => {
  await openScreen(page, 'settings')
  await selectWeek(page, '周日')
  await save(page).click()
  await expect(page.getByText('日历偏好已保存。')).toBeVisible()
  let preferenceReads = 0
  page.on('request', req => {
    if (new URL(req.url()).pathname === preferences && req.method() === 'GET') preferenceReads += 1
  })
  await navigateWorkspace(page, 'history')
  await assertWeek(page, false, 5)
  await page.route('**/api/plans?*', route => route.fulfill({
    status: 401, headers: { 'WWW-Authenticate': 'Bearer' }, json: { detail: '注入认证挑战' },
  }), { times: 1 })
  const refresh = page.waitForResponse('**/api/auth/refresh')
  const plans = page.waitForResponse(response => new URL(response.url()).pathname === '/api/plans' && response.status() === 200)
  await page.getByRole('button', { name: '上个月' }).click()
  expect((await refresh).status()).toBe(200)
  expect((await plans).status()).toBe(200)
  await assertWeek(page, false, 2, '2024-10-01')
  await navigateWorkspace(page, 'settings')
  await expect(page.getByText('当前设置为周日起始')).toBeVisible()
  expect(preferenceReads).toBe(0)
})

test('Settings 畸形的已提交响应只用真实 GET 核对，核对失败时保留已确认值', async ({ signedIn: page }) => {
  await openScreen(page, 'settings')
  await selectWeek(page, '周日')
  const calls: string[] = []
  let committed: unknown
  await page.route('**' + preferences, async route => {
    const method = route.request().method()
    calls.push(method)
    if (method === 'PATCH') {
      const response = await route.fetch()
      expect(response.status()).toBe(200)
      committed = await response.json()
      await route.fulfill({ response, json: { week_start: '0', updated_at: null } })
    } else if (calls.length === 2) {
      await route.abort('internetdisconnected')
    } else {
      await route.continue()
    }
  })
  await save(page).click()
  await expect(page.getByRole('alert')).toContainText('保存结果仍未确认')
  await expect(page.getByText('默认设置为周一起始')).toBeVisible()
  await expect(save(page)).toBeDisabled()
  await expect(radio(page, '周日')).toBeChecked()
  expect(calls).toEqual(['PATCH', 'GET'])
  expect((await readRows()).map(row => row.slice(0, 2))).toEqual([[101, 0]])
  const retry = preferenceResponse(page, 'GET')
  await confirm(page).click()
  expect(await (await retry).json()).toEqual(committed)
  await expect(page.getByText('当前设置为周日起始')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  expect(calls).toEqual(['PATCH', 'GET', 'GET'])
})

test('Settings 切号后迟到的真实 PATCH 不会释放新账号的保存锁', async ({ signedIn: page, request, testToken }) => {
  const seeded = await request.patch(preferences, {
    headers: { Authorization: 'Bearer ' + testToken }, data: { week_start: 0 },
  })
  expect(seeded.status()).toBe(200)
  const oldWrite = deferred()
  const newWrite = deferred()
  const oldCommitted = deferred()
  const newCommitted = deferred()
  let writes = 0
  await page.route('**' + preferences, async route => {
    if (route.request().method() !== 'PATCH') return route.continue()
    writes += 1
    const monday = route.request().postDataJSON().week_start === 1
    const response = await route.fetch()
    expect(response.status()).toBe(200)
    expect((await response.json()).week_start).toBe(monday ? 1 : 0)
    if (monday) {
      oldCommitted.resolve()
      await oldWrite.promise
    } else {
      newCommitted.resolve()
      await newWrite.promise
    }
    await route.fulfill({ response })
  })
  try {
    await openScreen(page, 'settings')
    await selectWeek(page, '周一')
    await save(page).click()
    await oldCommitted.promise
    await logout(page)
    await login(page, otherAccount)
    await navigateWorkspace(page, 'settings')
    await expect(page.getByText('默认设置为周一起始')).toBeVisible()
    await selectWeek(page, '周日')
    await save(page).click()
    await newCommitted.promise
    const late = preferenceResponse(page, 'PATCH')
    oldWrite.resolve()
    const oldResponse = await late
    expect(oldResponse.request().postDataJSON()).toEqual({ week_start: 1 })
    expect(await oldResponse.finished()).toBeNull()
    await navigateWorkspace(page, 'history')
    await assertWeek(page, true, 4)
    await navigateWorkspace(page, 'settings')
    await expect(page.getByText('默认设置为周一起始')).toBeVisible()
    await expect(page.getByText('正在保存日历偏好…')).toBeVisible()
    await expect(save(page)).toBeDisabled()
    await expect(radio(page, '周一')).toBeDisabled()
    const latest = preferenceResponse(page, 'PATCH')
    newWrite.resolve()
    expect(await (await latest).json()).toEqual({ week_start: 0, updated_at: expect.stringMatching(/Z$/) })
    await expect(page.getByText('当前设置为周日起始')).toBeVisible()
    await navigateWorkspace(page, 'history')
    await assertWeek(page, false, 5)
    expect(writes).toBe(2)
    expect((await readRows()).map(row => row.slice(0, 2))).toEqual([[101, 1], [102, 0]])
  } finally {
    oldWrite.resolve()
    newWrite.resolve()
  }
})

for (const viewport of [viewports.Mobile, viewports.Tablet, viewports.Desktop]) {
  test(`Settings 与 History 在 ${viewport.width}px 切换周起始日，实时统计和冻结快照不变`, async ({ signedIn: page, request, testToken }) => {
    await page.setViewportSize(viewport)
    const navigate = async (screen: 'settings' | 'history') => {
      const menu = page.getByRole('button', { name: '打开导航菜单' })
      if (await menu.isVisible()) await menu.click()
      await navigateWorkspace(page, screen)
      await expectNoHorizontalOverflow(page)
    }
    const path = apiRoutes.history.snapshot(workDate)
    const headers = { Authorization: 'Bearer ' + testToken }
    const created = await request.post(apiRoutes.history.snapshots, { headers, data: { date: workDate } })
    expect(created.status()).toBe(201)
    const frozen = await created.json()
    expect(frozen.summary.overall.rate).toBe(43)
    await openScreen(page, 'history')
    await assertWeek(page, true, 4)
    const cell = page.getByRole('button', { name: new RegExp('^' + workDate + '，完成率 43%') })
    const habitRate = page.getByRole('progressbar', { name: '习惯完成率' })
    const planRate = page.getByRole('progressbar', { name: '计划完成率' })
    await expect(cell).toHaveAttribute('aria-pressed', 'true')
    await expect(habitRate).toHaveAttribute('aria-valuenow', '67')
    await expect(planRate).toHaveAttribute('aria-valuenow', '25')
    await navigate('settings')
    await selectWeek(page, '周日')
    const patch = preferenceResponse(page, 'PATCH')
    await save(page).click()
    const response = await patch
    expect(response.status()).toBe(200)
    expect(await response.json()).toEqual({ week_start: 0, updated_at: expect.stringMatching(/Z$/) })
    await expect(page.getByText('当前设置为周日起始')).toBeVisible()
    await navigate('history')
    await assertWeek(page, false, 5)
    await expect(cell).toHaveAttribute('aria-pressed', 'true')
    await expect(habitRate).toHaveAttribute('aria-valuenow', '67')
    await expect(planRate).toHaveAttribute('aria-valuenow', '25')
    const view = page.getByRole('button', { name: '查看快照', exact: true })
    await view.click()
    const dialog = page.getByRole('dialog', { name: /^历史快照/ })
    await expect(dialog.getByText('整体完成率 43%', { exact: true })).toBeVisible()
    await dismissWithEscape(page, dialog, view)
    const after = await request.get(path, { headers })
    expect(after.status()).toBe(200)
    expect(await after.json()).toEqual(frozen)
  })
}
