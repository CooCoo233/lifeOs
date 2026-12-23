import type { Page, Response } from '@playwright/test'
import { account, apiOrigin, appOrigin, previousDate, refreshCookie, viewports, workDate } from '../fixtures/environment'
import { apiRoutes } from '../../../src/config/api'
import { chooseOption, enterDate, dismissWithEscape, expectFocusIn, expectNoHorizontalOverflow, expectVisibleFocus } from '../fixtures/interaction'
import { navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

const dueInput = (page: Page) => page.getByRole('textbox', { name: '截止日期（可选）' })
const duePopup = (page: Page) => page.locator('.task-due-popup:visible')

async function chooseDueDate(page: Page, date: string): Promise<void> {
  await dueInput(page).click()
  await duePopup(page).getByTitle(date, { exact: true }).click()
  await expect(dueInput(page)).toHaveValue(date)
}

test('Dashboard 和 History 使用习惯与计划的最新统计', async ({ signedIn: page }) => {
  await openScreen(page, 'dashboard')
  const overall = page.getByRole('progressbar', { name: '今日整体完成率' })
  await expect(overall).toHaveAttribute('aria-valuenow', '43')
  await navigateWorkspace(page, 'habits')
  await page.getByRole('button', { name: '打卡 睡前整理' }).click()
  await expect(page.getByRole('button', { name: '打卡 睡前整理' })).toHaveAttribute('aria-pressed', 'true')
  await navigateWorkspace(page, 'plans')
  await page.getByRole('button', { name: '切换完成 整理笔记' }).click()
  await expect(page.getByRole('button', { name: '切换完成 整理笔记' })).toHaveAttribute('aria-pressed', 'true')
  await navigateWorkspace(page, 'dashboard')
  await expect(overall).toHaveAttribute('aria-valuenow', '71')
  await navigateWorkspace(page, 'history')
  await expect(page.getByRole('progressbar', { name: '习惯完成率' })).toHaveAttribute('aria-valuenow', '100')
  await expect(page.getByRole('progressbar', { name: '计划完成率' })).toHaveAttribute('aria-valuenow', '50')
})

const invalidReadCases = [
  {
    target: '习惯统计',
    path: apiRoutes.habits.stats,
    screen: 'dashboard',
    message: /习惯服务响应无效/,
    corrupt: (value: any) => ({ ...value, days: value.days.map((day: any) => day.date === workDate
      ? { ...day, items: [{ ...day.items[0], completed: 'true' }, ...day.items.slice(1)] } : day) }),
  },
  {
    target: '计划范围',
    path: apiRoutes.plans.list,
    screen: 'plans',
    message: /计划服务响应无效/,
    corrupt: (rows: Record<string, unknown>[]) => rows.map((row) =>
      row.title === '整理笔记' ? { ...row, done: 'false' } : row),
  },
] as const

for (const { target, path, screen, message, corrupt } of invalidReadCases) {
  test(`异常读取：${target}不会污染跨页统计，重试后恢复`, async ({ signedIn: page }) => {
    let invalid = true
    let injected = 0
    await page.route((url) => url.pathname === path, async (route) => {
      if (!invalid || route.request().method() !== 'GET') return route.continue()
      const response = await route.fetch()
      const rows = await response.json()
      expect(response.status()).toBe(200)
      expect((Array.isArray(rows) ? rows : rows.days).length).toBeGreaterThan(0)
      injected += 1
      await route.fulfill({ response, json: corrupt(rows) })
    })

    const main = page.getByRole('main')
    // 多区块共用同一次加载失败时会各渲染一条 DataLoadNotice；用 .data-notice 断言存在即可。
    const notices = main.locator('.data-notice').filter({ hasText: message })
    const nav = page.getByRole('navigation', { name: '主导航' })
    await page.goto(`/${screen}`)
    await expect(notices.filter({ visible: true })).not.toHaveCount(0)
    await expect(main.getByText(screen === 'dashboard' ? '晨间阅读' : '整理笔记', { exact: true })).toHaveCount(0)

    await nav.getByRole('link', { name: '总览', exact: true }).click()
    await expect(page.getByRole('heading', { level: 1, name: /^(上午好|中午好|下午好|晚上好|夜深了)，/ })).toBeVisible()
    await expect(notices.filter({ visible: true })).not.toHaveCount(0)
    const overall = main.getByRole('progressbar', { name: '今日整体完成率' })
    await expect(overall).toHaveCount(0)

    await nav.getByRole('link', { name: '历史记录', exact: true }).click()
    await expect(notices.filter({ visible: true })).not.toHaveCount(0)
    const day = main.getByRole('button', { name: new RegExp(`^${workDate}，`) })
    await expect(day).toHaveAccessibleName(new RegExp(`^${workDate}，完成率暂不可用`))
    const habitRate = main.getByRole('progressbar', { name: '习惯完成率' })
    const planRate = main.getByRole('progressbar', { name: '计划完成率' })
    await expect(habitRate).toHaveCount(0)
    await expect(planRate).toHaveCount(0)
    expect(injected).toBeGreaterThan(0)

    invalid = false
    await notices.first().getByRole('button', { name: /^重\s*试$/ }).click()
    await expect(notices).toHaveCount(0)
    await expect(day).toHaveAccessibleName(new RegExp(`^${workDate}，完成率 43%`))
    await expect(habitRate).toHaveAttribute('aria-valuenow', '67')
    await expect(planRate).toHaveAttribute('aria-valuenow', '25')
    await navigateWorkspace(page, 'dashboard')
    await expect(overall).toHaveAttribute('aria-valuenow', '43')
    await navigateWorkspace(page, screen)
    await expect(main.getByText(screen === 'dashboard' ? '晨间阅读' : '整理笔记', { exact: true })).toBeVisible()
  })
}

for (const [name, path, shape] of [
  ['习惯定义', apiRoutes.habits.list, { items: [] }],
  ['打卡审计', apiRoutes.habits.checkins, [{ date: workDate, completed: 'true' }]],
] as const) {
  test(`${name}响应异常时保持日统计、标明失败且可重试`, async ({ signedIn: page }) => {
    let fail = true
    await page.route((url) => url.pathname === path, (route) => fail ? route.fulfill({ json: shape }) : route.continue())
    await page.goto('/habits')
    const main = page.getByRole('main')
    // 习惯定义失败可能同时出现在多个 DataLoadNotice；审计失败通常一条。
    const notices = main.locator('.data-notice').filter({ hasText: '习惯服务响应无效' })
    await expect(notices.filter({ visible: true })).not.toHaveCount(0)
    if (name === '习惯定义') await expect(notices).toHaveCount(2)
    else await expect(notices).toHaveCount(1)
    await expect(main.getByRole('progressbar', { name: '当日习惯完成率' })).toHaveAttribute('aria-valuenow', '67')
    fail = false
    const section = (title: string) => main.locator('section').filter({ has: page.getByRole('heading', { name: title, exact: true }) })
    if (name === '习惯定义') await main.getByRole('region', { name: '习惯清单' }).getByRole('button', { name: /^重\s*试$/ }).click()
    await section('回望与补记').getByRole('button', { name: /^重\s*试$/ }).click()
    await expect(notices).toHaveCount(0)
    await expect(main.getByRole('button', { name: '打卡 晨间阅读' })).toBeEnabled()
  })
}

test('Dashboard 无当日义务时显示空态，新建习惯不改旧日统计', async ({ signedIn: page }) => {
  await openScreen(page, 'habits')
  const date = page.getByLabel('打卡业务日期')
  await enterDate(date, '2024-10-16')
  await navigateWorkspace(page, 'dashboard')
  await expect(page.getByText('习惯 无应做习惯')).toBeVisible()
  const overall = page.getByRole('progressbar', { name: '当日整体完成率' })
  await expect(overall).toHaveAttribute('aria-valuenow', '0')
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '习惯', exact: true }).click()
  await page.getByRole('button', { name: '新增习惯' }).click()
  await page.getByRole('button', { name: '新建习惯 — 每天重复的小事' }).click()
  await page.getByLabel('习惯名称', { exact: true }).fill('只从上海今天生效')
  await page.getByRole('button', { name: '新建习惯' }).click()
  await expect(page.getByRole('button', { name: '管理 只从上海今天生效' })).toBeVisible()
  await navigateWorkspace(page, 'dashboard')
  await expect(page.getByText('习惯 无应做习惯')).toBeVisible()
  await expect(overall).toHaveAttribute('aria-valuenow', '0')
})

