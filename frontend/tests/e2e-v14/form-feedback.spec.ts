import { randomUUID } from 'node:crypto'
import { expect, test, type APIRequestContext, type Locator } from '@playwright/test'
import { watchFieldMotion } from '../e2e/fixtures/formMotion'
import { chooseOption, enterDate } from '../e2e/fixtures/interaction'

async function signIn(request: APIRequestContext, username = 'f3-a') {
  const result = await request.post('/api/auth/login', {
    headers: { Origin: 'http://127.0.0.1:4188' },
    data: { username, password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true },
  })
  expect(result.status()).toBe(200)
  return { Authorization: 'Bearer ' + (await result.json()).access_token }
}

if (process.env.VITE_LIFEOS_F3_MODE === 'legacy') {
  test('legacy task create and edit keep the same empty-title feedback', async ({ page, context }) => {
    await page.emulateMedia({ reducedMotion: 'no-preference' })
    const username = 'legacy-form-fixture'
    const password = process.env.LIFEOS_V14_PASSWORD
    const account = await context.request.post('/api/auth/register', {
      data: { username, nickname: '兼容测试账号', password, confirm_password: password },
    })
    expect(account.status(), await account.text()).toBe(201)
    const headers = await signIn(context.request, username)
    const seed = await context.request.post('/api/tasks', { headers, data: { title: '兼容编辑反馈' } })
    expect(seed.status(), await seed.text()).toBe(201)
    await page.goto('/tasks')
    await page.getByRole('button', { name: '新建任务', exact: true }).click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    const creator = page.getByRole('dialog', { name: '新建任务', exact: true })
    await submitInvalid(creator.getByRole('button', { name: '新建任务', exact: true }), [creator.getByLabel('任务名称')])
    await creator.getByRole('button', { name: '取消', exact: true }).click()
    await expect(creator).toBeHidden()
    await page.getByRole('button', { name: '编辑任务', exact: true }).click()
    const editor = page.getByRole('dialog', { name: '编辑任务', exact: true })
    const name = editor.getByLabel('任务名称')
    await name.fill('')
    await submitInvalid(editor.getByRole('button', { name: '保存', exact: true }), [name])
  })
}

async function submitInvalid(button: Locator, fields: Locator[], reduced = false, actionDialog?: Locator) {
  const root = actionDialog ?? button.locator('xpath=ancestor::form[1]')
  const read = await watchFieldMotion(root, fields, actionDialog ? 'click' : 'submit')
  await button.click()
  for (const field of fields) await expect(field).toHaveAttribute('aria-invalid', 'true')
  const motion = await read()
  for (const [i, field] of fields.entries()) {
    expect(motion.inputStayedMounted[i]).toBe(true)
    const border = await field.evaluate(input => {
      const surface = input.closest('.ant-picker, .ant-input-affix-wrapper')
        ?? input.closest('.ant-select')?.querySelector('.ant-select-selector') ?? input
      return getComputedStyle(surface).borderTopColor.match(/\d+/g)?.map(Number)
    })
    expect(border?.[0]).toBeGreaterThan(border?.[1] ?? 255)
    const offsets = motion.frames.map(frame => frame.offsets[i]!)
    if (reduced) {
      expect(motion.durations[i]).toEqual([])
      expect(Math.max(...offsets.map(Math.abs))).toBeLessThan(0.5)
    } else {
      expect(motion.durations[i]).toEqual([200])
      expect(motion.finished[i]).toBe(true)
      expect(Math.min(...offsets)).toBeLessThanOrEqual(-3)
      expect(Math.max(...offsets)).toBeGreaterThanOrEqual(3)
    }
  }
  if (!reduced && fields.length > 1) expect(motion.frames.some(frame => frame.offsets.every(x => Math.abs(x) >= 2.5))).toBe(true)
  await expect(fields[0]!).toBeFocused()
}

async function malformed(input: Locator) {
  await input.click()
  await input.fill('2026-02-30')
  await input.press('Escape')
}

