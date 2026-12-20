import { randomBytes } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'
import { devSessionPorts } from '../fixtures/environment'

const [generalPort, reviewPort] = devSessionPorts.map(([port]) => port)
const general = `http://127.0.0.1:${generalPort}`
const review = `http://127.0.0.1:${reviewPort}`

test('same Chromium context keeps the two local development sessions and account data independent', async ({ context }) => {
  const password = randomBytes(24).toString('hex')
  const users = ['audit-b-general', 'audit-b-review', 'audit-b-relogin']
  const register = async (instance: string, username: string) => {
    const result = await context.request.post(instance + '/api/auth/register', {
      headers: { Origin: instance }, data: { username, nickname: username, password, confirm_password: password },
    })
    expect(result.status()).toBe(201)
  }
  const login = async (page: Page, instance: string, username: string) => {
    await page.goto(instance + '/tasks')
    await expect(page).toHaveURL(/\/login/)
    const dialog = page.getByRole('dialog')
    if (!(await dialog.isVisible())) await page.getByRole('button', { name: /^登\s*录$/u }).click()
    await dialog.getByLabel('账号').fill(username)
    await dialog.getByLabel('密码', { exact: true }).fill(password)
    await dialog.getByRole('button', { name: '登录', exact: true }).click()
    await expect(page).toHaveURL(instance + '/tasks')
    await expect(page.getByRole('link', { name: '账户设置' })).toContainText(username)
  }
  const createTask = async (page: Page, name: string) => {
    await page.getByRole('button', { name: '新建任务', exact: true }).click()
    await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
    const dialog = page.getByRole('dialog', { name: '新建任务' })
    await dialog.getByLabel('任务名称').fill(name)
    await dialog.getByRole('button', { name: '创建任务' }).click()
    await expect(page.getByRole('link', { name, exact: true })).toBeVisible()
  }
  await register(general, users[0])
  await register(review, users[1])
  await register(general, users[2])
  const first = await context.newPage()
  const second = await context.newPage()
  await login(first, general, users[0])
  await createTask(first, '通用隔离实例专属任务')
  await login(second, review, users[1])
  await createTask(second, '验收端口专属任务')

  const names = (await context.cookies()).filter(cookie => cookie.name.startsWith('lifeos_refresh')).map(cookie => cookie.name).sort()
  console.log('Development refresh cookie names:', names.join(', '))
  const renewed = first.waitForResponse(res => res.url() === general + '/api/auth/refresh')
  await first.reload()
  expect((await renewed).status(), 'the first origin must restore its session after logging into the second').toBe(200)
  expect(names).toEqual([`lifeos_refresh_dev_${generalPort}`, `lifeos_refresh_dev_${reviewPort}`].sort())
  await expect(first.getByRole('link', { name: '账户设置' })).toContainText(users[0])
  await expect(first.getByRole('link', { name: '通用隔离实例专属任务', exact: true })).toBeVisible()
  await expect(first.getByRole('link', { name: '验收端口专属任务', exact: true })).toHaveCount(0)
  await expect(second.getByRole('link', { name: '通用隔离实例专属任务', exact: true })).toHaveCount(0)

  await first.getByRole('link', { name: '账户设置' }).click()
  await first.getByRole('button', { name: '退出登录' }).click()
  await first.getByRole('button', { name: '确认退出' }).click()
  await expect(first).toHaveURL(/\/login/)
  await second.reload()
  await expect(second.getByRole('link', { name: '账户设置' })).toContainText(users[1])
  await expect(second.getByRole('link', { name: '验收端口专属任务', exact: true })).toBeVisible()

  await login(first, general, users[2])
  await expect(first.getByText('还没有任务', { exact: true })).toBeVisible()
  await second.reload()
  await expect(second.getByRole('link', { name: '账户设置' })).toContainText(users[1])
  await expect(second.getByRole('link', { name: '验收端口专属任务', exact: true })).toBeVisible()
})
