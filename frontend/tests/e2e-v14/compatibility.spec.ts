import { randomUUID } from 'node:crypto'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

const password = process.env.LIFEOS_V14_PASSWORD!
const origin = 'http://127.0.0.1:4188'
const testNow = new Date(process.env.LIFEOS_V14_NOW!)
const dateOf = (time: Date) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(time)
const today = dateOf(testNow)
const dates = [1, 2, 3, 4, 5, 6].map((days) => dateOf(new Date(testNow.valueOf() - days * 86400000)))
const snapshotPaths = ['/api/history/snapshots', '/api/v2/history/snapshots', '/api/v3/history/snapshots']

async function account(request: APIRequestContext) {
  const username = 'v14-' + randomUUID().slice(0, 12)
  const response = await request.post('/api/auth/register', {
    headers: { Origin: origin },
    data: { username, nickname: username, password, confirm_password: password },
  })
  expect(response.status(), await response.text()).toBe(201)
  return username
}

async function login(request: APIRequestContext, username: string, cookie = false) {
  const result = await request.post('/api/auth/login', { headers: { Origin: origin },
    data: { username, password, cookie_session: cookie } })
  expect(result.status(), await result.text()).toBe(200)
  const { access_token } = await result.json()
  return { Authorization: `Bearer ${access_token}` }
}

async function visitHistory(page: Page) {
  await page.clock.setFixedTime(testNow)
  await page.goto('/history')
  await expect(page).toHaveURL(/\/history$/)
  await expect(page.getByRole('button', { name: '上个月' })).toBeVisible()
}

async function signInFromPage(page: Page, username: string) {
  await expect(page).toHaveURL(/\/login/)
  const dialog = page.getByRole('dialog')
  if (!(await dialog.isVisible())) await page.getByRole('button', { name: /^登\s*录$/ }).click()
  await dialog.getByLabel('账号').fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: '登录', exact: true }).press('Enter')
}

async function closeDialog(page: Page) {
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: /^关\s*闭$/ }).press('Enter')
  await expect(dialog).not.toBeVisible()
}

async function createLegacyTask(request: APIRequestContext, headers: Record<string, string>, due: string, title: string) {
  const result = await request.post('/api/tasks', { headers: { ...headers, 'Idempotency-Key': randomUUID() },
    data: { title, due } })
  expect(result.status(), await result.text()).toBe(201)
  expect(result.headers()['idempotency-status']).toBe('created')
  return result.json()
}

test('D1 real v14 routes cover all nine reads, concurrency, conflicts and immutable source data', async ({ request }) => {
  const headers = await login(request, await account(request))
  const other = await login(request, await account(request))
  const frozen: unknown[][] = []
  const sources = []
  for (const [store, endpoint] of snapshotPaths.entries()) {
    const date = dates[store]
    const task = await createLegacyTask(request, headers, date, '冻结源 ' + store)
    sources.push(task)
    const response = await request.post(endpoint, { headers, data: { date } })
    expect(response.status(), await response.text()).toBe(201)
    expect((await response.json()).schema_version).toBe(store + 1)
    const row = []
    for (const [reader, path] of snapshotPaths.entries()) {
      const read = await request.get(`${path}/${date}`, { headers })
      expect(read.status(), await read.text()).toBe(200)
      const body = await read.json()
      expect(body.schema_version).toBe(Math.min(reader, store) + 1)
      expect(body.record.tasks[0].title).toBe(task.title)
      row.push(body)
      expect((await request.get(`${path}/${date}`, { headers: other })).status()).toBe(404)
    }
    frozen.push(row)
  }
  for (const item of sources) {
    expect((await request.patch('/api/tasks/' + item.id, { headers, data: { title: '更改后的标题' } })).status()).toBe(200)
    expect((await request.delete('/api/tasks/' + item.id, { headers })).status()).toBe(204)
  }
  for (const [store, date] of dates.slice(0, 3).entries()) {
    for (const [reader, path] of snapshotPaths.entries()) {
      expect(await (await request.get(`${path}/${date}`, { headers })).json()).toEqual(frozen[store][reader])
    }
  }

  const concurrent = await Promise.all(snapshotPaths.map((path) =>
    request.post(path, { headers, data: { date: dates[3] } })))
  expect(concurrent.map((result) => result.status()).sort()).toEqual([201, 409, 409])

  for (const [index, path] of snapshotPaths.slice(1).entries()) {
    const date = dates[index + 4]
    const task = await createLegacyTask(request, headers, date, '旧端不支持 ' + index)
    const hold = await request.post(`/api/v2/tasks/${task.id}/actions`, { headers,
      data: { operation_id: randomUUID(), expected_revision: 1, action: 'hold' } })
    expect(hold.status(), await hold.text()).toBe(200)
    expect((await request.post(snapshotPaths[0], { headers, data: { date } })).status()).toBe(406)
    expect((await request.get(`${path}/${date}`, { headers })).status()).toBe(404)
    expect((await request.post(path, { headers, data: { date } })).status()).toBe(201)
    expect((await request.get(`${snapshotPaths[0]}/${date}`, { headers })).status()).toBe(406)
    expect((await request.post(snapshotPaths[0], { headers, data: { date } })).status()).toBe(409)
  }
})

