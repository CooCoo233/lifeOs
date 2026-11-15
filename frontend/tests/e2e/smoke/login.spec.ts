import { chromium, type Page } from '@playwright/test'
import { createHmac } from 'node:crypto'
import { join } from 'node:path'
import { account, appOrigin, otherAccount, password, refreshCookie, viewports } from '../fixtures/environment'
import { dismissWithEscape, expectFocusIn, expectVisibleFocus } from '../fixtures/interaction'
import { workspaceScreens } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

test.use({ trace: 'off', screenshot: 'off', video: 'off' })

async function fillLogin(page: Page, username = account) {
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dialog.getByLabel('账号', { exact: true }).fill(username)
  const secret = dialog.getByLabel('密码', { exact: true })
  await secret.fill(password)
  return { dialog, secret }
}

async function pushRoute(page: Page, path: string) {
  await page.evaluate(async (target) => {
    // 使用当前应用已经安装的真实 Router，保留同一份内存会话。
    const root = document.querySelector('#app') as Element & {
      __vue_app__: { config: { globalProperties: { $router: { push: (path: string) => Promise<unknown> } } } }
    }
    await root.__vue_app__.config.globalProperties.$router.push(target)
  }, path)
}

test('真实登录后调整设备时间仍可访问所有受保护页面', async ({ page }) => {
  await page.clock.setFixedTime(new Date())
  const statuses = new Map<string, { status: number; bearer: boolean }>()
  page.on('response', async (response) => {
    const path = new URL(response.url()).pathname
    if (path.startsWith('/api/')) statuses.set(path, {
      status: response.status(),
      bearer: (await response.request().headerValue('authorization'))?.startsWith('Bearer ') === true,
    })
  })
  await page.goto('/login')
  const { secret } = await fillLogin(page)
  await secret.press('Enter')
  await expect(page).toHaveURL('/dashboard')
  await page.clock.setFixedTime(new Date(Date.now() + 45 * 60_000))
  const nav = page.getByRole('navigation', { name: '主导航' })
  for (const screen of ['habits', 'plans', 'tasks', 'history', 'settings', 'dashboard'] as const) {
    const heading = workspaceScreens[screen].heading
    await nav.getByRole('link', { name: screen === 'habits' ? '习惯' : heading, exact: true }).click()
    await expect(page).toHaveURL(`/${screen}`)
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
    await expect(page.getByText('自动化验收', { exact: true }).first()).toBeVisible()
  }
  for (const guest of ['/login', '/register'] as const) {
    await pushRoute(page, guest)
    await expect(page).toHaveURL('/dashboard')
    await expect(page.getByText('自动化验收', { exact: true })).toBeVisible()
  }
  await expect.poll(() => statuses.get('/api/auth/login')).toEqual({ status: 200, bearer: false })
  for (const path of ['/api/tasks', '/api/habits', '/api/plans']) {
    await expect.poll(() => statuses.get(path)).toEqual({ status: 200, bearer: true })
  }
  expect(statuses.has('/api/auth/me')).toBe(false)
})

