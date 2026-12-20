import { mkdir } from 'node:fs/promises'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

/* 2026-12-20 网页模拟器同步验收：新建菜单/系统推荐、频率高级设置、
 * 休息灰卡、搜索小×与高亮、侧边栏无序号；截图存 review 目录。 */
const origin = 'http://127.0.0.1:4188'
const shots = join(homedir(), 'workspace/lifeos-web-review/sync-2026-12-20')

async function login(request: APIRequestContext) {
  const response = await request.post('/api/auth/login', {
    headers: { Origin: origin },
    data: { username: 'f3-b', password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true },
  })
  expect(response.status()).toBe(200)
  const body = await response.json()
  return { headers: { Authorization: 'Bearer ' + body.access_token }, user: body.user }
}

async function shot(page: Page, name: string) {
  await page.screenshot({ path: join(shots, name), fullPage: false })
}

test('2026-12-20 同步验收', async ({ page, context }) => {
  await mkdir(shots, { recursive: true })
  const { headers, user } = await login(context.request)
  const today = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Shanghai' })
  const yesterday = new Date(Date.parse(today) - 86_400_000).toISOString().slice(0, 10)

  const createHabit = async (name: string, note: string) => {
    const response = await context.request.post('/api/habits', {
      headers, data: { name, note, frequency_kind: 'daily', start_date: '2026-01-01' },
    })
    expect(response.status()).toBe(201)
    return (await response.json()).id as string
  }
  const runId = await createHabit('隔天跑步', '隔天一次，昨天已打卡')
  const readId = await createHabit('阅读二十分钟', '每天读一点')
  await createHabit('喝水', '每天八杯水，慢慢喝')
  /* 昨天实际打卡由 settings.lastActualDate 表达（新习惯规则今天才生效） */

  await page.goto('/')
  await page.evaluate(({ userId, runId: run, readId: read, yesterday: y }) => {
    const settings = {
      [ `habit:${run}` ]: {
        expectMode: 'manual', expectFrom: null, expectUntil: null, dailyTarget: null,
        unit: null, multi: false, goalId: null, longtermId: null, icon: 'run',
        habit_type: 'once', frequency: { type: 'interval', n: 2 }, marks: {},
        progress: {}, recoId: null, lastActualDate: y,
      },
      [ `habit:${read}` ]: {
        expectMode: 'long', expectFrom: null, expectUntil: null, dailyTarget: 20,
        unit: '分钟', multi: true, goalId: null, longtermId: null, icon: 'reading',
        habit_type: 'amount', frequency: { type: 'daily', n: 1 }, marks: {},
        progress: {}, recoId: null, lastActualDate: null,
      },
    }
    localStorage.setItem(`lifeos.web.item-settings.v1.${userId}`, JSON.stringify(settings))
  }, { userId: user.id, runId, readId, yesterday })
  await page.reload()
  await expect(page.getByRole('heading', { name: '今天的习惯' })).toBeVisible()
  await shot(page, '01-dashboard.png')

  // 总新建菜单：五入口分开 + 系统推荐四模块
  await page.getByRole('button', { name: '新建', exact: true }).click()
  const menu = page.getByRole('dialog', { name: '新建' })
  for (const label of ['习惯 — 每天重复的小事', '计划 — 某个时间要做的事',
    '任务 — 记下来，做完划掉', '目标 — 远处的事，拆成里程碑',
    '长期计划 — 跨越几个月的路，分阶段走', '系统推荐']) {
    await expect(menu.getByRole('button', { name: label })).toBeVisible()
  }
  await menu.getByRole('button', { name: '系统推荐' }).click()
  for (const module of ['运动健康', '生活作息', '工作效率', '财务管理', '学习成长']) {
    await expect(menu.getByText(module, { exact: true })).toBeVisible()
  }
  await shot(page, '02-create-menu-recommendations.png')
  await page.keyboard.press('Escape')

  // 习惯页：休息灰卡 exact 文案 + 图标 tile + 侧边栏无序号
  await page.goto('/habits')
  await expect(page.getByText('今天可休息')).toBeVisible()
  await expect(page.getByText('有些不用天天做的记录就在这里显示咯')).toBeVisible()
  await expect(page.locator('.rest-card', { hasText: '隔天跑步' })).toBeVisible()
  await expect(page.locator('[data-icon="reading"]')).toBeVisible()
  await expect(page.locator('.nav-badge')).toHaveCount(0)
  await shot(page, '03-habits-rest.png')

  // 习惯新建菜单推荐（习惯页分组）+ 添加后留在面板
  await page.getByRole('button', { name: '新增习惯' }).click()
  const habitMenu = page.getByRole('dialog', { name: '新建' })
  await habitMenu.getByRole('button', { name: '系统推荐' }).click()
  await expect(habitMenu.getByText('运动健康', { exact: true })).toBeVisible()
  await expect(habitMenu.getByText('工作效率')).toHaveCount(0)
  await shot(page, '04-habits-recommendations.png')
  await page.keyboard.press('Escape')

  // 编辑高级设置：频率四档只在高级设置
  await page.getByRole('button', { name: '编辑 阅读二十分钟' }).click()
  const form = page.getByRole('dialog', { name: '编辑习惯' })
  await expect(form.getByText('高级设置')).toBeVisible()
  await form.getByText('高级设置').click()
  for (const label of ['每日', '每周', '每月', '自定义间隔']) {
    await expect(form.getByRole('button', { name: label, exact: true })).toBeVisible()
  }
  await expect(form.getByLabel('今日完成量')).toHaveValue('20')
  await shot(page, '05-habit-advanced.png')
  await page.keyboard.press('Escape')

  // 搜索：小×有内容才出现、回车跳第一并高亮、保留内容
  const search = page.getByRole('textbox', { name: '全局搜索，支持拼音' })
  await expect(page.getByRole('button', { name: '清空搜索' })).toHaveCount(0)
  await search.fill('阅读')
  await expect(page.getByRole('button', { name: '清空搜索' })).toBeVisible()
  await shot(page, '06-search-dropdown.png')
  await search.press('Enter')
  await expect(page.locator('.search-flash')).toHaveCount(1)
  await expect(search).toHaveValue('阅读')
  await shot(page, '07-search-highlight.png')

  // 目标/长期计划/任务菜单推荐分组
  await page.goto('/goals')
  await page.getByRole('button', { name: '新建目标', exact: true }).first().click()
  const goalMenu = page.getByRole('dialog', { name: '新建目标' })
  await goalMenu.getByRole('button', { name: '系统推荐' }).click()
  await expect(goalMenu.getByText('财务管理', { exact: true })).toBeVisible()
  await shot(page, '08-goals-recommendations.png')
  await page.keyboard.press('Escape')

  await page.goto('/long-term-plans')
  await page.getByRole('button', { name: '新建长期计划', exact: true }).click()
  const longMenu = page.getByRole('dialog', { name: '新建长期计划' })
  await longMenu.getByRole('button', { name: '系统推荐' }).click()
  await expect(longMenu.getByText('学习成长', { exact: true })).toBeVisible()
  await shot(page, '09-longterm-recommendations.png')
  await page.keyboard.press('Escape')

  await page.goto('/tasks')
  await page.getByRole('button', { name: '新建任务', exact: true }).click()
  const taskMenu = page.getByRole('dialog', { name: '新建任务' })
  await taskMenu.getByRole('button', { name: '系统推荐' }).click()
  await expect(taskMenu.getByText('工作效率', { exact: true })).toBeVisible()
  await shot(page, '10-tasks-recommendations.png')
  await page.keyboard.press('Escape')

  // 设置开关
  await page.goto('/settings')
  await expect(page.getByText('全完成庆祝')).toBeVisible()
  await expect(page.getByText('系统推荐入口')).toBeVisible()
  await shot(page, '11-settings.png')

  // 窄宽不溢出
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/habits')
  await expect(page.getByText('有些不用天天做的记录就在这里显示咯')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await shot(page, '12-habits-narrow.png')
})