test('History 选日、逾期状态与详情弹窗', async ({ signedIn: page, seededTasks }) => {
  await openScreen(page, 'history')
  await page.getByRole('button', { name: new RegExp(`^${previousDate}，`) }).click()
  await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(previousDate)
  const details = page.getByRole('button', { name: '查看当日详情' })
  await details.press('Enter')
  const dialog = page.getByRole('dialog', { name: /当日详情/ })
  await expect(dialog.getByText('昨日未完成任务')).toBeVisible()
  await expect(dialog.getByText('已逾期')).toBeVisible()
  await dismissWithEscape(page, dialog, details)
})

test('Tasks 三态筛选、排序、逾期和刷新后的状态持久化', async ({ signedIn: page, seededTasks }) => {
  await openScreen(page, 'tasks')
  const main = page.getByRole('main')
  const scheduled = main.getByRole('region', { name: '有截止日期', exact: true })
  const unscheduled = main.getByRole('region', { name: '无截止日期', exact: true })
  const rows = scheduled.getByRole('listitem')
  await expect(main.getByRole('radio', { name: '全部' })).toBeChecked()
  await expect(rows).toHaveCount(4)
  await expect(rows.nth(0)).toContainText('昨日未完成任务')
  await expect(rows.nth(0)).toContainText('已逾期')
  await expect(rows.nth(0)).toContainText(previousDate)
  await expect(rows.nth(1)).toContainText('整理工作资料')
  await expect(rows.nth(1)).toContainText('进行中')
  await expect(rows.nth(1)).toContainText('高优先级')
  await expect(rows.nth(2)).toContainText('待开始')
  await expect(rows.nth(2)).toContainText('今天')
  await expect(rows.nth(3)).toContainText('已完成')
  await expect(unscheduled.getByRole('listitem')).toContainText('无截止日期')

  const filters = main.getByRole('radiogroup', { name: '筛选任务状态' })
  const counts = filters.locator('.tasks__filter-count')
  await expect(counts).toHaveText(['5', '4', '1'])
  await filters.getByText('待处理', { exact: true }).click()
  await expect(filters.getByRole('radio', { name: '待处理' })).toBeChecked()
  await expect(rows).toHaveCount(3)
  await expect(main.getByText('完成今日回顾')).toHaveCount(0)
  await filters.getByText('已完成', { exact: true }).click()
  await expect(filters.getByRole('radio', { name: '已完成' })).toBeChecked()
  await expect(rows).toHaveCount(1)
  await expect(rows).toContainText('完成今日回顾')
  await expect(unscheduled).toHaveCount(0)
  await expect(main.getByText('没有符合条件的任务', { exact: true })).toHaveCount(0)
  await filters.getByText('全部', { exact: true }).click()

  const row = main.getByRole('listitem').filter({ hasText: '整理工作资料' })
  await row.getByRole('button', { name: '标为完成' }).click()
  await expect(counts).toHaveText(['5', '3', '2'])
  await expect(row.getByRole('button', { name: '取消完成' })).toHaveAttribute('aria-pressed', 'true')
  const overdue = main.getByRole('listitem').filter({ hasText: '昨日未完成任务' })
  await overdue.getByRole('button', { name: '标为完成' }).click()
  await expect(overdue.getByText('已逾期')).toHaveCount(0)
  await page.reload()
  await expect(rows).toHaveCount(4)
  await expect(row.getByRole('button', { name: '取消完成' })).toHaveAttribute('aria-pressed', 'true')
  await expect(overdue.getByText('已逾期')).toHaveCount(0)
  await row.getByRole('button', { name: '取消完成' }).click()
  await expect(row.getByText('待开始')).toBeVisible()
})

