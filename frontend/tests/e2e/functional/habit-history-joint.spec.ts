import { chooseOption, enterDate, openOptions } from '../fixtures/interaction'
import { execFile } from 'node:child_process'
import { readFile, rename, unlink, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { promisify } from 'node:util'
import type { APIRequestContext, APIResponse, Page, TestInfo } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import { account, appOrigin, backend, frontend, otherAccount, password, python, workDate } from '../fixtures/environment'
import { openScreen, navigateWorkspace } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

const h = apiRoutes.habits
const dir = process.env.LIFEOS_E2E_RUN_DIR!
const auth = (token: string) => ({ Authorization: 'Bearer ' + token })
const params = (start: string, end = start) => ({ start_date: start, end_date: end })
const control = async (action: string, id?: string) => JSON.parse((await promisify(execFile)(
  python, ['-B', join(frontend, 'tests/e2e/fixtures/b1d_database.py'), action, ...(id ? [id] : [])],
  { cwd: backend },
)).stdout || '{}')
const evidence = (info: TestInfo, name: string, data: unknown) =>
  info.attach(name, { body: JSON.stringify(data, null, 2), contentType: 'application/json' })

async function tick(iso: string, page?: Page) {
  await writeFile(join(dir, 'b1d-tick.next'), iso, 'ascii')
  await rename(join(dir, 'b1d-tick.next'), join(dir, 'b1d-tick'))
  if (page) await page.clock.setFixedTime(new Date(iso))
}
async function resetTick() {
  await unlink(join(dir, 'b1d-tick')).catch((error: NodeJS.ErrnoException) => {
    if (error.code !== 'ENOENT') throw error
  })
}
async function json(response: APIResponse, status: number) {
  expect(response.status(), new URL(response.url()).pathname).toBe(status)
  return response.json()
}
async function token(request: APIRequestContext, username: string) {
  return auth((await json(await request.post(apiRoutes.auth.login, { data: { username, password } }), 200)).access_token)
}
async function login(page: Page, username: string) {
  await page.goto('/login')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dialog.getByLabel('账号', { exact: true }).fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  const response = page.waitForResponse((r) => r.url() === appOrigin + apiRoutes.auth.login)
  await dialog.getByRole('button', { name: /^登\s*录$/ }).click()
  expect((await response).status()).toBe(200)
  await expect(page).toHaveURL(/\/dashboard$/)
}

test('真实 HTTP：版本、逐日加权、周分段、补记审计、归档恢复和跨账号边界', async ({ request, testToken }, info) => {
  const a = auth(testToken), b = await token(request, otherAccount)
  const monday = '2024-12-02', tuesday = '2024-12-03', wednesday = '2024-12-04', thursday = '2024-12-05'
  const create = (headers: typeof a, data: object) => request.post(h.list, { headers, data }).then((r) => json(r, 201))
  const stats = (start: string, end = start) => request.get(h.stats, { headers: b, params: params(start, end) }).then((r) => json(r, 200))
  const revisionOf = async (id: string, date: string, headers: typeof b) => {
    const rows = await (await request.get(h.checkins, { headers, params: { start_date: date, end_date: date, include_incomplete: true } })).json()
    const row = Array.isArray(rows) ? rows.find((item: { habitId: string }) => item.habitId === id) : undefined
    return typeof row?.revision === 'number' ? row.revision : 0
  }
  const set = async (id: string, date: string, completed: boolean) =>
    request.put(h.checkin(id, date), { headers: b, params: { include_audit: true }, data: { completed, expected_revision: await revisionOf(id, date, b) } })
  const readRule = (id: string, date: string) => request.get(h.rule(id), { headers: b, params: { date } }).then((r) => json(r, 200))
  try {
    await tick('2024-12-02T15:59:00Z')
    expect((await stats('2024-12-01')).completion).toEqual({ done: 0, total: 0, rate: null })
    const daily = await create(b, { name: '联合每日原名', note: '联合原备注' })
    const weekly = await create(b, { name: '联合每周跑步', frequency_kind: 'weekly', weekly_target: 3 })
    expect(daily.createdAt).toBe(monday)
    const old = await readRule(daily.id, monday)
    expect(old).toMatchObject({ name: '联合每日原名', note: '联合原备注', effective_from: monday, frequency_kind: 'daily' })
    const first = await json(await set(daily.id, monday, true), 200)
    expect(first.date).toBe(monday)
    expect(Date.parse(first.created_at)).toBe(Date.parse('2024-12-02T15:59:00Z'))
    await json(await set(weekly.id, monday, true), 200)
    expect((await set(daily.id, tuesday, true)).status()).toBe(422)
    expect((await set(daily.id, '2024-12-01', true)).status()).toBe(422)

    await tick('2024-12-02T16:01:00Z') // Tuesday 00:01 in Shanghai
    expect(await json(await set(daily.id, monday, true), 200)).toEqual(first)
    const cancelled = await json(await set(daily.id, monday, false), 200)
    expect(cancelled).toMatchObject({ date: monday, created_at: first.created_at, completed: false })
    expect(Date.parse(cancelled.updated_at)).toBe(Date.parse('2024-12-02T16:01:00Z'))
    expect((await control('read', daily.id)).habit_checkins[0].completed).toBe(0)
    await tick('2024-12-02T16:02:00Z')
    expect(await json(await set(daily.id, monday, false), 200)).toEqual(cancelled)
    const restoredCheck = await json(await set(daily.id, monday, true), 200)
    expect(restoredCheck.created_at).toBe(first.created_at)
    expect(restoredCheck.updated_at).not.toBe(cancelled.updated_at)
    const extra = []
    for (let i = 0; i < 3; i++) extra.push(await create(b, { name: '联合加权 ' + i }))
    const weighted = await stats(monday, tuesday)
    expect(weighted.days.map((d: { completion: unknown }) => d.completion)).toEqual([
      { done: 1, total: 1, rate: 100 }, { done: 0, total: 4, rate: 0 },
    ])
    expect(weighted.completion).toEqual({ done: 1, total: 5, rate: 20 })
    expect((await stats('2024-12-01')).completion.total).toBe(0)
    const scheduled = await json(await request.post(h.rules(daily.id), { headers: b,
      data: { name: '联合每日新名', note: '预约备注', frequency_kind: 'weekly', weekly_target: 4 } }), 201)
    expect(scheduled.effective_from).toBe(wednesday)
    expect((await request.post(h.rules(daily.id), { headers: b, data: { effective_from: wednesday, name: '冲突' } })).status()).toBe(409)
    const changed = await json(await request.patch(h.scheduledRule(daily.id, wednesday), { headers: b, data: { note: '修改预约备注' } }), 200)
    expect(changed.created_at).toBe(scheduled.created_at)
    expect(await readRule(daily.id, monday)).toEqual(old)
    expect(await readRule(daily.id, wednesday)).toMatchObject({ name: '联合每日新名', note: '修改预约备注', frequency_kind: 'weekly' })
    expect(await stats(monday, tuesday)).toEqual(weighted)

    const paused = await json(await request.post(h.rules(extra[0].id), { headers: b, data: { status: 'paused' } }), 201)
    expect(paused.effective_from).toBe(wednesday)
    await json(await request.post(h.rules(weekly.id), { headers: b, data: { effective_from: thursday, weekly_target: 2 } }), 201)
    await tick('2024-12-04T02:00:00Z')
    await json(await set(weekly.id, wednesday, true), 200)
    await json(await set(weekly.id, monday, true), 200)
    expect((await set(extra[0].id, wednesday, true)).status()).toBe(422)
    expect((await stats(wednesday)).completion.total).toBe(2)
    const week = (await json(await request.get(h.weekly, { headers: b, params: params(wednesday) }), 200))
      .filter((row: { habit_id: string }) => row.habit_id === weekly.id)
    expect(week).toMatchObject([
      { week_start: monday, start_date: monday, end_date: wednesday, target: 3, done: 2, completed_dates: [monday, wednesday], partial: true },
      { week_start: monday, start_date: thursday, end_date: '2024-12-08', target: 2, done: 0, partial: true },
    ])
    const ownPlan = await json(await request.post(apiRoutes.plans.list, { headers: b,
      data: { date: monday, title: '归档习惯后仍保留计划' } }), 201)
    const link = h.plan(daily.id, ownPlan.id)
    for (let i = 0; i < 2; i++) expect((await request.put(link, { headers: b })).status()).toBe(204)
    await json(await request.post(h.transition(daily.id, 'archive'), { headers: b, data: {} }), 201)
    await tick('2024-12-05T02:00:00Z')
    expect((await readRule(daily.id, thursday)).status).toBe('archived')
    expect(await json(await request.get(h.plans(daily.id), { headers: b }), 200)).toEqual([ownPlan.id])
    const keptPlans = await json(await request.get(apiRoutes.plans.list, { headers: b, params: params(monday) }), 200)
    expect(keptPlans).toContainEqual(ownPlan)
    expect((await set(daily.id, thursday, true)).status()).toBe(422)
    await json(await set(daily.id, tuesday, true), 200)
    // 当前契约：删除生效习惯进入回收站并返回 204。随后从回收站恢复，才能继续归档恢复。
    expect((await request.delete(h.detail(daily.id), { headers: b })).status()).toBe(204)
    const recycled = await (await request.get('/api/v2/recycle-bin', { headers: b })).json()
    const trashed = recycled.find((row: { id?: string; key?: string }) => (row.id ?? row.key) === daily.id)
    expect(trashed).toBeTruthy()
    expect((await request.post(`/api/v2/recycle-bin/habits/${daily.id}/restore`, {
      headers: b,
      data: { operation_id: crypto.randomUUID(), expected_revision: trashed.revision },
    })).status()).toBe(204)
    await json(await request.post(h.transition(daily.id, 'restore'), { headers: b, data: {} }), 201)
    await tick('2024-12-06T02:00:00Z')
    const after = await json(await set(daily.id, '2024-12-06', true), 200)
    expect(after.completed).toBe(true)
    expect((await readRule(daily.id, thursday)).status).toBe('archived')
    const plan = await json(await request.post(apiRoutes.plans.list, { headers: a, data: { date: monday, title: '验收他人计划' } }), 201)
    const isolation = await Promise.all([
      request.get(h.detail(daily.id), { headers: a }),
      request.get(h.rule(daily.id), { headers: a, params: { date: monday } }),
      request.post(h.rules(daily.id), { headers: a, data: { name: '不得写入' } }),
      request.post(h.transition(daily.id, 'archive'), { headers: a, data: {} }),
      request.put(h.checkin(daily.id, monday), { headers: a, data: { completed: false, expected_revision: 0 } }),
      request.put(h.plan(daily.id, plan.id), { headers: b }),
      request.get(h.stats, { params: params(monday) }),
    ])
    expect(isolation.map(r => r.status())).toEqual([404, 404, 404, 404, 404, 404, 401])
    const beforePlanDelete = await control('read', daily.id)
    expect(beforePlanDelete.habit_plan_links).toHaveLength(1)
    expect((await request.delete(apiRoutes.plans.detail(ownPlan.id), { headers: b })).status()).toBe(204)
    expect(await json(await request.get(h.plans(daily.id), { headers: b }), 200)).toEqual([])
    expect(await json(await request.get(h.detail(daily.id), { headers: b }), 200)).toMatchObject({ id: daily.id })
    const audits = await json(await request.get(h.checkins, { headers: a,
      params: { ...params(monday, '2024-12-06'), include_incomplete: true } }), 200)
    expect(audits.some((row: { habitId: string }) => row.habitId === daily.id)).toBe(false)
    const persisted = await control('read', daily.id)
    expect(persisted).toMatchObject({ integrity: 'ok', fk: 0 })
    expect(persisted.habit_rule_versions).toHaveLength(4)
    expect(persisted.habit_checkins).toHaveLength(3)
    expect(persisted.habit_checkins).toEqual(beforePlanDelete.habit_checkins)
    expect(persisted.habit_rule_versions).toEqual(beforePlanDelete.habit_rule_versions)
    await evidence(info, 'HTTP and database evidence', { weighted, first, cancelled, restoredCheck, week,
      isolation: isolation.map(r => r.status()), persisted })
  } finally { await resetTick() }
})

test('真实 Chromium：登录、预约 PATCH、历史 v1 快照、解除绑定、切号及 SQL 核对', async ({ page, request, testToken }, info) => {
  const headers = auth(testToken)
  const detail = () => page.getByRole('dialog', { name: '习惯管理' })
  const close = () => detail().getByRole('button', { name: '关闭', exact: true }).last().click()
  const data = await json(await request.get(h.list, { headers }), 200)
  const habit = data.find((item: { name: string }) => item.name === '晨间阅读')
  await control('snapshot')
  const old = await json(await request.get(apiRoutes.history.snapshot(workDate), { headers }), 200)
  expect(old.schema_version).toBe(1)
  const problems: { message: string; url?: string }[] = []
  page.on('pageerror', error => problems.push({ message: error.message }))
  page.on('console', message => {
    if (message.type() === 'error') problems.push({ message: message.text(), url: message.location().url })
  })
  const requests: Array<{ method: string; url: string; status: number }> = []
  page.on('response', response => {
    if (new URL(response.url()).pathname.startsWith('/api/'))
      requests.push({ method: response.request().method(), url: response.url(), status: response.status() })
  })
  await login(page, account)
  await navigateWorkspace(page, 'habits')
  await page.getByRole('button', { name: '编辑 晨间阅读' }).click()
  await page.locator('summary').filter({ hasText: '高级设置' }).click()
  await page.getByLabel('习惯名称', { exact: true }).fill('联合预约新名')
  await page.getByLabel('备注（可选）').fill('预约第一稿')
  await enterDate(page.getByLabel('生效日期（北京时间）'), '2024-11-19')
  await page.getByRole('button', { name: '保存' }).click()
  await expect(page.getByText('已预约 2024-11-19')).toBeVisible()
  await page.getByRole('button', { name: '管理 晨间阅读' }).click()
  await detail().getByRole('button', { name: '修改预约规则' }).click()
  await page.getByLabel('备注（可选）').fill('预约第二稿')
  await page.getByRole('button', { name: '保存' }).click()
  await expect(page.getByRole('button', { name: '管理 晨间阅读' })).toBeEnabled()
  if (await detail().count()) await close()
  const expected = await json(await request.get(h.rules(habit.id), { headers }), 200)
  expect(expected.at(-1)).toMatchObject({ name: '联合预约新名', note: '预约第二稿', effective_from: '2024-11-19' })
  expect(expected[0].name).toBe('晨间阅读')
  const before = await control('read', habit.id)
  await page.getByRole('button', { name: '管理 晨间阅读' }).click()
  await chooseOption(detail().getByLabel('新增计划关联'), workDate + ' · 阅读资料')
  await detail().getByRole('button', { name: '添加关联' }).click()
  await expect(detail().getByText('阅读资料 · 查看计划详情')).toBeVisible()
  const linked = await control('read', habit.id)
  expect(linked.habit_plan_links).toHaveLength(1)
  await detail().getByRole('button', { name: '解除关联' }).click()
  await expect(detail().getByText('尚未关联计划，不关联也完全没关系。')).toBeVisible()
  const unlinked = await control('read', habit.id)
  expect(unlinked.habit_plan_links).toHaveLength(0)
  expect(unlinked.habit_checkins).toEqual(before.habit_checkins)
  await close()
  const check = page.getByRole('button', { name: '打卡 晨间阅读' })
  await expect(check).toBeEnabled()
  const wasChecked = (await check.getAttribute('aria-pressed')) === 'true'
  const changedCheck = page.waitForResponse(r => r.request().method() === 'PUT' && r.url().includes(h.checkin(habit.id, workDate)))
  await check.click()
  expect((await changedCheck).status()).toBe(200)
  await expect(check).toHaveAttribute('aria-pressed', String(!wasChecked))
  await navigateWorkspace(page, 'history')
  await page.getByRole('button', { name: '查看快照', exact: true }).click()
  const frozen = page.getByRole('dialog', { name: /^历史快照/ })
  await expect(frozen.getByText('旧版冻结阅读', { exact: true })).toBeVisible()
  await info.attach('v1 frozen snapshot', { body: await page.screenshot(), contentType: 'image/png' })
  await frozen.getByRole('button', { name: /^关\s*闭$/ }).click()
  await expect(frozen).not.toBeVisible()
  await page.getByRole('button', { name: '查看当日详情' }).click()
  const live = page.getByRole('dialog', { name: /^当日详情/ })
  await expect(live.getByText('晨间阅读', { exact: true }).first()).toBeVisible()
  await expect(live.getByText('旧版冻结阅读')).toHaveCount(0)
  await info.attach('live history', { body: await page.screenshot(), contentType: 'image/png' })
  expect(await json(await request.get(apiRoutes.history.snapshot(workDate), { headers }), 200)).toEqual(old)
  await live.getByRole('button', { name: /^关\s*闭$/ }).click()
  await expect(live).not.toBeVisible()
  await navigateWorkspace(page, 'settings')
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  const logout = page.waitForResponse('**/api/auth/logout')
  await page.getByRole('dialog', { name: '退出登录' }).getByRole('button', { name: '确认退出' }).click()
  expect((await logout).status()).toBe(204)
  await login(page, otherAccount)
  const isolatedList = page.waitForResponse(r => r.request().method() === 'GET' && new URL(r.url()).pathname === h.list)
  await page.goto('/habits')
  await expect(page.getByRole('region', { name: '习惯清单' })).toBeVisible()
  expect(await json(await isolatedList, 200)).toEqual([])
  await expect(page.getByRole('button', { name: '管理 晨间阅读' })).toHaveCount(0)
  expect(requests.every(row => new URL(row.url).origin === appOrigin)).toBe(true)
  expect(requests.filter(row => row.method === 'PATCH' && row.url.includes('/rules/')).map(r => r.status)).toEqual([200])
  const expectedAnonymousRefresh = (url?: string) => url === appOrigin + apiRoutes.auth.refresh &&
    requests.some(r => r.url === url && r.method === 'POST' && r.status === 401)
  expect(problems.filter(p => !(expectedAnonymousRefresh(p.url) && /\b401\b/.test(p.message)))).toEqual([])
  expect(requests.filter(r => r.status >= 400 &&
    !(r.status === 401 && expectedAnonymousRefresh(r.url)))).toEqual([])
  await evidence(info, 'browser network and persisted rules', { requests, before, linked, unlinked, frozen: old, problems })
})

test('隔离量测：History 规则扇出和计划管理实际 SQL、请求数量及耗时', async ({ signedIn: page }, info) => {
  await control('perf')
  const sample = await control('read')
  const sqlPath = join(dir, 'b1d-sql.jsonl')
  const measure = async (fn: () => Promise<void>) => {
    const before = (await readFile(sqlPath, 'utf8')).length
    const entries: Array<{ path: string; ms: number; status: number }> = []
    const onResponse = (response: import('@playwright/test').Response) => {
      const u = new URL(response.url())
      if (u.pathname.startsWith('/api/')) entries.push({ path: u.pathname + u.search, ms: response.request().timing().responseStart, status: response.status() })
    }
    page.on('response', onResponse)
    const started = performance.now()
    await fn()
    const elapsed = Math.round(performance.now() - started)
    page.off('response', onResponse)
    const sql = (await readFile(sqlPath, 'utf8')).slice(before).trim().split('\n').filter(Boolean)
      .map(line => JSON.parse(line) as { path: string; method: string; status: number; sql: number; ms: number })
    return { elapsed, entries, sql }
  }
  await openScreen(page, 'history')
  const historical = await measure(async () => {
    await page.getByRole('button', { name: '查看当日详情' }).click()
    const live = page.getByRole('dialog', { name: /^当日详情/ })
    await expect(live.getByRole('region', { name: '历史习惯及打卡记录' }).getByText('验收样本 23', { exact: true })).toBeVisible()
  })
  await page.keyboard.press('Escape')
  const live = page.getByRole('dialog', { name: /^当日详情/ })
  if (await live.isVisible()) await live.getByRole('button', { name: 'Close' }).click()
  await navigateWorkspace(page, 'habits')
  const catalog = await measure(async () => {
    await page.getByRole('button', { name: '管理 晨间阅读' }).click()
    const dialog = page.getByRole('dialog', { name: '习惯管理' })
    const options = await openOptions(dialog.getByRole('combobox', { name: '新增计划关联' }))
    await expect(options.locator('.ant-select-item-option-content')).toHaveCount(sample.counts.plans + 1)
  })
  const groups = (rows: typeof historical.sql) => ({
    requests: rows.length, sql: rows.reduce((n, r) => n + r.sql, 0),
    timings: rows.map(r => r.ms).sort((a, b) => a - b),
  })
  const report = { sample, historical, catalog, summary: {
    rules: groups(historical.sql.filter(r => r.path.endsWith('/rule'))),
    catalog: groups(catalog.sql.filter(r => r.path === '/api/plans')),
  } }
  await evidence(info, 'B1-D performance measurements', report)
  console.log('B1D_PERF', JSON.stringify({ summary: report.summary, historyMs: historical.elapsed,
    catalogMs: catalog.elapsed, counts: sample.counts, planRequests: catalog.entries.filter(r => r.path.startsWith('/api/plans?')) }))
  expect(report.summary.rules.requests).toBeGreaterThanOrEqual(24)
  expect(report.summary.catalog.requests).toBeGreaterThanOrEqual(1)
})

test('北京时间周日 23:59 至周一 00:01：服务端正确，浏览器业务日不依赖本地时区', async ({ browser, request, testToken }, info) => {
  const ctx = await browser.newContext({ baseURL: appOrigin, timezoneId: 'America/Los_Angeles', locale: 'zh-CN' })
  const page = await ctx.newPage()
  const headers = auth(testToken), sunday = '2024-11-17', monday = '2024-11-18'
  try {
    await tick('2024-11-17T15:59:00Z', page)
    await login(page, account)
    const runner = await json(await request.post(h.list, { headers, data: {
      name: '跨午夜联合', frequency_kind: 'weekly', weekly_target: 3,
    } }), 201)
    await json(await request.post(h.rules(runner.id), { headers, data: { name: '周一新名称' } }), 201)
    const before = await json(await request.put(h.checkin(runner.id, sunday), {
      headers, params: { include_audit: true }, data: { completed: true, expected_revision: 0 },
    }), 200)
    expect(Date.parse(before.created_at)).toBe(Date.parse('2024-11-17T15:59:00Z'))
    expect((await request.put(h.checkin(runner.id, monday), { headers, data: { completed: true, expected_revision: 0 } })).status()).toBe(422)
    await tick('2024-11-17T16:01:00Z', page)
    const after = await json(await request.put(h.checkin(runner.id, monday), {
      headers, params: { include_audit: true }, data: { completed: true, expected_revision: 0 },
    }), 200)
    expect(Date.parse(after.created_at)).toBe(Date.parse('2024-11-17T16:01:00Z'))
    const weeks = (await json(await request.get(h.weekly, { headers, params: params(sunday, monday) }), 200))
      .filter((row: { habit_id: string }) => row.habit_id === runner.id)
    expect(weeks).toMatchObject([{ week_start: '2024-11-11', done: 1, target: 3 }, { week_start: monday, done: 1, target: 3 }])
    await page.reload()
    await expect(page).toHaveURL(/\/dashboard$/)
    const field = page.getByLabel('当前工作日期', { exact: true })
    const observed = await field.inputValue()
    const persisted = await control('read', runner.id)
    await evidence(info, 'midnight HTTP, database and observed UI day', { before, after, weeks, persisted, observed, expected: monday })
    await info.attach('timezone date display', { body: await page.screenshot(), contentType: 'image/png' })
    expect(observed, '北京时间已是周一 00:01，海外浏览器仍必须默认查询北京时间周一').toBe(monday)
  } finally { await resetTick(); await ctx.close() }
})
