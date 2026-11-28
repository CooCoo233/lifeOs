import { chooseOption } from '../e2e/fixtures/interaction'
import { randomUUID } from 'node:crypto'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

const enabled = process.env.LIFEOS_F3_HISTORY_FIXTURES === '1'
const mode = process.env.VITE_LIFEOS_F3_MODE
const now = new Date(process.env.LIFEOS_V14_NOW!)
const day = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(now)
const yesterday = new Date(Date.parse(day + 'T00:00:00Z') - 86400000).toISOString().slice(0, 10)
const origin = 'http://127.0.0.1:4188'
const password = process.env.LIFEOS_V14_PASSWORD!

async function login(http: APIRequestContext, username = 'f3-a') {
  const res = await http.post('/api/auth/login', {
    headers: { Origin: origin }, data: { username, password, cookie_session: true },
  })
  expect(res.status(), await res.text()).toBe(200)
  return { Authorization: 'Bearer ' + (await res.json()).access_token }
}
async function get(http: APIRequestContext, path: string, headers: Record<string, string>) {
  const res = await http.get(path, { headers })
  expect(res.status(), await res.text()).toBe(200)
  return res.json()
}
async function details(page: Page, date: string) {
  await page.goto('/history?date=' + date)
  await page.getByRole('button', { name: '查看当日详情' }).press('Enter')
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('实时日历史')).toBeVisible()
  return dialog
}
const recyclePath = (id: string) => '/api/v2/recycle-bin/tasks/' + id
type BinRow = { id: string; name: string; revision: number }
const rowByName = (rows: BinRow[], name: string) => rows.find(row => row.name === name)!