test('浏览器快 45 分钟时仍能登录、刷新与恢复有效会话', async ({ page }, testInfo) => {
  await page.clock.setFixedTime(new Date(Date.now() + 45 * 60_000))
  const requests: { method: string; path: string; status: number; bearer: boolean; cookie: boolean }[] = []
  page.on('response', async (response) => {
    const path = new URL(response.url()).pathname
    if (!['/api/auth/login', '/api/auth/refresh', '/api/tasks'].includes(path)) return
    const request = response.request()
    requests.push({ method: request.method(), path, status: response.status(),
      bearer: (await request.headerValue('authorization'))?.startsWith('Bearer ') === true,
      cookie: (await request.headerValue('cookie'))?.includes(refreshCookie + '=') === true })
  })
  await page.goto('/tasks?filter=today#items')
  await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === '/tasks?filter=today#items')
  const { dialog, secret } = await fillLogin(page)
  await dialog.getByRole('checkbox', { name: '自动登录' }).check()
  const login = page.waitForResponse('**/api/auth/login')
  await secret.press('Enter')
  const signedIn = await login
  expect(signedIn.status()).toBe(200)
  const setCookie = await signedIn.headerValue('set-cookie')
  expect(Boolean(setCookie?.startsWith(refreshCookie + '='))).toBe(true)
  expect(Number.isFinite(Date.parse(signedIn.headers().date ?? ''))).toBe(true)
  await expect(page).toHaveURL('/tasks?filter=today#items')
  await expect(page.getByRole('radiogroup', { name: '筛选任务状态' })).toBeVisible()
  const cookie = (await page.context().cookies()).find(({ name }) => name === refreshCookie)
  expect(Boolean(cookie?.httpOnly && cookie.path === '/api/auth' && cookie.sameSite === 'Lax'
    && !cookie.secure && cookie.expires > 0)).toBe(true)
  expect(await page.evaluate((name) => document.cookie.includes(name) || localStorage.getItem('lifeos.auth.session') !== null,
    refreshCookie)).toBe(false)
  const initialRefreshes = requests.filter(({ path }) => path === '/api/auth/refresh').length
  await page.reload()
  await expect(page).toHaveURL('/tasks?filter=today#items')
  await expect(page.getByRole('radiogroup', { name: '筛选任务状态' })).toBeVisible()
  await expect.poll(() => requests.filter(({ path }) => path === '/api/auth/refresh').slice(initialRefreshes)).toEqual([
    { method: 'POST', path: '/api/auth/refresh', status: 200, bearer: false, cookie: true },
  ])
  await expect.poll(() => requests.filter(({ path }) => path === '/api/tasks')).toEqual([
    { method: 'GET', path: '/api/tasks', status: 200, bearer: true, cookie: false },
    { method: 'GET', path: '/api/tasks', status: 200, bearer: true, cookie: false },
  ])
  await testInfo.attach('Network 状态（不含凭证）', {
    body: JSON.stringify({ requests, cookieAttributes: setCookie?.split(';').slice(1).map((item) => item.trim()) }, null, 2),
    contentType: 'application/json',
  })
})

test('访客可访问登录页，键盘登录后回到原页面并可刷新恢复', async ({ page }) => {
  const restores: string[] = []
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/auth/refresh') restores.push(request.method())
  })
  await page.goto('/login')
  await expect(page).toHaveURL(/\/login$/)
  await page.goto('/tasks?filter=today#items')
  await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === '/tasks?filter=today#items')
  const trigger = page.getByRole('button', { name: '登录', exact: true })
  await expect(trigger).toBeVisible()
  await page.keyboard.press('Tab')
  await expectVisibleFocus(trigger)
  await page.keyboard.press('Enter')

  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dismissWithEscape(page, dialog, trigger)
  await trigger.press('Enter')
  await expectFocusIn(dialog)
  const username = dialog.getByLabel('账号', { exact: true })
  const secret = dialog.getByLabel('密码', { exact: true })
  await username.fill(account)
  await page.keyboard.press('Tab')
  await expect(secret).toBeFocused()
  await expect.poll(() => secret.evaluate((input) => {
    const wrapper = input.closest('.ant-input-affix-wrapper')
    return Boolean(input.matches(':focus-visible') && wrapper && getComputedStyle(wrapper).outlineStyle === 'solid')
  })).toBe(true)
  await secret.fill(password)
  const persist = dialog.getByRole('checkbox', { name: '自动登录' })
  await expect(persist).not.toBeChecked()
  await persist.press('Space')
  await expect(persist).toBeChecked()
  await secret.press('Enter')
  await expect(page).toHaveURL(/\/tasks\?filter=today#items$/)
  await expect(page.getByText('自动化验收', { exact: true })).toBeVisible()
  expect(restores).toEqual(['POST', 'POST'])
  await page.reload()
  await expect(page).toHaveURL(/\/tasks\?filter=today#items$/)
  await expect(page.getByText('自动化验收', { exact: true })).toBeVisible()
  expect(restores).toEqual(['POST', 'POST', 'POST'])
})

