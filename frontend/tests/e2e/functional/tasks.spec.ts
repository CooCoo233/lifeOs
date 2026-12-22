import type { Page } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import { account, otherAccount, password, refreshCookie, workDate } from '../fixtures/environment'
import { clickWorkspaceNav, navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

async function logout(page: Page): Promise<void> {
  await navigateWorkspace(page, 'settings')
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  const response = page.waitForResponse('**/api/auth/logout')
  await page.getByRole('dialog', { name: '退出登录' }).getByRole('button', { name: '确认退出' }).click()
  expect((await response).status()).toBe(204)
  await expect(page).toHaveURL(/\/login$/)
  await expect.poll(async () => (await page.context().cookies()).some(({ name }) => name === refreshCookie)).toBe(false)
}

async function login(page: Page, username: string): Promise<void> {
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dialog.getByLabel('账号', { exact: true }).fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: /^登\s*录$/ }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
}

test('Tasks 加载失败不冒充空列表或零完成率，重试验证响应', async ({ signedIn: page }) => {
  let attempts = 0
  await page.route('**/api/tasks', async (route) => {
    attempts += 1
    if (attempts === 1) {
      await route.fulfill({ status: 503, json: { detail: '任务暂时不可用' } })
    } else if (attempts === 2) {
      await route.fulfill({ status: 200, json: [{ id: 'broken', status: 'unknown' }] })
    } else {
      await route.continue()
    }
  })
  await page.goto('/history')
  await expect(page.getByRole('alert')).toContainText('任务暂时不可用')
  await expect(page.getByRole('button', { name: new RegExp(`^${workDate}，完成率暂不可用`) })).toBeVisible()
  await expect(page.getByRole('button', { name: '查看当日详情' })).toBeDisabled()
  const nav = page.getByRole('navigation', { name: '主导航' })
  await nav.getByRole('link', { name: '总览' }).click()
  await expect(page.getByRole('alert')).toContainText('任务暂时不可用')
  await expect(page.getByRole('progressbar', { name: '今日整体完成率' })).toHaveCount(0)
  await clickWorkspaceNav(page, 'tasks')
  await expect(page.getByRole('alert')).toContainText('任务暂时不可用')
  await expect(page.getByText('还没有任务')).toHaveCount(0)
  await expect(page.getByRole('button', { name: '新建任务' })).toBeDisabled()

  const retry = page.getByRole('button', { name: /^重\s*试$/ })
  await retry.click()
  await expect(page.getByRole('alert')).toContainText('任务服务响应无效')
  await expect(page.getByText('还没有任务')).toHaveCount(0)
  await retry.click()
  await expect(page.getByText('还没有任务')).toBeVisible()
  await expect(page.getByRole('button', { name: '新建任务' })).toBeEnabled()
  await navigateWorkspace(page, 'dashboard')
  await expect(page.getByRole('progressbar', { name: '今日整体完成率' })).toHaveAttribute('aria-valuenow', '43')
  expect(attempts).toBe(3)
})

test('Tasks 增改删失败保留草稿、原任务与删除确认', async ({ signedIn: page }) => {
  await openScreen(page, 'tasks')
  const failFirst = new Set(['POST', 'PATCH', 'DELETE'])
  await page.route(/\/api\/tasks(?:\/[^/?]+)?$/, async (route) => {
    const method = route.request().method()
    if (failFirst.delete(method)) {
      // 422 明确拒绝写入，保留原有草稿、确认框和手动重试行为。
      await route.fulfill({ status: 422, json: { detail: `${method} 暂时不可用` } })
    } else {
      await route.continue()
    }
  })

  await page.getByRole('button', { name: '新建任务' }).click()
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  const title = page.getByRole('textbox', { name: '任务名称' })
  const name = '失败保留测试任务'
  await title.fill(name)
  const submit = page.getByRole('dialog').getByRole('button', { name: '新建任务' })
  await submit.click()
  await expect(page.getByRole('alert')).toHaveText('POST 暂时不可用')
  await expect(title).toHaveValue(name)
  await expect(page.getByText('还没有任务')).toBeVisible()
  await expect(page.getByText('任务已新增')).toHaveCount(0)
  await submit.click()

  const row = page.getByRole('listitem').filter({ hasText: name })
  await row.getByRole('button', { name: '编辑任务' }).click()
  await title.fill('不应写入的标题')
  await page.getByRole('button', { name: '保存' }).click()
  await expect(page.getByRole('alert')).toHaveText('PATCH 暂时不可用')
  await expect(title).toHaveValue('不应写入的标题')
  await expect(row).toBeVisible()
  await expect(page.getByText('任务已更新')).toHaveCount(0)
  await page.getByRole('button', { name: /^取\s*消$/ }).click()

  await row.getByRole('button', { name: '删除任务' }).click()
  const dialog = page.getByRole('dialog', { name: '删除任务' })
  const confirm = dialog.getByRole('button', { name: '确认删除' })
  await confirm.click()
  await expect(dialog.getByRole('alert')).toHaveText('DELETE 暂时不可用')
  await expect(row).toBeVisible()
  await expect(page.getByText('任务已删除')).toHaveCount(0)
  await confirm.click()
  await expect(dialog).toBeHidden()
  await expect(page.getByText('还没有任务')).toBeVisible()
})

test('Tasks 双账号隔离，退出重登可恢复，旧账号迟到的读取不会回写', async ({ signedIn: page, request, seededTasks }) => {
  const otherLogin = await request.post(apiRoutes.auth.login, { data: { username: otherAccount, password } })
  expect(otherLogin.status()).toBe(200)
  const { access_token: otherToken } = await otherLogin.json()
  const secondTitle = '仅第二个账号可见'
  const secondTask = await request.post(apiRoutes.tasks.list, {
    headers: { Authorization: `Bearer ${otherToken}` }, data: { title: secondTitle },
  })
  expect(secondTask.status()).toBe(201)

  let release!: () => void
  let captured!: () => void
  const releaseOld = new Promise<void>((resolve) => { release = resolve })
  const oldFetched = new Promise<void>((resolve) => { captured = resolve })
  let held = false
  let oldAuthorization: string | undefined
  await page.route('**/api/tasks', async (route) => {
    if (!held) {
      held = true
      oldAuthorization = route.request().headers().authorization
      const response = await route.fetch()
      captured()
      await releaseOld
      await route.fulfill({ response })
    } else {
      await route.continue()
    }
  })

  try {
    await openScreen(page, 'settings')
    await oldFetched
    await logout(page)
    await expect(page.getByRole('heading', { level: 1, name: '任务' })).toHaveCount(0)
    await login(page, otherAccount)
    await navigateWorkspace(page, 'tasks')
    await expect(page.getByText('第二个验收账号', { exact: true })).toBeVisible()
    await expect(page.getByRole('listitem')).toHaveText([new RegExp(secondTitle)])

    const lateResponse = page.waitForResponse((response) => response.url().endsWith('/api/tasks')
      && response.request().headers().authorization === oldAuthorization)
    release()
    await (await lateResponse).finished()
    await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))))
    await expect(page.getByText('第二个验收账号', { exact: true })).toBeVisible()
    await expect(page.getByRole('listitem')).toHaveText([new RegExp(secondTitle)])

    await logout(page)
    await login(page, account)
    await navigateWorkspace(page, 'tasks')
    await expect(page.getByText('整理工作资料', { exact: true })).toBeVisible()
    await expect(page.getByText(secondTitle, { exact: true })).toHaveCount(0)
  } finally {
    release()
  }
})
