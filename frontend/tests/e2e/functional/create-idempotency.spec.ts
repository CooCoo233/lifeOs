import { execFile } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { promisify } from 'node:util'
import type { APIRequestContext, Page } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import { account, backend, databaseScript, otherAccount, password, previousDate, python, workDate } from '../fixtures/environment'
import { navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

const exec = promisify(execFile)
const keyPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

function bearer(token: string) {
  return { Authorization: `Bearer ${token}` }
}

async function list(request: APIRequestContext, path: string, token: string) {
  const response = await request.get(path, {
    headers: bearer(token),
    params: path === apiRoutes.plans.list ? { start_date: workDate, end_date: workDate } : undefined,
  })
  expect(response.status()).toBe(200)
  return await response.json() as { id: string; title?: string; name?: string }[]
}

async function probe(action: 'expire' | 'fail-insert' | 'allow-insert', key: string) {
  await exec(python, [databaseScript, action, key], { cwd: backend, timeout: 15_000 })
}

function taskForm(page: Page) {
  return {
    add: page.getByRole('button', { name: '新建任务', exact: true }),
    restore: page.getByRole('button', { name: '恢复任务创建', exact: true }),
    title: page.getByRole('textbox', { name: '任务名称' }),
    submit: page.getByRole('dialog').getByRole('button', { name: '新建任务', exact: true }),
    row: (title: string) => page.getByRole('listitem').filter({ hasText: title }),
  }
}

function taskResponse(page: Page, title: string) {
  return page.waitForResponse((response) => response.url().endsWith(apiRoutes.tasks.list)
    && response.request().method() === 'POST' && response.request().postDataJSON().title === title)
}

for (const screen of ['habits', 'plans', 'tasks'] as const) {
  test(`${screen} 正常创建收到带协议头的 201，列表立即更新且刷新后仍保留`, async ({ signedIn: page, request, testToken }) => {
    await openScreen(page, screen)
    const title = '正常创建后保留'
    if (screen === 'habits') await page.getByRole('button', { name: '新增习惯' }).click()
    await page.getByRole('button', { name: '新建习惯 — 每天重复的小事' }).click()
    if (screen === 'tasks') {
      await taskForm(page).add.click()
      await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    }
    await page.getByLabel({ habits: '习惯名称', plans: '标题', tasks: '任务名称' }[screen], { exact: true }).fill(title)
    const path = apiRoutes[screen].list
    const posted = page.waitForResponse((response) => response.url().endsWith(path) && response.request().method() === 'POST')
    await page.getByRole('dialog').getByRole('button', { name: { habits: '新建习惯', plans: '新建计划', tasks: '新建任务' }[screen] }).click()
    const response = await posted
    expect((await response.request().allHeaders())['idempotency-key']).toMatch(keyPattern)
    expect(response.status()).toBe(201)
    expect(response.headers()['idempotency-status']).toBe('created')
    const resource = await response.json()
    const row = screen === 'tasks' ? taskForm(page).row(title) : page.getByRole('button', {
      name: screen === 'habits' ? `打卡 ${title}` : `切换完成 ${title}`, exact: true,
    })
    await expect(row).toHaveCount(1)
    await page.reload()
    await expect(row).toHaveCount(1)
    expect((await list(request, path, testToken)).filter((item) => (item.title ?? item.name) === title))
      .toEqual([resource])
  })
}

for (const screen of ['habits', 'plans', 'tasks'] as const) {
  test(`SYS-001 ${screen} 刷新后仍可操作已有记录，原键恢复不重复创建`, async ({ signedIn: page, request, testToken }) => {
    const path = apiRoutes[screen].list
    const title = '待确认创建'
    const existing = '可编辑的已有任务'
    const create = { habits: '新增习惯', plans: '新建计划', tasks: '新建任务' }[screen]
    const restore = { habits: '恢复习惯创建', plans: '恢复计划创建', tasks: '恢复任务创建' }[screen]
    const save = { habits: '新建习惯', plans: '新建计划', tasks: '新建任务' }[screen]
    const titleField = page.getByRole('textbox', { name: { habits: '习惯名称', plans: '标题', tasks: '任务名称' }[screen], exact: true })
    const submit = page.getByRole('button', { name: save, exact: true })
    if (screen === 'tasks') {
      const seeded = await request.post(path, { headers: bearer(testToken), data: { title: existing, due: workDate } })
      expect(seeded.status()).toBe(201)
    }
    await openScreen(page, screen)
    const attempts: { key: string; data: object }[] = []
    let lookup404 = screen === 'plans'
    await page.route((url) => url.pathname === path, async (route) => {
      if (route.request().method() === 'GET' && attempts.length === 1 && lookup404) {
        lookup404 = false
        return route.fulfill({ status: 404, json: { detail: '测试代理核对未找到' } })
      }
      if (route.request().method() !== 'POST') return route.continue()
      attempts.push({ key: route.request().headers()['idempotency-key'], data: route.request().postDataJSON() })
      if (attempts.length !== 1) return route.continue()
      if (screen === 'plans') return route.fulfill({ status: 503, json: { detail: '服务暂不可用' } })
      return route.abort('internetdisconnected')
    })
    if (screen !== 'plans') {
      await page.getByRole('button', { name: create, exact: true }).click()
      await page.getByRole('button', {
        name: screen === 'habits' ? '新建习惯 — 每天重复的小事' : '新建任务 — 记下来，做完划掉',
      }).click()
    }
    await titleField.fill(title)
    if (screen === 'plans') await page.locator('[name="plan-time"]').fill('08:30')
    await submit.click()
    const notice = page.getByRole('alert').filter({ hasText: '待确认的创建' })
    await expect(notice).toContainText(screen === 'plans' ? '测试代理核对未找到' : '列表不能证明原提交失败')
    await page.reload()
    await expect(notice).toContainText('记不清原内容时，请保留待确认状态')
    await expect(page.getByRole('button', { name: restore })).toBeEnabled()
    await expect(submit).toHaveCount(0)

    if (screen === 'habits') {
      const habit = page.getByRole('button', { name: '打卡 睡前整理' })
      await expect(habit).toHaveAttribute('aria-pressed', 'false')
      await habit.click()
      await expect(habit).toHaveAttribute('aria-pressed', 'true')
      await habit.click()
      await expect(habit).toHaveAttribute('aria-pressed', 'false')
    } else if (screen === 'plans') {
      const plan = page.getByRole('button', { name: '切换完成 整理笔记' })
      await plan.click()
      await expect(plan).toHaveAttribute('aria-pressed', 'true')
    } else {
      await navigateWorkspace(page, 'dashboard')
      const quick = page.getByRole('button', { name: `切换任务完成 ${existing}` })
      await quick.click()
      await expect(quick).toHaveAttribute('aria-pressed', 'true')
      await navigateWorkspace(page, 'tasks')
      await taskForm(page).row(existing).getByRole('button', { name: '编辑任务' }).click()
      await titleField.fill('修改后的已有任务')
      await page.getByRole('button', { name: '保存' }).click()
      await taskForm(page).row('修改后的已有任务').getByRole('button', { name: '删除任务' }).click()
      await page.getByRole('button', { name: '确认删除' }).click()
      await expect(taskForm(page).row('修改后的已有任务')).toHaveCount(0)
    }
    await page.getByRole('button', { name: '重新读取服务端数据' }).click()
    await expect(notice).toContainText('列表不能证明原提交失败')
    expect(attempts).toHaveLength(1)
    expect(attempts[0].key).toMatch(keyPattern)
    const savedKey = await page.evaluate((module) => {
      const key = Object.keys(sessionStorage).find((name) => name.startsWith('lifeos:create-intent:') && name.endsWith(':' + module))
      return key ? JSON.parse(sessionStorage.getItem(key) ?? 'null').key : null
    }, screen)
    expect(savedKey).toBe(attempts[0].key)

    await page.getByRole('button', { name: restore }).press('Enter')
    await expect(titleField).toHaveValue('')
    await titleField.fill(title)
    if (screen === 'plans') {
      await expect(page.getByText('原计划日期')).toContainText(workDate)
      await submit.click()
      await expect(page.getByRole('alert').filter({ hasText: '内容与原提交不同' })).toBeVisible()
      expect(attempts).toHaveLength(1)
      await page.locator('[name="plan-time"]').fill('08:30')
    }
    const posted = page.waitForResponse((response) => response.url().endsWith(path) && response.request().method() === 'POST')
    await submit.click()
    const response = await posted
    expect(response.status()).toBe(201)
    expect(response.headers()['idempotency-status']).toBe('created')
    await expect(notice).toHaveCount(0)
    expect(attempts).toEqual([attempts[0], attempts[0]])

    // 原请求现在才穿过代理：服务端必须回放原结果，不能创建第二行。
    const late = await request.post(path, {
      headers: { ...bearer(testToken), 'Idempotency-Key': attempts[0].key }, data: attempts[0].data,
    })
    expect(late.status()).toBe(201)
    expect(late.headers()['idempotency-status']).toBe('replayed')
    expect(await late.json()).toEqual(await response.json())
    expect((await list(request, path, testToken)).filter((item) => (item.title ?? item.name) === title)).toEqual([await response.json()])
  })
}

test('真实 HTTP 验证三接口并发回放、冲突、双账号隔离和无键兼容', async ({ request, testToken }) => {
  const login = await request.post(apiRoutes.auth.login, { data: { username: otherAccount, password } })
  expect(login.status()).toBe(200)
  const otherToken = (await login.json()).access_token
  const key = randomUUID()
  const title = '相同键隔离创建'
  for (const [path, data, changed] of [
    [apiRoutes.habits.list, { name: title, createdAt: workDate }, { note: '不同内容' }],
    [apiRoutes.plans.list, { title, date: workDate }, { time: '08:30' }],
    [apiRoutes.tasks.list, { title }, { priority: 'high' }],
  ] as const) {
    const post = (token: string, useKey = true, body: object = data) => request.post(path, {
      headers: { ...bearer(token), ...(useKey ? { 'Idempotency-Key': key } : {}) }, data: body,
    })
    const pair = await Promise.all([post(testToken), post(testToken)])
    expect(pair.map((response) => response.status())).toEqual([201, 201])
    expect(pair.map((response) => response.headers()['idempotency-status']).sort()).toEqual(['created', 'replayed'])
    expect(await pair[0].body()).toEqual(await pair[1].body())
    const original = await pair[0].json()
    const conflict = await post(testToken, true, { ...data, ...changed })
    expect(conflict.status()).toBe(409)
    expect(typeof (await conflict.json()).detail).toBe('string')
    expect((await list(request, path, testToken)).filter((item) => (item.title ?? item.name) === title)).toEqual([original])

    const other = await post(otherToken)
    expect(other.status()).toBe(201)
    expect(other.headers()['idempotency-status']).toBe('created')
    const otherResource = await other.json()
    expect(otherResource.id).not.toBe(original.id)
    const otherReplay = await post(otherToken)
    expect(otherReplay.status()).toBe(201)
    expect(otherReplay.headers()['idempotency-status']).toBe('replayed')
    expect(await otherReplay.body()).toEqual(await other.body())
    expect(await list(request, path, otherToken)).toEqual([otherResource])

    const legacyIds: string[] = []
    for (let index = 0; index < 2; index += 1) {
      const legacy = await post(testToken, false)
      expect(legacy.status()).toBe(201)
      expect(legacy.headers()['idempotency-status']).toBeUndefined()
      legacyIds.push((await legacy.json()).id)
    }
    expect(new Set([original.id, ...legacyIds]).size).toBe(3)
    expect((await list(request, path, testToken)).filter((item) => (item.title ?? item.name) === title)
      .map(({ id }) => id).sort()).toEqual([original.id, ...legacyIds].sort())
  }
})

test('幂等记录插入失败时浏览器收到安全的 500，业务行回滚，原键可继续创建', async ({ signedIn: page, request, testToken }) => {
  const title = '插入故障后原键创建'
  const path = apiRoutes.tasks.list
  let key = ''
  let faultInstalled = false
  const post = () => request.post(path, { headers: { ...bearer(testToken), 'Idempotency-Key': key }, data: { title } })
  await openScreen(page, 'tasks')
  await page.route((url) => url.pathname === path, async (route) => {
    if (route.request().method() === 'POST' && !faultInstalled) {
      key = route.request().headers()['idempotency-key']
      expect(key).toMatch(keyPattern)
      await probe('fail-insert', key)
      faultInstalled = true
    }
    await route.continue()
  })
  try {
    const form = taskForm(page)
    await form.add.click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    await form.title.fill(title)
    const response = taskResponse(page, title)
    await form.submit.click()
    const failed = await response
    expect(failed.status()).toBe(500)
    expect(await failed.json()).toEqual({ detail: '暂时无法完成创建' })
    const notice = page.getByRole('alert').filter({ hasText: '待确认的创建' })
    await expect(notice).toContainText('暂时无法完成创建')
    await expect(notice).not.toContainText(/E2E injected|IntegrityError|INSERT INTO|Traceback/i)
    expect(await list(request, path, testToken)).toEqual([])
  } finally {
    if (faultInstalled) await probe('allow-insert', key)
  }
  const retry = await post()
  expect(retry.status()).toBe(201)
  expect(retry.headers()['idempotency-status']).toBe('created')
  expect(await list(request, path, testToken)).toEqual([await retry.json()])
})

test('计划首次核对 404、再次 GET 未找到，跨工作日同键重试，迟到原请求只回放', async ({ signedIn: page, request, testToken }) => {
  await openScreen(page, 'plans')
  let release!: () => void
  let finish!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  const firstFinished = new Promise<void>((resolve) => { finish = resolve })
  const keys: string[] = []
  const dates: string[] = []
  let reads = 0
  let forwardOriginal = false
  let lateBody: Buffer | undefined
  await page.route((url) => url.pathname === apiRoutes.plans.list, async (route) => {
    if (route.request().method() === 'GET') {
      if (keys.length && ++reads === 1) {
        return route.fulfill({ status: 404, json: { detail: '测试代理首次核对返回 404' } })
      }
      await route.continue()
      return
    }
    keys.push(route.request().headers()['idempotency-key'] ?? '')
    dates.push(route.request().postDataJSON().date)
    if (keys.length === 1) {
      // 模拟代理已收下请求但浏览器断线，代理直到第二次提交后才转发原请求。
      const original = route.request().postDataJSON()
      const key = keys[0]
      await route.abort('connectionreset')
      await held
      try {
        if (!forwardOriginal) return
        const late = await request.post(apiRoutes.plans.list, {
          headers: { Authorization: 'Bearer ' + testToken, 'Idempotency-Key': key }, data: original,
        })
        expect(late.status()).toBe(201)
        expect(late.headers()['idempotency-status']).toBe('replayed')
        lateBody = await late.body()
      } finally {
        finish()
      }
      return
    }
    await route.continue()
  })

  const title = '原日期只创建一次'
  const field = page.getByLabel('标题', { exact: true })
  const submit = page.getByRole('dialog').getByRole('button', { name: '新建计划' })
  try {
    await field.fill(title)
    await submit.click()
    await expect(page.getByRole('alert').filter({ hasText: '读取失败：测试代理首次核对返回 404' }))
      .toContainText('写入结果未确认')
    await expect(submit).toBeDisabled()
    expect(keys).toHaveLength(1)
    await page.getByRole('button', { name: '重新读取服务端数据' }).click()
    await expect(page.getByRole('alert').filter({ hasText: '列表不能证明原提交失败' })).toBeVisible()
    await expect(page.getByRole('button', { name: `切换完成 ${title}` })).toHaveCount(0)
    expect(reads).toBeGreaterThan(1)
    await page.getByRole('button', { name: '前一天' }).click()
    await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(previousDate)
    await field.fill(title)
    const posted = page.waitForResponse((response) => response.url().endsWith(apiRoutes.plans.list)
      && response.request().method() === 'POST')
    await submit.click()
    const created = await posted
    expect(created.status()).toBe(201)
    expect(created.headers()['idempotency-status']).toBe('created')
    forwardOriginal = true
    release()
    await firstFinished
    expect(lateBody).toEqual(await created.body())
    expect(keys).toHaveLength(2)
    expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/)
    expect(keys[1] === keys[0]).toBe(true)
    expect(dates).toEqual([workDate, workDate])
    await page.getByRole('button', { name: '回到今天' }).click()
    await expect(page.getByRole('button', { name: `切换完成 ${title}` })).toHaveCount(1)
    expect((await list(request, apiRoutes.plans.list, testToken)).filter((item) => item.title === title))
      .toEqual([await created.json()])
  } finally {
    release()
  }
})