test('已登录访问游客页去总览，并发导航共享一次 Cookie 恢复', async ({ signedIn: page }) => {
  await page.addInitScript(() => {
    const state = { sawLogin: false }
    Object.assign(window, { lifeosAuthProbe: state })
    new MutationObserver(() => {
      if (document.querySelector('.login-page')) state.sawLogin = true
    }).observe(document, { subtree: true, childList: true })
  })
  let release!: () => void
  const hold = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/auth/refresh', async (route) => {
    await hold
    await route.continue()
  }, { times: 1 })
  const restoring = page.waitForRequest('**/api/auth/refresh')
  await page.goto('/login?redirect=/tasks')
  await restoring
  let restoreRequests = 1
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/auth/refresh') restoreRequests += 1
  })
  await page.evaluate(async () => {
    const router = (document.querySelector('#app') as Element & {
      __vue_app__: { config: { globalProperties: { $router: { push: (path: string) => Promise<unknown> } } } }
    }).__vue_app__.config.globalProperties.$router
    const first = router.push('/habits')
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))
    Object.assign(window, { lifeosNavigations: Promise.all([first, router.push('/register')]) })
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))
  })
  try {
    await expect(page.locator('.login-page')).toHaveCount(0)
  } finally {
    release()
  }
  await page.evaluate(() => (window as Window & { lifeosNavigations: Promise<unknown> }).lifeosNavigations)
  const assertDashboardWithoutFlash = async () => {
    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(page.getByText('自动化验收', { exact: true })).toBeVisible()
    expect(await page.evaluate(() => (window as Window & { lifeosAuthProbe: { sawLogin: boolean } }).lifeosAuthProbe.sawLogin)).toBe(false)
  }
  await assertDashboardWithoutFlash()
  expect(restoreRequests).toBe(1)
  await page.goto('/register')
  await assertDashboardWithoutFlash()
  await page.reload()
  await assertDashboardWithoutFlash()
})

for (const remember of [true, false]) {
  test(remember ? '自动登录可关闭并重启真实 Chromium，复用磁盘配置恢复一次会话'
    : '普通登录的会话 Cookie 在默认 Chromium 配置关闭后不保留', async ({}, info) => {
      const runDir = process.env.LIFEOS_E2E_RUN_DIR
      if (!runDir) throw new Error('必须使用隔离 E2E 运行器')
      const profile = join(runDir, remember ? 'auth-persistent-profile' : 'auth-session-profile')
      const launch = () => chromium.launchPersistentContext(profile, {
        baseURL: appOrigin, locale: 'zh-CN', timezoneId: 'Asia/Shanghai', viewport: viewports.Desktop,
      })
      const initial = await launch()
      try {
        const page = initial.pages()[0]
        await page.goto('/login')
        const { dialog, secret } = await fillLogin(page)
        if (remember) await dialog.getByRole('checkbox', { name: '自动登录' }).check()
        await secret.press('Enter')
        await expect(page).toHaveURL('/dashboard')
        expect((await initial.cookies()).some(({ name, expires }) =>
          name === refreshCookie && (remember ? expires > 0 : expires === -1))).toBe(true)
      } finally {
        await initial.close()
      }
      const reopened = await launch()
      try {
        const page = reopened.pages()[0]
        let restores = 0
        page.on('request', (request) => {
          if (new URL(request.url()).pathname === '/api/auth/refresh') restores += 1
        })
        const restored = page.waitForResponse('**/api/auth/refresh')
        await page.goto('/tasks?filter=today#items')
        const response = await restored
        const cookie = (await response.request().headerValue('cookie'))?.includes(refreshCookie + '=') === true
        expect({ status: response.status(), cookie }).toEqual({ status: remember ? 200 : 401, cookie: remember })
        if (!remember) {
          await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === '/tasks?filter=today#items')
          expect(restores).toBe(1)
          return
        }
        await expect(page).toHaveURL('/tasks?filter=today#items')
        await expect(page.getByText('自动化验收', { exact: true })).toBeVisible()
        for (const path of ['/settings', '/login', '/tasks']) await pushRoute(page, path)
        await expect(page).toHaveURL('/tasks')
        expect(restores).toBe(1)
        await info.attach('浏览器及恢复请求（不含凭证）', {
          body: JSON.stringify({ userAgent: await page.evaluate(() => navigator.userAgent), method: 'POST',
            path: '/api/auth/refresh', status: response.status(), cookie, restores }),
          contentType: 'application/json',
        })
      } finally {
        // 清除本轮隔离配置中的站点数据，避免在磁盘上留下测试令牌。
        try {
          const cdp = await reopened.newCDPSession(reopened.pages()[0])
          await cdp.send('Storage.clearDataForOrigin', { origin: appOrigin, storageTypes: 'all' })
        } finally {
          await reopened.close()
        }
      }
  })
}