for (const width of [375, 1440]) {
  test(`browser ${width}px reads frozen versions and handles duplicate or lost save response`, async ({ page, context, request }) => {
    await page.setViewportSize({ width, height: 900 })
    const username = await account(request)
    const headers = await login(context.request, username, true)
    await visitHistory(page)
    const save = page.getByRole('button', { name: '保存快照' })
    await expect(save).toBeEnabled()
    const version = width === 375 ? 1 : 2
    expect((await request.post(snapshotPaths[version - 1], { headers, data: { date: today } })).status()).toBe(201)
    await save.click()
    await expect(page.getByText('该日期已有快照，已读取原快照。')).toBeVisible()
    await page.getByRole('button', { name: '查看快照' }).click()
    if (version === 1) await expect(page.getByText('已保存空快照', { exact: false })).toBeVisible()
    else await expect(page.getByText('快照版本 v2')).toBeVisible()
    await closeDialog(page)

    const nextUser = await account(request)
    await page.goto('/settings')
    await page.getByRole('button', { name: '退出登录' }).click()
    await page.getByRole('button', { name: '确认退出' }).click()
    await expect(page).toHaveURL(/\/login/)
    await signInFromPage(page, nextUser)
    await expect(page).toHaveURL(/\/dashboard$/)
    await visitHistory(page)
    await expect(save).toBeEnabled()
    let posts = 0
    await page.route('**/api/v3/history/snapshots', async (route) => {
      if (route.request().method() !== 'POST') return route.continue()
      posts += 1
      const result = await route.fetch()
      expect(result.status(), await result.text()).toBe(201)
      await route.abort('timedout')
    })
    await save.click()
    await expect(page.getByText('已核对：快照已保存。')).toBeVisible()
    await page.getByRole('button', { name: '查看快照' }).click()
    await expect(page.getByText('快照版本 v3')).toBeVisible()
    expect(posts).toBe(1)
  })
}

test('browser keeps day requests on demand and supports both device date boundaries', async ({ browser, request }) => {
  const username = await account(request)
  for (const timezoneId of ['UTC', 'America/Los_Angeles']) {
    const context = await browser.newContext({ timezoneId, baseURL: origin })
    try {
      await login(context.request, username, true)
      const page = await context.newPage()
      const calls: string[] = []
      page.on('request', (request) => {
        if (request.url().includes('/api/v2/daily-summary?')) calls.push(request.url())
      })
      await visitHistory(page)
      await page.getByRole('button', { name: '上个月' }).click()
      await page.getByRole('button', { name: '下个月' }).click()
      expect(calls.length).toBe(0)
      const day = await page.evaluate(async () => {
        const path = '/src/utils/date.ts'
        const date = await import(path)
        return [date.businessDate(new Date('2026-11-22T15:59:59Z')),
          date.businessDate(new Date('2026-11-22T16:00:00Z'))]
      })
      expect(day).toEqual(['2026-11-22', '2026-11-23'])
      let release!: () => void
      const hold = new Promise<void>((resolve) => { release = resolve })
      await page.route('**/api/v2/daily-summary?*', async (route) => {
        await hold
        await route.continue()
      })
      try {
        const details = page.getByRole('button', { name: '查看当日详情' })
        await details.click()
        await expect.poll(() => calls.length).toBe(1)
        await closeDialog(page)
        await details.click()
        release()
        await expect(page.getByLabel('当日任务统计')).toBeVisible()
        expect(calls.length).toBe(1)
      } finally {
        release()
      }
    } finally {
      await context.close()
    }
  }
})