test('习惯创建收到 Bearer 挑战，真实续期后沿用同一幂等键', async ({ signedIn: page }) => {
  await openScreen(page, 'habits')
  const keys: string[] = []
  await page.route((url) => url.pathname === apiRoutes.habits.list, async (route) => {
    if (route.request().method() === 'POST') {
      keys.push(route.request().headers()['idempotency-key'] ?? '')
      if (keys.length === 1) {
        const response = await route.fetch({ headers: { ...route.request().headers(), authorization: 'Bearer invalid-test-token' } })
        expect(response.status()).toBe(401)
        expect(response.headers()['www-authenticate']).toBe('Bearer')
        return route.fulfill({ response })
      }
    }
    await route.continue()
  })
  const refresh = page.waitForResponse((response) => response.url().endsWith(apiRoutes.auth.refresh))
  await page.getByRole('button', { name: '新增习惯' }).click()
  await page.getByRole('button', { name: '新建习惯 — 每天重复的小事' }).click()
  await page.getByLabel('习惯名称', { exact: true }).fill('续期后只创建一次')
  await page.getByRole('button', { name: '新建习惯' }).click()
  expect((await refresh).status()).toBe(200)
  await expect(page.getByRole('button', { name: '打卡 续期后只创建一次' })).toHaveCount(1)
  expect(keys).toHaveLength(2)
  expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/)
  expect(keys[1] === keys[0]).toBe(true)
})

