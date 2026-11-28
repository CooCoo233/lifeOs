import { expect, test, type Page } from '@playwright/test'
import { apiRoutes } from '../../src/config/api'
import { dailyBriefMock } from '../../src/data/dailyBriefMock'
import { addDays } from '../../src/utils/date'

const date = '2026-11-16'
const origin = 'http://127.0.0.1:4181'
const demoUrl = 'https://example.com/'
const taskTitle = '整理本周资料'
const timestamp = date + 'T02:00:00Z'
const viewports = [{ width: 1280, height: 800 }, { width: 1440, height: 900 }, { width: 1920, height: 1080 }]

async function openDashboard(page: Page) {
  let task = { id: 'brief-task', title: taskTitle, due: date, priority: 'medium', status: 'todo', note: null,
    created_at: timestamp, updated_at: timestamp }
  const unexpected: string[] = []
  const habits = ['晨间阅读', '每日运动'].map((name, index) => ({
    id: `brief-habit-${index + 1}`, name, createdAt: date, status: 'active',
    current_rule: { name, effective_from: date, status: 'active', note: null,
      frequency_kind: 'daily', weekly_target: null, created_at: timestamp },
  }))
  await page.clock.setFixedTime(new Date(date + 'T10:00:00+08:00'))
  await page.context().route('**/*', async (route) => {
    const url = new URL(route.request().url())
    const method = route.request().method()
    const path = url.pathname
    const send = (json: unknown) => route.fulfill({ json })
    if (url.href === demoUrl && method === 'GET' && route.request().isNavigationRequest()) {
      return route.fulfill({ contentType: 'text/plain; charset=utf-8', body: '演示链接（测试拦截）' })
    }
    if (url.origin === origin && !path.startsWith('/api/')) return route.continue()
    if (url.origin === origin && method === 'POST' && path === apiRoutes.auth.refresh) {
      const claims = Buffer.from(JSON.stringify({ exp: Date.parse(timestamp) / 1000 + 3600, sid: 'a'.repeat(32) })).toString('base64url')
      return send({ access_token: `demo.${claims}.demo`, token_type: 'bearer',
        user: { id: 1, username: 'brief-demo', nickname: '演示用户' } })
    }
    if (url.origin === origin && method === 'GET') {
      if (path === apiRoutes.dailyBrief.current) return send({
        brief_date: date, timezone: 'Asia/Shanghai', status: 'ready', server_time: timestamp,
        fetched_at: timestamp, published_at: timestamp, manual_retry_available: false, unavailable_reason: null,
        items: dailyBriefMock.map((item, index) => ({
          id: `11000000-0000-4000-8000-00000000000${index + 1}`, category: item.category,
          title: item.title, summary: item.summary, content: item.content, source_name: item.source,
          source_url: item.url ?? null, published_at: item.publishedAt ? new Date(item.publishedAt).toISOString() : null,
          display_order: index + 1,
        })),
      })
      if (path === apiRoutes.habits.list) return send(habits)
      if (path === apiRoutes.habits.checkins) return send([{ habitId: habits[0].id, date, completed: true }])
      if (path === apiRoutes.habits.stats) {
        const start = url.searchParams.get('start_date') ?? date
        const end = url.searchParams.get('end_date') ?? date
        const current = { done: 1, total: 2, rate: 50 }
        const empty = { done: 0, total: 0, rate: null }
        const items = habits.map((habit, index) => ({
          habit_id: habit.id, createdAt: habit.createdAt, rule: habit.current_rule,
          completed: index === 0, streak: index === 0 ? 1 : 0,
        }))
        const days = []
        for (let day = start; day <= end; day = addDays(day, 1)) {
          days.push({ date: day, items: day === date ? items : [], completion: day === date ? current : empty })
        }
        return send({ days, completion: start <= date && date <= end ? current : empty })
      }
      if (path === apiRoutes.plans.list) return send([
        { id: 'brief-plan-1', title: '整理阅读笔记', date, time: '09:30', done: true },
        { id: 'brief-plan-2', title: '安排明日重点', date, done: false },
      ])
      if (path === apiRoutes.tasks.list) return send([task])
    }
    if (url.origin === origin && method === 'PATCH' && path === apiRoutes.tasks.detail(task.id)) {
      task = { ...task, status: route.request().postDataJSON().status }
      return send(task)
    }
    unexpected.push(method + ' ' + url.origin + path)
    return route.abort()
  })
  await page.goto('/dashboard')
  await expect(page.getByRole('progressbar', { name: '今日整体完成率' })).toBeVisible()
  await expect(page.getByRole('button', { name: `切换任务完成 ${taskTitle}` })).toBeVisible()
  await page.evaluate(() => document.fonts.ready.then(() => undefined))
  return unexpected
}