test('过期 Access JWT 遇到并发 Bearer 401 时只刷新一次，并用新 JWT 重试', async ({ page }, info) => {
  const secret = process.env.LIFEOS_E2E_SECRET
  if (!secret) throw new Error('缺少隔离签名密钥')
  await page.route('**/api/auth/login', async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    const [header, payload] = body.access_token.split('.')
    const claims = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8'))
    const expired = header + '.' + Buffer.from(JSON.stringify({ ...claims, exp: Math.floor(Date.now() / 1000) - 1 })).toString('base64url')
    const token = expired + '.' + createHmac('sha256', secret).update(expired).digest('base64url')
    await route.fulfill({ response, json: { ...body, access_token: token } })
  })
  const paths = ['/api/habits', '/api/tasks']
  const first = new Set<string>()
  const oldBearer = new Map<string, string | null>()
  const observed: { path: string; status: number; newBearer: boolean }[] = []
  let release!: () => void
  const hold = new Promise<void>((resolve) => { release = resolve })
  await page.route((url) => paths.includes(url.pathname), async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const bearer = await request.headerValue('authorization')
    const response = await route.fetch()
    const initial = !first.has(path)
    if (initial) {
      first.add(path)
      oldBearer.set(path, bearer)
    }
    observed.push({ path, status: response.status(), newBearer: !initial && !!bearer && bearer !== oldBearer.get(path) })
    if (initial) await hold
    await route.fulfill({ response })
  })
  await page.goto('/login')
  const { secret: input } = await fillLogin(page)
  let refreshes = 0
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/auth/refresh') refreshes += 1
  })
  try {
    await input.press('Enter')
    await expect(page).toHaveURL('/dashboard')
    await expect.poll(() => observed.filter(({ status }) => status === 401).length).toBe(2)
  } finally {
    release()
  }
  await expect.poll(() => observed.filter(({ status, newBearer }) => status === 200 && newBearer).length).toBe(2)
  expect(observed).toHaveLength(4)
  expect(refreshes).toBe(1)
  await expect(page.getByText('自动化验收', { exact: true })).toBeVisible()
  await info.attach('并发续期状态（不含凭证）', { body: JSON.stringify({ observed, refreshes }), contentType: 'application/json' })
})

test('FastAPI 拒绝无效 Refresh Cookie，路由要求重新登录', async ({ page }) => {
  await page.context().addCookies([{
    name: refreshCookie, value: 'invalid-test-cookie', domain: new URL(appOrigin).hostname,
    path: '/api/auth', httpOnly: true, sameSite: 'Lax',
  }])
  const rejected = page.waitForResponse((response) => response.url().endsWith('/api/auth/refresh') && response.status() === 401)
  await page.goto('/tasks')
  const response = await rejected
  expect(await response.headerValue('set-cookie')).toBeNull()
  await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === '/tasks')
  await expect(page.getByText('登录已失效，请重新登录。')).toBeVisible()
})

async function confirmLogout(page: Page) {
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  await page.getByRole('button', { name: '确认退出' }).click()
}

