import { randomUUID } from 'node:crypto'
import { expect, test, type APIRequestContext, type Locator, type Page } from '@playwright/test'
import type { GoalResource, MilestoneResource, PhaseResource, PlanResource } from '../../src/types/planning'
import type { ArrangementResource } from '../../src/types/historyV14'
import type { TaskResourceV2 } from '../../src/types/taskV2'
import type { Occurrence, TemplateEditResult, TemplateResource } from '../../src/types/recurrence'
import { chooseOption } from '../e2e/fixtures/interaction'
import { dropCommittedResponse } from '../e2e/fixtures/writeFaults'

const origin = 'http://127.0.0.1:4188'
const password = process.env.LIFEOS_V14_PASSWORD!
const fixtureNow = new Date(process.env.LIFEOS_V14_NOW!)
const businessDate = (instant: Date) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(instant)
const day = () => businessDate(fixtureNow)
const later = () => businessDate(new Date(fixtureNow.valueOf() + 3 * 86_400_000))

async function openPage(page: Page, path: string) {
  await page.goto(path)
  const dialog = page.getByRole('dialog')
  await expect(page).toHaveURL(/\/login/)
  if (!(await dialog.isVisible())) await page.getByRole('button', { name: /^登\s*录$/ }).click()
  await dialog.getByLabel('账号').fill('f3-a')
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(origin + path)
}

async function concurrentEditor(request: APIRequestContext) {
  const grant = await request.post('/api/auth/login', {
    headers: { Origin: origin }, data: { username: 'f3-a', password, cookie_session: false },
  })
  expect(grant.status()).toBe(200)
  const headers = { Origin: origin, Authorization: 'Bearer ' + (await grant.json()).access_token }
  return async <T>(method: 'GET' | 'PATCH' | 'POST', path: string, data?: object): Promise<T> => {
    const res = await request.fetch(path, { method, data,
      headers: method === 'POST' ? { ...headers, 'Idempotency-Key': randomUUID() } : headers })
    expect(res.status(), await res.text()).toBe(method === 'POST' && !path.endsWith('/occurrences') ? 201 : 200)
    return res.json()
  }
}

async function saveAndInspect(page: Page, button: Locator, path: string, status: number, payload: object) {
  const response = page.waitForResponse(res => new URL(res.url()).pathname === path && res.request().method() === 'PATCH')
  await button.click()
  const saved = await response
  expect(saved.request().postDataJSON()).toEqual(payload)
  expect(saved.status(), await saved.text()).toBe(status)
}