function dailyBrief(page: Page) {
  return page.getByRole('region', { name: '每日简报' })
}

async function layout(page: Page) {
  return dailyBrief(page).evaluate((section) => {
    const box = (element: Element) => {
      const rect = element.getBoundingClientRect()
      return { x: rect.x, y: rect.y, width: rect.width, height: rect.height }
    }
    const cards = [...section.querySelectorAll('article')].filter((card) => card.getClientRects().length > 0)
    const main = section.closest('main')!
    const hero = main.querySelector('.dashboard__hero')!
    const workspace = main.querySelector('.dashboard__grid')!
    return {
      width: document.documentElement.clientWidth,
      documentWidth: document.documentElement.scrollWidth,
      mainWidth: main.clientWidth,
      mainScrollWidth: main.scrollWidth,
      hero: box(hero),
      section: box(section),
      workspace: box(workspace),
      cards: cards.map((card) => ({
        ...box(card),
        fits: card.scrollWidth <= card.clientWidth && card.scrollHeight <= card.clientHeight,
      })),
    }
  })
}

for (const viewport of viewports) {
  const size = `${viewport.width}x${viewport.height}`
  test(`Daily Brief ${size} 两列布局、展开与原有工作区位置`, async ({ page }, info) => {
    await page.setViewportSize(viewport)
    const unexpected = await openDashboard(page)
    const brief = dailyBrief(page)
    await expect(brief.getByRole('article')).toHaveCount(2)
    const collapsed = await layout(page)
    expect(collapsed.documentWidth).toBe(collapsed.width)
    expect(collapsed.mainScrollWidth).toBe(collapsed.mainWidth)
    expect(collapsed.section.width).toBe(collapsed.mainWidth)
    expect(collapsed.section.x).toBe(collapsed.hero.x)
    expect(collapsed.workspace.x).toBe(collapsed.hero.x)
    expect(collapsed.section.y - (collapsed.hero.y + collapsed.hero.height)).toBe(20)
    expect(collapsed.workspace.y - (collapsed.section.y + collapsed.section.height)).toBe(20)
    expect(collapsed.cards[0].width).toBe(collapsed.cards[1].width)
    expect(collapsed.cards[0].y).toBe(collapsed.cards[1].y)
    for (const card of collapsed.cards) {
      expect(card.height).toBeGreaterThanOrEqual(168)
      expect(card.height).toBeLessThanOrEqual(190)
      expect(card.fits).toBe(true)
    }
    const screenshot = await page.screenshot({ fullPage: true, animations: 'disabled',
      path: info.outputPath(`daily-brief-${size}.png`) })
    await info.attach(`daily-brief-${size}`, { body: screenshot, contentType: 'image/png' })

    await brief.getByRole('article').first().getByRole('button', { name: '展开内容' }).click()
    await brief.getByRole('button', { name: '查看另外 2 条 ↓' }).click()
    await expect(brief.getByRole('article')).toHaveCount(4)
    const expanded = await layout(page)
    expect(expanded.cards.every((card) => card.width === collapsed.cards[0].width && card.fits)).toBe(true)
    expect(expanded.cards[1].height).toBe(collapsed.cards[1].height)
    expect(expanded.workspace.y).toBeGreaterThan(collapsed.workspace.y)
    expect(expanded.hero).toEqual(collapsed.hero)
    expect(expanded.documentWidth).toBe(expanded.width)
    expect(unexpected).toEqual([])
    await info.attach('layout.json', { body: JSON.stringify({ viewport, collapsed, expanded }, null, 2),
      contentType: 'application/json' })
  })
}