for (const cookieMode of ['正常', '缺失', '无效'] as const) {
  test(`${cookieMode} Refresh Cookie 下退出可撤销会话，刷新后不能恢复`, async ({ signedIn: page, context, request }) => {
    const initialRestore = page.waitForResponse('**/api/auth/refresh')
    await page.goto('/settings')
    const access = (await (await initialRestore).json()).access_token as string
    await expect(page.getByRole('heading', { name: '当前账户' })).toBeVisible()
    const previous = (await context.cookies()).find(({ name }) => name === refreshCookie)
    if (!previous) throw new Error('缺少隔离测试 Cookie')
    if (cookieMode === '缺失') await context.clearCookies({ name: refreshCookie })
    if (cookieMode === '无效') await context.addCookies([{ ...previous, value: 'invalid-test-cookie' }])
    const completed = page.waitForResponse('**/api/auth/logout')
    await confirmLogout(page)
    const response = await completed
    expect(response.status()).toBe(204)
    expect(await response.headerValue('x-lifeos-logout')).toBe('revoked')
    expect(Boolean((await response.request().headerValue('authorization'))?.startsWith('Bearer '))).toBe(true)
    expect((await context.cookies()).some(({ name }) => name === refreshCookie)).toBe(false)
    expect((await request.get('/api/auth/me', { headers: { Authorization: 'Bearer ' + access } })).status()).toBe(401)
    expect((await request.post('/api/auth/refresh', {
      headers: { Origin: appOrigin, Cookie: refreshCookie + '=' + previous.value },
    })).status()).toBe(401)
    await expect(page).toHaveURL('/login')
    await page.reload()
    await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
    const reopened = await context.newPage()
    await reopened.goto('/settings')
    await expect(reopened).toHaveURL((url) => url.pathname === '/login')
    await reopened.close()
  })
}

test('两个标签页串行轮换，退出同步并撤销旧 Bearer 与 Cookie', async ({ signedIn: page, context, request }, info) => {
  const second = await context.newPage()
  let release!: () => void
  const hold = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/auth/refresh', async (route) => {
    await hold
    await route.continue()
  }, { times: 1 })
  let secondRefreshes = 0
  second.on('request', (item) => {
    if (new URL(item.url()).pathname === '/api/auth/refresh') secondRefreshes += 1
  })
  const firstRequested = page.waitForRequest('**/api/auth/refresh')
  const firstResponse = page.waitForResponse('**/api/auth/refresh')
  const secondResponse = second.waitForResponse('**/api/auth/refresh')
  const initial = (await context.cookies()).find(({ name }) => name === refreshCookie)
  if (!initial) throw new Error('隔离登录缺少刷新 Cookie')
  try {
    await page.goto('/tasks')
    await firstRequested
    await second.goto('/settings')
    await second.locator('#app[data-v-app]').waitFor()
    expect(secondRefreshes).toBe(0)
  } finally {
    release()
  }
  const responses = await Promise.all([firstResponse, secondResponse])
  expect(responses.map((response) => response.status())).toEqual([200, 200])
  const tokens = await Promise.all(responses.map(async (response) => (await response.json()).access_token as string))
  expect(Boolean(tokens[0] && tokens[1] && tokens[0] !== tokens[1])).toBe(true)
  expect(secondRefreshes).toBe(1)
  await expect(page).toHaveURL('/tasks')
  await expect(second.getByRole('heading', { name: '当前账户' })).toBeVisible()
  const current = (await context.cookies()).find(({ name }) => name === refreshCookie)
  expect(Boolean(current && current.value !== initial.value)).toBe(true)
  const logoutResponse = second.waitForResponse('**/api/auth/logout')
  await confirmLogout(second)
  expect((await logoutResponse).status()).toBe(204)
  await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === '/tasks')
  await expect(second).toHaveURL('/login')
  expect((await context.cookies()).some(({ name }) => name === refreshCookie)).toBe(false)
  const oldBearer = await request.get('/api/auth/me', { headers: { Authorization: 'Bearer ' + tokens[0] } })
  const oldCookie = await request.post('/api/auth/refresh', {
    headers: { Origin: appOrigin, Cookie: refreshCookie + '=' + current!.value },
  })
  expect([oldBearer.status(), oldCookie.status()]).toEqual([401, 401])
  const { secret } = await fillLogin(second, otherAccount)
  await secret.press('Enter')
  await expect(second).toHaveURL('/dashboard')
  await expect(page).toHaveURL('/tasks')
  await expect(page.getByText('第二个验收账号', { exact: true })).toBeVisible()
  await info.attach('跨标签页与退出状态（不含凭证）', {
    body: JSON.stringify({ rotation: [200, 200], secondRefreshes, logout: 204, oldBearer: 401, oldCookie: 401 }),
    contentType: 'application/json',
  })
})