async function holdLegacyTask(request: APIRequestContext, headers: Record<string, string>) {
  const task = await createLegacyTask(request, headers, today, '升级边界任务')
  const response = await request.post(`/api/v2/tasks/${task.id}/actions`, { headers,
    data: { action: 'hold', operation_id: randomUUID(), expected_revision: 1 } })
  expect(response.status(), await response.text()).toBe(200)
}

test('browser upgrade message, two tabs and late old-account response remain isolated', async ({ context, page, request }) => {
  const first = await account(request)
  const second = await account(request)
  const headers = await login(context.request, first, true)
  await holdLegacyTask(request, headers)
  const otherTab = await context.newPage()
  await page.goto('/tasks')
  await otherTab.goto('/tasks')
  const warning = '此任务状态需要新版客户端处理'
  await expect(page.getByText(warning)).toBeVisible()
  await expect(otherTab.getByText(warning)).toBeVisible()

  let release!: () => void
  let intercepted!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  const entered = new Promise<void>((resolve) => { intercepted = resolve })
  await page.route('**/api/v3/history/snapshots/*', async (route) => {
    const result = await route.fetch()
    intercepted()
    await held
    await route.fulfill({ response: result }).catch(() => {})
  }, { times: 1 })
  try {
    await page.getByRole('link', { name: '历史记录' }).click()
    await expect(page).toHaveURL(/\/history$/)
    await entered
    await otherTab.goto('/settings')
    await otherTab.getByRole('button', { name: '退出登录' }).click()
    await otherTab.getByRole('button', { name: '确认退出' }).click()
    await expect(otherTab).toHaveURL(/\/login/)
    await expect(page).toHaveURL(/\/login/)
    await signInFromPage(page, second)
    await expect(page).toHaveURL(/\/(?:dashboard|history)$/)
    if (!page.url().endsWith('/history')) await page.getByRole('link', { name: '历史记录' }).click()
    await expect(page).toHaveURL(/\/history$/)
    release()
    await expect(page.getByRole('button', { name: '保存快照' })).toBeEnabled()
    await page.goto('/tasks')
    await expect(page.getByText(warning)).toHaveCount(0)
    await expect(page.getByText('升级边界任务')).toHaveCount(0)
  } finally {
    release()
  }
})