test('任务回放后重新读取，不把已经删除的任务复活', async ({ signedIn: page, request, testToken }) => {
  await openScreen(page, 'tasks')
  let taskId: string | undefined
  const title = '后来被删除的任务'
  const row = page.getByRole('listitem').filter({ hasText: title })
  await page.route('**/api/tasks', async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    const saved = await route.fetch()
    expect(saved.status()).toBe(201)
    if (taskId) {
      expect(saved.headers()['idempotency-status']).toBe('replayed')
      return route.fulfill({ response: saved })
    }
    taskId = (await saved.json()).id
    await route.abort('connectionreset')
  })
  await page.getByRole('button', { name: '新建任务' }).click()
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  await page.getByRole('textbox', { name: '任务名称' }).fill(title)
  await page.getByRole('dialog').getByRole('button', { name: '新建任务' }).click()
  await expect(row).toHaveCount(1)
  expect(taskId).toBeTruthy()
  const deleted = await request.delete(apiRoutes.tasks.detail(taskId!), {
    headers: { Authorization: 'Bearer ' + testToken },
  })
  expect(deleted.status()).toBe(204)
  await page.getByRole('dialog').getByRole('button', { name: '新建任务' }).click()
  await expect(page.getByRole('button', { name: '新建任务' })).toBeEnabled()
  await expect(row).toHaveCount(0)
})