test('Tasks 新增校验、编辑字段、取消和确认删除，验证浏览器与 FastAPI 请求', async ({ signedIn: page, request, testToken }, info) => {
  const list = apiRoutes.tasks.list
  const observed: string[] = []
  const traffic: string[] = []
  function waitForTaskResponse(method: string, path: string = list): Promise<Response> {
    return page.waitForResponse((response) => response.request().method() === method && response.url() === `${appOrigin}${path}`)
  }
  async function verifyResponse(response: Response, status: number): Promise<void> {
    expect(response.status()).toBe(status)
    const auth = await response.request().headerValue('authorization')
    const bearer = auth?.startsWith('Bearer ') ? auth : undefined
    const who = bearer && await request.get(`${apiOrigin}${apiRoutes.auth.me}`, { headers: { Authorization: bearer } })
    const correctBearer = Boolean(who && who.ok() && (await who.json()).username === account)
    expect(correctBearer, '任务请求必须携带当前账号的 Bearer 凭证').toBe(true)
    traffic.push(`${response.request().method()} ${response.url()} → ${status}; Bearer: ${correctBearer}`)
  }
  page.on('request', (item) => {
    if (item.url().startsWith(`${appOrigin}${list}`) && item.method() !== 'GET') observed.push(item.method())
  })
  const initialList = waitForTaskResponse('GET')
  await openScreen(page, 'tasks')
  await verifyResponse(await initialList, 200)
  const add = page.getByRole('button', { name: '新建任务' })
  await add.press('Enter')
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  const title = page.getByRole('textbox', { name: '任务名称' })
  await expectVisibleFocus(title)
  await title.press('Enter')
  await expect(page.getByRole('alert')).toHaveText('请输入任务名称')
  await expect(title).toHaveAttribute('aria-invalid', 'true')
  expect(observed).toEqual([])
  await title.fill('验收临时任务')
  const creating = waitForTaskResponse('POST')
  await page.getByRole('dialog').getByRole('button', { name: '新建任务' }).click()
  const created = await creating
  await verifyResponse(created, 201)
  expect(created.request().postDataJSON()).toMatchObject({ title: '验收临时任务', due: null })
  const { id } = await created.json()
  expect(typeof id).toBe('string')
  const detail = apiRoutes.tasks.detail(id)
  // 从 FastAPI 地址独立读取刚创建的记录，确认代理请求实际写入后端。
  const directRead = await request.get(`${apiOrigin}${list}`, { headers: { Authorization: `Bearer ${testToken}` } })
  expect(directRead.status()).toBe(200)
  expect(await directRead.json()).toEqual([expect.objectContaining({ id, title: '验收临时任务', due: null })])
  await expect(add).toBeFocused()
  await expect(page.getByRole('status').filter({ hasText: '任务已新增' })).toBeVisible()

  const row = page.getByRole('listitem').filter({ hasText: '验收临时任务' })
  await expect(row).toContainText('无截止日期')
  await page.reload()
  await expect(row).toContainText('无截止日期')
  const edit = row.getByRole('button', { name: '编辑任务' })
  await edit.press('Enter')
  await expect(title).toBeFocused()
  await title.fill('放弃的标题')
  await title.press('Escape')
  await expect(edit).toBeFocused()
  await expect(row).toContainText('验收临时任务')

  await edit.click()
  await title.fill('验收已编辑任务')
  await chooseDueDate(page, '2024-11-20')
  await chooseOption(page.getByRole('combobox', { name: '优先级', exact: true }), '高')
  await chooseOption(page.getByRole('combobox', { name: '状态', exact: true }), '进行中')
  await page.getByRole('textbox', { name: '备注（可选）' }).fill('表单备注')
  const editing = waitForTaskResponse('PATCH', detail)
  await page.getByRole('button', { name: '保存' }).click()
  const edited = await editing
  await verifyResponse(edited, 200)
  expect(edited.request().postDataJSON()).toMatchObject({ due: '2024-11-20', status: 'doing' })

  const updated = page.getByRole('listitem').filter({ hasText: '验收已编辑任务' })
  await expect(updated).toContainText('2024-11-20')
  await expect(updated).toContainText('高优先级')
  await expect(updated).toContainText('进行中')
  await expect(updated).toContainText('表单备注')
  await expect(updated.getByText('无截止日期')).toHaveCount(0)
  await page.reload()
  await expect(updated).toContainText('进行中')
  await expect(updated).toContainText('2024-11-20')
  await expect(updated).toContainText('高优先级')
  await expect(updated).toContainText('表单备注')
  await updated.getByRole('button', { name: '编辑任务' }).click()
  await expect(dueInput(page)).toHaveValue('2024-11-20')
  await expect(title).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(dueInput(page)).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(duePopup(page).getByRole('button', { name: /^11(?:月)?$/ })).toBeVisible()
  await expectNoHorizontalOverflow(page)
  await page.keyboard.press('Escape')
  await expect(duePopup(page)).toBeHidden()
  await expect(dueInput(page)).toHaveValue('2024-11-20')
  await page.getByRole('button', { name: /^取\s*消$/ }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(updated.getByRole('button', { name: '编辑任务' })).toBeFocused()

  const remove = updated.getByRole('button', { name: '删除任务' })
  const dialog = page.getByRole('dialog', { name: '删除任务' })
  await remove.press('Enter')
  await expect(dialog).toContainText('验收已编辑任务')
  await dismissWithEscape(page, dialog, remove)
  await expect(updated).toBeVisible()
  await remove.click()
  const deleting = waitForTaskResponse('DELETE', detail)
  await dialog.getByRole('button', { name: '确认删除' }).click()
  const deleted = await deleting
  await verifyResponse(deleted, 204)
  expect(await deleted.text()).toBe('')
  await expect(dialog).toBeHidden()
  await expect(updated).toHaveCount(0)
  await expect(add).toBeFocused()
  await page.reload()
  await expect(page.getByText('还没有任务')).toBeVisible()
  await expect(updated).toHaveCount(0)
  expect(observed).toEqual(['POST', 'PATCH', 'DELETE'])
  await info.attach('浏览器实际请求', { body: traffic.join('\n'), contentType: 'text/plain; charset=utf-8' })
})

test('Tasks 改期同步更新 Dashboard 和 History 原日期与新日期的统计及详情', async ({ signedIn: page }) => {
  await openScreen(page, 'dashboard')
  const overall = page.getByRole('progressbar', { name: '今日整体完成率' })
  const taskRate = page.getByRole('progressbar', { name: '任务完成率' })
  const details = page.getByRole('button', { name: '查看当日详情' })
  const dialog = page.getByRole('dialog', { name: /当日详情/ })
  const dateCell = (date: string) => page.getByRole('button', { name: new RegExp(`^${date}，`) })
  const name = '改期联动任务'
  const nextDate = '2024-11-16'
  await expect(overall).toHaveAttribute('aria-valuenow', '43')
  await navigateWorkspace(page, 'tasks')
  await page.getByRole('button', { name: '新建任务' }).click()
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  await page.getByRole('textbox', { name: '任务名称' }).fill(name)
  await page.getByRole('button', { name: '高级设置', exact: true }).click()
  await chooseOption(page.getByRole('combobox', { name: '状态', exact: true }), '已完成')
  await page.getByRole('textbox', { name: '备注（可选）' }).fill('待清除备注')
  let createCount = 0
  page.on('request', (request) => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === apiRoutes.tasks.list) createCount += 1
  })
  const create = page.getByRole('dialog').getByRole('button', { name: '新建任务', exact: true })
  const confirmation = page.getByRole('dialog', { name: '以已完成状态创建任务？' })
  await create.click()
  await expect(confirmation).toBeVisible()
  expect(createCount).toBe(0)
  await confirmation.getByRole('button', { name: '返回修改' }).click()
  await expect(confirmation).toBeHidden()
  await expect(create).toBeFocused()
  await expect(page.getByRole('textbox', { name: '任务名称' })).toHaveValue(name)
  await expect(page.getByRole('textbox', { name: '备注（可选）' })).toHaveValue('待清除备注')
  expect(createCount).toBe(0)
  await create.click()
  const created = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === apiRoutes.tasks.list)
  await confirmation.getByRole('button', { name: '确认创建' }).click()
  const response = await created
  expect(response.status()).toBe(201)
  expect(response.request().postDataJSON()).toMatchObject({ title: name, status: 'done' })
  await expect(page.getByText('任务已新增', { exact: false })).toBeVisible()
  expect(createCount).toBe(1)
  await navigateWorkspace(page, 'dashboard')
  await expect(overall).toHaveAttribute('aria-valuenow', '43')
  await expect(page.getByText(name, { exact: true })).toHaveCount(0)

  await navigateWorkspace(page, 'tasks')
  const edit = page.getByRole('listitem').filter({ hasText: name }).getByRole('button', { name: '编辑任务' })
  await edit.click()
  await chooseDueDate(page, workDate)
  await page.getByRole('button', { name: '保存' }).click()
  await expect(page.getByText('任务已更新', { exact: false })).toBeVisible()
  await navigateWorkspace(page, 'dashboard')
  await expect(overall).toHaveAttribute('aria-valuenow', '50')
  await expect(page.getByText(name, { exact: true })).toBeVisible()
  const shortcut = page.getByRole('button', { name: `切换任务完成 ${name}` })
  await shortcut.click()
  await expect(shortcut).toHaveAttribute('aria-pressed', 'false')
  await expect(overall).toHaveAttribute('aria-valuenow', '38')
  await shortcut.click()
  await expect(shortcut).toHaveAttribute('aria-pressed', 'true')
  await navigateWorkspace(page, 'history')
  await expect(dateCell(workDate)).toHaveAccessibleName(/完成率 50%/)
  await expect(taskRate).toHaveAttribute('aria-valuenow', '100')
  await details.press('Enter')
  await expect(dialog.getByText(name, { exact: true })).toBeVisible()
  await dismissWithEscape(page, dialog, details)

  await navigateWorkspace(page, 'tasks')
  await edit.click()
  await chooseDueDate(page, nextDate)
  await page.getByRole('button', { name: '保存' }).click()
  await expect(page.getByText('任务已更新', { exact: false })).toBeVisible()
  await navigateWorkspace(page, 'dashboard')
  await expect(overall).toHaveAttribute('aria-valuenow', '43')
  await expect(page.getByText(name, { exact: true })).toHaveCount(0)
  await navigateWorkspace(page, 'history')
  await expect(dateCell(workDate)).toHaveAccessibleName(/完成率 43%/)
  await expect(taskRate).toHaveAttribute('aria-valuenow', '0')
  await details.press('Enter')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText(name, { exact: true })).toHaveCount(0)
  await dismissWithEscape(page, dialog, details)
  await dateCell(nextDate).click()
  await expect(dateCell(nextDate)).toHaveAccessibleName(/完成率 25%/)
  await expect(taskRate).toHaveAttribute('aria-valuenow', '100')
  await details.press('Enter')
  await expect(dialog.getByText(name, { exact: true })).toBeVisible()
  await expect(dialog.getByText('已逾期')).toHaveCount(0)
  await dismissWithEscape(page, dialog, details)
  await navigateWorkspace(page, 'dashboard')
  await expect(page.getByRole('progressbar', { name: '当日整体完成率' })).toHaveAttribute('aria-valuenow', '25')
  await expect(page.getByText(name, { exact: true })).toBeVisible()

  await navigateWorkspace(page, 'tasks')
  await edit.click()
  await expect(dueInput(page)).toHaveValue(nextDate)
  await expect(page.getByRole('textbox', { name: '任务名称' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(dueInput(page)).toBeFocused()
  await page.keyboard.press('Delete')
  await expect(dueInput(page)).toHaveValue('')
  await page.getByRole('textbox', { name: '备注（可选）' }).fill('')
  const clearing = page.waitForResponse((response) => response.request().method() === 'PATCH'
    && response.url().startsWith(`${appOrigin}${apiRoutes.tasks.list}/`))
  await page.getByRole('button', { name: '保存' }).click()
  const cleared = await clearing
  expect(cleared.status()).toBe(200)
  expect(cleared.request().postDataJSON()).toMatchObject({ due: null, note: null })
  const unscheduled = page.locator('section').filter({ has: page.getByRole('heading', { name: '无截止日期', exact: true }) })
  await expect(unscheduled.getByRole('listitem').filter({ hasText: name })).toContainText('无截止日期')
  await expect(unscheduled.getByText('待清除备注')).toHaveCount(0)
  await navigateWorkspace(page, 'history')
  await expect(dateCell(workDate)).toHaveAccessibleName(/完成率 43%/)
  await expect(dateCell(nextDate)).toHaveAccessibleName(/完成率 0%/)
  await expect(taskRate).toHaveAttribute('aria-valuenow', '0')
  await details.press('Enter')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText(name, { exact: true })).toHaveCount(0)
})

