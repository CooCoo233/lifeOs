import { chooseOption, enterDate, selectWorkDate } from '../e2e/fixtures/interaction'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const mode = process.env.VITE_LIFEOS_F3_MODE
const defaultSnapshot = process.env.LIFEOS_F3_D1_DEFAULT === '1'
const now = new Date(process.env.LIFEOS_V14_NOW!)
const businessDate = (instant: Date) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(instant)
const day = businessDate(now)
const yesterday = businessDate(new Date(now.valueOf() - 86_400_000))
const tomorrow = businessDate(new Date(now.valueOf() + 86_400_000))
const later = businessDate(new Date(now.valueOf() + 2 * 86_400_000))
const origin = 'http://127.0.0.1:4188'
const blocked = /^\/api\/(?:tasks$|v2\/(?:tasks|goals|plans|arrangements|task-templates)$|v2\/(?:goals\/[^/]+\/milestones|plans\/[^/]+\/phases)$)/u

async function login(request: APIRequestContext, username = 'f3-a') {
  const result = await request.post('/api/auth/login', {
    headers: { Origin: origin }, data: { username, password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true },
  })
  expect(result.status(), await result.text()).toBe(200)
  return { Authorization: 'Bearer ' + (await result.json()).access_token }
}

type Headers = Awaited<ReturnType<typeof login>>
async function get(request: APIRequestContext, path: string, headers: Headers) {
  const result = await request.get(path, { headers })
  expect(result.status(), await result.text()).toBe(200)
  return result.json()
}
const taskList = (request: APIRequestContext, headers: Headers) => get(request, '/api/v2/tasks', headers) as
  Promise<Array<{ id: string; title: string }>>
const panel = (page: Page, heading: string) =>
  page.locator('section').filter({ has: page.getByRole('heading', { name: heading, exact: true }) })
const taskUrl = (id: string) => '/tasks/' + id
const actionUrl = (id: string) => '/api/v2/tasks/' + id + '/actions'

async function confirmAction(page: Page, action?: 'complete' | 'reopen', undo = false) {
  if (action) await page.locator(`[data-action="${action}"]`).press('Enter')
  const dialog = page.getByRole('dialog')
  if (undo) await dialog.getByRole('checkbox', { name: /联动习惯/ }).check()
  const response = page.waitForResponse(res => new URL(res.url()).pathname.endsWith('/actions') && res.request().method() === 'POST')
  await dialog.getByRole('button', { name: '确认操作' }).press('Enter')
  const result = await response
  expect(result.status(), await result.text()).toBe(200)
  await expect(dialog).toBeHidden()
  return result.json()
}

