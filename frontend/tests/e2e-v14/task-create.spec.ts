import { expect, test, type APIRequestContext, type BrowserContext, type Page } from '@playwright/test'
import { chooseOption } from '../e2e/fixtures/interaction'
import { dropCommittedResponse } from '../e2e/fixtures/writeFaults'

const endpoint = '/api/v2/tasks'
const origin = 'http://127.0.0.1:4188'
const optionsEndpoint = '/api/v2/task-creation-options'
const mode = process.env.VITE_LIFEOS_F3_MODE

async function login(request: APIRequestContext, username = 'f3-a') {
  const response = await request.post('/api/auth/login', { headers: { Origin: origin }, data: {
    username, password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true,
  } })
  expect(response.status()).toBe(200)
  return { Authorization: 'Bearer ' + (await response.json()).access_token }
}

function watchCreates(context: BrowserContext) {
  const writes: string[] = []
  context.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === endpoint) writes.push(request.postData() ?? '')
  })
  return writes
}

async function open(page: Page) {
  await page.getByRole('button', { name: '新建任务', exact: true }).click()
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  const dialog = page.getByRole('dialog', { name: '新建任务' })
  await expect(dialog.getByRole('textbox', { name: '任务名称' })).toBeFocused()
  return dialog
}

if (mode === 'core') {
  test('title-only keyboard creation keeps the selected filter and links to the newly created task', async ({ page, context }) => {
    await login(context.request)
    const writes = watchCreates(context)
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto('/tasks?status=completed')
    const form = await open(page)
    const title = form.getByRole('textbox', { name: '任务名称' })
    await title.press('Enter')
    await expect(title).toHaveAttribute('aria-invalid', 'true')
    expect(writes).toHaveLength(0)
    await form.getByRole('button', { name: '高级设置', exact: true }).click()
    await expect(form.getByRole('combobox', { name: '状态', exact: true })).toBeVisible()
    await form.getByRole('button', { name: '收起高级设置' }).click()
    await title.fill('仅填写名称的新版任务')
    await title.press('Enter')
    await expect(form).toBeHidden()
    await expect(page).toHaveURL(/status=completed/)
    await expect(page.getByRole('button', { name: '新建任务' })).toBeFocused()
    expect(writes).toHaveLength(1)
    await page.getByRole('link', { name: '查看任务' }).click()
    await expect(page.getByRole('heading', { name: '仅填写名称的新版任务' })).toBeVisible()
    await expect(page.getByTestId('task-status')).toHaveText('未开始')
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(375)
  })

  test('completion confirmation preserves the draft and checks in only the chosen linked habits', async ({ page, context, request }, testInfo) => {
    const headers = await login(context.request)
    async function newHabit(name: string) {
      const response = await request.post('/api/habits', { headers, data: { name } })
      expect(response.status(), await response.text()).toBe(201)
      return (await response.json()).id
    }
    const checked = await newHabit('创建时联动')
    const excluded = await newHabit('创建时只关联')
    const writes = watchCreates(context)
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/tasks')
    const form = await open(page)
    const capture = async (name: string) => testInfo.attach(name, {
      body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png',
    })
    await capture('新建任务（简洁）')
    const title = form.getByRole('textbox', { name: '任务名称' })
    await title.fill('即时完成的新版任务')
    await form.getByRole('button', { name: '高级设置' }).click()
    const picker = form.getByRole('combobox', { name: '关联已有习惯（可选）' })
    await chooseOption(picker, '创建时联动')
    await chooseOption(picker, '创建时只关联')
    await chooseOption(form.getByRole('combobox', { name: '状态', exact: true }), '已完成')
    await expect(form.getByRole('button', { name: '创建任务', exact: true })).toBeInViewport({ ratio: 1 })
    await capture('新建任务（高级设置）')
    await form.getByRole('button', { name: '创建任务', exact: true }).click()
    const confirm = page.getByRole('dialog', { name: '以已完成状态创建任务？' })
    await expect(confirm.getByRole('checkbox', { name: '创建时联动' })).toBeChecked()
    await capture('即时完成和习惯联动确认')
    await confirm.getByRole('checkbox', { name: '创建时只关联' }).uncheck()
    await confirm.getByRole('button', { name: '返回修改' }).click()
    await expect(confirm).toBeHidden()
    await expect(title).toHaveValue('即时完成的新版任务')
    expect(writes).toHaveLength(0)
    await form.getByRole('button', { name: '创建任务', exact: true }).click()
    await expect(confirm.getByRole('checkbox', { name: '创建时只关联' })).not.toBeChecked()
    const receipt = page.waitForResponse(response => response.url().endsWith(endpoint) && response.request().method() === 'POST')
    await confirm.getByRole('button', { name: '确认创建' }).click()
    const response = await receipt
    expect(response.status(), await response.text()).toBe(201)
    const task = await response.json()
    expect(task.status).toBe('completed')
    expect(task.completion_time_known).toBe(true)
    expect(JSON.parse(writes[0]).completion.selected_habit_ids).toEqual([checked])
    expect(writes).toHaveLength(1)
    const linked = await request.get(`${endpoint}/${task.id}/habits`, { headers })
    expect((await linked.json()).map((habit: { habit_id: string }) => habit.habit_id).sort()).toEqual([checked, excluded].sort())
    const details = await request.get(`${endpoint}/${task.id}/completion-options`, { headers })
    const action = await request.get(`/api/v2/operations/${(await details.json()).target_completion_id}`, { headers })
    expect((await action.json()).habit_results.map((row: { habit_id: string }) => row.habit_id)).toEqual([checked])
  })

  test('lost success resolves after reload by receipt only, with no duplicate or cross-account receipt', async ({ page, context, request, browser }) => {
    const headers = await login(context.request)
    const writes = watchCreates(context)
    let key = ''
    let taskId = ''
    await dropCommittedResponse(page, '**' + endpoint, 'POST', 201, async (response, idempotencyKey) => {
      expect(response.headers()['idempotency-status']).toBe('created')
      key = idempotencyKey ?? ''
      expect(key).toMatch(/^[\da-f-]{36}$/)
      taskId = (await response.json()).id
    })
    let checks = 0
    await page.route('**/api/v2/create-operations/**', async route => {
      expect(new URL(route.request().url()).pathname).toBe(`/api/v2/create-operations/${key}`)
      if (++checks === 1) await route.abort()
      else await route.continue()
    })
    await page.goto('/tasks')
    let form = await open(page)
    await form.getByRole('textbox', { name: '任务名称' }).fill('刷新核对原收据')
    await form.getByRole('button', { name: '创建任务', exact: true }).press('Enter')
    await expect(form.getByRole('button', { name: '查询上次提交' })).toBeVisible()
    await expect(form.getByRole('textbox', { name: '任务名称' })).toHaveValue('刷新核对原收据')
    await page.reload()
    form = await open(page)
    await expect(form.getByRole('textbox', { name: '任务名称' })).toBeEmpty()
    await form.getByRole('button', { name: '查询上次提交' }).click()
    await expect(form).toBeHidden()
    await expect(page.getByRole('link', { name: '查看任务' })).toHaveAttribute('href', new RegExp(`/tasks/${taskId}`))
    expect(writes).toHaveLength(1)
    expect(checks).toBe(2)
    expect((await request.get(`${endpoint}/${taskId}`, { headers })).status()).toBe(200)
    const other = await browser.newContext()
    try {
      const owner = await login(other.request, 'f3-b')
      expect((await other.request.get(`/api/v2/create-operations/${key}`, { headers: owner })).status()).toBe(404)
      expect((await other.request.get(`${endpoint}/${taskId}`, { headers: owner })).status()).toBe(404)
    } finally { await other.close() }
  })

  test('an old or incompatible backend cannot expose task creation', async ({ context, page }) => {
    await login(context.request)
    await page.route('**' + optionsEndpoint, route => route.fulfill({ status: 404, json: { detail: 'Not Found' } }))
    await page.goto('/tasks')
    await expect(page.getByRole('heading', { name: '任务', exact: true })).toBeVisible()
    await expect(page.getByRole('alert')).toHaveText('当前服务未确认支持安全创建，请检查服务后重试。')
    await expect(page.getByRole('button', { name: '新建任务', exact: true })).toHaveCount(0)
  })
}

if (mode === 'read') {
  test('read mode keeps the task creation entry closed', async ({ context, page }) => {
    await login(context.request)
    await page.goto('/tasks')
    await expect(page.getByRole('heading', { name: '任务', exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: '新建任务' })).toHaveCount(0)
  })
}