test('Settings 真实账户、月历偏好保存后刷新恢复、确认退出及凭据清理', async ({ signedIn: page }) => {
  await openScreen(page, 'settings')
  const currentAccount = page.locator('section').filter({ has: page.getByRole('heading', { name: '账户资料' }) })
  await expect(currentAccount.getByText(account, { exact: true })).toBeVisible()
  await expect(currentAccount.getByText('自动化验收', { exact: true })).toBeVisible()
  await expect(currentAccount.getByText('已登录', { exact: true })).toBeVisible()
  const sunday = page.getByRole('radio', { name: '周日' })
  const monday = page.getByRole('radio', { name: '周一' })
  await expect(monday).toBeEnabled()
  await expect(monday).toBeChecked()
  await monday.press('ArrowRight')
  await expect(sunday).toBeChecked()
  await expect(page.getByText('当前选择尚未保存。')).toBeVisible()
  await page.getByRole('button', { name: '保存日历偏好' }).click()
  await expect(page.getByText('日历偏好已保存。')).toBeVisible()
  await expect(page.getByText('当前设置为周日起始')).toBeVisible()
  await navigateWorkspace(page, 'history')
  await expect(page.locator('.calendar__weekday')).toHaveText(['日', '一', '二', '三', '四', '五', '六'])
  await navigateWorkspace(page, 'settings')
  await expect(sunday).toBeChecked()
  await page.reload()
  await expect(sunday).toBeEnabled()
  await expect(sunday).toBeChecked()
  await expect(currentAccount.getByText(account, { exact: true })).toBeVisible()

  const exit = page.getByRole('button', { name: '退出登录', exact: true })
  const dialog = page.getByRole('dialog', { name: '退出登录' })
  await exit.press('Enter')
  await dismissWithEscape(page, dialog, exit)
  await expect(page).toHaveURL(/\/settings$/)
  expect((await page.context().cookies()).some(({ name }) => name === refreshCookie)).toBe(true)
  await exit.click()
  const logoutResponse = page.waitForResponse('**/api/auth/logout')
  await dialog.getByRole('button', { name: '确认退出' }).press('Enter')
  expect((await logoutResponse).status()).toBe(204)
  await expect(page).toHaveURL(/\/login$/)
  await expect.poll(async () => (await page.context().cookies()).some(({ name }) => name === refreshCookie)).toBe(false)
  for (const path of ['/dashboard', '/habits', '/plans', '/tasks', '/history', '/settings']) {
    await page.goto(path)
    await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === path)
  }
  await page.goto('/login')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
})