if (process.env.LIFEOS_F3_WORKFLOW_FIXTURES === '1' && mode === 'core' && !defaultSnapshot) {
  test('same shared Task flows through Goal, both Phases, Dashboard, Habit, Daily Plan and History', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const writes: string[] = []
    const reads: string[] = []
    context.on('request', request => {
      const path = new URL(request.url()).pathname
      if (request.method() === 'POST' && blocked.test(path)) writes.push(path)
      if (request.method() === 'GET' && path.startsWith('/api/')) reads.push(path)
    })
    const tasks = await taskList(request, headers)
    const shared = tasks.find(row => row.title === '历史共享任务')!
    const habitPeer = tasks.find(row => row.title === '联动任务甲')!
    const goal = (await get(request, '/api/v2/goals', headers))[0]
    const plans = await get(request, '/api/v2/plans', headers)
    await page.goto('/goals/' + goal.id)
    await expect(page.getByTestId('progress-count')).toHaveText('0/1')
    for (const suffix of ['甲', '乙']) {
      await page.getByRole('link', { name: '长期计划' + suffix, exact: true }).click()
      await expect(page).toHaveURL(/\/long-term-plans\/[^/]+$/)
      const row = page.getByRole('listitem').filter({ has: page.getByRole('link', { name: shared.title }) })
      await expect(row).toContainText('联合阶段' + suffix)
      await row.getByRole('link', { name: shared.title }).click()
      await expect(page.locator('.detail[data-task-id]')).toHaveAttribute('data-task-id', shared.id)
      await page.getByRole('link', { name: '返回来源计划' }).click()
      await expect(page).toHaveURL(/\/long-term-plans\/[^/]+$/)
      await page.goto('/goals/' + goal.id)
    }

    await page.goto('/dashboard?date=' + day)
    const planned = page.getByRole('list', { name: '计划执行事项' })
    await expect(planned.getByRole('link', { name: shared.title, exact: true })).toHaveCount(1)
    await expect(planned.getByRole('link', { name: '仅到期事项' })).toHaveCount(0)
    await expect(page.getByRole('list', { name: '到期事项' }).getByRole('link', { name: '仅到期事项', exact: true })).toBeVisible()
    expect(reads).not.toContain('/api/tasks')
    const observer = await context.newPage()
    try {
      await observer.goto('/dashboard?date=' + day)
      await observer.getByText('打卡明细', { exact: true }).click()
      await expect(observer.getByRole('list', { name: '习惯完成明细' })).toContainText('联动习惯 · 未打卡')
      await page.getByRole('link', { name: '前往完成 ' + shared.title }).press('Enter')
      await expect(page.getByRole('dialog').getByRole('checkbox', { name: '联动习惯' })).toBeChecked()
      const first = await confirmAction(page)
      expect(first.habit_results[0].status).toBe('generated')
      await observer.bringToFront()
      await expect(observer.getByRole('list', { name: '习惯完成明细' })).toContainText('联动习惯 · 已打卡')
      await page.bringToFront()
    } finally { await observer.close() }

    await page.goto(taskUrl(habitPeer.id))
    const second = await confirmAction(page, 'complete')
    expect(second.habit_results[0].status).toBe('supported')
    await page.goto(taskUrl(shared.id))
    const reversed = await confirmAction(page, 'reopen', true)
    expect(reversed.habit_results[0].status).toBe('retained')
    const final = await confirmAction(page, 'complete')
    const summary = await get(request, '/api/v2/daily-summary?date=' + day, headers)
    await page.goto('/dashboard?date=' + day)
    await expect(page.getByTestId('dashboard-plan-completion')).toContainText(`${summary.task_plan.done} / ${summary.task_plan.total}`)
    await expect(page.getByTestId('dashboard-actual-completion')).toContainText(String(summary.actual_completion_count.value))
    await page.getByText('打卡明细', { exact: true }).click()
    await expect(page.getByRole('list', { name: '习惯完成明细' })).toContainText('联动习惯 · 已打卡')
    await page.goto('/plans?date=' + day)
    await expect(page.getByTestId('scheduled-completion')).toContainText(`${summary.task_plan.done}/${summary.task_plan.total}`)
    await page.goto('/history?date=' + day)
    await page.getByRole('button', { name: '查看当日详情' }).press('Enter')
    const history = page.getByRole('dialog')
    await expect(history.getByLabel('当日任务统计')).toContainText(`计划执行 ${summary.task_plan.done} / ${summary.task_plan.total}`)
    await expect(history.getByText('实际完成量：' + summary.actual_completion_count.value, { exact: true })).toBeVisible()
    expect(summary.completions.filter((event: { event_id: string }) => event.event_id === final.event_id)).toHaveLength(1)
    await page.goto('/goals/' + goal.id)
    await expect(page.getByTestId('progress-count')).toHaveText('1/1')
    await page.goto('/long-term-plans/' + plans[0].id)
    const relation = page.getByRole('listitem').filter({ has: page.getByRole('link', { name: shared.title }) })
    await relation.getByRole('button', { name: '解除关联' }).click()
    await expect(relation).toHaveCount(0)
    await page.goto('/long-term-plans/' + plans[1].id)
    await expect(page.getByRole('link', { name: shared.title })).toBeVisible()
    expect(writes).toEqual([])
  })

  test('Task detail performs confirmed soft delete, audit and restore; frozen snapshot survives final purge', async ({ page, context, request }) => {
    await page.setViewportSize({ width: 375, height: 812 })
    const headers = await login(context.request)
    const shared = (await taskList(request, headers)).find(row => row.title === '历史共享任务')!
    await page.goto(taskUrl(shared.id))
    const impact = page.waitForResponse(res => res.url().endsWith('/delete-impact'))
    await page.getByRole('button', { name: '删除任务', exact: true }).press('Enter')
    expect((await impact).status()).toBe(200)
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByLabel('引用详情')).toContainText('计划—任务关联')
    await expect(dialog.getByRole('button', { name: '最终回收', exact: true })).toHaveCount(0)
    await dialog.getByRole('button', { name: '移入回收站', exact: true }).press('Enter')
    const deletion = page.waitForResponse(res => res.request().method() === 'DELETE')
    await dialog.getByRole('button', { name: '确认移入回收站' }).press('Enter')
    expect((await deletion).status()).toBe(204)
    await expect(dialog.getByText('任务已移入回收站。')).toBeVisible()
    await dialog.getByRole('link', { name: '前往回收站' }).press('Enter')
    const deleted = page.getByRole('button', { name: '查看详情 · ' + shared.title })
    await deleted.press('Enter')
    await expect(dialog.getByRole('button', { name: '最终回收', exact: true })).toBeDisabled()
    await expect(dialog.getByLabel('回收限制')).toContainText('尚未满 30 天')
    await dialog.getByRole('button', { name: '恢复实体' }).press('Enter')
    await dialog.getByRole('button', { name: '确认恢复' }).press('Enter')
    await expect(dialog.getByText('已恢复原实体，ID 保持不变。')).toBeVisible()
    await dialog.getByRole('button', { name: '关闭详情' }).press('Enter')
    await expect(page.getByText('已删除的实体至少保留 30 天。', { exact: false })).toBeFocused()
    await page.goto(taskUrl(shared.id))
    await expect(page.locator('.detail[data-task-id]')).toHaveAttribute('data-task-id', shared.id)
    const events = await get(request, '/api/v2/history/events?start_date=' + day + '&end_date=' + day, headers)
    const deletedEvent = events.items.find((event: { event_type: string; subject_key: string }) =>
      event.subject_key === shared.id && event.event_type === 'task.soft-delete')
    expect(deletedEvent).toBeDefined()
    await page.goto('/history?date=' + day)
    await page.getByRole('button', { name: '查看审计时间线' }).press('Enter')
    await expect(page.locator(`[data-event-id="${deletedEvent.event_id}"]`)).toContainText('移入回收站')
    const before = await get(request, '/api/v3/history/snapshots/' + day, headers)
    await page.goto('/settings/recycle-bin')
    await page.getByRole('button', { name: '查看详情 · 引用阻塞任务' }).press('Enter')
    await expect(dialog.getByLabel('回收限制')).toContainText('仍有有效业务引用')
    await dialog.getByRole('button', { name: '关闭详情' }).press('Enter')
    await page.getByRole('button', { name: '查看详情 · 已改名的冻结源' }).press('Enter')
    await dialog.getByRole('button', { name: '最终回收', exact: true }).press('Enter')
    await dialog.getByRole('button', { name: '确认最终回收' }).press('Enter')
    await expect(dialog.getByText('最终回收已确认。')).toBeVisible()
    expect(await get(request, '/api/v3/history/snapshots/' + day, headers)).toEqual(before)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(375)

    const bin = await get(request, '/api/v2/recycle-bin', headers)
    const race = bin.find((row: { name: string }) => row.name === '竞争回收任务')
    const raceUrl = '/api/v2/recycle-bin/tasks/' + race.id
    const otherHeaders = await login(request)
    const [restore, purge] = await Promise.all([
      request.post(raceUrl + '/restore', { headers, data: { operation_id: randomUUID(), expected_revision: race.revision } }),
      request.post(raceUrl + '/purge', { headers: otherHeaders,
        data: { operation_id: randomUUID(), expected_revision: race.revision } }),
    ])
    expect([[204, 409], [404, 200]]).toContainEqual([restore.status(), purge.status()])
  })

  test('one occurrence retains its Task ID through generation, arrangement move and late completion', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const templates = await get(request, '/api/v2/task-templates', headers)
    const template = templates.find((row: { title: string }) => row.title === '联合周期实例')
    const occurrencesUrl = '/api/v2/task-templates/' + template.id + '/occurrences'
    const initial = (await get(request, occurrencesUrl, headers))[0]
    const before = await get(request, '/api/v2/daily-summary?date=' + yesterday, headers)
    expect(before.planned_tasks.map((row: { id: string }) => row.id)).toContain(initial.task_id)
    await page.goto('/plans?date=' + tomorrow)
    await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(tomorrow)
    const section = panel(page, '周期任务')
    await page.getByRole('button', { name: '查看周期模板' }).click()
    await chooseOption(section.getByLabel('周期模板'), template.title)
    const occurrence = section.getByRole('link', { name: '联合周期实例' })
    await expect(occurrence).toHaveAttribute('href', taskUrl(initial.task_id))
    await enterDate(section.getByLabel('生成起日'), yesterday)
    await enterDate(section.getByLabel('生成止日'), yesterday)
    const generator = page.waitForResponse(res => res.url().endsWith(occurrencesUrl) && res.request().method() === 'POST')
    await section.getByRole('button', { name: '生成该模板的执行' }).press('Enter')
    const generated = await generator
    expect(generated.status()).toBe(200)
    expect(await generated.json()).toMatchObject({ created_task_ids: [], occurrences: [{ task_id: initial.task_id }] })
    const list = page.getByRole('list', { name: '每日任务安排' })
    const templateDialog = page.getByRole('dialog', { name: '周期模板' })
    await templateDialog.getByRole('button', { name: /^关\s*闭$/ }).click()
    await expect(templateDialog).toBeHidden()
    await expect(list.locator(`[data-task-id="${initial.task_id}"]`)).toBeVisible()
    await page.getByRole('button', { name: '编辑安排 · 联合周期实例' }).press('Enter')
    const editor = page.getByRole('dialog')
    await enterDate(editor.getByLabel('安排日期（北京时间）'), later)
    await editor.getByRole('button', { name: '保存安排' }).press('Enter')
    await expect(editor).toBeHidden()
    await expect(list.locator(`[data-task-id="${initial.task_id}"]`)).toHaveCount(0)
    await selectWorkDate(page, later)
    await expect(list.locator(`[data-task-id="${initial.task_id}"]`)).toBeVisible()
    await list.getByRole('link', { name: '联合周期实例' }).press('Enter')
    await expect(page.locator('.detail[data-task-id]')).toHaveAttribute('data-task-id', initial.task_id)
    const completed = await confirmAction(page, 'complete')
    await page.getByRole('link', { name: '返回任务安排' }).press('Enter')
    await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(later)
    await expect(list.locator(`[data-task-id="${initial.task_id}"]`)).toHaveCount(0)
    await chooseOption(page.getByLabel('安排视图'), '任务 · 全部（含历史）')
    await expect(list.locator(`[data-task-id="${initial.task_id}"]`)).toContainText('已完成')
    await page.goto('/history?date=' + yesterday)
    await page.getByRole('button', { name: '查看当日详情' }).press('Enter')
    await expect(page.getByRole('dialog').locator(`[data-history-task="${initial.task_id}"]`)).toBeVisible()
    expect((await get(request, '/api/v2/daily-summary?date=' + yesterday, headers)).task_plan).toEqual(before.task_plan)
    const today = await get(request, '/api/v2/daily-summary?date=' + day, headers)
    expect(today.completions).toContainEqual(expect.objectContaining({
      event_id: completed.event_id, task_id: initial.task_id,
    }))
  })

  test('explicit replay uses the original payload and produces one server event', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const task = (await taskList(request, headers)).find(row => row.title === '显式重放任务')!
    const bodies: Array<{ operation_id: string }> = []
    await page.route('**' + actionUrl(task.id), async route => {
      bodies.push(route.request().postDataJSON())
      if (bodies.length === 1) await route.abort()
      else await route.continue()
    })
    await page.goto(taskUrl(task.id))
    await page.locator('[data-action="complete"]').press('Enter')
    const confirm = page.getByRole('dialog').getByRole('button', { name: '确认操作' })
    await expect(confirm).toBeEnabled()
    await confirm.press('Enter')
    const retry = page.getByRole('button', { name: '重试原操作' })
    await expect(retry).toBeVisible()
    expect(bodies).toHaveLength(1)
    await retry.press('Enter')
    await expect(page.getByTestId('task-status')).toHaveText('已完成')
    expect(bodies).toHaveLength(2)
    expect(bodies[1]).toEqual(bodies[0])
    const duplicate = await request.post(actionUrl(task.id), { headers, data: bodies[0] })
    expect(duplicate.status()).toBe(200)
    const { operation_id } = bodies[0]!
    expect((await duplicate.json()).event_id).toBe(operation_id)
    const events = await get(request, '/api/v2/history/events?start_date=' + day + '&end_date=' + day + '&event_type=task.complete', headers)
    expect(events.items.filter((event: { event_id: string }) => event.event_id === operation_id)).toHaveLength(1)
  })

  test('two tab intents survive reload independently, scope UI by Task and query only after account change', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const rows = await taskList(request, headers)
    const a = rows.find(row => row.title === '联动任务乙')!
    const b = rows.find(row => row.title === '仅到期事项')!
    const other = await context.newPage()
    const posted: Array<{ path: string; operation_id: string }> = []
    const lookedUp: string[] = []
    const allowedReceipts = new Set<string>()
    await context.route('**/api/v2/operations/*', async route => {
      const id = new URL(route.request().url()).pathname.split('/').at(-1)!
      lookedUp.push(id)
      if (allowedReceipts.has(id)) await route.continue()
      else await route.abort()
    })
    await context.route('**/api/v2/tasks/*/actions', async route => {
      const response = await route.fetch()
      expect(response.status(), await response.text()).toBe(200)
      posted.push({ path: new URL(route.request().url()).pathname, operation_id: route.request().postDataJSON().operation_id })
      await route.abort()
    })
    try {
      for (const [tab, task] of [[page, a], [other, b]] as const) {
        await tab.goto(taskUrl(task.id))
        await tab.locator('[data-action="complete"]').press('Enter')
        const confirm = tab.getByRole('dialog').getByRole('button', { name: '确认操作' })
        await expect(confirm).toBeEnabled()
        await confirm.press('Enter')
        await expect(tab.getByText('操作结果待核对', { exact: false })).toBeVisible()
      }
      expect(posted.map(item => item.path)).toEqual([actionUrl(a.id), actionUrl(b.id)])
      const nav = page.getByRole('navigation', { name: '主导航', exact: true })
      const hub = nav.getByRole('button', { name: '目标', exact: true })
      if (await hub.getAttribute('aria-expanded') === 'false') await hub.click()
      await nav.getByRole('navigation', { name: '目标二级导航' }).getByRole('link', { name: '任务', exact: true }).click()
      await page.getByRole('link', { name: b.title }).click()
      await expect(page.locator('.detail[data-task-id]')).toHaveAttribute('data-task-id', b.id)
      await expect(page.getByRole('button', { name: '查询收据' })).toHaveCount(0)
      await page.goto(taskUrl(a.id))
      await expect(page.getByRole('button', { name: '查询收据' })).toBeVisible()
      await expect(page.getByRole('button', { name: '重试原操作' })).toHaveCount(0)
      const secondId = posted[1]!.operation_id
      allowedReceipts.add(secondId)
      const recoveredOther = other.waitForResponse(res => res.url().endsWith(secondId))
      await other.reload()
      expect((await recoveredOther).status()).toBe(200)
      await expect(other.getByText('已核对原操作收据。')).toBeVisible()
      await other.close()
      const beforeSwitch = lookedUp.length
      await login(context.request, 'f3-b')
      await page.reload()
      await expect(page.getByRole('alert').filter({ hasText: '资源不存在' })).toBeVisible()
      expect(lookedUp).toHaveLength(beforeSwitch)
      await login(context.request)
      allowedReceipts.add(posted[0]!.operation_id)
      const recovered = page.waitForResponse(res => res.url().endsWith(posted[0]!.operation_id))
      await page.reload()
      expect((await recovered).status()).toBe(200)
      await expect(page.getByText('已核对原操作收据。')).toBeVisible()
      expect(posted).toHaveLength(2)
      const currentHeaders = await login(request)
      const events = await get(request, '/api/v2/history/events?start_date=' + day + '&end_date=' + day + '&event_type=task.complete', currentHeaders)
      for (const { operation_id } of posted) {
        expect(events.items.filter((event: { event_id: string }) => event.event_id === operation_id)).toHaveLength(1)
      }
    } finally { await other.close() }
  })
}