if (process.env.VITE_LIFEOS_F3_MODE === 'core') {
  test.beforeEach(async ({ page }) => page.emulateMedia({ reducedMotion: 'no-preference' }))

  test('task creation shakes on the actual Create button, repeats, and honors reduced motion', async ({ page, context }) => {
    await signIn(context.request)
    const writes: string[] = []
    page.on('request', req => { if (req.method() === 'POST' && req.url().endsWith('/api/v2/tasks')) writes.push(req.url()) })
    await page.goto('/tasks')
    await page.getByRole('button', { name: '新建任务', exact: true }).click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    const form = page.getByRole('dialog', { name: '新建任务' })
    const name = form.getByRole('textbox', { name: '任务名称' })
    const create = form.getByRole('button', { name: '新建任务', exact: true })
    await submitInvalid(create, [name])
    await expect(name).toHaveAttribute('placeholder', '请输入任务名称')
    await submitInvalid(create, [name])
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await submitInvalid(create, [name], true)
    await name.fill('有效任务名称')
    await expect(name).toHaveAttribute('aria-invalid', 'false')
    expect(writes).toEqual([])
  })

  test('task edit marks blank title and malformed optional date together', async ({ page, context }) => {
    await signIn(context.request)
    await page.goto('/tasks')
    await page.getByRole('link', { name: '共享任务', exact: true }).click()
    await page.getByRole('button', { name: '编辑任务', exact: true }).click()
    const form = page.getByRole('dialog', { name: '编辑任务' })
    const title = form.getByLabel('任务标题')
    const date = form.getByLabel('计划执行日')
    await title.fill('')
    await malformed(date)
    await submitInvalid(form.getByRole('button', { name: '保存' }), [title, date])
  })

  test('habit creation and editing identify the name, weekly count and effective date', async ({ page, context }) => {
    const headers = await signIn(context.request)
    const seed = await context.request.post('/api/habits', { headers, data: { name: '校验反馈习惯' } })
    expect(seed.status(), await seed.text()).toBe(201)
    await page.goto('/habits')
    await page.getByRole('button', { name: '新增习惯' }).click()
    await page.getByRole('button', { name: '新建习惯 — 每天重复的小事' }).click()
    const create = page.getByRole('dialog', { name: '新建习惯' })
    await chooseOption(create.getByLabel('频率'), '每周')
    const target = create.getByRole('spinbutton', { name: '每周目标次数' })
    await target.fill('8')
    await submitInvalid(create.getByRole('button', { name: '新建习惯' }), [create.getByLabel('习惯名称', { exact: true }), target])
    await create.getByRole('button', { name: '取消', exact: true }).click()
    await expect(create).toBeHidden()
    await page.getByRole('button', { name: '编辑 校验反馈习惯', exact: true }).click()
    const editor = page.getByRole('dialog', { name: '编辑习惯' })
    const date = editor.getByLabel('生效日期（北京时间）')
    await malformed(date)
    await submitInvalid(editor.getByRole('button', { name: '保存', exact: true }), [date])
    await editor.getByRole('button', { name: '取消', exact: true }).click()
    await expect(editor).toBeHidden()
    await page.getByRole('button', { name: '更多操作 校验反馈习惯', exact: true }).click()
    await page.getByRole('menuitem', { name: '查看记录与规则', exact: true }).click()
    const manager = page.getByRole('dialog', { name: '习惯管理' })
    await manager.getByRole('button', { name: '归档习惯', exact: true }).click()
    const effective = manager.getByLabel('生效日期（默认北京时间次日）')
    await malformed(effective)
    await submitInvalid(manager.getByRole('button', { name: '确认归档', exact: true }), [effective])
  })

  test('independent schedule and arrangement reject their own invalid controls', async ({ page, context }) => {
    const headers = await signIn(context.request)
    const day = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date(process.env.LIFEOS_V14_NOW!))
    const seed = await context.request.post('/api/plans', { headers, data: { title: '反馈独立日程', date: day } })
    expect(seed.status(), await seed.text()).toBe(201)
    await page.goto('/plans')
    const save = page.getByRole('dialog').getByRole('button', { name: '新建计划', exact: true })
    await submitInvalid(save, [page.getByPlaceholder('例如：复习 Python 基础')])
    await page.getByRole('button', { name: '编辑安排 · 双来源安排', exact: true }).click()
    const form = page.getByRole('dialog', { name: '编辑安排 · 双来源安排' })
    const date = form.getByLabel('安排日期（北京时间）')
    await malformed(date)
    await submitInvalid(form.getByRole('button', { name: '保存安排' }), [date])
    await form.getByRole('button', { name: 'Close', exact: true }).click()
    await expect(form).toBeHidden()
    await page.getByRole('button', { name: '编辑 反馈独立日程', exact: true }).click()
    const title = page.getByPlaceholder('例如：复习 Python 基础')
    await title.fill('')
    await submitInvalid(page.getByRole('button', { name: '保存', exact: true }), [title])
  })

  test('login and registration highlight missing fields and password mismatch', async ({ page }) => {
    await page.goto('/login')
    await page.getByRole('button', { name: '登录', exact: true }).click()
    const login = page.getByRole('dialog', { name: '登录 LifeOS' })
    await submitInvalid(login.getByRole('button', { name: '登录', exact: true }), [
      login.getByLabel('账号', { exact: true }), login.getByLabel('密码', { exact: true }),
    ])
    await login.getByRole('button', { name: '去注册' }).click()
    const register = page.getByRole('dialog', { name: '注册 LifeOS' })
    const create = register.getByRole('button', { name: '注册', exact: true })
    const account = register.getByLabel('账号', { exact: true })
    const nickname = register.getByLabel('昵称', { exact: true })
    const password = register.getByLabel('密码', { exact: true })
    const confirm = register.getByLabel('确认密码', { exact: true })
    await submitInvalid(create, [account, nickname, password, confirm])
    await account.fill('fixture-form-validation')
    await nickname.fill('表单校验测试')
    await password.fill('fixture-password')
    await confirm.fill('fixture-mismatch')
    await submitInvalid(create, [confirm])
    await expect(register.getByRole('alert')).toHaveText('两次输入的密码不一致')
  })

  test('recurrence edit and generation use the corresponding invalid fields', async ({ page, context }) => {
    await signIn(context.request)
    await page.goto('/plans')
    await page.getByRole('button', { name: '查看周期模板' }).click()
    await chooseOption(page.getByLabel('周期模板'), '月末模板')
    await page.getByRole('button', { name: '编辑周期规则' }).click()
    await chooseOption(page.getByLabel('修改范围'), '只修改这一次')
    const title = page.getByLabel('周期标题')
    await title.fill('')
    await submitInvalid(page.getByRole('button', { name: '保存周期规则' }), [page.getByRole('combobox', { name: '指定执行', exact: true }), title])
    await page.getByRole('button', { name: '取消编辑' }).click()
    const start = page.getByLabel('生成起日')
    await malformed(start)
    await submitInvalid(page.getByRole('button', { name: '生成该模板的执行' }), [start])
  })

  test('audit search marks both malformed dates', async ({ page, context }) => {
    await signIn(context.request)
    await page.goto('/history')
    await page.getByRole('button', { name: '查看审计时间线' }).click()
    const start = page.getByLabel('审计起日')
    const end = page.getByLabel('审计止日')
    await malformed(start)
    await malformed(end)
    await submitInvalid(page.getByRole('button', { name: '查询审计事件' }), [start, end])
  })

  test('goal, long-term plan and phase reminders mark an existing date rule on the picker', async ({ page, context }) => {
    const headers = await signIn(context.request)
    const seed = async (endpoint: string, data: object) => {
      const result = await context.request.post(endpoint, { headers: { ...headers, 'Idempotency-Key': randomUUID() }, data })
      expect(result.status(), await result.text()).toBe(201)
      return result.json() as Promise<{ id: string }>
    }
    const goal = await seed('/api/v2/goals', { name: '提醒反馈目标', start_date: '2025-01-01' })
    const plan = await seed('/api/v2/plans', { name: '提醒反馈计划', kind: 'staged', start_date: '2025-01-01', end_date: '2025-03-01' })
    const phase = await seed(`/api/v2/plans/${plan.id}/phases`, { name: '提醒反馈阶段', start_date: '2025-01-01', end_date: '2025-02-01' })
    const link = await context.request.put(`/api/v2/goals/${goal.id}/plans/${plan.id}`, { headers })
    expect(link.status(), await link.text()).toBe(204)
    for (const endpoint of [`/api/v2/goals/${goal.id}`, `/api/v2/plans/${plan.id}`, `/api/v2/phases/${phase.id}`]) {
      const row = await context.request.get(endpoint, { headers })
      expect(row.status(), await row.text()).toBe(200)
      const evaluate = await context.request.post(endpoint + '/actions', {
        headers, data: { action: 'evaluate', expected_revision: (await row.json()).revision, operation_id: randomUUID() },
      })
      expect(evaluate.status(), await evaluate.text()).toBe(200)
    }
    for (const screen of [`/goals/${goal.id}`, `/long-term-plans/${plan.id}`]) {
      await page.goto(screen)
      const actions = screen.startsWith('/goals')
        ? [page.getByRole('button', { name: '稍后提醒', exact: true })]
        : [
          page.locator('section').filter({ has: page.getByRole('heading', { name: '计划进度' }) }).getByRole('button', { name: '稍后提醒', exact: true }),
          page.locator(`[data-child-id="${phase.id}"]`).getByRole('button', { name: '稍后提醒', exact: true }),
        ]
      for (const action of actions) {
        await action.click()
        const dialog = page.getByRole('dialog', { name: '稍后提醒' })
        const date = dialog.getByLabel('提醒日期')
        await enterDate(date, '2025-01-01')
        await submitInvalid(dialog.getByRole('button', { name: '确认操作' }), [date], false, dialog)
        await expect(dialog.getByRole('alert')).toHaveText('提醒日期须晚于今天')
        await dialog.getByRole('button', { name: 'Close', exact: true }).click()
        await expect(dialog).toBeHidden()
      }
    }
  })
}