test('浏览器收到真实 409 后明确阻止冲突意图，不换键或覆盖原行', async ({ signedIn: page, request, testToken }) => {
  const path = apiRoutes.tasks.list
  const title = '浏览器本次冲突内容'
  const originalTitle = '服务端已有的原内容'
  let writes = 0
  let original: unknown
  await openScreen(page, 'tasks')
  await page.route('**' + path, async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    writes += 1
    const key = route.request().headers()['idempotency-key']
    expect(key).toMatch(keyPattern)
    const seeded = await request.post(path, {
      headers: { ...bearer(testToken), 'Idempotency-Key': key }, data: { title: originalTitle },
    })
    expect(seeded.status()).toBe(201)
    original = await seeded.json()
    await route.continue()
  })
  const form = taskForm(page)
  await form.add.click()
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  await form.title.fill(title)
  const rejected = taskResponse(page, title)
  await form.submit.click()
  expect((await rejected).status()).toBe(409)
  await expect(page.getByRole('alert').filter({ hasText: '不能改用新键' })).toBeVisible()
  await expect(form.submit).toBeDisabled()
  await expect(page.getByRole('button', { name: '已核对，开始新的创建' })).toHaveCount(0)
  await page.reload()
  await expect(form.add).toBeDisabled()
  await expect(page.getByRole('alert').filter({ hasText: '不能改用新键' })).toBeVisible()
  expect(writes).toBe(1)
  expect(await list(request, path, testToken)).toEqual([original])
})