test.describe('C0 窄屏交互', () => {
  test.use({ viewport: viewports.Mobile, isMobile: true, hasTouch: true })

  test('Tasks 和 Settings 在 375px 的表单、弹窗和键盘焦点', async ({ signedIn: page, seededTasks }) => {
    await openScreen(page, 'tasks')
    const add = page.getByRole('button', { name: '新建任务' })
    await add.press('Enter')
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    await expectFocusIn(page.locator('form.task-form'))
    await expectNoHorizontalOverflow(page)
    await page.getByRole('textbox', { name: '任务名称' }).press('Escape')
    await expect(add).toBeFocused()
    await add.click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    await page.getByRole('textbox', { name: '任务名称' }).fill('窄屏日历临时任务')
    await page.getByRole('button', { name: '高级设置', exact: true }).tap()
    await dueInput(page).tap()
    await expect(duePopup(page)).toBeVisible()
    await expectNoHorizontalOverflow(page)
    await expect.poll(async () => {
      const box = await duePopup(page).boundingBox()
      return Boolean(box && box.x >= 0 && box.x + box.width <= viewports.Mobile.width)
    }).toBe(true)
    await duePopup(page).getByTitle(workDate, { exact: true }).tap()
    await expect(dueInput(page)).toHaveValue(workDate)
    const clear = page.locator('.task-form__date .ant-picker-clear')
    await expect(clear).toHaveCSS('opacity', '1')
    await clear.tap()
    await expect(dueInput(page)).toHaveValue('')
    await page.getByRole('button', { name: /^取\s*消$/ }).click()
    const remove = page.getByRole('button', { name: '删除任务' }).first()
    await remove.press('Enter')
    const removeDialog = page.getByRole('dialog', { name: '删除任务' })
    await expectFocusIn(removeDialog)
    await expectNoHorizontalOverflow(page)
    await dismissWithEscape(page, removeDialog, remove)

    await openScreen(page, 'settings')
    const exit = page.getByRole('button', { name: '退出登录', exact: true })
    await exit.press('Enter')
    const exitDialog = page.getByRole('dialog', { name: '退出登录' })
    await expectFocusIn(exitDialog)
    await expectNoHorizontalOverflow(page)
    await dismissWithEscape(page, exitDialog, exit)
  })
})