test('默认两条，额外两条可折叠，键盘每次展开一张卡片', async ({ page }) => {
  const unexpected = await openDashboard(page)
  const brief = dailyBrief(page)
  await expect(brief.getByText('Daily Brief · 每天 06:00 更新', { exact: true })).toBeVisible()
  await expect(brief.getByText(date, { exact: true })).toBeVisible()
  const agent = brief.getByRole('article', { name: 'AI Agent 正在从问答工具走向任务执行' })
  const sky = brief.getByRole('article', { name: '为什么晴朗的天空通常是蓝色的？' })
  const more = brief.getByRole('button', { name: '查看另外 2 条 ↓' })
  await expect(brief.getByRole('article')).toHaveCount(2)
  await expect(agent.getByText('2026-11-16 09:30')).toBeVisible()
  await expect(sky.locator('time')).toHaveCount(0)
  await expect(sky.getByRole('link')).toHaveCount(0)
  await agent.getByRole('button', { name: '展开内容' }).press('Enter')
  await expect(agent.getByText(/传统 AI 助手主要围绕单轮问答展开/)).toBeVisible()
  await expect(sky.getByText(/太阳光包含多种不同波长/)).toBeHidden()
  await sky.getByRole('button', { name: '展开内容' }).press('Space')
  await expect(brief.getByRole('button', { name: '收起内容', exact: true })).toHaveCount(1)
  await expect(sky.getByText(/太阳光包含多种不同波长/)).toBeVisible()
  await expect(agent.getByRole('button', { name: '展开内容' })).toBeVisible()
  await expect(agent.getByText(/传统 AI 助手主要围绕单轮问答展开/)).toBeHidden()
  await expect(sky.getByText(/太阳光包含多种不同波长/)).toBeVisible()
  await more.press('Enter')
  await expect(brief.getByRole('article')).toHaveCount(4)
  await expect(brief.getByRole('article', { name: '程序员为什么喜欢黑夜？' })).toBeVisible()
  await expect(brief.getByRole('article', { name: '复杂的问题，往往需要简单的第一步' })).toBeVisible()
  await brief.getByRole('button', { name: '收起多余内容 ↑' }).press('Space')
  await expect(brief.getByRole('article')).toHaveCount(2)
  await expect(more).toBeFocused()
  await page.reload()
  await expect(brief.getByRole('article')).toHaveCount(2)
  await expect(brief.getByRole('button', { name: '收起内容', exact: true })).toHaveCount(0)
  expect(unexpected).toEqual([])
})

test('演示链接用独立标签页打开，既有总览快捷操作仍更新原统计', async ({ page }) => {
  const unexpected = await openDashboard(page)
  const brief = dailyBrief(page)
  const link = brief.getByRole('link', { name: '查看原文' })
  await expect(brief.getByRole('link')).toHaveCount(1)
  await expect(link).toHaveAttribute('target', '_blank')
  await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  const [popup] = await Promise.all([page.context().waitForEvent('page'), link.click()])
  await expect(popup).toHaveURL(demoUrl)
  expect(await popup.evaluate(() => window.opener)).toBeNull()
  await expect(popup.getByText('演示链接（测试拦截）')).toBeVisible()
  await popup.close()
  await expect(page).toHaveURL(/\/dashboard$/)
  const rate = page.getByRole('progressbar', { name: '今日整体完成率' })
  await expect(rate).toHaveAttribute('aria-valuenow', '40')
  await page.getByRole('button', { name: `切换任务完成 ${taskTitle}` }).click()
  await expect(rate).toHaveAttribute('aria-valuenow', '60')
  expect(unexpected).toEqual([])
})
