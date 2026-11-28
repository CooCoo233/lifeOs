import { chooseOption, enterDate, selectWorkDate } from '../e2e/fixtures/interaction'
import { dropCommittedResponse } from '../e2e/fixtures/writeFaults'
import { expect, test, type APIRequestContext, type BrowserContext, type Page, type Response } from '@playwright/test'

const enabled = process.env.LIFEOS_F3_EXECUTION_FIXTURES === '1'
const now = new Date(process.env.LIFEOS_V14_NOW!)
const origin = 'http://127.0.0.1:4188'
const password = process.env.LIFEOS_V14_PASSWORD!
const businessDate = (instant: Date) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(instant)
const day = businessDate(now)
function shift(date: string, offset: number) {
  const instant = new Date(date + 'T00:00:00Z')
  instant.setUTCDate(instant.getUTCDate() + offset)
  return instant.toISOString().slice(0, 10)
}
const tomorrow = shift(day, 1)
const later = shift(day, 2)
const creation = /^\/api\/(?:tasks$|v2\/(?:tasks|goals|plans|arrangements|task-templates)$|v2\/(?:goals\/[^/]+\/milestones|plans\/[^/]+\/phases)$)/u

function record(context: BrowserContext) {
  const writes: string[] = []
  const blocked: string[] = []
  context.on('request', (request) => {
    const path = new URL(request.url()).pathname
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(request.method()) && path.startsWith('/api/v2/')) writes.push(path)
    if (request.method() === 'POST' && creation.test(path)) blocked.push(path)
  })
  return { writes, blocked }
}
async function login(request: APIRequestContext, username = 'f3-a') {
  const response = await request.post('/api/auth/login', {
    headers: { Origin: origin }, data: { username, password, cookie_session: true },
  })
  expect(response.status(), await response.text()).toBe(200)
  return { Authorization: 'Bearer ' + (await response.json()).access_token }
}
async function get(request: APIRequestContext, path: string, headers: Record<string, string>) {
  const response = await request.get(path, { headers })
  expect(response.status(), await response.text()).toBe(200)
  return response.json()
}
const panel = (page: Page, heading: string) => page.locator('section').filter({
  has: page.getByRole('heading', { name: heading, exact: true }),
})
const ends = (response: Response, endpoint: string, method: string) =>
  new URL(response.url()).pathname.endsWith(endpoint) && response.request().method() === method

async function action(page: Page, name: string, configure?: () => Promise<unknown>) {
  await page.locator(`[data-action="${name}"]`).press('Enter')
  const dialog = page.getByRole('dialog')
  if (configure) await configure()
  const confirm = dialog.getByRole('button', { name: '确认操作' })
  await expect(confirm).toBeEnabled()
  const response = page.waitForResponse(res => ends(res, '/actions', 'POST'))
  await confirm.press('Enter')
  const committed = await response
  expect(committed.status(), await committed.text()).toBe(200)
  await expect(dialog).toBeHidden()
  return committed.json()
}

