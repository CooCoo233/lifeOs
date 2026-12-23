import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { dropCommittedResponse } from '../e2e/fixtures/writeFaults'
import { randomUUID } from 'node:crypto'
import { chooseOption, enterDate } from '../e2e/fixtures/interaction'

const mode = process.env.VITE_LIFEOS_F3_MODE
const selected = process.env.LIFEOS_PLANNING_CASE
const origin = 'http://127.0.0.1:4188'
const uuidV4 = /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/

async function login(request: APIRequestContext, username = 'f3-a') {
  const response = await request.post('/api/auth/login', { headers: { Origin: origin }, data: {
    username, password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true,
  } })
  expect(response.status()).toBe(200)
  return { Authorization: 'Bearer ' + (await response.json()).access_token }
}

async function open(page: Page, title: string, entry = title) {
  // 目标页同时有顶栏新建菜单和正文新建按钮，两者可访问名都是「新建目标」。
  // 顶栏按钮打开的是菜单，正文按钮才直接打开创建表单。限定 main，不用序号压掉 strict mode。
  const button = entry === '新建目标'
    ? page.getByRole('main').getByRole('button', { name: entry, exact: true })
    : page.getByRole('button', { name: entry, exact: true })
  await button.click()
  const form = page.getByRole('dialog', { name: title, exact: true })
  await expect(form).toBeVisible()
  return form
}

const matches = (url: string, endpoint: string) => new URL(url).pathname === endpoint

async function seed(request: APIRequestContext, headers: Record<string, string>, path: string, data: object) {
  const response = await request.post(path, { headers: { ...headers, 'Idempotency-Key': randomUUID() }, data })
  expect(response.status(), await response.text()).toBe(201)
  return response.json() as Promise<{ id: string; revision: number }>
}

async function archive(request: APIRequestContext, headers: Record<string, string>, path: string, revision: number) {
  const response = await request.post(path + '/actions', { headers, data: {
    operation_id: randomUUID(), expected_revision: revision, action: 'archive',
  } })
  expect(response.status(), await response.text()).toBe(200)
}

function trackWrites(page: Page, endpoint: string) {
  const attempts: Array<{ key: string | undefined; body: unknown }> = []
  page.on('request', request => {
    if (matches(request.url(), endpoint) && request.method() === 'POST') {
      attempts.push({ key: request.headers()['idempotency-key'], body: request.postDataJSON() })
    }
  })
  return attempts
}

async function loseCreation(page: Page, endpoint: string) {
  const created = { id: '', key: '', default_phase_id: null as string | null, checks: 0 }
  await dropCommittedResponse(page, '**' + endpoint, 'POST', 201, async (response, key) => {
    expect(response.headers()['idempotency-status']).toBe('created')
    expect(key).toMatch(uuidV4)
    created.key = key!
    const row = await response.json()
    created.id = row.id
    created.default_phase_id = row.default_phase_id ?? null
  })
  await page.route('**/api/v2/create-operations/**', async route => {
    expect(matches(route.request().url(), '/api/v2/create-operations/' + created.key)).toBe(true)
    if (++created.checks === 1) await route.abort()
    else await route.continue()
  })
  return created
}

