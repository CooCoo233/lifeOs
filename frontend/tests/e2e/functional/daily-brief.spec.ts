import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import type { Page, Route } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import { appOrigin, backend, databaseScript, otherAccount, password, python } from '../fixtures/environment'
import { expect, test } from '../fixtures/test'

const path = apiRoutes.dailyBrief.current
const retryPath = apiRoutes.dailyBrief.retry
const accountBriefDate = '2026-11-16'
const shanghaiMorning = '2026-11-16T02:00:00Z'
const base = { brief_date: accountBriefDate, timezone: 'Asia/Shanghai', server_time: shanghaiMorning,
  fetched_at: null, published_at: null, manual_retry_available: false, unavailable_reason: null, items: [] }
const pending = { ...base, status: 'pending' }
const unavailable = { ...base, status: 'unavailable', unavailable_reason: 'not_collected', manual_retry_available: true }
const exhausted = { ...unavailable, unavailable_reason: 'generation_unavailable', manual_retry_available: false }
const items = ['tech_news', 'knowledge', 'joke', 'inspiration'].map((category, index) => ({
  id: `11000000-0000-4000-8000-00000000000${index + 1}`, category, title: `正式标题 ${index + 1}`,
  summary: `简短摘要 ${index + 1}`, content: `完整正文 ${index + 1}`, source_name: `正式来源 ${index + 1}`,
  source_url: index === 0 ? 'https://example.org/news' : null,
  published_at: index === 0 ? '2026-11-16T01:30:00Z' : null, display_order: index + 1,
}))
const ready = (count = 4) => ({ ...base, status: 'ready', fetched_at: shanghaiMorning,
  published_at: shanghaiMorning, items: items.slice(0, count) })
const knowledge = (count = 4) => ({ ...ready(count),
  items: items.slice(0, count).map((item) => ({ ...item, category: 'knowledge' })) })

const brief = (page: Page) => page.getByRole('region', { name: '每日简报' })
const fallback = (page: Page) => brief(page).getByRole('heading', { name: '为什么程序员把闹钟设在 06:01？' })
const progress = (page: Page) => page.getByRole('progressbar', { name: /整体完成率/ })