test('旧标签页迟到的退出保留新账号和 Cookie', async ({ signedIn: oldTab, context }) => {
  await oldTab.addInitScript(() => {
    // 模拟旧页尚未收到广播。Cookie、登录和退出仍通过真实 HTTP。
    const NativeChannel = window.BroadcastChannel
    window.BroadcastChannel = class extends NativeChannel {
      constructor(name: string) {
        super(name)
        if (name === 'lifeos.auth.session.v3') Object.defineProperty(this, 'onmessage', { set() {} })
      }
    }
  })
  await oldTab.goto('/settings')
  await expect(oldTab.getByRole('heading', { name: '当前账户' })).toBeVisible()
  const newTab = await context.newPage()
  await newTab.goto('/settings')
  const firstLogout = newTab.waitForResponse('**/api/auth/logout')
  await confirmLogout(newTab)
  expect((await firstLogout).status()).toBe(204)
  await expect(newTab).toHaveURL('/login')
  const { secret } = await fillLogin(newTab, otherAccount)
  await secret.press('Enter')
  await expect(newTab.getByText('第二个验收账号', { exact: true })).toBeVisible()
  const newCookie = (await context.cookies()).find(({ name }) => name === refreshCookie)
  if (!newCookie) throw new Error('新会话缺少隔离测试 Cookie')
  const lateLogout = oldTab.waitForResponse('**/api/auth/logout')
  await confirmLogout(oldTab)
  const response = await lateLogout
  expect(response.status()).toBe(409)
  expect(await response.headerValue('x-lifeos-logout')).toBe('already-revoked')
  expect(await response.headerValue('set-cookie')).toBeNull()
  expect((await context.cookies()).some(({ name, value }) => name === refreshCookie && value === newCookie.value)).toBe(true)
  await expect(oldTab).toHaveURL('/login')
  await expect(newTab.getByText('第二个验收账号', { exact: true })).toBeVisible()
  await newTab.reload()
  await expect(newTab.getByText('第二个验收账号', { exact: true })).toBeVisible()
})

test('退出网络错误时本地立即退出，记录撤销未确认且不广播成功', async ({ signedIn: page, context, request }) => {
  const initialRestore = page.waitForResponse('**/api/auth/refresh')
  await page.goto('/settings')
  const access = (await (await initialRestore).json()).access_token as string
  const anotherTab = await context.newPage()
  await anotherTab.goto('/settings')
  await expect(anotherTab.getByRole('heading', { name: '当前账户' })).toBeVisible()
  const warning = page.waitForEvent('console', { predicate: (message) => message.type() === 'warning'
    && message.text() === '本地已退出，无法确认服务端会话撤销。' })
  await page.route('**/api/auth/logout', (route) => route.abort('failed'), { times: 1 })
  await confirmLogout(page)
  await expect(page).toHaveURL('/login')
  await warning
  await expect(anotherTab.getByRole('heading', { name: '当前账户' })).toBeVisible()
  expect((await request.get('/api/auth/me', { headers: { Authorization: 'Bearer ' + access } })).status()).toBe(200)
  await page.reload()
  await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
  await page.goto('/settings')
  await expect(page).toHaveURL((url) => url.pathname === '/login')
})

for (const feature of ['Web Locks', 'BroadcastChannel'] as const) {
  test(`缺少 ${feature} 时仅建立短时内存会话`, async ({ page }) => {
    await page.addInitScript((name) => {
      if (name === 'Web Locks') Object.defineProperty(navigator, 'locks', { value: undefined })
      else Object.defineProperty(window, 'BroadcastChannel', { value: undefined })
    }, feature)
    let refreshes = 0
    page.on('request', (item) => {
      if (new URL(item.url()).pathname === '/api/auth/refresh') refreshes += 1
    })
    await page.goto('/login')
    const { dialog, secret } = await fillLogin(page)
    await expect(dialog.getByRole('checkbox', { name: '自动登录' })).toBeDisabled()
    await secret.press('Enter')
    await expect(page).toHaveURL('/dashboard')
    await pushRoute(page, '/tasks')
    await expect(page).toHaveURL('/tasks')
    expect((await page.context().cookies()).some(({ name }) => name === refreshCookie)).toBe(false)
    await page.reload()
    await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === '/tasks')
    expect(refreshes).toBe(0)
  })
}