if (process.env.LIFEOS_F3_WORKFLOW_FIXTURES === '1' && mode === 'read' && !defaultSnapshot) {
  test('read Dashboard, direct Task and Recycle Bin show v14 data without F3 writes', async ({ page, context, request }) => {
    const headers = await login(context.request)
    for (const [date, title] of [[day, '今日独立日程'], [tomorrow, '明日独立日程']]) {
      const plan = await request.post('/api/plans', { headers, data: { date, title } })
      expect(plan.status(), await plan.text()).toBe(201)
    }
    const writes: string[] = []
    context.on('request', request => {
      const path = new URL(request.url()).pathname
      if (request.method() !== 'GET' && (path.startsWith('/api/v2/') || path === '/api/tasks')) writes.push(path)
    })
    await page.goto('/dashboard?date=' + day)
    await expect(page.getByTestId('dashboard-plan-completion')).toBeVisible()
    await expect(page.getByRole('link', { name: /^前往完成/ })).toHaveCount(0)
    await page.getByRole('link', { name: '历史共享任务' }).press('Enter')
    await expect(page.getByRole('heading', { name: '历史共享任务' })).toBeVisible()
    await expect(page.getByRole('button', { name: '删除任务' })).toHaveCount(0)
    await expect(page.locator('[data-action]')).toHaveCount(0)
    await page.goto('/plans?date=' + tomorrow)
    await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(tomorrow)
    await expect(page.getByText('明日独立日程', { exact: true })).toBeVisible()
    await expect(page.getByText('今日独立日程', { exact: true })).toHaveCount(0)
    await page.goto('/settings/recycle-bin')
    await expect(page.getByRole('button', { name: '查看详情 · 保留期任务' })).toBeVisible()
    expect(writes).toEqual([])
  })
}

if (process.env.LIFEOS_F3_WORKFLOW_FIXTURES === '1' && mode === 'core' && defaultSnapshot) {
  test('default v1 shows the real 406 for an existing v3 snapshot and never rewrites it', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const before = await get(request, '/api/v3/history/snapshots/' + yesterday, headers)
    expect(before.schema_version).toBe(3)
    const writes: string[] = []
    context.on('request', request => {
      if (request.method() === 'POST' && request.url().includes('/history/snapshots')) writes.push(request.url())
    })
    const incompatible = page.waitForResponse(res => new URL(res.url()).pathname === '/api/history/snapshots/' + yesterday)
    await page.goto('/history?date=' + yesterday)
    expect((await incompatible).status()).toBe(406)
    await expect(page.getByRole('button', { name: '快照需要新版客户端' })).toBeDisabled()
    expect(writes).toEqual([])
    expect(await get(request, '/api/v3/history/snapshots/' + yesterday, headers)).toEqual(before)
  })
}