for (const [width, height, count] of [[1280, 800, 2], [1440, 900, 3], [1920, 1080, 4]]) {
  test(`Daily Brief ready ${count} 条、单卡开合和 ${width}px 布局`, async ({ signedIn: page }, info) => {
    await page.setViewportSize({ width, height })
    let release!: () => void
    const hold = new Promise<void>((resolve) => { release = resolve })
    await page.route('**' + path, async (route) => { await hold; await route.fulfill({ json: knowledge(count) }) })
    let posts = 0
    await page.route('**' + retryPath, async (route) => { posts++; await route.abort() })
    await page.context().route('https://example.org/news', (route) => route.fulfill({ body: '原文测试', contentType: 'text/plain' }))
    try {
      await page.goto('/dashboard')
      await expect(brief(page).getByRole('status')).toContainText('正在读取今日简报')
      await expect(progress(page)).toBeVisible()
    } finally {
      release()
    }
    const section = brief(page)
    const cards = section.getByRole('article')
    await expect(cards).toHaveCount(2)
    await expect(cards.getByText('每日知识', { exact: true })).toHaveCount(2)
    await expect(fallback(page)).toHaveCount(0)
    await expect(cards.first()).toContainText('正式来源 1')
    await expect(cards.first().locator('time')).toHaveText('2026-11-16 09:30（北京时间）')
    await expect(cards.first().locator('time')).toHaveAttribute('datetime', '2026-11-16T01:30:00Z')
    await expect(cards.nth(1).locator('time')).toHaveCount(0)
    await expect(cards.nth(1).getByRole('link')).toHaveCount(0)
    const [left, right] = [await cards.first().boundingBox(), await cards.nth(1).boundingBox()]
    expect(left?.width).toBe(right?.width)
    expect(left?.y).toBe(right?.y)
    await cards.first().getByRole('button', { name: '展开内容' }).press('Enter')
    await expect(cards.first()).toContainText('完整正文 1')
    await cards.nth(1).getByRole('button', { name: '展开内容' }).press('Space')
    await expect(cards.first().getByRole('button', { name: '展开内容' })).toBeVisible()
    await expect(cards.nth(1)).toContainText('完整正文 2')
    if (count > 2) {
      await section.getByRole('button', { name: `查看另外 ${count - 2} 条 ↓` }).click()
      await expect(cards).toHaveCount(count)
      await section.getByRole('button', { name: '收起多余内容 ↑' }).click()
      await expect(cards).toHaveCount(2)
    }
    const link = section.getByRole('link', { name: '查看原文' })
    await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    const [popup] = await Promise.all([page.context().waitForEvent('page'), link.click()])
    await expect(popup).toHaveURL('https://example.org/news')
    expect(await popup.evaluate(() => window.opener === null)).toBe(true)
    await popup.close()
    const fits = () => page.evaluate(() => document.documentElement.scrollWidth === document.documentElement.clientWidth
      && [...document.querySelectorAll('.brief__item')].every((card) => card.scrollWidth <= card.clientWidth))
    expect(await fits()).toBe(true)
    await info.attach('ready', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
    await page.route('**' + path, (route) => route.fulfill({ json: unavailable }))
    await page.reload()
    await expect(fallback(page)).toBeVisible()
    await expect(section.getByRole('status')).toContainText('暂不可用')
    await expect(progress(page)).toBeVisible()
    expect(await fits()).toBe(true)
    await info.attach('fallback', { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
    expect(posts).toBe(0)
  })
}

test('Daily Brief 保留旧混合简报的分类、原文与顺序', async ({ signedIn: page }) => {
  await page.route('**' + path, (route) => route.fulfill({ json: ready() }))
  await page.goto('/dashboard')
  const section = brief(page)
  await section.getByRole('button', { name: '查看另外 2 条 ↓' }).click()
  const cards = section.getByRole('article')
  await expect(cards.getByRole('heading')).toHaveText(items.map((item) => item.title))
  for (const [index, label] of ['科技资讯', '每日知识', '趣味内容', '每日思考'].entries()) {
    await expect(cards.nth(index).getByText(label, { exact: true })).toBeVisible()
  }
  await expect(cards.first().getByRole('link', { name: '查看原文' })).toHaveAttribute('target', '_blank')
  await expect(fallback(page)).toHaveCount(0)
})

test('Daily Brief 故障、畸形数据和非法字段仅显示本地笑话', async ({ signedIn: page }) => {
  const invalid = [
    { ...ready(), items: null }, { ...ready(), brief_date: '2026-02-30' }, { ...ready(), timezone: 'UTC' },
    { ...ready(), status: 'unknown' }, { ...ready(), manual_retry_available: 'false' },
    ready(1), { ...knowledge(), items: [...knowledge().items, { ...knowledge().items[0],
      id: '11000000-0000-4000-8000-000000000005', display_order: 5 }] },
    { ...ready(), items: [{ ...items[0], summary: undefined }, items[1]] },
    { ...ready(), items: [items[0], { ...items[1], id: items[0].id }] },
    { ...ready(), items: [{ ...items[0], category: 'sports' }, items[1]] },
    { ...ready(), items: [{ ...items[0], source_url: 'javascript:void(0)' }, items[1]] },
    { ...ready(), items: [{ ...items[0], source_name: ' ' }, items[1]] },
    { ...ready(), items: [{ ...items[0], display_order: 2 }, items[1]] },
  ]
  const responses: ((route: Route) => Promise<void>)[] = [
    (route) => route.fulfill({ status: 500 }), (route) => route.abort('internetdisconnected'),
    (route) => route.fulfill({ body: '{' }), ...invalid.map((json) => (route: Route) => route.fulfill({ json })),
  ]
  let next = 0
  await page.route('**' + path, (route) => responses[next++](route))
  let posts = 0
  await page.route('**' + retryPath, async (route) => { posts++; await route.abort() })
  await page.goto('/dashboard')
  for (const [index] of responses.entries()) {
    if (index > 0) await brief(page).getByRole('button', { name: '刷新简报' }).click()
    await expect(brief(page).getByRole('button', { name: '刷新简报' })).toBeEnabled()
    await expect(fallback(page)).toBeVisible()
    await expect(brief(page).getByRole('article')).toHaveCount(1)
    await expect(brief(page).getByRole('button', { name: '重新采集' })).toHaveCount(0)
    await expect(progress(page)).toBeVisible()
    expect(next).toBe(index + 1)
  }
  expect(posts).toBe(0)
})

for (const outcome of ['ready', 'pending', 'exhausted', 'timeout', 'challenge'] as const) {
  test(`Daily Brief 手动重试结果 ${outcome}，每次点击最多一个 POST`, async ({ signedIn: page }) => {
    let gets = 0
    let posts = 0
    await page.route('**' + path, (route) => {
      gets++
      return route.fulfill({ json: gets === 1 ? unavailable : exhausted })
    })
    let release!: () => void
    const hold = new Promise<void>((resolve) => { release = resolve })
    await page.route('**' + retryPath, async (route) => {
      posts++
      await hold
      if (outcome === 'timeout') return route.abort().catch(() => {})
      if (outcome === 'challenge') return route.fulfill({ status: 401, headers: { 'WWW-Authenticate': 'Bearer' } })
      await route.fulfill({ status: outcome === 'pending' ? 202 : 200,
        json: outcome === 'ready' ? knowledge(2) : outcome === 'pending' ? pending : exhausted })
    })
    await page.goto('/dashboard')
    const collect = brief(page).getByRole('button', { name: '重新采集' })
    await expect(collect).toBeEnabled()
    expect(posts).toBe(0)
    if (outcome === 'timeout') await page.evaluate(() => {
      const original = AbortSignal.timeout
      AbortSignal.timeout = () => original.call(AbortSignal, 600)
    })
    try {
      await collect.evaluate((button: HTMLButtonElement) => { button.click(); button.click() })
      await expect(brief(page).getByRole('button', { name: '正在采集…' })).toBeDisabled()
      expect(posts).toBeLessThanOrEqual(1)
      if (outcome === 'timeout') {
        await expect(brief(page).getByRole('status')).toContainText('无法确认采集结果')
      }
    } finally {
      release()
    }
    if (outcome === 'ready') await expect(brief(page).getByRole('article')).toHaveCount(2)
    else {
      await expect(fallback(page)).toBeVisible()
      await expect(brief(page).getByRole('status')).toContainText(
        outcome === 'pending' ? '准备中' : outcome === 'exhausted' ? '次数已用完' : '无法确认采集结果')
      const refresh = brief(page).getByRole('button', { name: '刷新简报' })
      await expect(refresh).toBeEnabled()
      await expect(collect).toHaveCount(0)
      await refresh.click()
      await expect(brief(page).getByRole('status')).toContainText('次数已用完')
    }
    expect(posts).toBe(1)
    expect(gets).toBe(outcome === 'ready' ? 1 : 2)
  })
}

test('Daily Brief GET 超时，已有统计继续可用', async ({ signedIn: page }) => {
  let release!: () => void
  const hold = new Promise<void>((resolve) => { release = resolve })
  await page.route('**' + path, async (route) => { await hold; await route.abort().catch(() => {}) })
  try {
    await page.goto('/dashboard')
    await expect(brief(page).getByRole('status')).toContainText('正在读取')
    await expect(progress(page)).toBeVisible()
    await expect(fallback(page)).toBeVisible({ timeout: 18_000 })
    await expect(brief(page).getByRole('button', { name: '刷新简报' })).toBeEnabled()
  } finally {
    release()
  }
})

test('Daily Brief 沿用 Bearer 续期，退出重登丢弃旧账号迟到的 GET', async ({ signedIn: page }) => {
  let reads = 0
  let posts = 0
  let release!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  await page.route('**' + retryPath, async (route) => { posts++; await route.abort() })
  await page.route('**' + path, async (route) => {
    reads++
    if (reads === 1) return route.fulfill({ status: 401, headers: { 'WWW-Authenticate': 'Bearer' } })
    if (reads === 2) {
      await held
      return route.fulfill({ json: { ...ready(2), items: [{ ...items[0], title: '迟到的旧账号简报' }, items[1]] } })
    }
    return route.fulfill({ json: ready(2) })
  })
  try {
    await page.goto('/dashboard')
    await expect.poll(() => reads).toBe(2)
    await expect(brief(page).getByRole('status')).toContainText('正在读取')
    await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '设置' }).click()
    await page.getByRole('button', { name: '退出登录', exact: true }).click()
    await page.getByRole('dialog', { name: '退出登录' }).getByRole('button', { name: '确认退出' }).click()
    await expect(page).toHaveURL(/\/login$/)
    await expect(brief(page)).toHaveCount(0)
    await page.getByRole('button', { name: '登录', exact: true }).click()
    const login = page.getByRole('dialog', { name: '登录 LifeOS' })
    await login.getByLabel('账号', { exact: true }).fill(otherAccount)
    await login.getByLabel('密码', { exact: true }).fill(password)
    await login.getByRole('button', { name: /^登\s*录$/ }).click()
    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(brief(page).getByRole('heading', { name: '正式标题 1' })).toBeVisible()
    const late = page.waitForResponse((response) => response.url().endsWith(path) && response.status() === 200)
    release()
    await late
    await expect(brief(page).getByRole('heading', { name: '正式标题 1' })).toBeVisible()
    await expect(brief(page).getByRole('heading', { name: '迟到的旧账号简报' })).toHaveCount(0)
    expect(posts).toBe(0)
  } finally {
    release()
  }
})

test('Daily Brief 使用服务器北京时间日期，跨日和焦点变化不触发采集', async ({ signedIn: page }) => {
  await page.clock.install({ time: new Date('2024-11-15T10:00:00+08:00') })
  const beforeMidnight = '2026-11-16T15:59:55Z'
  let gets = 0
  let posts = 0
  await page.route('**' + path, (route) => {
    gets++
    return route.fulfill({ json: { ...ready(2), server_time: beforeMidnight } })
  })
  await page.route('**' + retryPath, async (route) => { posts++; await route.abort() })
  await page.goto('/dashboard')
  await expect(brief(page).getByText(accountBriefDate, { exact: true })).toBeVisible()
  await page.clock.fastForward(6000)
  await expect(brief(page).getByRole('status')).toContainText('北京时间已跨日')
  await expect(fallback(page)).toBeVisible()
  await page.getByRole('button', { name: '前一天' }).click()
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  expect(gets).toBe(1)
  expect(posts).toBe(0)
})

test('Daily Brief 真实 HTTP 验证读取、并发、次数及双账号全局简报', async ({ request, testToken, signedIn: page }) => {
  const arrange = (mode: string) => promisify(execFile)(python, [databaseScript, 'brief-scenario', mode], { cwd: backend })
  const bearer = { Authorization: `Bearer ${testToken}` }
  const read = () => request.get(path, { headers: bearer })
  const post = () => request.post(retryPath, { headers: { ...bearer, Origin: appOrigin } })
  expect((await request.get(path)).status()).toBe(401)
  expect((await request.post(retryPath)).status()).toBe(401)
  try {
    await arrange('pending')
    expect(await (await read()).json()).toMatchObject({ status: 'pending', manual_retry_available: false })
    const tooEarly = await post()
    expect(tooEarly.status()).toBe(200)
    expect(await tooEarly.json()).toMatchObject({ status: 'pending' })

    await arrange('unavailable')
    for (let n = 0; n < 2; n++) {
      const response = await read()
      expect(response.status()).toBe(200)
      expect(response.headers()['cache-control']).toBe('no-store')
      expect(await response.json()).toMatchObject(unavailable)
    }
    const noMaterial = { ...exhausted, unavailable_reason: 'insufficient_content' }
    expect(await (await post()).json()).toMatchObject(noMaterial)
    expect(await (await post()).json()).toMatchObject(noMaterial)

    await arrange('ready')
    expect(await (await read()).json()).toMatchObject({ status: 'unavailable', manual_retry_available: true })
    const first = post()
    try {
      await expect.poll(async () => (await (await read()).json()).status).toBe('pending')
      const concurrent = await post()
      expect(concurrent.status()).toBe(202)
      expect(await concurrent.json()).toMatchObject({ status: 'pending' })
    } finally {
      await arrange('release')
      const published = await first
      expect(published.status()).toBe(200)
      expect(await published.json()).toMatchObject({ status: 'ready' })
    }
    const result = await (await read()).json()
    expect(result.items).toHaveLength(4)
    expect(result.items.map((item: { category: string }) => item.category)).toEqual(Array(4).fill('knowledge'))
    expect(await (await post()).json()).toEqual(result)
    const second = await request.post(apiRoutes.auth.login, { data: { username: otherAccount, password } })
    expect(second.status()).toBe(200)
    const other = await request.get(path, { headers: { Authorization: `Bearer ${(await second.json()).access_token}` } })
    expect(await other.json()).toEqual(result)
    await page.goto('/dashboard')
    await expect(brief(page).getByRole('article')).toHaveCount(2)
    await expect(brief(page).getByRole('heading', { name: result.items[0].title })).toBeVisible()
    await expect(progress(page)).toBeVisible()
  } finally {
    await arrange('live')
  }
})

test('Daily Brief 真实单条发布占满内容宽度，摘要与正文相同不显示开合按钮', async ({ request, testToken, signedIn: page }, info) => {
  const arrange = (mode: string) => promisify(execFile)(python, [databaseScript, 'brief-scenario', mode], { cwd: backend })
  try {
    await arrange('single')
    const response = await request.post(retryPath, { headers: { Authorization: `Bearer ${testToken}`, Origin: appOrigin } })
    expect(response.status()).toBe(200)
    const result = await response.json()
    expect(result.items).toHaveLength(1)
    expect(result.items[0]).toMatchObject({ category: 'knowledge', title: '唯一合格知识', display_order: 1 })
    await page.goto('/dashboard')
    const section = brief(page)
    const card = section.getByRole('article')
    for (const [width, height] of [[1280, 800], [1440, 900], [1920, 1080]]) {
      await page.setViewportSize({ width, height })
      await expect(card).toHaveCount(1)
      await expect(card.getByRole('heading', { name: '唯一合格知识' })).toBeVisible()
      await expect(card.getByText('单条知识正文', { exact: true })).toBeVisible()
      await expect(section.getByRole('button', { name: /展开内容|查看另外/ })).toHaveCount(0)
      await expect(progress(page)).toBeVisible()
      expect(await card.evaluate((item) => item.getBoundingClientRect().width === item.parentElement?.getBoundingClientRect().width
        && item.scrollWidth <= item.clientWidth && document.documentElement.scrollWidth === document.documentElement.clientWidth)).toBe(true)
      await info.attach(`single-${width}`, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
    }
  } finally {
    await arrange('live')
  }
})