test('登录表单校验空值、显隐、在途去重并区分错误密码和断网', async ({ page }) => {
  let attempts = 0
  let releaseWrong!: () => void
  const holdWrong = new Promise<void>((resolve) => { releaseWrong = resolve })
  let releaseSuccess!: () => void
  const holdSuccess = new Promise<void>((resolve) => { releaseSuccess = resolve })
  await page.route('**/api/auth/login', async (route) => {
    attempts += 1
    if (attempts === 1) {
      await holdWrong
      await route.continue()
    } else if (attempts === 2) {
      await route.abort('failed')
    } else {
      await holdSuccess
      await route.continue()
    }
  })
  await page.goto('/login')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  const username = dialog.getByLabel('账号', { exact: true })
  const secret = dialog.getByLabel('密码', { exact: true })
  const submit = dialog.getByRole('button', { name: /^登\s*录$/ })
  await expect(username).toHaveAttribute('autocomplete', 'username')
  await expect(secret).toHaveAttribute('autocomplete', 'current-password')
  await submit.click()
  await expect(username).toBeFocused()
  await username.fill(account)
  await submit.click()
  await expect(secret).toBeFocused()
  expect(attempts).toBe(0)
  await secret.fill('sample')
  await dialog.getByRole('button', { name: '显示密码' }).press('Enter')
  await expect(secret).toHaveAttribute('type', 'text')
  await dialog.getByRole('button', { name: '隐藏密码' }).press('Enter')
  await expect(secret).toHaveAttribute('type', 'password')
  await secret.fill(`${password}x`)
  const first = page.waitForRequest('**/api/auth/login')
  await secret.press('Enter')
  await first
  try {
    await expect(submit).toBeDisabled()
    await expect(submit.getByRole('img', { name: 'loading' })).toBeVisible()
    await expect(dialog.locator('form')).toHaveAttribute('aria-busy', 'true')
    await page.keyboard.press('Enter')
    await page.keyboard.press('Enter')
    await dialog.locator('form').dispatchEvent('submit', { cancelable: true })
  } finally {
    releaseWrong()
  }
  const error = dialog.getByRole('alert')
  await expect(error).toHaveText('用户名或密码错误')
  expect(attempts).toBe(1)
  await expect(submit).toBeEnabled()
  await secret.fill(password)
  await secret.press('Enter')
  await expect(error).toHaveText('无法连接服务，请稍后重试')
  expect(attempts).toBe(2)
  await expect(page).toHaveURL(/\/login$/)
  await expect(submit).toBeEnabled()
  const box = await submit.boundingBox()
  if (!box) throw new Error('登录按钮没有可点击区域')
  const retry = page.waitForRequest('**/api/auth/login')
  try {
    await page.mouse.dblclick(box.x + box.width / 2, box.y + box.height / 2)
    await retry
    await expect(submit).toBeDisabled()
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
  } finally {
    releaseSuccess()
  }
  await expect(page).toHaveURL('/dashboard')
  expect(attempts).toBe(3)
})

test('游客注册使用独立路由，注册后仍可回到原目标', async ({ page }) => {
  await page.goto('/register?redirect=/habits')
  const register = page.getByRole('dialog', { name: '注册 LifeOS' })
  const username = 'register-e2e'
  await register.getByLabel('账号', { exact: true }).fill(username)
  await expect(register.getByLabel('账号', { exact: true })).toHaveAttribute('autocomplete', 'username')
  await register.getByLabel('昵称', { exact: true }).fill('新账户')
  const newPassword = register.getByLabel('密码', { exact: true })
  const confirm = register.getByLabel('确认密码', { exact: true })
  await expect(newPassword).toHaveAttribute('autocomplete', 'new-password')
  await expect(confirm).toHaveAttribute('autocomplete', 'new-password')
  await newPassword.fill(password)
  await confirm.fill(password)
  const response = page.waitForResponse((item) => item.url().endsWith('/api/auth/register') && item.status() === 201)
  await confirm.press('Enter')
  await response
  await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('redirect') === '/habits')
  const login = page.getByRole('dialog', { name: '登录 LifeOS' })
  await expect(login.getByRole('status')).toHaveText('注册成功，请登录。')
  await expect(login.getByLabel('账号', { exact: true })).toHaveValue(username)
  const secret = login.getByLabel('密码', { exact: true })
  expect(await secret.inputValue() === '').toBe(true)
  await secret.fill(password)
  await secret.press('Enter')
  await expect(page).toHaveURL(/\/habits$/)
  expect(await page.evaluate(() => localStorage.getItem('lifeos.auth.session') === null)).toBe(true)
})