if (mode === 'core' && (!selected || selected === 'goal')) {
  test('goal title validation, single UUIDv4 write, default date and detail persistence', async ({ page, context, request }, info) => {
    const headers = await login(context.request)
    const endpoint = '/api/v2/goals'
    const writes = trackWrites(page, endpoint)
    await page.goto('/goals')
    const form = await open(page, '新建目标')
    const name = form.getByRole('textbox', { name: '目标名称' })
    await name.press('Enter')
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    expect(writes).toHaveLength(0)
    await info.attach('目标必填校验', { body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png' })
    await form.getByRole('button', { name: '更多设置', exact: true }).click()
    await expect(form.getByLabel('开始日期', { exact: true })).toHaveValue('')
    await info.attach('目标更多设置', { body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png' })
    await name.fill('仅填写目标名称')
    const sent = page.waitForResponse(response => matches(response.url(), endpoint) && response.request().method() === 'POST')
    await form.getByRole('button', { name: '创建目标', exact: true }).dblclick()
    const response = await sent
    expect(response.status()).toBe(201)
    const row = await response.json()
    expect(writes).toEqual([{ key: expect.stringMatching(uuidV4), body: { name: '仅填写目标名称' } }])
    expect(row).toMatchObject({ time_type: 'long', start_date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) })
    await expect(page).toHaveURL(new RegExp('/goals/' + row.id + '\\b'))
    await expect(page.getByRole('heading', { name: '仅填写目标名称', exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: '仅填写目标名称', exact: true })).toBeVisible()
    expect((await request.get(endpoint + '/' + row.id, { headers })).status()).toBe(200)
  })

  test('goal lost success resolves after refresh using the original receipt and no repeat POST', async ({ page, context }) => {
    await login(context.request)
    const endpoint = '/api/v2/goals'
    const writes = trackWrites(page, endpoint)
    const created = await loseCreation(page, endpoint)
    await page.goto('/goals')
    let form = await open(page, '新建目标')
    await form.getByRole('textbox', { name: '目标名称' }).fill('查询创建目标原收据')
    await form.getByRole('button', { name: '创建目标', exact: true }).click()
    await expect(form.getByRole('button', { name: '查询本次创建' })).toBeVisible()
    await expect(form.getByRole('textbox', { name: '目标名称' })).toHaveValue('查询创建目标原收据')
    await page.reload()
    form = await open(page, '新建目标')
    await form.getByRole('button', { name: '查询本次创建' }).click()
    await expect(page).toHaveURL(new RegExp('/goals/' + created.id + '\\b'))
    await expect(page.getByRole('heading', { name: '查询创建目标原收据', exact: true })).toBeVisible()
    expect(writes.map(row => row.key)).toEqual([created.key])
    expect(created.checks).toBe(2)
  })

  test('goal only repeats a missing write with the original key and unchanged input', async ({ page, context }, info) => {
    await login(context.request)
    const endpoint = '/api/v2/goals'
    const attempts = trackWrites(page, endpoint)
    await page.route('**' + endpoint, async route => {
      if (route.request().method() === 'POST' && attempts.length === 1) await route.abort('timedout')
      else await route.continue()
    })
    let receiptChecks = 0
    page.on('request', request => {
      if (request.method() === 'GET' && matches(request.url(), '/api/v2/create-operations/' + attempts[0]?.key)) receiptChecks += 1
    })
    await page.goto('/goals')
    const form = await open(page, '新建目标')
    const name = form.getByRole('textbox', { name: '目标名称' })
    await name.fill('显式重试原目标')
    await form.getByRole('button', { name: '创建目标', exact: true }).click()
    const check = form.getByRole('button', { name: '查询本次创建' })
    await expect(check).toBeVisible()
    await expect(form.getByRole('button', { name: '创建目标', exact: true })).toBeDisabled()
    expect(receiptChecks).toBe(1)
    await info.attach('创建结果待核对', { body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png' })
    await check.click()
    const replay = form.getByRole('button', { name: '用原内容重试' })
    await expect(replay).toBeEnabled()
    await name.fill('不同名称不应重试')
    await replay.click()
    await expect(form.getByRole('alert')).toHaveText('内容与原提交不同，请恢复原表单内容再核对。')
    expect(attempts).toHaveLength(1)
    await name.fill('显式重试原目标')
    await check.click()
    await replay.click()
    await expect(page.getByRole('heading', { name: '显式重试原目标', exact: true })).toBeVisible()
    expect(attempts).toHaveLength(2)
    expect(attempts[1]).toEqual(attempts[0])
    expect(attempts[0].key).toMatch(uuidV4)
    expect(receiptChecks).toBe(4)
  })

  test('goal advanced inputs preserve explicit dates and type and reject a reversed range locally', async ({ page, context }) => {
    await login(context.request)
    const attempts = trackWrites(page, '/api/v2/goals')
    await page.goto('/goals')
    const form = await open(page, '新建目标')
    await form.getByRole('textbox', { name: '目标名称' }).fill('带目标日期的短期目标')
    await form.getByRole('button', { name: '更多设置' }).click()
    await enterDate(form.getByLabel('开始日期', { exact: true }), '2026-11-10')
    await enterDate(form.getByLabel('目标日期', { exact: true }), '2026-11-09')
    await chooseOption(form.getByRole('combobox', { name: '目标类型' }), '短期目标')
    const submit = form.getByRole('button', { name: '创建目标', exact: true })
    await submit.click()
    await expect(form.getByRole('alert')).toHaveText('目标日期不得早于开始日期。')
    expect(attempts).toHaveLength(0)
    await enterDate(form.getByLabel('目标日期', { exact: true }), '2026-11-30')
    await form.getByRole('textbox', { name: /描述/ }).fill('填写计划前的目标')
    await submit.click()
    await expect(page.getByRole('heading', { name: '带目标日期的短期目标', exact: true })).toBeVisible()
    expect(attempts).toEqual([{ key: expect.stringMatching(uuidV4), body: { name: '带目标日期的短期目标',
      time_type: 'short', start_date: '2026-11-10', target_date: '2026-11-30', description: '填写计划前的目标' } }])
  })
}

if (mode === 'core' && (!selected || selected === 'milestone')) {
  const title = '新建里程碑'
  const trigger = '创建里程碑'
  const path = (id: string) => '/api/v2/goals/' + id

  test('milestone validates its name, submits once and focuses the new row under its owner', async ({ page, context, request }, info) => {
    const headers = await login(context.request)
    const goal = await seed(request, headers, '/api/v2/goals', { name: '里程碑父目标', start_date: '2026-09-01' })
    const endpoint = path(goal.id) + '/milestones'
    const attempts = trackWrites(page, endpoint)
    await page.goto('/goals/' + goal.id)
    const form = await open(page, title)
    await expect(form.getByText(/所属目标.*里程碑父目标/)).toBeVisible()
    const name = form.getByRole('textbox', { name: '里程碑名称' })
    await name.press('Enter')
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    expect(attempts).toHaveLength(0)
    await name.fill('页面原型')
    await form.getByRole('textbox', { name: /描述/ }).fill('补充说明')
    await enterDate(form.getByLabel('预计完成日期（选填）'), '2026-08-25')
    await info.attach('里程碑表单', { body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png' })
    const posted = page.waitForResponse(response => matches(response.url(), endpoint) && response.request().method() === 'POST')
    await form.getByRole('button', { name: trigger, exact: true }).dblclick()
    const response = await posted
    expect(response.status()).toBe(201)
    const row = await response.json()
    expect(row).toMatchObject({ goal_id: goal.id, expected_on: '2026-08-25', completed: false })
    expect(attempts).toEqual([{ key: expect.stringMatching(uuidV4),
      body: { name: '页面原型', description: '补充说明', expected_on: '2026-08-25' } }])
    await expect(page).toHaveURL(new RegExp('/goals/' + goal.id + '\\?focusMilestone=' + row.id))
    const focused = page.locator('[data-child-id="' + row.id + '"]')
    await expect(focused).toBeFocused()
    await page.reload()
    await expect(focused).toContainText('页面原型')
    await expect(focused).toBeFocused()
  })

  test('milestone recovers an unknown success after refresh using its original receipt', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const goal = await seed(request, headers, '/api/v2/goals', { name: '核对里程碑父目标' })
    const endpoint = path(goal.id) + '/milestones'
    const attempts = trackWrites(page, endpoint)
    const created = await loseCreation(page, endpoint)
    await page.goto('/goals/' + goal.id)
    let form = await open(page, title)
    await form.getByRole('textbox', { name: '里程碑名称' }).fill('刷新后核对里程碑')
    await form.getByRole('button', { name: trigger, exact: true }).click()
    await expect(form.getByRole('button', { name: '查询本次创建' })).toBeVisible()
    await page.reload()
    form = await open(page, title)
    await form.getByRole('button', { name: '查询本次创建' }).click()
    await expect(page).toHaveURL(new RegExp('/goals/' + goal.id + '\\?focusMilestone=' + created.id))
    await expect(page.locator('[data-child-id="' + created.id + '"]')).toBeFocused()
    expect(attempts.map(row => row.key)).toEqual([created.key])
    expect(created.checks).toBe(2)
  })

  test('milestone renders archived parent conflict and preserves draft without leaving a pending retry', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const goal = await seed(request, headers, '/api/v2/goals', { name: '即将归档的目标' })
    const endpoint = path(goal.id) + '/milestones'
    await page.goto('/goals/' + goal.id)
    const form = await open(page, title)
    await form.getByRole('textbox', { name: '里程碑名称' }).fill('原输入保持')
    await archive(request, headers, path(goal.id), goal.revision)
    const posted = page.waitForResponse(response => matches(response.url(), endpoint) && response.request().method() === 'POST')
    await form.getByRole('button', { name: trigger, exact: true }).click()
    expect((await posted).status()).toBe(409)
    await expect(form.getByRole('alert')).toHaveText('请先恢复已归档的父资源')
    await expect(form.getByRole('textbox', { name: '里程碑名称' })).toHaveValue('原输入保持')
    await expect(form.getByRole('button', { name: '查询本次创建' })).toHaveCount(0)
    await form.getByRole('button', { name: /^取\s*消$/ }).click()
    await expect(page.getByText('恢复后可新建')).toBeVisible()
    await expect(page.getByRole('button', { name: title })).toHaveCount(0)
  })
}

if (mode === 'core' && (!selected || selected === 'plan')) {
  const endpoint = '/api/v2/plans'
  const title = '新建长期计划'
  const entry = '新建计划'
  const trigger = '创建计划'

  test('plan validates the draft, creates one opted-in default phase and uses its receipt ID', async ({ page, context, request }, info) => {
    const headers = await login(context.request)
    const attempts = trackWrites(page, endpoint)
    await page.goto('/long-term-plans')
    const form = await open(page, title, entry)
    const name = form.getByRole('textbox', { name: '长期计划名称' })
    await name.press('Enter')
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    expect(attempts).toHaveLength(0)
    await name.fill('带默认阶段的长期计划')
    await expect(form.getByLabel('开始日期', { exact: true })).toHaveValue('今天（北京时间）')
    await info.attach('长期计划默认', { body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png' })
    await form.getByRole('button', { name: '更多设置' }).click()
    const toggle = form.getByRole('checkbox', { name: '启用阶段管理' })
    await expect(toggle).not.toBeChecked()
    await enterDate(form.getByLabel('结束日期（选填）'), '2000-01-01')
    const submit = form.getByRole('button', { name: trigger, exact: true })
    await submit.click()
    await expect(form.getByRole('alert')).toHaveText('结束日期不得早于开始日期。')
    expect(attempts).toHaveLength(0)
    await enterDate(form.getByLabel('结束日期（选填）'), '2099-12-31')
    await toggle.check()
    await info.attach('长期计划更多设置', { body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png' })
    const posted = page.waitForResponse(response => matches(response.url(), endpoint) && response.request().method() === 'POST')
    await submit.dblclick()
    const response = await posted
    expect(response.status()).toBe(201)
    const row = await response.json()
    expect(row).toMatchObject({ kind: 'ongoing', default_phase_id: expect.stringMatching(uuidV4) })
    expect(attempts).toEqual([{ key: expect.stringMatching(uuidV4), body: { name: '带默认阶段的长期计划',
      kind: 'ongoing', start_date: new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date()),
      end_date: '2099-12-31', enable_phases: true } }])
    await expect(page).toHaveURL(new RegExp('/long-term-plans/' + row.id + '.*focusPhase=' + row.default_phase_id))
    const focused = page.locator('[data-child-id="' + row.default_phase_id + '"]')
    await expect(focused).toContainText('默认阶段')
    await expect(focused).toBeFocused()
    const detail = await request.get(endpoint + '/' + row.id, { headers })
    expect((await detail.json()).default_phase_id ?? null).toBeNull()
    await page.reload()
    await expect(focused).toBeFocused()
  })

  test('plan defaults to no generated phase when stage management is left disabled', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const attempts = trackWrites(page, endpoint)
    await page.goto('/long-term-plans')
    const form = await open(page, title, entry)
    await form.getByRole('textbox', { name: '长期计划名称' }).fill('未启用阶段的计划')
    const posted = page.waitForResponse(response => matches(response.url(), endpoint) && response.request().method() === 'POST')
    await form.getByRole('button', { name: trigger, exact: true }).click()
    const response = await posted
    expect(response.status()).toBe(201)
    const row = await response.json()
    expect(row.default_phase_id ?? null).toBeNull()
    expect(attempts).toHaveLength(1)
    expect(attempts[0].body).not.toHaveProperty('enable_phases')
    await expect(page).toHaveURL(new RegExp('/long-term-plans/' + row.id + '\\b'))
    await expect(page.getByText('没有阶段')).toBeVisible()
    const phases = await request.get(endpoint + '/' + row.id + '/phases', { headers })
    expect(await phases.json()).toEqual([])
  })

  test('plan recovers both original IDs after refresh without sending another create', async ({ page, context }) => {
    await login(context.request)
    const attempts = trackWrites(page, endpoint)
    const created = await loseCreation(page, endpoint)
    await page.goto('/long-term-plans')
    let form = await open(page, title, entry)
    await form.getByRole('textbox', { name: '长期计划名称' }).fill('恢复计划和默认阶段')
    await form.getByRole('button', { name: '更多设置' }).click()
    await form.getByRole('checkbox', { name: '启用阶段管理' }).check()
    await form.getByRole('button', { name: trigger, exact: true }).click()
    await expect(form.getByRole('button', { name: '查询本次创建' })).toBeVisible()
    await page.reload()
    form = await open(page, title, entry)
    await form.getByRole('button', { name: '查询本次创建' }).click()
    expect(created.default_phase_id).toMatch(uuidV4)
    await expect(page).toHaveURL(new RegExp('/long-term-plans/' + created.id + '.*focusPhase=' + created.default_phase_id))
    await expect(page.locator('[data-child-id="' + created.default_phase_id + '"]')).toBeFocused()
    expect(attempts.map(row => row.key)).toEqual([created.key])
    expect(created.checks).toBe(2)
  })
}

if (mode === 'core' && (!selected || selected === 'phase')) {
  const title = '新建计划阶段'
  const entry = '新建阶段'
  const trigger = '创建阶段'
  const path = (id: string) => '/api/v2/plans/' + id
  const planDraft = { name: '阶段父计划', kind: 'ongoing', start_date: '2020-01-01', end_date: '2020-12-31' }

  test('phase validates, appends after archived positions and focuses beyond the first page', async ({ page, context, request }, info) => {
    const headers = await login(context.request)
    const plan = await seed(request, headers, '/api/v2/plans', planDraft)
    const endpoint = path(plan.id) + '/phases'
    for (let position = 0; position < 50; position += 1) {
      await seed(request, headers, endpoint, { name: '原阶段 ' + position, start_date: '2020-01-01', position })
    }
    const old = await seed(request, headers, endpoint, { name: '归档的最后阶段', start_date: '2020-01-01', position: 80 })
    await archive(request, headers, '/api/v2/phases/' + old.id, old.revision)
    const attempts = trackWrites(page, endpoint)
    await page.goto('/long-term-plans/' + plan.id)
    const form = await open(page, title, entry)
    await expect(form.getByText(/所属计划.*阶段父计划/)).toBeVisible()
    const name = form.getByRole('textbox', { name: '阶段名称' })
    await name.press('Enter')
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    expect(attempts).toHaveLength(0)
    await expect(form.getByLabel('开始日期', { exact: true })).toHaveValue('今天（北京时间）')
    await name.fill('分页后的阶段')
    await enterDate(form.getByLabel('结束日期（选填）'), '2019-12-31')
    const submit = form.getByRole('button', { name: trigger, exact: true })
    await submit.click()
    await expect(form.getByRole('alert')).toHaveText('结束日期不得早于开始日期。')
    expect(attempts).toHaveLength(0)
    await enterDate(form.getByLabel('结束日期（选填）'), '2099-09-30')
    await info.attach('计划阶段表单', { body: await page.screenshot({ animations: 'disabled' }), contentType: 'image/png' })
    const posted = page.waitForResponse(response => matches(response.url(), endpoint) && response.request().method() === 'POST')
    await submit.dblclick()
    const response = await posted
    expect(response.status()).toBe(201)
    const row = await response.json()
    expect(row).toMatchObject({ plan_id: plan.id, position: 81, end_date: '2099-09-30' })
    expect(attempts).toEqual([{ key: expect.stringMatching(uuidV4), body: {
      name: '分页后的阶段', start_date: row.start_date, end_date: '2099-09-30',
    } }])
    await expect(page).toHaveURL(new RegExp('/long-term-plans/' + plan.id + '\\?focusPhase=' + row.id))
    const focused = page.locator('[data-child-id="' + row.id + '"]')
    await expect(focused).toBeFocused()
    await page.reload()
    await expect(focused).toBeFocused()
    await expect(focused).toContainText('分页后的阶段')
  })

  test('phase resolves its original receipt after a reload without a second POST', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const plan = await seed(request, headers, '/api/v2/plans', planDraft)
    const endpoint = path(plan.id) + '/phases'
    const attempted = trackWrites(page, endpoint)
    const created = await loseCreation(page, endpoint)
    await page.goto('/long-term-plans/' + plan.id)
    await page.setViewportSize({ width: 375, height: 812 })
    let form = await open(page, title, entry)
    await form.getByRole('textbox', { name: '阶段名称' }).fill('刷新后核对阶段')
    await expect(form.getByRole('button', { name: trigger, exact: true })).toBeInViewport()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(375)
    await form.getByRole('button', { name: trigger, exact: true }).click()
    await expect(form.getByRole('button', { name: '查询本次创建' })).toBeVisible()
    await page.reload()
    form = await open(page, title, entry)
    await form.getByRole('button', { name: '查询本次创建' }).click()
    await expect(page).toHaveURL(new RegExp('/long-term-plans/' + plan.id + '\\?focusPhase=' + created.id))
    await expect(page.locator('[data-child-id="' + created.id + '"]')).toBeFocused()
    expect(attempted.map(row => row.key)).toEqual([created.key])
    expect(created.checks).toBe(2)
  })

  test('phase rejects an archived parent after opening and holds the draft for review', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const plan = await seed(request, headers, '/api/v2/plans', planDraft)
    const endpoint = path(plan.id) + '/phases'
    await page.goto('/long-term-plans/' + plan.id)
    const form = await open(page, title, entry)
    await form.getByRole('textbox', { name: '阶段名称' }).fill('保留阶段输入')
    await archive(request, headers, path(plan.id), plan.revision)
    const posted = page.waitForResponse(response => matches(response.url(), endpoint) && response.request().method() === 'POST')
    await form.getByRole('button', { name: trigger, exact: true }).click()
    expect((await posted).status()).toBe(409)
    await expect(form.getByRole('alert')).toHaveText('请先恢复已归档的父资源')
    await expect(form.getByRole('textbox', { name: '阶段名称' })).toHaveValue('保留阶段输入')
    await expect(form.getByRole('button', { name: '查询本次创建' })).toHaveCount(0)
    await form.getByRole('button', { name: /^取\s*消$/ }).click()
    await expect(page.getByText('恢复后可新建')).toBeVisible()
    await expect(page.getByRole('button', { name: entry })).toHaveCount(0)
  })
}

if (mode === 'core' && (!selected || selected === 'viewport')) {
  test('planning modal stays usable at 320px and returns keyboard focus on cancel', async ({ page, context }) => {
    await login(context.request)
    await page.setViewportSize({ width: 320, height: 740 })
    await page.goto('/long-term-plans')
    const entry = page.getByRole('button', { name: '新建计划', exact: true })
    await entry.press('Enter')
    const form = page.getByRole('dialog', { name: '新建长期计划', exact: true })
    await expect(form.getByRole('textbox', { name: '长期计划名称' })).toBeFocused()
    await enterDate(form.getByLabel('开始日期', { exact: true }), '2026-11-20')
    await form.getByRole('button', { name: '更多设置', exact: true }).press('Enter')
    await expect(form.getByRole('checkbox', { name: '启用阶段管理' })).toBeVisible()
    await expect.poll(() => form.evaluate(el => ({
      document: document.documentElement.scrollWidth,
      modalFits: el.scrollWidth <= el.clientWidth,
    }))).toEqual({ document: 320, modalFits: true })
    await page.keyboard.press('Escape')
    await expect(form).toBeHidden()
    await expect(entry).toBeFocused()
  })
}

if (mode === 'read') {
  test('read mode keeps all four planning creation entries hidden', async ({ page, context, request }) => {
    const headers = await login(context.request)
    const goal = await seed(request, headers, '/api/v2/goals', { name: '只读目标' })
    const plan = await seed(request, headers, '/api/v2/plans', { name: '只读计划', kind: 'ongoing', start_date: '2026-11-20' })
    for (const [url, heading, unavailable] of [
      ['/goals', '目标', '新建目标'],
      ['/goals/' + goal.id, '只读目标', '新建里程碑'],
      ['/long-term-plans', '长期计划', '新建计划'],
      ['/long-term-plans/' + plan.id, '只读计划', '新建阶段'],
    ]) {
      await page.goto(url)
      await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
      await expect(page.getByRole('button', { name: unavailable, exact: true })).toHaveCount(0)
    }
  })
}

if (mode === 'legacy') {
  test('legacy leaves planning routes and creation entries gated', async ({ page, context }) => {
    const username = 'legacy-' + randomUUID().slice(0, 12)
    const password = process.env.LIFEOS_V14_PASSWORD!
    const registered = await context.request.post('/api/auth/register', { headers: { Origin: origin },
      data: { username, nickname: username, password, confirm_password: password } })
    expect(registered.status()).toBe(201)
    await login(context.request, username)
    for (const url of ['/goals', '/long-term-plans']) {
      await page.goto(url)
      await expect(page).toHaveURL(origin + '/dashboard')
      await expect(page.getByRole('button', { name: /新建目标|新建计划|新建阶段|新建里程碑/ })).toHaveCount(0)
    }
  })
}