if (process.env.VITE_LIFEOS_F3_MODE === 'core' && process.env.LIFEOS_F3_EXECUTION_FIXTURES === '1') {
  const fixtures = [
    { kind: '目标', parent: 'goals', list: 'goals', route: 'goals', editor: '描述', field: 'description' },
    { kind: '里程碑', parent: 'goals', list: 'milestones', route: 'goals', editor: '描述', field: 'description' },
    { kind: '长期计划', parent: 'plans', list: 'plans', route: 'long-term-plans', editor: '描述', field: 'description' },
    { kind: '阶段', parent: 'plans', list: 'phases', route: 'long-term-plans', editor: '排序', field: 'position' },
  ] as const

  for (const fixture of fixtures) {
    test(`${fixture.kind}的不同字段冲突恢复只提交用户改动`, async ({ page, request }) => {
      const api = await concurrentEditor(request)
      const parent = await api<GoalResource | PlanResource>('POST', '/api/v2/' + fixture.parent, {
        name: `冲突验证${fixture.kind}父项`, start_date: day(), ...(fixture.parent === 'plans' && { kind: 'staged' }),
      })
      const child = fixture.list !== fixture.parent
      const row = child ? await api<MilestoneResource | PhaseResource>('POST', `/api/v2/${fixture.parent}/${parent.id}/${fixture.list}`, {
        name: `冲突验证${fixture.kind}`, ...(fixture.kind === '阶段' && { start_date: day() }),
      }) : parent
      const endpoint = `/api/v2/${fixture.list}/${row.id}`
      await openPage(page, `/${fixture.route}/${parent.id}`)
      await page.getByRole('button', { name: `编辑${fixture.kind}`, exact: true }).click()
      const form = page.getByRole('dialog', { name: `编辑${fixture.kind}` })
      const value = fixture.kind === '阶段' ? 87 : '仅本端修改的描述'
      const field = form.getByLabel(fixture.editor, { exact: true })
      await field.fill(String(value))
      const remoteName = `另一端保存的${fixture.kind}名称`
      const remote = await api<typeof row>('PATCH', endpoint, { name: remoteName, expected_revision: row.revision })
      const save = form.getByRole('button', { name: '保存', exact: true })
      await saveAndInspect(page, save, endpoint, 409, { [fixture.field]: value, expected_revision: row.revision })
      await expect(save).toBeDisabled()
      await form.getByRole('button', { name: '用当前草稿继续编辑' }).click()
      await expect(form.getByLabel('名称', { exact: true })).toHaveValue(remoteName)
      await expect(field).toHaveValue(String(value))
      await saveAndInspect(page, save, endpoint, 200, { [fixture.field]: value, expected_revision: remote.revision })
      expect(await api('GET', endpoint)).toMatchObject({ name: remoteName, [fixture.field]: value, revision: remote.revision + 1 })
    })
  }

  test('任务同一字段再次冲突时须重新确认，选择服务器值仍保留其他草稿', async ({ page, request }) => {
    const api = await concurrentEditor(request)
    const row = await api<TaskResourceV2>('POST', '/api/v2/tasks', { title: '任务原始标题' })
    const endpoint = `/api/v2/tasks/${row.id}`
    await openPage(page, `/tasks/${row.id}`)
    await page.getByRole('button', { name: '编辑任务', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '编辑任务' })
    const title = dialog.getByLabel('任务标题')
    const save = dialog.getByRole('button', { name: '保存任务' })
    await title.fill('我的任务标题')
    await dialog.getByLabel('备注', { exact: true }).fill('我的备注')
    const first = await api<TaskResourceV2>('PATCH', endpoint, { title: '服务器标题甲', expected_revision: row.revision })
    const firstDraft = { title: '我的任务标题', note: '我的备注', expected_revision: row.revision }
    await saveAndInspect(page, save, endpoint, 409, firstDraft)
    await expect(dialog.locator('.edit-conflict-review')).toContainText('服务器标题甲')
    await expect(dialog.locator('.edit-conflict-review')).toContainText('我的任务标题')
    await expect(save).toBeDisabled()
    await dialog.getByRole('button', { name: '保留我的冲突值并继续编辑' }).click()
    expect(await api<TaskResourceV2>('GET', endpoint)).toMatchObject({ revision: first.revision, title: '服务器标题甲', note: null })
    const second = await api<TaskResourceV2>('PATCH', endpoint, { title: '服务器标题乙', expected_revision: first.revision })
    await saveAndInspect(page, save, endpoint, 409, { ...firstDraft, expected_revision: first.revision })
    await expect(dialog.locator('.edit-conflict-review')).toContainText('服务器标题乙')
    await expect(save).toBeDisabled()
    await dialog.getByRole('button', { name: '保留服务器值并继续编辑' }).click()
    await expect(title).toHaveValue('服务器标题乙')
    await saveAndInspect(page, save, endpoint, 200, { note: '我的备注', expected_revision: second.revision })
    expect(await api('GET', endpoint)).toMatchObject({ title: '服务器标题乙', note: '我的备注', revision: second.revision + 1 })
  })

  test('任务安排的并发改期获保留，修改时刻只发送时间字段', async ({ page, request }) => {
    const api = await concurrentEditor(request)
    const [row] = (await api<ArrangementResource[]>('GET', `/api/v2/arrangements?date=${day()}`)).filter(item => item.time === '09:00')
    expect(row).toBeDefined()
    const endpoint = `/api/v2/arrangements/${row.id}`
    await openPage(page, `/plans?date=${day()}`)
    await page.getByRole('button', { name: '编辑安排 · 双来源安排', exact: true }).click()
    const dialog = page.getByRole('dialog')
    await dialog.locator('input[type=time]').fill('09:45')
    const remote = await api<ArrangementResource>('PATCH', endpoint, { arrangement_date: later(), expected_revision: row.revision })
    const save = dialog.getByRole('button', { name: '保存安排' })
    await saveAndInspect(page, save, endpoint, 409, { time: '09:45', expected_revision: row.revision })
    await dialog.getByRole('button', { name: '使用最新版本继续编辑' }).click()
    await expect(dialog.getByLabel('安排日期（北京时间）')).toHaveValue(later())
    await saveAndInspect(page, save, endpoint, 200, { time: '09:45', expected_revision: remote.revision })
    expect(await api('GET', endpoint)).toMatchObject({ arrangement_date: later(), time: '09:45', revision: remote.revision + 1 })
  })

  test('目标保存响应未知时读回相同值，继续编辑后不重复写入', async ({ page, request }) => {
    const api = await concurrentEditor(request)
    const row = await api<GoalResource>('POST', '/api/v2/goals', { name: '验证保存响应', start_date: day() })
    const endpoint = `/api/v2/goals/${row.id}`
    await openPage(page, `/goals/${row.id}`)
    await page.getByRole('button', { name: '编辑目标', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '编辑目标' })
    const save = dialog.getByRole('button', { name: '保存', exact: true })
    await dialog.getByLabel('描述', { exact: true }).fill('服务端实际已保存')
    let attempts = 0
    await dropCommittedResponse(page, '**' + endpoint, 'PATCH', 200, async () => { attempts++ })
    await save.click()
    await expect(save).toBeDisabled()
    await dialog.getByRole('button', { name: '用当前草稿继续编辑' }).click()
    await save.click()
    await expect(dialog).toBeHidden()
    expect(attempts).toBe(1)
    expect(await api('GET', endpoint)).toMatchObject({ description: '服务端实际已保存', revision: row.revision + 1 })
  })

  for (const mode of ['future', 'current'] as const) {
    test(`周期${mode === 'current' ? '单次执行' : '规则'}保全并发数据`, async ({ page, request }) => {
      const api = await concurrentEditor(request)
      const row = await api<TemplateResource>('POST', '/api/v2/task-templates', { title: '并发周期模板', frequency: 'daily', anchor_date: day() })
      const endpoint = `/api/v2/task-templates/${row.id}`
      const occurrence = (await api<Occurrence[]>('GET', `${endpoint}/occurrences`))[0]
      expect(occurrence).toBeDefined()
      await openPage(page, '/plans')
      await page.getByRole('button', { name: '查看周期模板' }).click()
      const dialog = page.getByRole('dialog', { name: '周期模板' })
      await chooseOption(dialog.getByLabel('周期模板'), row.title)
      await dialog.getByRole('button', { name: '编辑周期规则' }).click()
      if (mode === 'current') {
        await chooseOption(dialog.getByLabel('修改范围'), '只修改这一次')
        await chooseOption(dialog.getByLabel('指定执行'), new RegExp(occurrence.title + '$'))
      }
      await dialog.getByLabel('周期标题').fill('本端修改的周期标题')
      const save = dialog.getByRole('button', { name: '保存周期规则' })
      if (mode === 'future') {
        const remote = await api<TemplateEditResult>('PATCH', endpoint, { scope: mode, end_date: later(), expected_revision: row.revision })
        if (!('template' in remote)) throw new Error('缺少周期规则响应')
        await saveAndInspect(page, save, endpoint, 409, { title: '本端修改的周期标题', scope: mode, expected_revision: row.revision })
        await dialog.getByRole('button', { name: '核对后使用最新版本' }).click()
        await expect(dialog.getByLabel('截止生成日')).toHaveValue(later())
        await saveAndInspect(page, save, endpoint, 200, { title: '本端修改的周期标题', scope: mode, expected_revision: remote.template.revision })
        expect(await api('GET', endpoint)).toMatchObject({ title: '本端修改的周期标题', end_date: later() })
      } else {
        const task = `/api/v2/tasks/${occurrence.task_id}`
        const remote = await api<TaskResourceV2>('PATCH', task, { title: '另一端一次执行标题', note: '另一端备注', expected_revision: occurrence.revision })
        const changes = { title: '本端修改的周期标题', scope: mode, expected_revision: row.revision,
          boundary_task_id: occurrence.task_id, expected_task_revision: occurrence.revision }
        await saveAndInspect(page, save, endpoint, 409, changes)
        await expect(dialog.locator('.edit-conflict-review')).toContainText('另一端一次执行标题')
        await dialog.getByRole('button', { name: '保留我的冲突值并继续编辑' }).click()
        await saveAndInspect(page, save, endpoint, 200, { ...changes, expected_task_revision: remote.revision })
        expect(await api('GET', task)).toMatchObject({ title: '本端修改的周期标题', note: '另一端备注' })
      }
    })
  }

  test('今日习惯读取失败保留未知状态，在当前页重试后恢复打卡', async ({ page }) => {
    let reads = 0
    await page.route(url => url.pathname === '/api/habits/checkins' && url.searchParams.get('include_incomplete') === 'true', route =>
      ++reads === 1 ? route.fulfill({ status: 503, json: { detail: '模拟临时失败' } }) : route.continue())
    await openPage(page, '/habits')
    const catalog = page.getByRole('region', { name: '习惯清单' })
    const checkin = page.getByRole('button', { name: '打卡 联动习惯', exact: true })
    const item = page.getByRole('listitem').filter({ has: checkin })
    await expect(item).toContainText('打卡状态未知')
    await expect(item).not.toContainText('当日不打卡')
    await expect(checkin).toBeDisabled()
    await catalog.getByRole('button', { name: /^重\s*试$/u }).click()
    await expect(item).toContainText('待打卡')
    await expect(checkin).toBeEnabled()
    expect(reads).toBe(2)
    await checkin.click()
    await expect(item).toContainText('已打卡')
  })

  test('创建选项失败可创建普通任务，独立重试后可选习惯', async ({ page, request }) => {
    const api = await concurrentEditor(request)
    let offline = true
    await page.route('**/api/v2/task-creation-options', route =>
      offline ? route.fulfill({ status: 503, json: { detail: '模拟临时失败' } }) : route.continue())
    await openPage(page, '/tasks')
    const create = page.getByRole('button', { name: '新建任务', exact: true })
    await create.click()
    const dialog = page.getByRole('dialog', { name: '新建任务' })
    const title = dialog.getByLabel('任务名称')
    const submit = dialog.getByRole('button', { name: '创建任务' })
    await dialog.getByRole('button', { name: '高级设置', exact: true }).click()
    await expect(dialog.getByRole('alert')).toContainText('无法读取可关联的习惯')
    await title.fill('选项失败仍可新建任务')
    const response = page.waitForResponse(res => new URL(res.url()).pathname === '/api/v2/tasks' && res.request().method() === 'POST')
    await submit.click()
    const saved = await response
    expect(saved.status()).toBe(201)
    expect(saved.request().postDataJSON()).not.toHaveProperty('habit_ids')
    expect(saved.request().postDataJSON()).not.toHaveProperty('completion')
    const row = await saved.json() as TaskResourceV2
    expect(await api('GET', `/api/v2/tasks/${row.id}`)).toMatchObject({ id: row.id, title: '选项失败仍可新建任务' })
    await expect(dialog).toBeHidden()
    await create.click()
    await title.fill('重试保留草稿')
    await dialog.getByRole('button', { name: '高级设置', exact: true }).click()
    await expect(dialog.getByRole('alert')).toContainText('无法读取可关联的习惯')
    offline = false
    await dialog.getByRole('button', { name: /^重\s*试$/u }).click()
    await chooseOption(dialog.getByLabel('关联已有习惯（可选）'), '联动习惯')
    await expect(title).toHaveValue('重试保留草稿')
    await expect(dialog.getByRole('list', { name: '已选关联习惯' })).toContainText('联动习惯')
  })

  test('即时完成必须重新取得选项，失败保留草稿且不发送创建请求', async ({ page, request }) => {
    const api = await concurrentEditor(request)
    let offline = true
    let creates = 0
    page.on('request', req => {
      if (req.method() === 'POST' && new URL(req.url()).pathname === '/api/v2/tasks') creates++
    })
    await page.route('**/api/v2/task-creation-options', route =>
      offline ? route.fulfill({ status: 503, json: { detail: '模拟临时失败' } }) : route.continue())
    await openPage(page, '/tasks')
    await page.getByRole('button', { name: '新建任务', exact: true }).click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    const dialog = page.getByRole('dialog', { name: '新建任务' })
    await dialog.getByLabel('任务名称').fill('等待核对的即时完成任务')
    await dialog.getByRole('button', { name: '高级设置', exact: true }).click()
    await chooseOption(dialog.getByLabel('状态', { exact: true }), '已完成')
    const submit = dialog.getByRole('button', { name: '创建任务' })
    const confirm = page.getByRole('dialog', { name: '以已完成状态创建任务？' })
    await submit.click()
    await expect(dialog.getByText(/无法核对即时完成所需信息/)).toBeVisible()
    await expect(confirm).toHaveCount(0)
    await expect(dialog.getByLabel('任务名称')).toHaveValue('等待核对的即时完成任务')
    expect(creates).toBe(0)
    offline = false
    await submit.click()
    await expect(confirm).toBeVisible()
    expect(creates).toBe(0)
    const response = page.waitForResponse(res => new URL(res.url()).pathname === '/api/v2/tasks' && res.request().method() === 'POST')
    await confirm.getByRole('button', { name: '确认创建' }).click()
    const saved = await response
    expect(saved.status()).toBe(201)
    expect(saved.request().postDataJSON()).toMatchObject({ completion: { business_date: day(), selected_habit_ids: [] } })
    const row = await saved.json() as TaskResourceV2
    expect(await api('GET', `/api/v2/tasks/${row.id}`)).toMatchObject({ title: '等待核对的即时完成任务', outcome: 'completed' })
    expect(creates).toBe(1)
  })

  test('选项协议无效时仍关闭创建，重试确认支持后才显示入口', async ({ page }) => {
    let reads = 0
    await page.route('**/api/v2/task-creation-options', route => ++reads === 1
      ? route.fulfill({ status: 200, json: { habits: [] } }) : route.continue())
    await openPage(page, '/tasks')
    await expect(page.getByRole('alert')).toContainText('当前服务未确认支持安全创建')
    const create = page.getByRole('button', { name: '新建任务', exact: true })
    await expect(create).toHaveCount(0)
    await page.getByRole('button', { name: /^重\s*试$/u }).click()
    await expect(create).toBeEnabled()
    expect(reads).toBe(2)
  })
}