test('browser reconciles a real committed task command and preserves original Habit source identity', async ({ page, context, request }) => {
  const username = await account(request)
  const headers = await login(context.request, username, true)
  const task = await createLegacyTask(request, headers, today, '联动恢复任务')
  const habitResponse = await request.post('/api/habits', {
    headers: { ...headers, 'Idempotency-Key': randomUUID() },
    data: { name: '联动打卡', frequency_kind: 'daily', effective_from: today },
  })
  expect(habitResponse.status(), await habitResponse.text()).toBe(201)
  const habit = await habitResponse.json()
  expect((await request.put(`/api/v2/tasks/${task.id}/habits/${habit.id}`, { headers })).status()).toBe(204)
  await visitHistory(page)
  const operationId = randomUUID()
  const operations: string[] = []
  page.on('request', (sent) => {
    if (sent.url().includes('/api/v2/operations/')) operations.push(sent.url())
  })
  let posts = 0
  await page.route(`**/api/v2/tasks/${task.id}/actions`, async (route) => {
    posts += 1
    const result = await route.fetch()
    expect(result.status(), await result.text()).toBe(200)
    await route.abort('timedout')
  }, { times: 1 })
  const prepared = await page.evaluate(async ({ taskId, habitId, operationId, today, reopenId }) => {
    const { useVersionedWorkspace } = await import('/src/stores/versionedWorkspace.ts' as string)
    const { useOperationRecovery } = await import('/src/stores/operationRecovery.ts' as string)
    const app = document.querySelector('#app') as Element & {
      __vue_app__: { config: { globalProperties: { $pinia: import('pinia').Pinia } } }
    }
    const pinia = app.__vue_app__.config.globalProperties.$pinia
    const workspace = useVersionedWorkspace(pinia)
    const recovery = useOperationRecovery(pinia)
    const initial = await workspace.task(taskId)
    await workspace.taskAction(taskId, {
      action: 'complete', operation_id: operationId, expected_revision: initial.revision, selected_habit_ids: [habitId],
    })
    const recovered = recovery.state
    const completed = await workspace.task(taskId)
    await workspace.taskAction(taskId, {
      action: 'reopen', operation_id: reopenId, expected_revision: completed.revision,
      target_completion_id: operationId, undo_habit_ids: [habitId],
    })
    const reopened = recovery.state
    const open = await workspace.task(taskId)
    return { recovered, completed, reopened, open }
  }, { taskId: task.id, habitId: habit.id, operationId, today, reopenId: randomUUID() })
  const rows = await (await request.get('/api/habits/checkins', {
    headers, params: { start_date: today, end_date: today, include_incomplete: true },
  })).json()
  const row = Array.isArray(rows) ? rows.find((item: { habitId: string }) => item.habitId === habit.id) : undefined
  const revision = typeof row?.revision === 'number' ? row.revision : 0
  const canceled = await page.evaluate(async ({ habitId, today, cancelId, revision }) => {
    const { useVersionedWorkspace } = await import('/src/stores/versionedWorkspace.ts' as string)
    const { useOperationRecovery } = await import('/src/stores/operationRecovery.ts' as string)
    const app = document.querySelector('#app') as Element & {
      __vue_app__: { config: { globalProperties: { $pinia: import('pinia').Pinia } } }
    }
    const pinia = app.__vue_app__.config.globalProperties.$pinia
    const workspace = useVersionedWorkspace(pinia)
    const recovery = useOperationRecovery(pinia)
    await workspace.checkin(habitId, today, false, cancelId, revision)
    return recovery.state
  }, { habitId: habit.id, today, cancelId: randomUUID(), revision })
  expect(posts).toBe(1)
  expect(operations).toEqual([origin + '/api/v2/operations/' + operationId])
  expect(prepared.recovered).toMatchObject({ kind: 'confirmed',
    receipt: { event_id: operationId, habit_results: [{ habit_id: habit.id, status: 'generated' }] } })
  expect(prepared.completed.status).toBe('completed')
  expect(prepared.reopened).toMatchObject({ kind: 'confirmed',
    receipt: { habit_results: [{ habit_id: habit.id, status: 'reverted' }] } })
  expect(prepared.open.outcome).toBe('open')
  expect(canceled).toMatchObject({ kind: 'confirmed', receipt: { checkin: { completed: false } } })
})


if ((process.env.VITE_LIFEOS_F3_MODE ?? 'legacy') === 'legacy') {
  test('legacy workspace has no recycle restore entry or request', async ({ page, context, request }) => {
    const username = await account(request)
    await login(context.request, username, true)
    const calls: string[] = []
    page.on('request', sent => {
      if (sent.url().includes('/recycle-bin')) calls.push(sent.url())
    })
    await page.goto('/settings')
    await expect(page.getByRole('link', { name: '打开回收站' })).toHaveCount(0)
    await page.goto('/settings/recycle-bin')
    await expect(page).not.toHaveURL(/\/settings\/recycle-bin$/)
    expect(calls.filter(url => url.includes('/api/'))).toEqual([])
  })
}