if (enabled && process.env.VITE_LIFEOS_F3_MODE === 'core') {
  test('arrangements preserve day identity, due separation, draft on 409 and uncertain commit', async ({ page, context, browser, request }) => {
    const traffic = record(context)
    const headers = await login(context.request)
    const arrangementToday = (await get(request, '/api/v2/arrangements?date=' + day, headers))[0]
    const first = '/plans?date=' + day
    const scheduled = () => page.getByRole('list', { name: '每日任务安排' })
    const arrange = page.getByRole('button', { name: '编辑安排 · 双来源安排', exact: true })
    const switchDate = (date: string) => selectWorkDate(page, date)
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto(first)
    await expect(scheduled().getByRole('link', { name: '双来源安排' })).toHaveCount(1)
    await expect(scheduled()).toContainText('计划执行日、日程安排')
    await expect(scheduled().getByRole('link', { name: '仅到期事项' })).toHaveCount(0)
    await expect(page.getByRole('list', { name: '到期事项' }).getByRole('link', { name: '仅到期事项' })).toBeVisible()
    await expect(page.getByTestId('scheduled-completion')).toHaveText(/0\/1/)
    await switchDate(tomorrow)
    await expect(page).toHaveURL(url => url.searchParams.get('date') === tomorrow)
    await expect(scheduled().getByRole('link', { name: '双来源安排' })).toBeVisible()
    await expect(scheduled().getByRole('link', { name: '提前完成任务' })).toHaveCount(0)
    await chooseOption(page.getByLabel('安排视图'), '任务 · 全部（含历史）')
    await expect(scheduled().getByRole('link', { name: '提前完成任务' })).toBeVisible()
    await switchDate(later)
    await expect(panel(page, '当日执行').getByText('这一天没有符合条件的任务安排。')).toBeVisible()
    await switchDate(day)
    await arrange.press('Enter')
    const dialog = page.getByRole('dialog')
    await enterDate(dialog.getByLabel('安排日期（北京时间）'), tomorrow)
    const conflict = page.waitForResponse(response => ends(response, '/arrangements/' + arrangementToday.id, 'PATCH'))
    await dialog.getByRole('button', { name: '保存安排' }).press('Enter')
    expect((await conflict).status()).toBe(409)
    await expect(dialog.getByRole('status')).toContainText('已保留输入')
    await expect(dialog.getByLabel('安排日期（北京时间）')).toHaveValue(tomorrow)
    await expect(dialog.getByRole('button', { name: '保存安排' })).toBeDisabled()
    await dialog.getByRole('button', { name: '使用最新版本继续编辑' }).click()
    await enterDate(dialog.getByLabel('安排日期（北京时间）'), later)
    await dropCommittedResponse(page, '**/api/v2/arrangements/' + arrangementToday.id, 'PATCH', 200)
    await dialog.getByRole('button', { name: '保存安排' }).click()
    await expect(dialog.getByRole('status')).toContainText(later)
    await expect(dialog.getByRole('button', { name: '保存安排' })).toBeDisabled()
    await dialog.getByLabel('安排日期（北京时间）').press('Escape')
    await expect(dialog).toBeHidden()
    await expect(page.getByLabel('当前工作日期', { exact: true })).toBeFocused()
    await expect(scheduled()).toContainText('计划执行日')
    await expect(scheduled()).not.toContainText('日程安排')
    await switchDate(later)
    await expect(scheduled()).toContainText('双来源安排')
    const moved = await get(request, '/api/v2/arrangements/' + arrangementToday.id, headers)
    expect(moved.arrangement_date).toBe(later)
    await scheduled().getByRole('link', { name: '双来源安排' }).click()
    await page.getByRole('link', { name: '返回任务安排' }).click()
    await expect(page).toHaveURL(url => url.searchParams.get('date') === later)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(375)
    const other = await browser.newContext()
    try {
      const otherHeaders = await login(other.request, 'f3-b')
      const separate = await other.newPage()
      await separate.goto('/plans?date=' + later)
      await expect(panel(separate, '当日执行').getByText('这一天没有符合条件的任务安排。')).toBeVisible()
      const forbidden = await request.get('/api/v2/arrangements/' + arrangementToday.id, { headers: otherHeaders })
      expect(forbidden.status()).toBe(404)
    } finally { await other.close() }
    expect(traffic.blocked).toEqual([])
  })

  test('targeted Habit reversal, independent source and cancellation preserve the server audit trail', async ({ context, page, request }) => {
    const traffic = record(context)
    const headers = await login(context.request)
    const tasks = await get(request, '/api/v2/tasks', headers) as { id: string; title: string }[]
    const first = tasks.find(row => row.title === '联动任务甲')!.id
    const second = tasks.find(row => row.title === '联动任务乙')!.id
    const habits = await get(request, '/api/habits', headers) as { id: string; name: string }[]
    const habitId = habits.find(row => row.name === '联动习惯')!.id
    await page.goto('/tasks/' + first)
    const a = await action(page, 'complete', async () => {
      await expect(page.getByRole('dialog').getByRole('checkbox', { name: '联动习惯' })).toBeChecked()
    })
    expect(a.habit_results).toEqual([{ habit_id: habitId, business_date: day, status: 'generated' }])
    await page.goto('/tasks/' + second)
    const b = await action(page, 'complete')
    expect(b.habit_results[0].status).toBe('supported')
    await page.goto('/habits')
    const toggle = page.getByRole('button', { name: '打卡 联动习惯', exact: true })
    await expect(toggle).toHaveAttribute('aria-pressed', 'true')
    const checkin = page.waitForResponse(response => ends(response, '/checkins/' + day, 'PUT'))
    await page.getByRole('button', { name: '更多操作 联动习惯' }).press('Enter')
    await page.getByRole('menuitem', { name: '确认独立打卡' }).click()
    const manualResponse = await checkin
    expect(manualResponse.status()).toBe(200)
    const manual = await manualResponse.json()
    expect(manual.sources.map((source: { kind: string }) => source.kind)).toEqual(['manual', 'task', 'task'])
    await expect(page.getByText(/独立打卡已确认/)).toBeVisible()

    await page.goto('/tasks/' + first)
    const keep = await action(page, 'reopen', async () => {
      await expect(page.getByRole('dialog').getByRole('checkbox', { name: /联动习惯/ })).not.toBeChecked()
    })
    expect(keep.habit_results).toEqual([{ habit_id: habitId, business_date: day, status: 'retained', reason: 'keep' }])
    await page.goto('/tasks/' + second)
    const undo = await action(page, 'reopen', () => page.getByRole('dialog').getByRole('checkbox', { name: /联动习惯/ }).check())
    expect(undo.habit_results[0].status).toBe('retained')
    await expect(page.getByText(/保留其他来源/)).toBeVisible()
    const after = await action(page, 'complete')
    await page.goto('/habits')
    await expect(toggle).toHaveAttribute('aria-pressed', 'true')
    const canceled = page.waitForResponse(response => ends(response, '/checkins/' + day, 'PUT'))
    await toggle.press('Enter')
    const receipt = await (await canceled).json()
    expect(receipt.released_source_ids).toEqual(expect.arrayContaining([a.event_id, after.event_id]))
    expect(receipt.released_source_ids).not.toContain(b.event_id)
    await expect(toggle).toHaveAttribute('aria-pressed', 'false')
    await page.reload()
    await expect(toggle).toHaveAttribute('aria-pressed', 'false')
    expect((await get(request, '/api/v2/tasks/' + second, headers)).outcome).toBe('completed')
    await page.goto('/tasks/' + second)
    await action(page, 'reopen', async () => {
      await expect(page.getByRole('dialog').getByRole('checkbox', { name: /来源已解除/ })).toBeDisabled()
    })
    await expect(page.getByText(/来源已解除/)).toBeVisible()
    expect(traffic.blocked).toEqual([])
  })

  test('recurring generation is idempotent, retains calendar anchors and protects completed occurrences', async ({ context, page, request }) => {
    const traffic = record(context)
    const headers = await login(context.request)
    await page.goto('/plans')
    const schedules = panel(page, '周期任务')
    await page.getByRole('button', { name: '查看周期模板' }).press('Enter')
    const select = (label: string) => chooseOption(schedules.getByRole('combobox', { name: '周期模板', exact: true }), label)
    const occurrences = page.getByRole('list', { name: '周期执行' })
    async function generate(start: string, end = start) {
      await enterDate(schedules.getByLabel('生成起日'), start)
      await enterDate(schedules.getByLabel('生成止日'), end)
      const response = page.waitForResponse(res => ends(res, '/occurrences', 'POST'))
      await schedules.getByRole('button', { name: '生成该模板的执行' }).press('Enter')
      const result = await response
      expect(result.status(), await result.text()).toBe(200)
      return result.json()
    }
    const year = Number(day.slice(0, 4)) + 1
    const nonLeap = year % 4 === 0 ? year + 1 : year
    const leap = nonLeap + (4 - nonLeap % 4)
    await select('月末模板')
    const generated = await generate(`${nonLeap}-02-01`, `${nonLeap}-03-31`)
    expect(generated.occurrences.map((item: { scheduled_date: string }) => item.scheduled_date))
      .toEqual([`${nonLeap}-02-28`, `${nonLeap}-03-31`])
    const repeated = await generate(`${nonLeap}-02-01`, `${nonLeap}-03-31`)
    expect(repeated.created_task_ids).toEqual([])
    expect(repeated.occurrences.map((item: { task_id: string }) => item.task_id))
      .toEqual(generated.occurrences.map((item: { task_id: string }) => item.task_id))
    const existing = generated.occurrences[0].task_id
    await occurrences.locator('li').filter({ hasText: `${nonLeap}-02-28` }).getByRole('link').click()
    await action(page, 'complete')
    await page.goto('/plans')
    await page.getByRole('button', { name: '查看周期模板' }).click()
    await select('月末模板')
    await expect(occurrences).toContainText('已完成')
    await schedules.getByRole('button', { name: '编辑周期规则' }).click()
    await chooseOption(schedules.getByLabel('修改范围'), '从指定执行起同步可编辑的未来执行')
    const boundary = schedules.getByRole('combobox', { name: '指定执行', exact: true })
    await chooseOption(boundary, new RegExp(`^${nonLeap}-02-28 · 月末模板$`))
    await schedules.getByLabel('周期标题').fill('修改后月末模板')
    const saved = page.waitForResponse(res => res.request().method() === 'PATCH' && res.url().includes('/task-templates/'))
    await schedules.getByRole('button', { name: '保存周期规则' }).click()
    expect((await saved).status()).toBe(200)
    await expect(occurrences.locator('li').filter({ hasText: `${nonLeap}-02-28` })).toContainText('月末模板')
    await expect(occurrences.locator('li').filter({ hasText: `${nonLeap}-02-28` })).not.toContainText('修改后月末模板')
    expect((await get(request, '/api/v2/tasks/' + existing, headers)).outcome).toBe('completed')
    await select('闰日模板')
    expect((await generate(`${nonLeap}-02-28`)).occurrences[0].scheduled_date).toBe(`${nonLeap}-02-28`)
    expect((await generate(`${leap}-02-29`)).occurrences[0].scheduled_date).toBe(`${leap}-02-29`)
    await select('暂停间隔模板')
    await expect(schedules.getByRole('button', { name: '生成该模板的执行' })).toHaveCount(0)
    await schedules.getByRole('button', { name: '恢复模板' }).press('Enter')
    const resumed = await generate(shift(day, -3), tomorrow)
    expect(resumed.occurrences.map((item: { scheduled_date: string }) => item.scheduled_date))
      .toEqual([shift(day, -3), tomorrow])
    expect(traffic.blocked).toEqual([])
  })

  test('generation recovers the committed receipt after reload without posting another write', async ({ context, page, request }) => {
    const headers = await login(context.request)
    const traffic = record(context)
    const year = Number(day.slice(0, 4)) + 6
    const date = `${year}-02-01`
    const rangeEnd = `${year}-03-01`
    const nextDay = date.slice(0, 8) + '02'
    const template = (await get(request, '/api/v2/task-templates', headers)).find((row: { title: string }) => row.title === '闰日模板')
    expect(template).toBeDefined()
    const endpoint = `/api/v2/task-templates/${template.id}/occurrences`
    const schedules = panel(page, '周期任务')
    const submit = schedules.getByRole('button', { name: '生成该模板的执行' })
    const setDates = async (start: string) => {
      await enterDate(schedules.getByLabel('生成起日'), start)
      await enterDate(schedules.getByLabel('生成止日'), rangeEnd)
    }
    const openTemplate = async () => {
      await page.getByRole('button', { name: '查看周期模板' }).click()
      await chooseOption(schedules.getByRole('combobox', { name: '周期模板', exact: true }), '闰日模板')
    }
    const receipts: string[] = []
    let committedId = ''
    let committedKey = ''
    await page.route('**/api/v2/create-operations/**', async route => {
      receipts.push(new URL(route.request().url()).pathname)
      if (receipts.length === 1) await route.abort()
      else await route.continue()
    })
    await dropCommittedResponse(page, '**' + endpoint, 'POST', 200, async (response, key) => {
      expect(key).toMatch(/^[\da-f-]{36}$/)
      expect(response.headers()['idempotency-status']).toBe('created')
      const payload = await response.json()
      expect(payload.created_task_ids).toHaveLength(1)
      committedId = payload.created_task_ids[0]
      committedKey = key!
    })
    await page.goto('/plans')
    await openTemplate()
    await setDates(date)
    await submit.click()
    await expect(schedules.getByRole('status')).toContainText('原提交尚未确认')
    await expect(schedules.getByLabel('生成起日')).toHaveValue(date)
    expect(receipts).toEqual([`/api/v2/create-operations/${committedKey}`])
    await setDates(nextDay)
    await submit.click()
    await expect(schedules.getByRole('alert')).toContainText('内容与原提交不同')
    expect(traffic.writes.filter(path => path === endpoint)).toHaveLength(1)
    await page.reload()
    await openTemplate()
    await setDates(date)
    await submit.click()
    await expect(schedules.getByRole('status')).toHaveText('本次生成 1 条执行。')
    expect(receipts).toEqual(Array(2).fill(`/api/v2/create-operations/${committedKey}`))
    expect(traffic.writes.filter(path => path === endpoint)).toHaveLength(1)
    const rows = await get(request, endpoint, headers)
    expect(rows.filter((row: { task_id: string }) => row.task_id === committedId)).toHaveLength(1)
    expect(traffic.blocked).toEqual([])
  })

  test('default execution date follows Shanghai midnight on an overseas device', async ({ browser }) => {
    const context = await browser.newContext({ timezoneId: 'America/Los_Angeles' })
    try {
      await login(context.request)
      const page = await context.newPage()
      const before = new Date(day + 'T15:59:59Z')
      await page.clock.setFixedTime(before)
      await page.goto('/plans')
      await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(day)
      await page.clock.setFixedTime(new Date(before.valueOf() + 1000))
      await page.reload()
      await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(tomorrow)
      await expect(page.getByRole('list', { name: '每日任务安排' }).getByRole('link', { name: '双来源安排' })).toBeVisible()
    } finally { await context.close() }
  })
}