test('登录忽略外站跳转参数，默认进入总览', async ({ page }) => {
  await page.goto('/login?redirect=%2F%2Fexample.com%2Ftasks')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
  await dialog.getByLabel('账号', { exact: true }).fill(account)
  const secret = dialog.getByLabel('密码', { exact: true })
  await secret.fill(password)
  await secret.press('Enter')
  await expect(page).toHaveURL('/dashboard')
})

test('记住密码交给浏览器，普通登录只用会话 Cookie 并能刷新恢复', async ({ page }) => {
  await page.addInitScript(() => {
    const probe = { requests: 0 }
    Object.assign(window, { lifeosPasswordProbe: probe })
    Object.defineProperty(window, 'PasswordCredential', { configurable: true, value: class {} })
    Object.defineProperty(navigator, 'credentials', {
      configurable: true,
      value: { store: () => { probe.requests += 1; return Promise.reject(new Error('浏览器拒绝保存')) } },
    })
  })
  let restores = 0
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/api/auth/refresh') restores += 1
  })
  await page.goto('/login')
  const { dialog, secret } = await fillLogin(page)
  await expect(dialog.getByRole('checkbox', { name: '自动登录' })).not.toBeChecked()
  const remember = dialog.getByRole('checkbox', { name: '记住密码' })
  await expect(remember).not.toBeChecked()
  await remember.check()
  await secret.press('Enter')
  await expect(page).toHaveURL('/dashboard')
  expect(await page.evaluate(() => (window as Window & { lifeosPasswordProbe: { requests: number } }).lifeosPasswordProbe.requests)).toBe(1)
  expect(await page.evaluate(() => localStorage.getItem('lifeos.auth.session') === null)).toBe(true)
  expect(await page.evaluate((value) => [JSON.stringify(localStorage), JSON.stringify(sessionStorage), document.cookie]
    .some((contents) => contents.includes(value)), password)).toBe(false)
  expect((await page.context().cookies()).some(({ name, expires, httpOnly }) =>
    name === refreshCookie && expires === -1 && httpOnly)).toBe(true)
  await pushRoute(page, '/tasks')
  await expect(page).toHaveURL('/tasks')
  await page.reload()
  await expect(page).toHaveURL('/tasks')
  await expect(page.getByText('自动化验收', { exact: true })).toBeVisible()
  expect(restores).toBe(2)
})

for (const width of [1440, 768, 375]) {
  test(`登录页在 ${width}px 保持标题两行且表单不溢出`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/login')
    const title = page.getByRole('heading', { level: 1 })
    await expect(title).toBeVisible()
    expect(await title.locator('span').evaluateAll((lines) => lines.map((line) => {
      const text = document.createRange()
      text.selectNodeContents(line)
      return text.getClientRects().length
    }))).toEqual([1, 1])
    await page.getByRole('button', { name: '登录', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '登录 LifeOS' })
    await expect(dialog).toBeVisible()
    const box = await dialog.boundingBox()
    expect(box).not.toBeNull()
    expect(box!.x).toBeGreaterThanOrEqual(0)
    expect(box!.x + box!.width).toBeLessThanOrEqual(width)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    const register = dialog.getByRole('button', { name: '去注册' })
    await register.press('Enter')
    await expect(page).toHaveURL('/register')
    await expect(page.getByRole('dialog', { name: '注册 LifeOS' })).toBeVisible()
  })
}