test('原键有效时回放，过期后浏览器收到真实 410，只能在核对后明确开始新意图', async ({ signedIn: page, request, testToken }) => {
  const path = apiRoutes.tasks.list
  const title = '过期前已成功创建'
  const keys: string[] = []
  await openScreen(page, 'tasks')
  await page.route('**' + path, async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    keys.push(route.request().headers()['idempotency-key'])
    if (keys.length !== 1) return route.continue()
    const saved = await route.fetch()
    expect(saved.status()).toBe(201)
    expect(saved.headers()['idempotency-status']).toBe('created')
    await route.abort('connectionreset')
  })
  const form = taskForm(page)
  await form.add.click()
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  await form.title.fill(title)
  await form.submit.click()
  await expect(page.getByRole('alert').filter({ hasText: '列表不能证明原提交失败' })).toBeVisible()
  await expect(form.row(title)).toHaveCount(1)
  expect(keys[0]).toMatch(keyPattern)
  const original = await list(request, path, testToken)
  const replay = await request.post(path, {
    headers: { ...bearer(testToken), 'Idempotency-Key': keys[0] }, data: { title },
  })
  expect(replay.status()).toBe(201)
  expect(replay.headers()['idempotency-status']).toBe('replayed')
  expect(await replay.json()).toEqual(original[0])
  await probe('expire', keys[0])

  const expired = taskResponse(page, title)
  await form.submit.click()
  expect((await expired).status()).toBe(410)
  await expect(page.getByRole('alert').filter({ hasText: '超过服务端重放期限' })).toBeVisible()
  await expect(form.submit).toBeDisabled()
  expect(keys).toEqual([keys[0], keys[0]])
  expect(await list(request, path, testToken)).toEqual(original)
  await page.reload()
  await expect(form.add).toBeDisabled()
  const startNew = page.getByRole('button', { name: '已核对，开始新的创建' })
  await expect(startNew).toHaveCount(0)
  await page.getByRole('button', { name: '重新读取服务端数据' }).press('Enter')
  await startNew.press('Enter')
  expect(keys).toHaveLength(2)
  const newTitle = '明确开始的新任务'
  await form.add.click()
  await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
  await form.title.fill(newTitle)
  const created = taskResponse(page, newTitle)
  await form.submit.click()
  const result = await created
  expect(result.status()).toBe(201)
  expect(result.headers()['idempotency-status']).toBe('created')
  expect(keys[2]).toMatch(keyPattern)
  expect(keys[2]).not.toBe(keys[0])
  expect(await list(request, path, testToken)).toEqual(expect.arrayContaining([original[0], await result.json()]))
})

