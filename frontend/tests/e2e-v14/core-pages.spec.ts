import { chooseOption, openOptions } from '../e2e/fixtures/interaction'
import { expect, test, type APIRequestContext, type BrowserContext, type Page } from '@playwright/test'

const mode = process.env.VITE_LIFEOS_F3_MODE
const origin = 'http://127.0.0.1:4188'
const password = process.env.LIFEOS_V14_PASSWORD!
const createPath = /^\/api\/(?:tasks$|v2\/(?:tasks|goals|plans|arrangements|task-templates|milestones)$|v2\/(?:goals\/[^/]+\/milestones|plans\/[^/]+\/phases)$)/u
const writeControl = /^(编辑|保存|确认操作|选择已有记录|解除关联|关联$|开始|暂停|归档|恢复|评估|拒绝|稍后|重开|完成任务|跳过)/

function observe(context: BrowserContext) {
  const writes: string[] = []
  const creates: string[] = []
  const reads: string[] = []
  context.on('request', (request) => {
    const { pathname } = new URL(request.url())
    const method = request.method()
    if (method === 'GET' && pathname.startsWith('/api/v2/')) reads.push(pathname)
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && pathname.startsWith('/api/')
      && !pathname.startsWith('/api/auth/')) writes.push(method + ' ' + pathname)
    if (method === 'POST' && createPath.test(pathname)) creates.push(pathname)
  })
  return { writes, creates, reads }
}

async function login(request: APIRequestContext, username = 'f3-a', cookie = false) {
  const res = await request.post('/api/auth/login', {
    headers: { Origin: origin }, data: { username, password, cookie_session: cookie },
  })
  expect(res.status(), await res.text()).toBe(200)
  return { Authorization: 'Bearer ' + (await res.json()).access_token }
}

async function get(request: APIRequestContext, path: string, headers: Record<string, string>) {
  const response = await request.get(path, { headers })
  expect(response.status(), await response.text()).toBe(200)
  return response.json()
}

async function signIn(page: Page, username = 'f3-a') {
  await expect(page).toHaveURL(/\/login/)
  const dialog = page.getByRole('dialog')
  if (!(await dialog.isVisible())) await page.getByRole('button', { name: /^登\s*录$/ }).click()
  await dialog.getByLabel('账号').fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: '登录', exact: true }).press('Enter')
}

async function fixtures(request: APIRequestContext) {
  const headers = await login(request)
  const [goals, plans, tasks, archived] = await Promise.all([
    get(request, '/api/v2/goals', headers), get(request, '/api/v2/plans', headers),
    get(request, '/api/v2/tasks', headers), get(request, '/api/v2/tasks?status=archived', headers),
  ]) as { id: string; name?: string; title?: string }[][]
  const key = (items: typeof goals, name: string) => {
    const result = items.find(row => (row.name ?? row.title) === name)
    expect(result, name).toBeDefined()
    return result!.id
  }
  return { headers, goal: key(goals!, '共享目标'), independent: key(goals!, '独立目标'),
    a: key(plans!, '长期计划甲'), b: key(plans!, '长期计划乙'),
    task: tasks!.find(row => row.title === '共享任务' || row.title === '共享任务已更新')!.id,
    taskKey: (title: string) => key([...tasks!, ...archived!], title) }
}

const panel = (page: Page, heading: string) => page.locator('section').filter({
  has: page.getByRole('heading', { name: heading, exact: true }),
})