if (enabled && mode === 'core') {
  test('a v3 snapshot with a real Habit opens after saving and reloading', async ({ context, page, request }) => {
    const username = 'snapshot-' + randomUUID().slice(0, 8)
    const registered = await request.post('/api/auth/register', {
      headers: { Origin: origin }, data: { username, nickname: '快照验收', password, confirm_password: password },
    })
    expect(registered.status(), await registered.text()).toBe(201)
    const headers = await login(context.request, username)
    const habit = await request.post('/api/habits', { headers, data: { name: '冻结习惯记录' } })
    expect(habit.status(), await habit.text()).toBe(201)
    await page.goto('/history?date=' + day)
    const saved = page.waitForResponse(res => new URL(res.url()).pathname === '/api/v3/history/snapshots'
      && res.request().method() === 'POST')
    await page.getByRole('button', { name: '保存快照', exact: true }).click()
    const response = await saved
    expect(response.status(), await response.text()).toBe(201)
    const snapshot = await response.json()
    expect(snapshot.record.habits).toHaveLength(1)
    expect(snapshot.daily_history.habits.items[0]).toMatchObject({ created_at_date: day })
    await page.reload()
    await page.getByRole('button', { name: '查看快照', exact: true }).click()
    await expect(page.getByRole('dialog').getByText('冻结习惯记录', { exact: false })).toBeVisible()
    expect(await get(request, '/api/v3/history/snapshots/' + day, headers)).toEqual(snapshot)
  })

  test('History reads dated server events, deduplicates plan paths and preserves historical unknowns', async ({ context, page, request, browser }) => {
    const headers = await login(context.request)
    const dialog = await details(page, day)
    const shared = dialog.locator('[data-history-task]').filter({ hasText: '历史共享任务' })
    await expect(shared).toHaveCount(1)
    await expect(shared).toContainText('长期计划甲')
    await expect(shared).toContainText('长期计划乙')
    await expect(dialog.getByRole('heading', { name: 'Task 安排记录' })).toBeVisible()
    const before = await get(request, '/api/v2/daily-summary?date=' + yesterday, headers)
    expect(before.task_plan).toMatchObject({ done: 0, total: 1 })
    const late = before.planned_tasks.find((item: { title: string }) => item.title === '昨日安排今天完成')
    expect(late).toBeDefined()
    const current = await get(request, '/api/v2/tasks/' + late.id, headers)
    const completed = await request.post('/api/v2/tasks/' + late.id + '/actions', {
      headers, data: { action: 'complete', operation_id: randomUUID(), expected_revision: current.revision, selected_habit_ids: [] },
    })
    expect(completed.status(), await completed.text()).toBe(200)
    const past = await details(page, yesterday)
    await expect(past.getByLabel('当日任务统计')).toContainText('计划执行 0 / 1')
    expect((await get(request, '/api/v2/daily-summary?date=' + yesterday, headers)).task_plan).toEqual(before.task_plan)
    const unknown = await details(page, '2024-01-01')
    await expect(unknown.getByText('该日期的计划与安排历史未知。')).toBeVisible()
    await expect(unknown.getByText('实际完成量：未知')).toBeVisible()
    await unknown.getByRole('button', { name: /^关\s*闭$/ }).press('Enter')

    await page.getByRole('button', { name: '查看审计时间线' }).press('Enter')
    await chooseOption(page.getByLabel('事件类型'), '任务完成')
    await page.getByRole('button', { name: '查询审计事件' }).press('Enter')
    const id = (await completed.json()).event_id
    const event = page.locator(`[data-event-id="${id}"]`)
    await expect(event).toHaveCount(1)
    await expect(event).toContainText(day)
    await event.getByText('事件上下文').click()
    await expect(event).not.toContainText(/refresh_token|access_token|password_hash|authorization/i)
    const other = await browser.newContext()
    try {
      const secondHeaders = await login(other.request, 'f3-b')
      const separate = await other.newPage()
      await separate.goto('/history?date=' + day)
      await separate.getByRole('button', { name: '查看审计时间线' }).click()
      await expect(separate.getByText('该区间未找到已记录事件。')).toBeVisible()
      expect((await get(request, '/api/v2/recycle-bin', secondHeaders))).toEqual([])
      const denied = await request.get('/api/v3/history/snapshots/' + day, { headers: secondHeaders })
      expect(denied.status()).toBe(404)
    } finally { await other.close() }
  })

  test('Recycle Bin retains IDs, exposes blockers, reconciles a lost purge receipt and preserves all frozen projections', async ({ context, page, request }) => {
    const headers = await login(context.request)
    await page.setViewportSize({ width: 375, height: 812 })
    const rows = await get(request, '/api/v2/recycle-bin', headers) as BinRow[]
    const young = rowByName(rows, '保留期任务')
    const blocked = rowByName(rows, '引用阻塞任务')
    const source = rowByName(rows, '已改名的冻结源')
    const snapshotPaths = ['/api/history/snapshots/', '/api/v2/history/snapshots/', '/api/v3/history/snapshots/']
    const frozen = await Promise.all(snapshotPaths.map(path => get(request, path + day, headers)))
    expect(frozen.map(row => row.schema_version)).toEqual([1, 2, 3])
    expect(JSON.stringify(frozen[2])).toContain('冻结原名')
    expect(JSON.stringify(frozen[2])).not.toContain('已改名的冻结源')
    const checkBlock = async (item: BinRow, reason: string) => {
      const res = await request.post(recyclePath(item.id) + '/purge', {
        headers, data: { operation_id: randomUUID(), expected_revision: item.revision },
      })
      expect(res.status()).toBe(409)
      expect((await res.json()).detail.blockers).toContain(reason)
    }
    await page.goto('/settings')
    await page.getByRole('link', { name: '打开回收站' }).click()
    const dialog = page.getByRole('dialog')
    const youngButton = page.getByRole('button', { name: '查看详情 · 保留期任务' })
    await youngButton.press('Enter')
    await expect(dialog.getByText('尚未满 30 天')).toBeVisible()
    await expect(dialog.getByRole('button', { name: '最终回收', exact: true })).toBeDisabled()
    await checkBlock(young, 'retention_period')
    await dialog.getByRole('button', { name: '关闭详情' }).press('Enter')
    await expect(youngButton).toBeFocused()
    await page.getByRole('button', { name: '查看详情 · 引用阻塞任务' }).press('Enter')
    await expect(dialog.getByText('仍有有效业务引用')).toBeVisible()
    await expect(dialog.getByLabel('引用详情')).toContainText('计划—任务关联')
    await expect(dialog.getByRole('button', { name: '最终回收', exact: true })).toBeDisabled()
    await checkBlock(blocked, 'business_references')
    await dialog.getByRole('button', { name: '恢复实体' }).press('Enter')
    await dialog.getByRole('button', { name: '确认恢复' }).press('Enter')
    await expect(dialog.getByText('已恢复原实体，ID 保持不变。')).toBeVisible()
    expect((await get(request, '/api/v2/tasks/' + blocked.id, headers)).id).toBe(blocked.id)
    await dialog.getByRole('button', { name: '关闭详情' }).press('Enter')
    await expect(page.getByRole('button', { name: '查看详情 · 引用阻塞任务' })).toHaveCount(0)

    await page.getByRole('button', { name: '查看详情 · 已改名的冻结源' }).press('Enter')
    let intent: unknown
    let writes = 0
    await page.route('**' + recyclePath(source.id) + '/purge', async route => {
      writes++
      intent = route.request().postDataJSON()
      const reply = await route.fetch()
      expect(reply.status()).toBe(200)
      await route.abort()
    })
    await dialog.getByRole('button', { name: '最终回收', exact: true }).press('Enter')
    expect(writes).toBe(0)
    await dialog.getByRole('button', { name: '确认最终回收' }).press('Enter')
    await expect(dialog.getByText('最终回收已确认。')).toBeVisible()
    expect(writes).toBe(1)
    const replay = await request.post(recyclePath(source.id) + '/purge', { headers, data: intent })
    expect(replay.status()).toBe(200)
    expect(await replay.json()).toMatchObject({ id: source.id, purged: true })
    expect((await request.get('/api/v2/tasks/' + source.id, { headers })).status()).toBe(404)
    expect(await Promise.all(snapshotPaths.map(path => get(request, path + day, headers)))).toEqual(frozen)
    await page.goto('/history?date=' + day)
    await page.getByRole('button', { name: '查看快照' }).click()
    await expect(page.getByRole('dialog').getByText('快照版本 v3')).toBeVisible()
    await expect(page.getByRole('dialog').getByText(/冻结原名/)).toBeVisible()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(375)
    const audit = await get(request, '/api/v2/history/events?start_date=' + day + '&end_date=' + day + '&event_type=entity.purge', headers)
    expect(audit.items.filter((item: { subject_key: string }) => item.subject_key === source.id)).toHaveLength(1)
  })

  for (const committed of [true, false]) {
    test(`restore survives reload with the original intent (committed: ${committed})`, async ({ context, page, request }) => {
      const headers = await login(context.request)
      const other = await login(request, 'f3-b')
      const title = '恢复刷新 ' + randomUUID().slice(0, 8)
      const created = await request.post('/api/v2/tasks', { headers, data: { title } })
      expect(created.status()).toBe(201)
      const { id } = await created.json()
      const task = '/api/v2/tasks/' + id
      expect((await request.delete(task, { headers })).status()).toBe(204)
      const revision = (await get(request, task + '/delete-impact', headers)).revision
      const path = recyclePath(id) + '/restore'
      const posts: { operation_id: string; expected_revision: number }[] = []
      await page.route('**' + path, async route => {
        posts.push(route.request().postDataJSON())
        if (posts.length > 1) return route.continue()
        if (committed) expect((await route.fetch()).status()).toBe(204)
        await route.abort()
      })
      const receipts: string[] = []
      await page.route('**/api/v2/operations/*', async route => {
        receipts.push(route.request().url())
        if (receipts.length === 1) await route.abort()
        else await route.continue()
      })
      await page.goto('/settings/recycle-bin')
      const item = page.getByRole('button', { name: '查看详情 · ' + title })
      await item.click()
      const dialog = page.getByRole('dialog')
      await dialog.getByRole('button', { name: '恢复实体' }).click()
      await dialog.getByRole('button', { name: '确认恢复' }).click()
      await expect(dialog.getByText('恢复结果待核对。')).toBeVisible()
      const original = posts[0]
      expect(original).toEqual({ operation_id: expect.stringMatching(/^[a-f0-9-]{36}$/), expected_revision: revision })
      const receipt = '/api/v2/operations/' + original.operation_id
      expect((await request.get(receipt, { headers: other })).status()).toBe(404)

      if (!committed) {
        // A different command restores the first deletion before the original request arrives.
        expect((await request.post(path, { headers, data: { ...original, operation_id: randomUUID() } })).status()).toBe(204)
      }
      expect((await request.delete(task, { headers })).status()).toBe(204)
      await page.reload()
      await expect(item).toBeVisible()
      await expect.poll(() => receipts.length).toBeGreaterThan(1)
      expect(receipts.every(url => url.endsWith(receipt))).toBe(true)
      if (committed) {
        await expect(page.getByText('存在未确认的操作。')).toHaveCount(0)
        expect((await request.post(path, { headers, data: original })).status()).toBe(204)
      } else {
        await page.getByRole('button', { name: '重试原操作' }).click()
        await expect(page.getByRole('alert').filter({ hasText: '删除版本已改变' })).toBeVisible()
        expect(posts).toEqual([original, original])
      }
      expect((await request.get(task, { headers })).status()).toBe(404)
      const current = await get(request, task + '/delete-impact', headers)
      expect(current.revision).toBeGreaterThan(revision)
      await expect(item).toBeVisible()
    })
  }

  test('true concurrent restore and purge permit one terminal outcome', async ({ context, page, request }) => {
    const headers = await login(context.request)
    const other = await login(request)
    const list = await get(request, '/api/v2/recycle-bin', headers)
    const race = rowByName(list, '竞争回收任务')
    await page.goto('/settings/recycle-bin')
    await page.getByRole('button', { name: '查看详情 · 竞争回收任务' }).click()
    await expect(page.getByRole('button', { name: '最终回收', exact: true })).toBeEnabled()
    const [restored, purged] = await Promise.all([
      request.post(recyclePath(race.id) + '/restore', { headers, data: { operation_id: randomUUID(), expected_revision: race.revision } }),
      request.post(recyclePath(race.id) + '/purge', { headers: other,
        data: { operation_id: randomUUID(), expected_revision: race.revision } }),
    ])
    const outcomes = [restored.status(), purged.status()]
    expect([[204, 409], [404, 200]]).toContainEqual(outcomes)
    const live = await request.get('/api/v2/tasks/' + race.id, { headers })
    expect(live.status()).toBe(purged.ok() ? 404 : 200)
    if (live.ok()) expect((await live.json()).id).toBe(race.id)
    await page.reload()
    await expect(page.getByRole('button', { name: '查看详情 · 竞争回收任务' })).toHaveCount(0)
  })

  test('frozen progress reads original values after rename and duplicate capture', async ({ context, page, request }) => {
    const headers = await login(context.request)
    const goals = await get(request, '/api/v2/goals', headers) as { id: string; name: string; revision: number }[]
    const goal = goals.find(item => item.name === '独立目标')!
    await page.goto('/goals/' + goal.id)
    await page.getByRole('link', { name: '查看冻结进度趋势' }).press('Enter')
    const save = page.getByRole('button', { name: '保存今日进度样本' })
    await save.press('Enter')
    await expect(page.getByLabel('冻结进度样本')).toContainText('独立目标')
    const patch = await request.patch('/api/v2/goals/' + goal.id, { headers,
      data: { expected_revision: goal.revision, name: '后来修改的目标' } })
    expect(patch.status()).toBe(200)
    await save.press('Enter')
    await expect(page.getByText('已读回今日的冻结进度记录。')).toBeVisible()
    await chooseOption(page.getByLabel('采样周期'), '周')
    await expect(page.getByLabel('冻结进度样本')).toContainText('独立目标')
    await expect(page.getByLabel('冻结进度样本')).not.toContainText('后来修改的目标')
  })
}

if (enabled && mode === 'read') {
  test('read mode keeps audit and recycle inspection and closes the new write controls', async ({ context, page }) => {
    await login(context.request)
    const writes: string[] = []
    context.on('request', req => {
      if (req.url().includes('/api/v2/') && ['POST', 'PUT', 'DELETE', 'PATCH'].includes(req.method())) writes.push(req.url())
    })
    await page.goto('/settings/recycle-bin')
    await page.getByRole('button', { name: '查看详情 · 已改名的冻结源' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByText(/最早可申请回收/)).toBeVisible()
    await expect(dialog.getByRole('button', { name: /恢复实体|最终回收/ })).toHaveCount(0)
    await page.goto('/history?date=' + day)
    await page.getByRole('button', { name: '查看审计时间线' }).click()
    await expect(page.getByRole('list', { name: '审计事件' })).toBeVisible()
    expect(writes).toEqual([])
  })
}