if (enabled && process.env.VITE_LIFEOS_F3_MODE === 'read') {
  test('read mode keeps arrangement and occurrence data available with execution writes closed', async ({ context, page }) => {
    const traffic = record(context)
    await login(context.request)
    await page.goto('/plans?date=' + day)
    await expect(page.getByRole('list', { name: '每日任务安排' }).getByRole('link', { name: '双来源安排' })).toBeVisible()
    await expect(page.getByRole('button', { name: /编辑安排/ })).toHaveCount(0)
    const templates = panel(page, '周期任务')
    await page.getByRole('button', { name: '查看周期模板' }).click()
    await chooseOption(templates.getByRole('combobox', { name: '周期模板' }), '暂停间隔模板')
    await expect(page.getByRole('list', { name: '周期执行' })).toContainText(shift(day, -3))
    await expect(templates.getByRole('button', { name: /编辑周期规则|恢复模板|生成该模板/ })).toHaveCount(0)
    const dialog = page.getByRole('dialog', { name: '周期模板' })
    await dialog.getByRole('button', { name: /^关\s*闭$/ }).click()
    await expect(dialog).toBeHidden()
    await page.getByRole('link', { name: '双来源安排' }).click()
    await expect(page.getByRole('link', { name: '返回任务安排' })).toBeVisible()
    await expect(page.locator('[data-action]')).toHaveCount(0)
    expect(traffic.writes).toEqual([])
    expect(traffic.blocked).toEqual([])
  })
}