if (mode === 'read') {
  test('read keeps direct detail routes and legacy daily plan write while emitting no F3 writes', async ({ context, page, request }) => {
    const data = await fixtures(request)
    const traffic = observe(context)
    await page.goto('/goals/' + data.goal)
    await signIn(page)
    await expect(page).toHaveURL(url => url.pathname === '/goals/' + data.goal)
    await expect(page.getByRole('heading', { name: '共享目标', exact: true })).toBeVisible()
    const primary = page.getByRole('navigation', { name: '主导航' })
    await expect(primary.locator(':scope > a')).toHaveCount(5)
    const hub = primary.getByRole('button', { name: '目标', exact: true })
    const secondary = primary.getByRole('navigation', { name: '目标二级导航' })
    await expect(secondary.getByRole('link')).toHaveText(['任务', '目标', '计划'])
    for (const [path, heading] of [
      ['/goals', '目标列表'], ['/goals/' + data.goal, '共享目标'],
      ['/long-term-plans', '长期计划列表'], ['/long-term-plans/' + data.a, '阶段'],
      ['/tasks', '任务清单'], ['/tasks/' + data.task, '共享任务'],
    ] as const) {
      await page.goto(path)
      await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
      await expect(hub).toHaveAttribute('aria-expanded', 'true')
      const active = path.startsWith('/goals') ? '目标' : path.startsWith('/tasks') ? '任务' : '计划'
      await expect(secondary.getByRole('link', { name: active, exact: true })).toHaveAttribute('aria-current', 'page')
      await expect(secondary.locator('[aria-current=page]')).toHaveCount(1)
      await expect(page.getByRole('button', { name: writeControl })).toHaveCount(0)
      await expect(page.locator('[data-action]')).toHaveCount(0)
      await expect(page.getByRole('button', { name: /新建|创建/ })).toHaveCount(0)
      if (heading === '阶段') await expect(panel(page, '阶段').getByText('阶段甲', { exact: true })).toBeVisible()
      if (heading === '共享任务') await expect(page.getByText('完整关联信息未知。可核对单个计划的当前关系。', { exact: true })).toBeVisible()
    }
    expect(traffic.writes).toEqual([])
    await page.goto('/plans')
    await page.getByPlaceholder('例如：复习 Python 基础').fill('只读模式旧日程')
    const legacySaved = page.waitForResponse(res => new URL(res.url()).pathname === '/api/plans' && res.request().method() === 'POST')
    await page.getByRole('dialog').getByRole('button', { name: '新建计划', exact: true }).click()
    expect((await legacySaved).status()).toBe(201)
    await expect(page.getByText('只读模式旧日程', { exact: true })).toBeVisible()
    expect(traffic.writes).toEqual(['POST /api/plans'])
    expect(traffic.creates).toEqual([])
  })
} else if (mode === 'core') {
  test('shared Task identity, latest edit, phase isolation, Goal deduplication and real revision conflict', async ({ browser, context, page, request }) => {
    const data = await fixtures(request)
    const traffic = observe(context)
    await page.goto('/tasks/' + data.task)
    await signIn(page)
    await expect(page).toHaveURL(url => url.pathname === '/tasks/' + data.task)
    await expect(page.locator('.detail[data-task-id]')).toHaveAttribute('data-task-id', data.task)
    await expect(page.getByText('完整关联信息未知。可核对单个计划的当前关系。', { exact: true })).toBeVisible()
    expect(traffic.reads.filter(path => path.startsWith('/api/v2/plans'))).toEqual([])
    await page.getByRole('button', { name: '核对一个计划' }).click()
    const other = await browser.newContext()
    const otherTraffic = observe(other)
    try {
      const second = await other.newPage()
      await login(other.request, 'f3-a', true)
      await second.goto('/tasks/' + data.task)
      await second.getByRole('button', { name: '编辑任务' }).click()
      const stale = second.getByRole('dialog')
      await stale.getByLabel('任务标题').fill('第二会话草稿')
      await page.getByRole('button', { name: '编辑任务' }).click()
      const editor = page.getByRole('dialog')
      await editor.getByLabel('任务标题').fill('共享任务已更新')
      await chooseOption(editor.getByLabel('分类'), '健康')
      await editor.getByRole('button', { name: '保存' }).press('Enter')
      await expect(page.getByRole('heading', { name: '共享任务已更新' })).toBeVisible()
      const facts = page.getByRole('region', { name: '任务属性' })
      await expect(facts.getByText('分类', { exact: true })).toBeVisible()
      await expect(facts.getByText('健康', { exact: true })).toBeVisible()
      const conflict = second.waitForResponse(res => res.request().method() === 'PATCH' && res.status() === 409)
      await stale.getByRole('button', { name: '保存' }).click()
      expect((await conflict).status()).toBe(409)
      await expect(stale.getByLabel('任务标题')).toHaveValue('第二会话草稿')
      await expect(stale.getByText('共享任务已更新', { exact: true })).toBeVisible()
      await expect(stale.getByRole('button', { name: '保存' })).toBeDisabled()
      await stale.getByRole('button', { name: '取消' }).click()
      await page.goto('/goals/' + data.goal)
      await page.getByRole('link', { name: '共享任务已更新', exact: true }).click()
      await expect(page.locator('.detail[data-task-id]')).toHaveAttribute('data-task-id', data.task)
      await page.getByRole('link', { name: '返回来源目标' }).click()
      await expect(page.getByRole('heading', { name: '共享目标', exact: true })).toBeVisible()
      for (const [id, phase] of [[data.a, '阶段甲'], [data.b, '阶段乙']]) {
        await page.goto('/long-term-plans/' + id)
        const row = panel(page, '关联任务').locator(`[data-entity-id="${data.task}"]`)
        await expect(row).toContainText(phase!)
        await expect(row).toContainText('未开始')
        await row.getByRole('link', { name: '共享任务已更新' }).click()
        await expect(page.locator('.detail[data-task-id]')).toHaveAttribute('data-task-id', data.task)
        await page.getByRole('link', { name: '返回来源计划' }).click()
        await expect(row).toBeVisible()
      }
      await page.goto('/tasks/' + data.task)
      await page.getByRole('button', { name: '完成任务', exact: true }).press('Enter')
      await page.getByRole('dialog').getByRole('button', { name: '确认操作' }).click()
      await expect(page.getByTestId('task-status')).toHaveText('已完成')
      await page.goto('/goals/' + data.goal)
      await expect(page.getByTestId('progress-count')).toHaveText('1/1')
      for (const id of [data.a, data.b]) {
        await page.goto('/long-term-plans/' + id)
        await expect(page.getByTestId('progress-count')).toHaveText('1/1')
        await expect(panel(page, '关联任务').getByText(/已完成/)).toBeVisible()
      }
      await page.goto('/long-term-plans/' + data.a)
      const aRow = panel(page, '关联任务').locator(`[data-entity-id="${data.task}"]`)
      await chooseOption(aRow.getByRole('combobox'), '阶段甲二')
      await aRow.getByRole('button', { name: '保存阶段' }).click()
      await expect(aRow).toContainText('阶段甲二')
      await aRow.getByRole('button', { name: '解除关联' }).click()
      await expect(panel(page, '关联任务').getByText('无关联', { exact: true })).toBeVisible()
      await page.goto('/tasks/' + data.task + '?from=plan&sourceId=' + data.a)
      await expect(page.getByText('与此计划无关联')).toBeVisible()
      await page.goto('/long-term-plans/' + data.b)
      const bRow = panel(page, '关联任务').locator(`[data-entity-id="${data.task}"]`)
      await expect(bRow).toContainText('阶段乙')
      await expect(bRow).toContainText('已完成')
      await expect(page.getByTestId('progress-count')).toHaveText('1/1')
      const secondOwner = await login(request, 'f3-b')
      const forbidden = await request.get('/api/v2/tasks/' + data.task, { headers: secondOwner })
      expect(forbidden.status()).toBe(404)
    } finally {
      expect(traffic.creates).toEqual([])
      expect(otherTraffic.creates).toEqual([])
      await other.close()
    }
  })

  test('six statuses use exact server actions and preserve unknown legacy completion time', async ({ page, context, request }) => {
    const data = await fixtures(request)
    const traffic = observe(context)
    await login(context.request, 'f3-a', true)
    for (const [status, title, label, action, result] of [
      ['not_started', '未开始夹具', '未开始', 'start', '进行中'],
      ['in_progress', '进行中夹具', '进行中', 'complete', '已完成'],
      ['completed', '已完成夹具', '已完成', 'reopen', '进行中'],
      ['skipped', '已跳过夹具', '已跳过', 'restore-skip', '未开始'],
      ['on_hold', '已暂停夹具', '已暂停', 'resume', '进行中'],
      ['archived', '已归档夹具', '已归档', 'resume', '已完成'],
    ]) {
      const id = data.taskKey(title!)
      await page.goto('/tasks')
      await page.getByRole('button', { name: '筛选', exact: true }).click()
      const choice = page.getByRole('group', { name: '状态筛选' }).getByRole('button', { name: label, exact: true })
      await choice.click()
      await expect(choice).toHaveAttribute('aria-pressed', 'true')
      await choice.press('Escape')
      await page.getByRole('link', { name: title, exact: true }).click()
      await expect(page.getByTestId('task-status')).toHaveText(label!)
      const server = await get(request, '/api/v2/tasks/' + id, data.headers)
      expect(await page.locator('[data-action]').evaluateAll(elements => elements.map(node => node.getAttribute('data-action'))))
        .toEqual(server.available_actions)
      await page.locator(`[data-action="${action}"]`).click()
      await page.getByRole('dialog').getByRole('button', { name: '确认操作' }).click()
      await expect(page.getByTestId('task-status')).toHaveText(result!)
      expect((await get(request, '/api/v2/tasks/' + id, data.headers)).id).toBe(id)
      if (status === 'in_progress') {
        await page.locator('[data-action="hold"]').click()
        await page.getByRole('dialog').getByRole('button', { name: '确认操作' }).click()
        await expect(page.getByTestId('task-status')).toHaveText('已暂停')
        await expect(page.locator('[data-action="reopen"]')).toBeVisible()
        expect((await get(request, '/api/v2/tasks/' + id, data.headers)).outcome).toBe('completed')
      }
    }
    await page.goto('/tasks/f3-legacy-task')
    await expect(page.getByText('完成时间未知')).toBeVisible()
    await page.locator('[data-action="reopen"]').click()
    await page.getByRole('dialog').getByRole('button', { name: '确认操作' }).click()
    await expect(page.getByTestId('task-status')).toHaveText('未开始')
    expect(traffic.creates).toEqual([])
  })

  test('approved creation entries and existing relation selectors work with empty lists at 375px', async ({ page, context, request }) => {
    const data = await fixtures(request)
    const traffic = observe(context)
    await page.setViewportSize({ width: 375, height: 812 })
    await login(context.request, 'f3-a', true)
    await page.goto('/goals/' + data.independent)
    await expect(page.getByRole('heading', { name: '独立目标' })).toBeVisible()
    const relations = panel(page, '关联任务')
    await relations.getByRole('button', { name: '选择已有记录' }).press('Enter')
    const choices = relations.getByRole('combobox')
    const popup = await openOptions(choices)
    await expect(popup.locator('.ant-select-item-option-content').nth(1)).toBeVisible()
    await choices.press('Escape')
    await expect(page.getByRole('button', { name: /新建|创建/ })).toHaveAccessibleName('新建里程碑')
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(375)
    const editor = page.getByRole('button', { name: '编辑目标' })
    await editor.press('Enter')
    await page.getByRole('dialog').getByLabel('名称').press('Escape')
    await expect(page.getByRole('dialog')).not.toBeVisible()
    await expect(editor).toBeFocused()

    await editor.press('Enter')
    await page.getByRole('dialog').getByLabel('描述').fill('独立目标的编辑记录')
    await page.getByRole('dialog').getByRole('button', { name: '保存', exact: true }).press('Enter')
    await expect(page.getByText('独立目标的编辑记录')).toBeVisible()
    await page.goto('/goals/' + data.goal)
    const milestone = panel(page, '里程碑')
    await milestone.getByRole('button', { name: '确认完成', exact: true }).press('Enter')
    await page.getByRole('dialog').getByRole('button', { name: '确认操作' }).press('Enter')
    await expect(milestone.getByText('已完成', { exact: true })).toBeVisible()
    await milestone.getByRole('button', { name: '重开', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: '确认操作' }).click()
    await expect(milestone.getByText('未完成', { exact: true })).toBeVisible()

    const b = await context.browser()!.newContext({ viewport: { width: 375, height: 812 } })
    const bTraffic = observe(b)
    try {
      await login(b.request, 'f3-b', true)
      const empty = await b.newPage()
      for (const path of ['/goals', '/long-term-plans', '/tasks']) {
        await empty.goto(path)
        await expect(empty.getByText(path === '/tasks' ? '还没有任务' : '没有符合条件的记录', { exact: true })).toBeVisible()
        const creationName = path === '/tasks' ? '新建任务' : path === '/goals' ? '新建目标' : '新建计划'
        await expect(empty.getByRole('button', { name: creationName, exact: true }).first()).toBeVisible()
      }
      await empty.goto('/goals/' + data.goal)
      await expect(empty.getByRole('alert')).toBeVisible()
      await expect(empty.getByRole('heading', { name: '共享目标' })).toHaveCount(0)
      expect(bTraffic.creates).toEqual([])
    } finally { await b.close() }
    expect(traffic.creates).toEqual([])
  })
}