async function switchAccount(page: Page, username: string) {
  await navigateWorkspace(page, 'settings')
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  const logout = page.waitForResponse('**/api/auth/logout')
  await page.getByRole('dialog', { name: '退出登录' }).getByRole('button', { name: '确认退出' }).click()
  expect((await logout).status()).toBe(204)
  await expect(page).toHaveURL(/\/login$/)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dialog.getByLabel('账号', { exact: true }).fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  const login = page.waitForResponse('**/api/auth/login')
  await dialog.getByRole('button', { name: /^登\s*录$/ }).click()
  expect((await login).status()).toBe(200)
  await expect(page).toHaveURL(/\/dashboard$/)
  await navigateWorkspace(page, 'tasks')
}

test('切号不继承原意图，旧账号的迟到 201 不回写，同账号重新登录后可恢复', async ({ signedIn: page, request, testToken }) => {
  const path = apiRoutes.tasks.list
  const title = '两个账号输入相同内容'
  const keys: string[] = []
  let release!: () => void
  let markCommitted!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  const committed = new Promise<void>((resolve) => { markCommitted = resolve })
  let original: unknown
  await openScreen(page, 'tasks')
  await page.route('**' + path, async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    keys.push(route.request().headers()['idempotency-key'])
    if (keys.length !== 1) return route.continue()
    const saved = await route.fetch()
    expect(saved.status()).toBe(201)
    original = await saved.json()
    markCommitted()
    await held
    await route.fulfill({ response: saved })
  })
  const form = taskForm(page)
  const submit = async (button: typeof form.add) => {
    await button.click()
    await form.title.fill(title)
    await form.submit.click()
  }
  try {
    const late = taskResponse(page, title)
    await submit(form.add)
    await committed
    const createDialog = page.getByRole('dialog')
    await createDialog.getByRole('button', { name: 'Close', exact: true }).click()
    await expect(createDialog).toBeHidden()
    await switchAccount(page, otherAccount)
    await expect(form.restore).toHaveCount(0)
    await expect(form.add).toBeEnabled()
    release()
    const stale = await late
    expect(stale.status()).toBe(201)
    expect(await stale.finished()).toBeNull()
    await expect(form.row(title)).toHaveCount(0)

    const other = taskResponse(page, title)
    await submit(form.add)
    const otherResult = await other
    expect(otherResult.headers()['idempotency-status']).toBe('created')
    await expect(form.row(title)).toHaveCount(1)
    await switchAccount(page, account)
    await expect(form.restore).toBeEnabled()
    const replay = taskResponse(page, title)
    await submit(form.restore)
    const replayed = await replay
    expect(replayed.status()).toBe(201)
    expect(replayed.headers()['idempotency-status']).toBe('replayed')
    expect(await replayed.json()).toEqual(original)
    expect(keys).toHaveLength(3)
    expect(keys[1]).toMatch(keyPattern)
    expect(keys[1]).not.toBe(keys[0])
    expect(keys[2]).toBe(keys[0])
    await expect(form.add).toBeEnabled()
    await expect(form.row(title)).toHaveCount(1)
    expect(await list(request, path, testToken)).toEqual([original])
  } finally {
    release()
  }
})
